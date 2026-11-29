"""Risk mode for theme runs (theme-risk-mode slice 2): risk theme, assess_risk, the run row and the two endpoints."""

from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from arp.api import deps, run_scheduling
from arp.api.auth import Principal, current_user
from arp.api.routers import themes
from arp.config import Settings, get_settings
from arp.llm.factory import build_llm_client
from arp.research.pipeline import create_theme_run, execute_theme_run
from arp.research.risk_mode import assess_risk, build_risk_theme, create_risk_theme_run
from arp.schemas.common import CompanyRef, SourceDocument
from arp.schemas.thematic import CompanyMatch, ThemeDefinition

T = build_risk_theme("Water scarcity", ["water scarcity", "drought"])
D_SEC = ["Item 1A. Risk Factors", "Competition is intense.", "Drought could stop production at two plants.",
         "We recycle water at both plants.", "Item 1B. Unresolved Staff Comments", "Water scarcity is a global issue."]
D_OUT = ["Item 1A. Risk Factors", "Competition is intense.", "Item 1B. Unresolved Staff Comments",
         "Water scarcity is a global issue."]
D_NOSEC = ["Our plants need water.", "Droughts hit our region in 2025."]
D_TOC = ["Item 1A. Risk Factors 12", "Item 1B. Unresolved Staff Comments 20", "Drought is mentioned in our letter.",
         "Item 1A. Risk Factors", "Competition is intense.", "We rely on rain.", "Our suppliers face more storms.",
         "Item 1B. Unresolved Staff Comments"]
D_20F = ["Item 3. Key Information", "Our 2025 drought report is online.", "D. Risk Factors", "Competition is intense.",
         "Drought could reduce our harvest.", "Item 4. Information on the Company"]


def doc(lines, **kw) -> SourceDocument:
    return SourceDocument(company_id="x", doc_type=kw.pop("doc_type", "10-K"), title="t", full_text="\n".join(lines), **kw)


def matches(*verdicts, theme=T) -> list[CompanyMatch]:
    return [CompanyMatch(company_id="x", name="X", activity_id=a.activity_id, activity_name="any", verdict=v,
                         exposure_estimate="none", confidence=0.5, adjudicator_rationale="r") for a, v in zip(theme.activities, verdicts, strict=True)]


OPS = ("include", "exclude", "exclude")


@pytest.fixture
def env(tmp_path, monkeypatch):
    stand = tmp_path / "standins"
    (stand / "model").mkdir(parents=True)
    (stand / "model" / "MitigationQuotes.json").write_text(json.dumps([{"output": {"quotes": []}}]))
    for k, v in {"ARP_STANDINS_DIR": stand, "ARP_HYBRID_RETRIEVAL_ENABLED": "false",
                 "ARP_MODELS_UNIVERSE_FUNNEL_ENABLED": "false"}.items():
        monkeypatch.setenv(k, str(v))
    for key in ("ARP_ANTHROPIC_API_KEY", "ARP_GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield stand
    get_settings.cache_clear()


def calls(stand, name=None) -> int:
    path = stand / "calls.jsonl"
    lines = path.read_text().splitlines() if path.exists() else []
    return sum(name is None or f'"name": "{name}"' in line for line in lines)


def assess(docs, verdicts, theme=T):
    risk, _ = asyncio.run(assess_risk(theme, docs, matches(*verdicts, theme=theme), build_llm_client(get_settings())))
    return risk


def test_build_risk_theme():
    assert T.kind == "risk" and T.name == "Water scarcity" and T.risk_terms == ["water scarcity", "drought"]
    assert [(a.activity_id, a.name) for a in T.activities] == [
        ("risk_operations", "Operations"), ("risk_supply_chain", "Supply chain"), ("risk_regulation", "Regulation")]
    assert all(a.seed_keywords == ["water scarcity", "drought"] and "Water scarcity" in a.in_scope_description
               for a in T.activities)
    t = build_risk_theme(" Water scarcity ", [" drought ", "Drought", "", "water stress"], ["cooling water", "drought"])
    assert t.name == "Water scarcity" and t.risk_terms == ["drought", "water stress"]
    assert all(a.seed_keywords == ["drought", "water stress", "cooling water"] for a in t.activities)
    with pytest.raises(ValueError, match="Provide a topic."):
        build_risk_theme("  ", ["drought"])
    with pytest.raises(ValueError, match="Provide at least one search term."):
        build_risk_theme("Water", [" ", ""])


def test_disclosed_with_stated_mitigation(env):
    (env / "model" / "MitigationQuotes.json").write_text(json.dumps([{"output": {"quotes": ["We recycle water at both plants."]}}]))
    d = doc(D_SEC)
    risk = assess([d], OPS)
    assert (risk.label, risk.channels, risk.mitigation, risk.mitigation_quotes) == (
        "exposed_disclosed", ["Operations"], "stated", ["We recycle water at both plants."])
    assert risk.disclosure.model_dump() == {"term": "drought", "quote": "Drought could stop production at two plants.",
                                            "doc_id": d.doc_id, "page": None, "where": "risk_section"}


def test_ungrounded_mitigation_is_none_stated(env):
    (env / "model" / "MitigationQuotes.json").write_text(json.dumps([{"output": {"quotes": ["We pray for rain."]}}]))
    risk = assess([doc(D_SEC)], OPS)
    assert (risk.mitigation, risk.mitigation_quotes) == ("none_stated", [])


def test_labels_without_mitigation_call(env):
    r = assess([doc(D_OUT)], ("include", "include", "exclude"))
    assert (r.label, r.channels, r.disclosure, r.mitigation) == ("exposed_undisclosed", ["Operations", "Supply chain"], None, None)
    r = assess([doc(D_SEC)], ("exclude",) * 3)
    assert (r.label, r.disclosure.quote, r.mitigation) == ("not_exposed", "Drought could stop production at two plants.", None)
    assert (assess([doc(D_SEC)], ("uncertain",) * 3).label, assess([doc(D_SEC)], ("uncertain",) * 3).channels) == ("not_exposed", [])
    r = assess([], ("uncertain",) * 3)
    assert (r.label, r.channels, r.disclosure, r.mitigation) == ("not_assessed", [], None, None)
    assert assess([doc(D_TOC)], OPS).disclosure is None
    arid = build_risk_theme("Drylands", ["arid"])
    assert assess([doc(["Item 1A. Risk Factors", "We sell aridity sensors.", "Item 1B. Unresolved Staff Comments"])], OPS,
                  theme=arid).label == "exposed_undisclosed"
    assert calls(env) == 0


def test_disclosure_where_page_and_document_order(env):
    r = assess([doc(D_NOSEC)], OPS)
    assert (r.label, r.disclosure.term, r.disclosure.quote, r.disclosure.where) == (
        "exposed_disclosed", "drought", "Droughts hit our region in 2025.", "document")
    r = assess([doc(D_20F, doc_type="other")], OPS)
    assert (r.disclosure.quote, r.disclosure.where) == ("Drought could reduce our harvest.", "risk_section")
    r = assess([doc(["Annual report", "Risk report", "Drought could stop our plants."], page_breaks=[0, 14])], OPS)
    assert (r.disclosure.page, r.disclosure.where) == (2, "risk_section")
    nosec = doc(D_NOSEC)
    assert assess([doc(D_OUT), nosec], OPS).disclosure.doc_id == nosec.doc_id


class _Registry:
    def __init__(self, docs):
        self.docs = docs

    async def fetch_all(self, company):
        return self.docs


def _stand_ins(stand):
    (stand / "model" / "AdjudicatorOutput.json").write_text(json.dumps([{"output": {
        "verdict": "include", "confidence": 0.9, "adjudicator_rationale": "r", "exposure_estimate": "significant",
        "citations": []}}]))
    (stand / "model" / "AgentOpinion.json").write_text(json.dumps(
        [{"output": {"stance": "s", "rationale": "r", "citations": [], "exposure_estimate": "significant"}}]))


def test_risk_run_row_has_risk(env, run_store):
    _stand_ins(env)
    settings = get_settings()
    x = CompanyRef(company_id="x", name="X")
    run_id = create_risk_theme_run("Water scarcity", ["water scarcity", "drought"], [x], settings, run_store)
    theme = ThemeDefinition.model_validate_json((run_store.run_dir(run_id) / "theme.json").read_text())
    asyncio.run(execute_theme_run(run_id, theme, [x], llm=build_llm_client(settings), registry=_Registry([doc(D_SEC)]),
                                  settings=settings, run_store=run_store))
    [row] = run_store.read_results(run_id)
    assert set(row) - {"_key"} == {"company_matches", "risk"} and len(row["company_matches"]) == 3
    assert row["risk"]["label"] == "exposed_disclosed"
    assert row["risk"]["channels"] == ["Operations", "Supply chain", "Regulation"]


def test_activity_run_row_unchanged(env, run_store):
    _stand_ins(env)
    settings = get_settings()
    x = CompanyRef(company_id="x", name="X")
    theme = ThemeDefinition.model_validate({"name": "t", "description": "d", "activities": [
        {"name": "a", "in_scope_description": "i", "out_of_scope_description": "o", "seed_keywords": ["drought"]}]})
    run_id = create_theme_run(theme, [x], settings, run_store)
    asyncio.run(execute_theme_run(run_id, theme, [x], llm=build_llm_client(settings), registry=_Registry([doc(D_SEC)]),
                                  settings=settings, run_store=run_store))
    [row] = run_store.read_results(run_id)
    assert set(row) - {"_key"} == {"company_matches"} and calls(env, "MitigationQuotes") == 0


@pytest.fixture
def client(env, run_store, monkeypatch):
    jobs = []

    class _Launcher:
        def launch(self, run_id, job):
            jobs.append(job)

    monkeypatch.setattr(run_scheduling, "get_job_launcher", _Launcher)
    app = FastAPI()
    app.include_router(themes.router)
    app.dependency_overrides[deps.settings_dep] = lambda: Settings()
    app.dependency_overrides[deps.get_run_store] = lambda: run_store
    app.dependency_overrides[deps.get_registry] = lambda: _Registry([])
    app.dependency_overrides[current_user] = lambda: Principal(user_id="u", name="U", role="analyst")
    c = TestClient(app)
    c.jobs = jobs
    return c


def test_post_risk_run(client, run_store):
    body = {"topic": "Water scarcity", "search_terms": [" drought ", "Drought", "water stress"],
            "companies": [{"company_id": "a", "name": "A"}, {"company_id": "b", "name": "B"}]}
    res = client.post("/api/themes/risk-runs", json=body)
    assert res.status_code == 200, res.text
    assert set(res.json()) == {"run_id", "theme_id", "company_count"} and res.json()["company_count"] == 2
    m = run_store.load_manifest(res.json()["run_id"])
    assert (m.run_type, m.params["mode"], m.params["topic"], m.params["search_terms"], m.params["taxonomy_id"]) == (
        "theme", "risk", "Water scarcity", ["drought", "water stress"], None)
    assert m.params["theme_id"] == res.json()["theme_id"]
    asyncio.run(client.jobs[0]())
    risk = client.get(f"/api/themes/runs/{m.run_id}/risk").json()
    assert risk["counts"] == {"exposed_disclosed": 0, "exposed_undisclosed": 0, "not_exposed": 0, "not_assessed": 2}
    for patch, detail in (({"topic": "  "}, "Provide a topic."), ({"search_terms": ["", " "]}, "Provide at least one search term."),
                          ({"companies": None}, "Provide either `companies` or `universe_path`.")):
        res = client.post("/api/themes/risk-runs", json={**body, **patch})
        assert (res.status_code, res.json()["detail"]) == (400, detail)


def test_get_risk(client, run_store):
    from arp.orchestration.job_manager import JobManager

    run_id = JobManager(run_store).create_run("theme", {"mode": "risk", "topic": "Water scarcity"}, 3).run_id
    for cid, label in (("a", "exposed_disclosed"), ("b", "not_exposed"), ("c", "exposed_disclosed")):
        run_store.append_result(run_id, {"key": cid, "company_matches": [], "risk": {
            "company_id": cid, "name": cid, "label": label, "channels": [], "disclosure": None, "mitigation": None}})
    res = client.get(f"/api/themes/runs/{run_id}/risk")
    assert res.status_code == 200 and set(res.json()) == {"topic", "counts", "results"}
    assert res.json()["counts"] == {"exposed_disclosed": 2, "exposed_undisclosed": 0, "not_exposed": 1, "not_assessed": 0}
    assert [r["company_id"] for r in res.json()["results"]] == ["a", "b", "c"]
    other = JobManager(run_store).create_run("theme", {}, 1).run_id
    for rid in (other, "run_missing"):
        res = client.get(f"/api/themes/runs/{rid}/risk")
        assert (res.status_code, res.json()["detail"]) == (404, "Not a risk run.")


def test_stored_theme_without_kind_loads():
    t = ThemeDefinition.model_validate_json('{"name": "t", "description": "d"}')
    assert (t.kind, t.risk_terms) == ("activity", [])

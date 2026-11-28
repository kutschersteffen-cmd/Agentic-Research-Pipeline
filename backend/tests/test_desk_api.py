"""Research Desk slice 1, the unit rows of spec research-desk-wave1 (AC-17, AC-29, AC-30, AC-31, AC-85), over HTTP
with the stand-in model."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from arp.api.auth import Principal, current_user
from arp.api.main import app
from arp.config import get_settings
from arp.db import models as m
from arp.db.session import transaction

ALICE = Principal(user_id="alice", name="alice", role="analyst")
GROUP = "Group capex: EUR 3,100 million."
ANSWER = {"output": {"sentences": [{"text": "Group capex was EUR 3,100 million.",
                                    "citations": [{"source": 1, "quote": GROUP}]}]}}


class Env:
    def __init__(self, client, folder):
        self.client, self.folder = client, folder

    def answer(self, entry=ANSWER):
        (self.folder / "model" / "DeskAnswer.json").write_text(json.dumps(entry))

    def model_calls(self, name):
        path = self.folder / "calls.jsonl"
        return [c for c in map(json.loads, path.read_text().splitlines()) if c.get("name") == name] if path.exists() else []

    def chat(self, ref="beta"):
        cid = self.client.post("/api/desk/chats", json={}).json()["id"]
        assert self.client.put(f"/api/desk/chats/{cid}/scope", json={"items": [{"kind": "company", "ref": ref}]}).status_code == 200
        return cid

    def ask(self, cid, question="capex", mode="quick"):
        r = self.client.post(f"/api/desk/chats/{cid}/turns", json={"question": question, "mode": mode})
        assert r.status_code == 202, r.text
        return r.json()["turn_id"]

    def wait(self, tid, timeout=30.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            out = self.client.get(f"/api/desk/turns/{tid}").json()
            if out["status"] != "running":
                return out
            time.sleep(0.05)
        raise AssertionError(f"turn {tid} still running")


@pytest.fixture
def env(pg, tmp_path, monkeypatch):
    folder = tmp_path / "standins"
    (folder / "model").mkdir(parents=True)
    docs = tmp_path / "documents"
    (docs / "beta" / "other").mkdir(parents=True)
    (docs / "beta" / "other" / "beta-2025.txt").write_text(
        "Capital expenditure in 2025 amounted to EUR 6,400 million.\nInvestments in renewables and grids: "
        f"EUR 1,900 million.\n{GROUP}\n")
    for name, value in {"STANDINS_DIR": folder, "DOCUMENTS_DIR": docs, "RUNS_DIR": tmp_path / "runs",
                        "DOCUMENT_STORE_DIR": tmp_path / "store", "XBRL_DIR": tmp_path / "xbrl", "HYBRID_RETRIEVAL_ENABLED": "false",
                        "RERANK_ENABLED": "false"}.items():
        monkeypatch.setenv(f"ARP_{name}", str(value))
    monkeypatch.delenv("ARP_ANTHROPIC_API_KEY", raising=False)
    get_settings.cache_clear()
    app.dependency_overrides[current_user] = lambda: ALICE
    with TestClient(app) as c:  # one event loop for the test, so a background turn keeps running
        e = Env(c, folder)
        e.answer()
        yield e
    app.dependency_overrides.pop(current_user, None)


def test_ac17_quick_never_reranks(env, monkeypatch):
    monkeypatch.setenv("ARP_RERANK_ENABLED", "true")
    get_settings.cache_clear()
    out = env.wait(env.ask(env.chat()))
    assert out["status"] == "done"
    assert next(s for s in out["stages"] if s["name"] == "rank")["status"] == "skipped"
    assert out["sources"] and all("rerank" not in s["scores"] for s in out["sources"])


def test_ac29_first_question_names_the_chat(env):
    cid = env.chat()
    question = "How much capex went to renewables and grids in 2025, and what share of group capex is that?"[:70]
    env.wait(env.ask(cid, question))
    assert env.client.get(f"/api/desk/chats/{cid}").json()["title"] == question[:60]


def test_ac30_stale_running_turn_is_reaped(env):
    cid = env.chat()
    with transaction() as s:
        old = m.DeskTurn(chat_id=cid, user_id="alice", question="old", mode="quick", stages=[],
                         updated_at=datetime.now(UTC) - timedelta(minutes=11))
        s.add(old)
        s.flush()
        old_id = old.id
    new_id = env.ask(cid)
    out = env.client.get(f"/api/desk/turns/{old_id}").json()
    assert (out["status"], out["error"]) == ("failed", "interrupted")
    env.wait(new_id)


def test_ac31_prompt_holds_earlier_questions(env):
    cid = env.chat()
    env.wait(env.ask(cid, "first question about capex"))
    env.wait(env.ask(cid, "second question about grids"))
    env.wait(env.ask(cid, "third"))
    prompt = env.model_calls("DeskAnswer")[-1]["prompt"]
    assert "first question about capex" in prompt and "second question about grids" in prompt


def test_ac85_chat_list_holds_20(env):
    for _ in range(21):
        assert env.client.post("/api/desk/chats", json={}).status_code == 201
    assert len(env.client.get("/api/desk/chats").json()) == 20


def _events(body):
    return [(b.split("\n")[0].removeprefix("event: "), json.loads(b.split("\n")[1].removeprefix("data: ")))
            for b in body.strip().split("\n\n")]


def test_event_stream_of_a_done_turn(env):  # slice 2: AC-32's shape, and AC-35's owner rule
    tid = env.ask(env.chat())
    env.wait(tid)
    r = env.client.get(f"/api/desk/turns/{tid}/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _events(r.text)
    assert [e for e, _ in events] == ["stage"] * 6 + ["end"]
    assert [d["name"] for _, d in events[:6]] == ["pick_sources", "split", "search", "rank", "write", "check"]
    assert events[-1][1] == {"status": "done"}
    app.dependency_overrides[current_user] = lambda: Principal(user_id="bob", name="bob", role="analyst")
    r = env.client.get(f"/api/desk/turns/{tid}/events")
    assert (r.status_code, r.json()["detail"]) == (404, "Turn not found")


def test_event_stream_follows_a_running_turn(env):  # slice 2: AC-33
    env.answer({**ANSWER, "delay_seconds": 2})
    tid = env.ask(env.chat())
    events = _events(env.client.get(f"/api/desk/turns/{tid}/events").text)
    assert any(e == "stage" and d["status"] == "running" for e, d in events)
    assert events[-1] == ("end", {"status": "done"})


def _review(run_id, company, field_id, value, *decisions):
    """A review item for `company` in run `run_id` with its decisions in order: (decision, edited_value)."""
    with transaction() as s:
        if s.get(m.Run, run_id) is None:
            s.add(m.Run(run_id=run_id, run_type="extraction", status=m.RunStatus.PENDING))
            s.flush()
        item = m.ReviewItem(run_id=run_id, item_key=f"{company}|{field_id}", payload={
            "company_id": company, "field_id": field_id, "period_end": "2025-12-31",
            "field": {"field_id": field_id, "value": value, "unit": "EUR m"}})
        s.add(item)
        s.flush()
        for decision, edited in decisions:
            s.add(m.ReviewDecision(run_id=run_id, review_item_id=item.id, decision=decision, row={},
                                   edited_value=edited))


def _xbrl(env):
    from arp.xbrl_pipeline.models import FactRow
    from arp.xbrl_pipeline.store import XbrlStore

    store = XbrlStore(get_settings().xbrl_dir)
    store.set_meta("0000000001", source_sha="0" * 64, tags=None, company_id="beta", company_name=None, fact_count=1)
    store.write_facts("0000000001", [FactRow(
        company_id="beta", cik="0000000001", taxonomy="us-gaap", concept="CapitalExpenditure", unit="USD",
        value=6400000000.0, period_start="2025-01-01", period_end="2025-12-31", fiscal_year=2025, fiscal_period="FY",
        form="10-K", filed="2026-02-01", accession=None, source_sha="0" * 64)])


def _saved(out):
    return [s for s in out["sources"] if s["kind"] in ("review_value", "xbrl_fact")]


def test_slice3_reviewed_values_latest_decision_wins(env):  # AC-51, AC-52, AC-53, AC-56
    _review("r1", "beta", "capex_total", 6400, ("approve", None))
    _review("r1", "beta", "capex_grid", 1900, ("approve", None), ("reject", None))
    _review("r1", "beta", "capex_wind", 900, ("approve", None), ("edit", {"value": 950}))
    cid, question = env.chat(), "capex_total capex_grid capex_wind"
    out = env.wait(env.ask(cid, question))
    saved = _saved(out)
    assert {s["field_id"]: (s["value"], s["decision"]) for s in saved} == {
        "capex_total": (6400, "approve"), "capex_wind": (950, "edit")}
    total = next(s for s in saved if s["field_id"] == "capex_total")
    assert total["text"] == "beta · capex_total · 2025-12-31 · 6400 EUR m · reviewed value, run r1"
    assert out["stages"][0]["detail"]["saved_rows"] == 2
    env.answer({"output": {"sentences": [{"text": "6400.", "citations": [{"source": total["n"], "quote": "6400 EUR m"}]}]}})
    out = env.wait(env.ask(cid, question))  # the same question: the same sources, numbered the same
    [sentence] = out["answer"]["sentences"]
    assert sentence["status"] == "found"
    assert (sentence["citations"][0]["source_kind"], sentence["citations"][0]["grounded"]) == ("review_value", True)


def test_slice3_run_scope_keeps_its_runs_values(env, monkeypatch):  # AC-57
    monkeypatch.setattr("arp.research_desk.turn.scope_companies", lambda kind, ref: ["beta"])
    monkeypatch.setattr("arp.api.routers.desk.scope_companies", lambda kind, ref: ["beta"])
    monkeypatch.setattr("arp.api.routers.desk.get_run_store", lambda: type("S", (), {"load_manifest": lambda self, r: {}})())
    _review("r1", "beta", "capex_total", 6400, ("approve", None))
    _review("r2", "beta", "capex_total", 6500, ("approve", None))
    cid = env.client.post("/api/desk/chats", json={}).json()["id"]
    assert env.client.put(f"/api/desk/chats/{cid}/scope", json={"items": [{"kind": "run", "ref": "r1"}]}).status_code == 200
    out = env.wait(env.ask(cid, "capex_total"))
    assert [s["run_id"] for s in _saved(out)] == ["r1"]


def test_slice3_xbrl_facts_and_company_counts(env):  # AC-54, AC-58
    _xbrl(env)
    _review("r1", "beta", "capex_total", 6400, ("approve", None))
    out = env.wait(env.ask(env.chat(), "CapitalExpenditure"))
    [fact] = [s for s in out["sources"] if s["kind"] == "xbrl_fact"]
    assert (fact["cik"], fact["value"], fact["form"]) == ("0000000001", 6400000000, "10-K")
    assert fact["text"] == "CapitalExpenditure · FY2025 FY · 6400000000 USD · XBRL fact, 10-K filed 2026-02-01"
    [beta] = env.client.get("/api/desk/companies", params={"q": "bet"}).json()["items"]
    assert beta == {"company_id": "beta", "name": "beta", "reports": 1, "reviewed_values": 1,
                    "xbrl_first_year": 2025, "xbrl_last_year": 2025}


def test_slice3_saved_rows_capped_at_20(env):  # AC-55
    for i in range(30):
        _review("r1", "beta", f"capex_{i}", i, ("approve", None))
    out = env.wait(env.ask(env.chat(), "reviewed value"))
    assert len(_saved(out)) <= 20
    assert out["stages"][0]["detail"]["saved_rows"] == len(_saved(out))

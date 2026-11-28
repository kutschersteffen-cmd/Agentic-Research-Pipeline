"""`arp golden-set funnel-tune` (spec theme-funnel-tuning, slice 2). Model stand-ins only, no real model call."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arp.cli import app
from arp.config import get_settings

EXPOSURE = Path(__file__).parent / "golden" / "exposure"

CASES = [  # case, split, label, rerank, P1, N (None rerank: no file)
    ("t1", "tune", "core", 3.0, 0.95, 0.10),
    ("t2", "tune", "core", 2.0, 0.85, 0.10),
    ("t3", "tune", "peripheral", 2.5, 0.70, 0.20),
    ("t4", "tune", "not", 1.0, 0.90, 0.10),
    ("t5", "tune", "not", 2.8, 0.60, 0.10),
    ("t6", "tune", "not", 3.0, 0.95, 0.97),
    ("t7", "tune", "core", None, None, None),
    ("h1", "holdout", "core", 3.0, 0.75, 0.10),
    ("h2", "holdout", "peripheral", 1.5, 0.90, 0.10),
    ("h3", "holdout", "not", 2.5, 0.65, 0.10),
]
P1 = "The company researches, develops, pilots, manufactures or sells Electrolysers."
N = "Buys electrolysers."
F0 = {"default": {"k1": 25, "k2": 6, "t_rerank": 1.5, "t_entail": 0.8}}
BLOCK = """tune: assessed positives 3, assessed not 3, not assessed 1
fitted: t_rerank 2.000, t_entail 0.700, k1 25, k2 6
tune recall: 1.000 (3/3)
tune not kept: 0.000 (0/3)
holdout: assessed positives 2, assessed not 1, not assessed 0
holdout recall: 0.500 (1/2)
holdout not kept: 0.000 (0/1)
Holdout recall 0.500 is below 0.95; thresholds not written."""


def _set(root):
    rows = [{"case_id": c, "company": c.upper(), "label": lab, "role": "r", "rationale": "x", "split": split,
             "label_sources": ["https://example.com/a"], "documents": [{"url": "https://example.com/d.pdf"}]}
            for c, split, lab, *_ in CASES]
    root.mkdir()
    (root / "cases.json").write_text(json.dumps({"set_id": "fixture_tune", "kind": "activity", "subject": "s",
                                                 "labels": ["core", "peripheral", "not"], "checked_on": "2026-11-26",
                                                 "cases": rows}))
    tax = json.loads((EXPOSURE / "electrolyser_makers/taxonomies/tax_electrolyser_makers/v1.json").read_text())
    tax["taxonomy_id"], tax["version"] = "tax_fixture_tune", 1
    tax["theme"].update(theme_id="theme_fixture_tune", description="", technologies=[], definitions=[])
    tax["theme"]["activities"] = [{**tax["theme"]["activities"][0], "name": "Electrolysers",
                                   "in_scope_description": "Makes electrolysers.", "out_of_scope_description": N,
                                   "seed_keywords": ["electrolyser"], "contrast_statements": []}]
    d = root / "taxonomies" / "tax_fixture_tune"
    d.mkdir(parents=True)
    (d / "latest.json").write_text('{"latest_version": 1}')
    (d / "v1.json").write_text(json.dumps(tax))


@pytest.fixture
def env(tmp_path, monkeypatch):
    docs, standins, f0 = tmp_path / "docs", tmp_path / "standins", tmp_path / "f0.json"
    standins.mkdir()
    f0.write_text(json.dumps(F0))
    rerank, nli = {}, {}
    for case, _, _, r, p1, n in CASES:
        if r is None:
            continue
        text = f"Electrolyser passage {case}."
        f = docs / case / "annual_report" / f"{case}.txt"
        f.parent.mkdir(parents=True)
        f.write_text(text)
        rerank[text], nli[text] = r, {P1: p1, N: n}
    prov = {"model": "m", "revision": "x", "where": "local"}
    monkeypatch.setattr("arp.models.embed", lambda texts, load=None: (np.array([[1.0, 0.0]] * len(texts)), prov))
    monkeypatch.setattr("arp.models.rerank", lambda q, texts, **k: ([rerank.get(t, 0.0) for t in texts], prov))
    monkeypatch.setattr("arp.models.classify", lambda texts, labels, **k: (
        [{lab: nli.get(t, {}).get(lab, 0.0) for lab in labels} for t in texts], prov))
    for k, v in {"ARP_STANDINS_DIR": standins, "ARP_HYBRID_RETRIEVAL_ENABLED": "false",
                 "ARP_FUNNEL_THRESHOLDS_PATH": f0, "ARP_DOCUMENT_CACHE_ENABLED": "false"}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr("arp.db.session.require_postgres", lambda s: None)
    monkeypatch.setattr("arp.db.session.require_cutover", lambda s: None)
    for key in ("ARP_ANTHROPIC_API_KEY", "ARP_GEMINI_API_KEY"):  # stand-ins refuse a real key
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    _set(tmp_path / "T")
    yield tmp_path, nli
    get_settings.cache_clear()


def _tune(env, *args):
    root = env[0]
    return CliRunner().invoke(app, ["golden-set", "funnel-tune", "--set", str(root / "T"),
                                    "--documents-dir", str(root / "docs"), *args])


def test_fit_fails_the_holdout_check_and_writes_nothing(env):
    r = _tune(env)
    assert r.exit_code == 1, r.output
    assert BLOCK in r.output
    assert (env[0] / "f0.json").read_text() == json.dumps(F0)


def test_passing_fit_writes_the_tuned_entry(env):
    f0 = env[0] / "f0.json"
    r = _tune(env, "--min-recall", "0.5")
    assert r.exit_code == 0, r.output
    assert "fitted: t_rerank 2.000, t_entail 0.700, k1 25, k2 6" in r.output
    assert f"Holdout recall 0.500 meets 0.5; wrote theme_fixture_tune to {f0}." in r.output
    data = json.loads(f0.read_text())
    assert list(data) == ["default", "theme_fixture_tune"] and data["default"] == F0["default"]
    entry = data["theme_fixture_tune"]
    assert {k: entry[k] for k in ("k1", "k2", "t_rerank", "t_entail")} == {"k1": 25, "k2": 6, "t_rerank": 2.0, "t_entail": 0.7}
    tuned = entry.pop("tuned")
    assert list(entry) == ["k1", "k2", "t_rerank", "t_entail"]
    tuned.pop("created_at")
    assert tuned == {"set_id": "fixture_tune", "taxonomy_id": "tax_fixture_tune", "taxonomy_version": 1,
                     "min_recall": 0.5, "tune_recall": 1.0, "holdout_recall": 0.5, "holdout_positives": 2}
    calls = env[0] / "standins" / "calls.jsonl"
    assert not calls.exists() or '"kind": "model"' not in calls.read_text()


def test_no_candidate_keeps_the_tune_positives(env):
    env[1]["Electrolyser passage t3."][N] = 0.80
    r = _tune(env)
    assert r.exit_code == 1
    assert "No thresholds keep 0.95 of tune positives; thresholds not written." in r.output
    assert not any(line.startswith("holdout:") for line in r.output.splitlines())
    assert (env[0] / "f0.json").read_text() == json.dumps(F0)


def test_model_failure_writes_nothing(env, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("models missing")

    monkeypatch.setattr("arp.models.classify", broken)
    r = _tune(env)
    assert r.exit_code == 1
    assert "The funnel models could not run: models missing" in r.output
    assert (env[0] / "f0.json").read_text() == json.dumps(F0)


def test_refusals(env, tmp_path):
    r = CliRunner().invoke(app, ["golden-set", "funnel-tune", "--set", "water_scarcity_exposed",
                                 "--documents-dir", str(tmp_path / "empty")])
    assert r.exit_code == 1 and "Risk sets can't be scored yet: water_scarcity_exposed" in r.output
    r = CliRunner().invoke(app, ["golden-set", "funnel-tune", "--set", "no_such_set"])
    assert r.exit_code == 1 and "Golden set not found: no_such_set" in r.output

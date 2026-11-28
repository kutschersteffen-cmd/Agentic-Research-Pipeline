"""Calibrated confidence (spec theme-precision-scorecard, slice 2)."""

from __future__ import annotations

import asyncio
import json
import logging

import pytest
from typer.testing import CliRunner

from arp.cli import app
from arp.config import Settings, get_settings
from arp.llm.factory import build_llm_client
from arp.research.match_graph import match_company_activity
from arp.schemas.common import CompanyRef, SourceDocument
from arp.schemas.thematic import ActivityDefinition

AC5 = [{"low": 0.9, "high": 1.0, "calls": 2, "correct": 2, "rate": 1.0},
       {"low": 0.7, "high": 0.9, "calls": 1, "correct": 1, "rate": 1.0},
       {"low": 0.5, "high": 0.7, "calls": 2, "correct": 0, "rate": 0.0},
       {"low": 0.0, "high": 0.5, "calls": 0, "correct": 0, "rate": None}]
R2 = [{"low": 0.9, "high": 1.0, "calls": 4, "correct": 3, "rate": 0.75},
      {"low": 0.7, "high": 0.9, "calls": 4, "correct": 3, "rate": 0.75},
      {"low": 0.5, "high": 0.7, "calls": 3, "correct": 1, "rate": 0.333},
      {"low": 0.0, "high": 0.5, "calls": 0, "correct": 0, "rate": None}]
AC20_BINS = [{"low": 0.9, "high": 1.0, "calls": 6, "correct": 5, "rate": 0.833},
             {"low": 0.7, "high": 0.9, "calls": 5, "correct": 4, "rate": 0.8},
             {"low": 0.5, "high": 0.7, "calls": 5, "correct": 1, "rate": 0.2},
             {"low": 0.0, "high": 0.5, "calls": 0, "correct": 0, "rate": None}]
TEXT = "We manufacture electrolyser stacks."


def _report(path, **splits):
    path.write_text(json.dumps({"set_id": "s", "splits": {k: {"confidence": v} for k, v in splits.items()}}))
    return path


@pytest.fixture
def cal(tmp_path, monkeypatch):
    monkeypatch.setattr("arp.db.session.require_postgres", lambda s: None)
    monkeypatch.setattr("arp.db.session.require_cutover", lambda s: None)
    path = tmp_path / "S" / "cal.json"
    monkeypatch.setenv("ARP_CONFIDENCE_CALIBRATION_PATH", str(path))
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


def test_calibrate_pools_tune_bins(tmp_path, cal):
    r1, r2 = _report(tmp_path / "r1.json", tune=AC5), _report(tmp_path / "r2.json", tune=R2)
    result = CliRunner().invoke(app, ["golden-set", "calibrate", "--report", str(r1), "--report", str(r2)])
    assert result.exit_code == 0, result.output
    assert json.loads(cal.read_text())["bins"] == AC20_BINS
    assert "0.90-1.00: rate 0.833 from 6 calls" in result.output.splitlines()
    assert "0.00-0.50: 0 calls, too few; raw confidence kept" in result.output.splitlines()


def test_calibrate_refuses_a_report_without_tune(tmp_path, cal, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _report(tmp_path / "h.json", holdout=AC5)
    result = CliRunner().invoke(app, ["golden-set", "calibrate", "--report", "h.json"])
    assert result.exit_code == 1
    assert "h.json has no tune split." in result.output
    assert not cal.exists()


def test_calibrate_ignores_holdout(tmp_path, cal):
    holdout = [dict(b, calls=10, correct=0) for b in AC5]
    r3 = _report(tmp_path / "r3.json", tune=AC5, holdout=holdout)
    assert CliRunner().invoke(app, ["golden-set", "calibrate", "--report", str(r3)]).exit_code == 0
    bins = json.loads(cal.read_text())["bins"]
    assert [b["calls"] for b in bins] == [2, 1, 2, 0]
    assert all(b["rate"] is None for b in bins)


def _match(tmp_path, monkeypatch, cal_path, *, confidence=0.65, text=TEXT):
    standins = tmp_path / "standins"
    (standins / "model").mkdir(parents=True)
    (standins / "model" / "AgentOpinion.json").write_text(json.dumps(
        {"output": {"stance": "s", "rationale": "r", "citations": [], "exposure_estimate": "pure_play"}}))
    (standins / "model" / "AdjudicatorOutput.json").write_text(json.dumps({"output": {
        "verdict": "include", "confidence": confidence, "adjudicator_rationale": "r", "exposure_estimate": "pure_play",
        "citations": [{"doc_id": "doc_1", "doc_type": "other", "quote": TEXT}]}}))
    for key in ("ARP_ANTHROPIC_API_KEY", "ARP_GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(standins_dir=standins, confidence_calibration_path=cal_path, hybrid_retrieval_enabled=False,
                        anthropic_api_key=None, gemini_api_key=None)
    doc = SourceDocument(doc_id="doc_1", company_id="co", doc_type="other", title="t", full_text=text)
    activity = ActivityDefinition(name="Electrolysers", in_scope_description="i", out_of_scope_description="o",
                                  seed_keywords=["electrolyser"])
    match, _ = asyncio.run(match_company_activity(
        CompanyRef(company_id="co", name="Co"), activity, documents=[doc], documents_by_id={"doc_1": doc},
        llm=build_llm_client(settings), settings=settings))
    return match


@pytest.fixture
def ac20_file(tmp_path):
    path = tmp_path / "cal.json"
    path.write_text(json.dumps({"created_at": "x", "reports": [], "bins": AC20_BINS}))
    return path


@pytest.mark.parametrize(("confidence", "calibrated", "flagged"), [(0.95, 0.833, False), (0.65, 0.2, True), (0.40, None, True)])
def test_calibrated_confidence_routes_review(tmp_path, monkeypatch, ac20_file, confidence, calibrated, flagged):
    match = _match(tmp_path, monkeypatch, ac20_file, confidence=confidence)
    assert (match.confidence, match.calibrated_confidence, match.flagged_for_review) == (confidence, calibrated, flagged)


def test_no_calibration_file_keeps_raw_routing(tmp_path, monkeypatch):
    match = _match(tmp_path, monkeypatch, tmp_path / "missing.json")
    assert (match.calibrated_confidence, match.flagged_for_review) == (None, False)


def test_no_evidence_match_has_no_calibrated_confidence(tmp_path, monkeypatch, ac20_file):
    match = _match(tmp_path, monkeypatch, ac20_file, text="We make cement.")
    assert (match.verdict, match.confidence, match.calibrated_confidence) == ("exclude", 1.0, None)


def test_unreadable_calibration_file_warns(tmp_path, monkeypatch, caplog):
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    with caplog.at_level(logging.WARNING):
        match = _match(tmp_path, monkeypatch, bad)
    assert (match.calibrated_confidence, match.flagged_for_review) == (None, False)
    assert any(r.levelno == logging.WARNING and str(bad) in r.getMessage() for r in caplog.records)

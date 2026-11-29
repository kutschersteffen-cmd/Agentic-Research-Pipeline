import json

import pytest
from fastapi.testclient import TestClient

from arp.api.deps import get_run_store
from arp.api.main import app
from arp.config import get_settings
from arp.schemas.common import RunManifest

HOLDOUT = {"companies": 33, "precision": 0.912, "recall_core": 0.95, "recall_peripheral": 0.7, "quotes_found": 1.0}


@pytest.fixture
def client(run_store, tmp_path, monkeypatch):
    monkeypatch.setenv("ARP_SCORECARDS_DIR", str(tmp_path / "scorecards"))
    (tmp_path / "scorecards").mkdir()
    app.dependency_overrides[get_run_store] = lambda: run_store
    get_settings.cache_clear()
    run_store.save_manifest(RunManifest(run_id="run_q", run_type="theme", status="completed",
                                        params={"taxonomy_id": "tax_x", "taxonomy_version": 2}))
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_run_store, None)
    get_settings.cache_clear()


def _write(tmp_path, name, splits):
    report = {"set_id": "electrolyser_makers", "taxonomy_id": "tax_x", "taxonomy_version": 2,
              "created_at": "2026-11-28T10:00:00+00:00", "splits": splits}
    (tmp_path / "scorecards" / name).write_text(json.dumps(report))


def test_quality_reads_the_holdout_split(client, tmp_path):  # AC-28
    _write(tmp_path, "tax_x_v2.json", {"holdout": HOLDOUT})
    res = client.get("/api/themes/runs/run_q/quality")
    assert res.status_code == 200, res.text
    assert res.json() == {
        "set_id": "electrolyser_makers", "taxonomy_id": "tax_x", "taxonomy_version": 2,
        "created_at": "2026-11-28T10:00:00+00:00", "holdout_companies": 33, "precision": 0.912,
        "recall_core": 0.95, "recall_peripheral": 0.7, "quotes_found": 1.0,
    }


@pytest.mark.parametrize("run_id, name, splits", [
    ("run_q", "tax_x_v1.json", {"holdout": HOLDOUT}),  # AC-29: other version
    ("run_q", "tax_x_v2.json", {"tune": HOLDOUT}),  # AC-30: no holdout split
    ("run_nope", "tax_x_v2.json", {"holdout": HOLDOUT}),  # unknown run
])
def test_quality_404(client, tmp_path, run_id, name, splits):
    _write(tmp_path, name, splits)
    res = client.get(f"/api/themes/runs/{run_id}/quality")
    assert res.status_code == 404
    assert res.json()["detail"] == "No holdout scorecard for this run."

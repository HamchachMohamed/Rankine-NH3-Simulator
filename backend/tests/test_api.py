"""End-to-end API, SQLite persistence, and CSV/Excel/PDF export tests."""

import os
import tempfile
import pytest
from fastapi.testclient import TestClient

from database import db
from api.main import app


@pytest.fixture()
def client(tmp_path):
    test_db = str(tmp_path / "test_rankine.db")
    old_path = db.DEFAULT_DB_PATH
    db.DEFAULT_DB_PATH = test_db
    db.init_db(test_db)
    with TestClient(app) as c:
        yield c
    db.DEFAULT_DB_PATH = old_path


def test_health_and_seeded_projects(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    projects = client.get("/api/projects").json()
    assert len(projects) == 3
    ids = {p["id"] for p in projects}
    assert "rankine-nh3-reference" in ids
    assert "rankine-nh3-optimized" in ids


def test_simulate_project_and_save_scenario_and_exports(client: TestClient):
    proj = client.get("/api/projects/rankine-nh3-optimized").json()
    res = client.post("/api/simulate", json={"flowsheet": proj["flowsheet"], "include_diagrams": True})
    assert res.status_code == 200
    data = res.json()
    assert data["simulation"]["converged"] is True
    assert data["simulation"]["status"] == "converged"
    assert len(data["validation"]["equipment_comparisons"]) >= 4

    # Save scenario
    scen = client.post(
        "/api/projects/rankine-nh3-optimized/scenarios",
        json={
            "name": "Baseline 85 kg/s",
            "notes": "No pinch cross",
            "flowsheet": proj["flowsheet"],
            "simulation_result": data["simulation"],
        },
    )
    assert scen.status_code == 200
    scens = client.get("/api/projects/rankine-nh3-optimized/scenarios").json()
    assert len(scens) == 1

    # Exports
    export_payload = {
        "project_name": proj["name"],
        "simulation_result": data["simulation"],
        "validation_result": data["validation"],
    }
    r_csv = client.post("/api/export/csv", json=export_payload)
    assert r_csv.status_code == 200
    assert b"STREAMS" in r_csv.content

    r_xlsx = client.post("/api/export/excel", json=export_payload)
    assert r_xlsx.status_code == 200
    assert r_xlsx.content[:2] == b"PK"  # zip header for .xlsx

    r_pdf = client.post("/api/export/pdf", json=export_payload)
    assert r_pdf.status_code == 200
    assert r_pdf.content[:4] == b"%PDF"


def test_create_update_delete_project(client: TestClient):
    presets = client.get("/api/presets").json()
    flowsheet = presets[0]
    flowsheet["project_id"] = None

    created = client.post(
        "/api/projects",
        json={"name": "Custom Cycle", "description": "User test", "flowsheet": flowsheet},
    )
    assert created.status_code == 200
    pid = created.json()["id"]

    updated = client.put(
        f"/api/projects/{pid}",
        json={"name": "Custom Cycle v2", "description": "Updated", "flowsheet": created.json()["flowsheet"]},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Custom Cycle v2"

    deleted = client.delete(f"/api/projects/{pid}")
    assert deleted.status_code == 200
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_concurrent_simulations_are_thread_safe(client: TestClient):
    from concurrent.futures import ThreadPoolExecutor

    proj = client.get("/api/projects/rankine-nh3-reference").json()

    def run_once():
        return client.post("/api/simulate", json={"flowsheet": proj["flowsheet"], "include_diagrams": True})

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: run_once(), range(4)))

    for r in responses:
        assert r.status_code == 200
        assert r.json()["simulation"]["converged"] is True

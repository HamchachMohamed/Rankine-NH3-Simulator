"""FastAPI application exposing flowsheet simulation, project persistence, validation, and exports."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api.exports import generate_csv_bytes, generate_excel_bytes, generate_pdf_bytes
from database import db
from flowsheet.presets import ALL_PRESETS
from flowsheet.schema import (
    FlowsheetDocument,
    ProjectCreateRequest,
    ScenarioSaveRequest,
    SimulationRequest,
)
from solver.flowsheet_solver import solve_flowsheet
from thermodynamics.engine import get_default_thermo_engine
from validation.validator import validate_against_reference


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    # Warm up ThermoPack singleton on server boot
    get_default_thermo_engine()
    yield


app = FastAPI(
    title="Rankine NH3 Process Simulator API",
    version="1.0.0",
    description="Thermodynamic simulation engine (ThermoPack Peng-Robinson) for Ammonia Rankine Cycle.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ExportRequest(BaseModel):
    project_name: str = "Rankine NH3 Simulation"
    simulation_result: dict[str, Any]
    validation_result: dict[str, Any] | None = None


@app.get("/api/health")
def health() -> dict[str, str]:
    engine = get_default_thermo_engine()
    return {"status": "ok", "thermo_model": engine.model_name}


@app.get("/api/presets")
def get_presets() -> list[dict[str, Any]]:
    return [fn().model_dump() for fn in ALL_PRESETS]


@app.get("/api/projects")
def list_projects() -> list[dict[str, Any]]:
    return db.list_projects()


@app.post("/api/projects")
def create_project(req: ProjectCreateRequest) -> dict[str, Any]:
    return db.save_project(req.name, req.description, req.flowsheet)


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    proj = db.get_project(project_id)
    if proj is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return proj


@app.put("/api/projects/{project_id}")
def update_project(project_id: str, req: ProjectCreateRequest) -> dict[str, Any]:
    return db.save_project(req.name, req.description, req.flowsheet, project_id=project_id)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, bool]:
    deleted = db.delete_project(project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": True}


@app.get("/api/projects/{project_id}/scenarios")
def list_scenarios(project_id: str) -> list[dict[str, Any]]:
    return db.list_scenarios(project_id)


@app.post("/api/projects/{project_id}/scenarios")
def save_scenario(project_id: str, req: ScenarioSaveRequest) -> dict[str, Any]:
    return db.save_scenario(project_id, req.name, req.notes, req.flowsheet, req.simulation_result)


@app.delete("/api/scenarios/{scenario_id}")
def delete_scenario(scenario_id: str) -> dict[str, bool]:
    deleted = db.delete_scenario(scenario_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return {"deleted": True}


@app.post("/api/simulate")
def simulate(req: SimulationRequest) -> dict[str, Any]:
    output = solve_flowsheet(req.flowsheet, include_diagrams=req.include_diagrams)
    sim_dict = output.to_dict()
    validation = validate_against_reference(sim_dict) if output.converged else {
        "stream_comparisons": [],
        "equipment_comparisons": [],
        "anomalies": [],
    }
    payload = {
        "simulation": sim_dict,
        "validation": validation,
    }
    if req.flowsheet.project_id:
        existing = db.get_project(req.flowsheet.project_id)
        if existing is not None:
            db.save_project(
                req.flowsheet.name or existing["name"],
                req.flowsheet.description or existing["description"],
                req.flowsheet,
                project_id=req.flowsheet.project_id,
                last_result=payload,
            )
    return payload


@app.post("/api/export/csv")
def export_csv(req: ExportRequest) -> Response:
    data = generate_csv_bytes(req.simulation_result)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="rankine_nh3_results.csv"'},
    )


@app.post("/api/export/excel")
def export_excel(req: ExportRequest) -> Response:
    data = generate_excel_bytes(req.simulation_result, req.validation_result)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="rankine_nh3_results.xlsx"'},
    )


@app.post("/api/export/pdf")
def export_pdf(req: ExportRequest) -> Response:
    data = generate_pdf_bytes(req.project_name, req.simulation_result, req.validation_result)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="rankine_nh3_report.pdf"'},
    )

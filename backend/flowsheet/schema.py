"""Pydantic schemas for Flowsheet serialization, API contracts, and simulation results."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


NodeType = Literal[
    "MaterialStream",
    "EnergyStream",
    "Turbine",
    "Pump",
    "HeatExchanger",
    "Recycle",
]


class Position(BaseModel):
    x: float
    y: float


class FlowsheetNode(BaseModel):
    id: str
    name: str
    type: NodeType
    position: Position = Field(default_factory=lambda: Position(x=0.0, y=0.0))
    params: dict[str, Any] = Field(default_factory=dict)


class FlowsheetEdge(BaseModel):
    id: str
    source: str
    target: str
    source_handle: str | None = None
    target_handle: str | None = None
    edge_type: Literal["material", "energy"] = "material"
    label: str | None = None


class FlowsheetDocument(BaseModel):
    project_id: str | None = None
    name: str = "Rankine Cycle NH3"
    description: str = ""
    thermodynamic_package: str = "Peng-Robinson"
    kij_nh3_h2o: float = -0.2533
    use_volume_translation: bool = True
    nodes: list[FlowsheetNode]
    edges: list[FlowsheetEdge]


class SimulationRequest(BaseModel):
    flowsheet: FlowsheetDocument
    include_diagrams: bool = True


class ProjectCreateRequest(BaseModel):
    name: str
    description: str = ""
    flowsheet: FlowsheetDocument


class ScenarioSaveRequest(BaseModel):
    name: str
    notes: str = ""
    flowsheet: FlowsheetDocument
    simulation_result: dict[str, Any] | None = None

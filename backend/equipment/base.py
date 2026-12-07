"""Base classes and registry for extensible process unit operations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import ThermoEngine


@dataclass
class UnitResult:
    """Standardized calculation output from a unit operation."""

    unit_id: str
    unit_name: str
    unit_type: str
    converged: bool
    metrics: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    mass_balance_residual_kg_s: float = 0.0
    energy_balance_residual_kw: float = 0.0


class UnitOperation(ABC):
    """Abstract base class for all flowsheet unit operations."""

    unit_type: str = "BaseUnit"

    def __init__(self, unit_id: str, name: str) -> None:
        self.id = unit_id
        self.name = name
        self.last_result: UnitResult | None = None

    @abstractmethod
    def solve(
        self,
        thermo: ThermoEngine,
        material_streams: dict[str, MaterialStream],
        energy_streams: dict[str, EnergyStream],
    ) -> UnitResult:
        """Execute the mathematical model of this unit operation."""


EQUIPMENT_REGISTRY: dict[str, type[UnitOperation]] = {}


def register_equipment(unit_type: str):
    """Decorator to register unit operation classes by type name for extensibility."""

    def decorator(cls: type[UnitOperation]) -> type[UnitOperation]:
        cls.unit_type = unit_type
        EQUIPMENT_REGISTRY[unit_type] = cls
        return cls

    return decorator

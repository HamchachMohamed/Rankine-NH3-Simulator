"""Unit conversion utilities powered by Pint for consistent SI internal calculations."""

from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

# Friendly aliases used across UI and API payloads
_UNIT_ALIASES: dict[str, str] = {
    "°C": "degC",
    "C": "degC",
    "°F": "degF",
    "F": "degF",
    "J/kg.K": "J/(kg*K)",
    "kJ/kg.K": "kJ/(kg*K)",
    "J/mol.K": "J/(mol*K)",
    "kJ/mol.K": "kJ/(mol*K)",
    "W/m2.K": "W/(m**2*K)",
    "kW/m2.K": "kW/(m**2*K)",
    "kg/m3": "kg/m**3",
    "m3/s": "m**3/s",
    "m3/h": "m**3/h",
    "m3/mol": "m**3/mol",
    "m2": "m**2",
}


def normalize_unit(unit: str) -> str:
    """Normalize display unit strings to Pint-compatible unit expressions."""
    u = unit.strip()
    return _UNIT_ALIASES.get(u, u)


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a scalar value between compatible physical units using Pint."""
    src = normalize_unit(from_unit)
    dst = normalize_unit(to_unit)
    if src == dst:
        return float(value)
    qty = Q_(float(value), src)
    return float(qty.to(dst).magnitude)


def to_si_temperature(value: float, unit: str = "K") -> float:
    """Convert temperature from K, °C, or °F to Kelvin (K)."""
    return convert(value, unit, "K")


def from_si_temperature(value_k: float, unit: str = "degC") -> float:
    """Convert temperature from Kelvin (K) to target unit."""
    return convert(value_k, "K", unit)


def to_si_pressure(value: float, unit: str = "Pa") -> float:
    """Convert pressure from Pa, kPa, bar, atm, psi to Pascal (Pa)."""
    return convert(value, unit, "Pa")


def from_si_pressure(value_pa: float, unit: str = "atm") -> float:
    """Convert pressure from Pascal (Pa) to target unit."""
    return convert(value_pa, "Pa", unit)


def to_si_mass_flow(value: float, unit: str = "kg/s") -> float:
    """Convert mass flow from kg/s, g/s, kg/h to kg/s."""
    return convert(value, unit, "kg/s")


def from_si_mass_flow(value_kgs: float, unit: str = "g/s") -> float:
    """Convert mass flow from kg/s to target unit."""
    return convert(value_kgs, "kg/s", unit)


def to_si_power(value: float, unit: str = "kW") -> float:
    """Convert power/heat duty to kW (project internal power unit) or W."""
    return convert(value, unit, "W")


def from_si_power(value_w: float, unit: str = "kW") -> float:
    """Convert power from W to target unit (e.g., kW, kcal/h)."""
    return convert(value_w, "W", unit)

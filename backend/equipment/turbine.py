"""Adiabatic Turbine / Expander mathematical model."""

from __future__ import annotations

from typing import Literal

from equipment.base import UnitOperation, UnitResult, register_equipment
from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import ThermoEngine


@register_equipment("Turbine")
class Turbine(UnitOperation):
    """Adiabatic expansion turbine with isentropic efficiency."""

    def __init__(
        self,
        unit_id: str,
        name: str,
        inlet_stream_id: str,
        outlet_stream_id: str,
        energy_stream_id: str | None = None,
        calc_mode: Literal["OutletPressure", "DeltaP", "PressureRatio"] = "OutletPressure",
        P_out_pa: float | None = None,
        delta_p_pa: float | None = None,
        pressure_ratio: float | None = None,
        isentropic_efficiency: float = 0.75,
    ) -> None:
        super().__init__(unit_id, name)
        self.inlet_stream_id = inlet_stream_id
        self.outlet_stream_id = outlet_stream_id
        self.energy_stream_id = energy_stream_id
        self.calc_mode = calc_mode
        self.P_out_pa = P_out_pa
        self.delta_p_pa = delta_p_pa
        self.pressure_ratio = pressure_ratio
        self.isentropic_efficiency = isentropic_efficiency

    def solve(
        self,
        thermo: ThermoEngine,
        material_streams: dict[str, MaterialStream],
        energy_streams: dict[str, EnergyStream],
    ) -> UnitResult:
        warnings: list[str] = []
        errors: list[str] = []

        inlet = material_streams.get(self.inlet_stream_id)
        outlet = material_streams.get(self.outlet_stream_id)
        if inlet is None or outlet is None:
            errors.append(f"Turbine '{self.name}' missing inlet or outlet stream.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if inlet.state is None or inlet.mass_flow_kg_s is None:
            errors.append(f"Turbine '{self.name}' inlet stream '{inlet.name}' is not solved.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        eta = float(self.isentropic_efficiency)
        if not (0.0 < eta <= 1.0):
            errors.append(f"Turbine '{self.name}' efficiency must be in (0, 1], got {eta}.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        p_in = inlet.state.P_pa
        if self.calc_mode == "OutletPressure":
            if self.P_out_pa is None:
                errors.append(f"Turbine '{self.name}' requires P_out_pa.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            p_out = float(self.P_out_pa)
        elif self.calc_mode == "DeltaP":
            if self.delta_p_pa is None:
                errors.append(f"Turbine '{self.name}' requires delta_p_pa.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            p_out = p_in - float(self.delta_p_pa)
        elif self.calc_mode == "PressureRatio":
            if self.pressure_ratio is None or self.pressure_ratio <= 0:
                errors.append(f"Turbine '{self.name}' requires positive pressure_ratio.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            p_out = p_in / float(self.pressure_ratio)
        else:
            errors.append(f"Unsupported Turbine calc_mode '{self.calc_mode}'.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if p_out <= 0.0:
            errors.append(f"Turbine '{self.name}' outlet pressure must be positive (got {p_out} Pa).")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if p_out > p_in + 1.0:
            errors.append(
                f"Turbine '{self.name}': outlet pressure ({p_out/101325:.4f} atm) exceeds inlet pressure ({p_in/101325:.4f} atm)."
            )
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if inlet.state.vapor_fraction < 0.99:
            warnings.append(
                f"Turbine '{self.name}' inlet has liquid droplets (VF={inlet.state.vapor_fraction:.4f})."
            )

        z = inlet.composition_mol
        h_in = inlet.state.h_j_kg
        s_in = inlet.state.s_j_kg_k
        m_dot = inlet.mass_flow_kg_s

        # Isentropic expansion state at P_out, s_in
        isentropic_state = thermo.flash_ps(p_out, s_in, z)
        h_out_isen = isentropic_state.h_j_kg

        # Real enthalpy: eta_t = (h_in - h_out) / (h_in - h_out_s)
        h_out_real = h_in - eta * (h_in - h_out_isen)
        real_state = thermo.flash_ph(p_out, h_out_real, z)

        if real_state.vapor_fraction < 0.85:
            warnings.append(
                f"Turbine '{self.name}' outlet moisture is high (VF={real_state.vapor_fraction:.4f} < 0.85)."
            )

        power_kw = m_dot * (h_in - real_state.h_j_kg) / 1000.0
        isentropic_power_kw = m_dot * (h_in - h_out_isen) / 1000.0

        outlet.set_from_state(real_state, m_dot, z)
        if self.energy_stream_id and self.energy_stream_id in energy_streams:
            es = energy_streams[self.energy_stream_id]
            es.power_kw = power_kw
            es.status = "calculated"

        mass_res = abs(inlet.mass_flow_kg_s - (outlet.mass_flow_kg_s or 0.0))
        energy_res = abs(
            (inlet.energy_flow_kw or 0.0) - (outlet.energy_flow_kw or 0.0) - power_kw
        )

        result = UnitResult(
            unit_id=self.id,
            unit_name=self.name,
            unit_type=self.unit_type,
            converged=True,
            metrics={
                "power_kw": power_kw,
                "isentropic_power_kw": isentropic_power_kw,
                "isentropic_efficiency": eta,
                "P_in_pa": p_in,
                "P_out_pa": p_out,
                "delta_p_pa": p_in - p_out,
                "T_in_c": inlet.state.T_k - 273.15,
                "T_out_c": real_state.T_k - 273.15,
                "T_out_isentropic_c": isentropic_state.T_k - 273.15,
                "h_in_kj_kg": h_in / 1000.0,
                "h_out_isentropic_kj_kg": h_out_isen / 1000.0,
                "h_out_real_kj_kg": real_state.h_j_kg / 1000.0,
                "s_in_kj_kg_k": s_in / 1000.0,
                "s_out_kj_kg_k": real_state.s_j_kg_k / 1000.0,
                "vapor_fraction_out": real_state.vapor_fraction,
            },
            warnings=warnings,
            errors=errors,
            mass_balance_residual_kg_s=mass_res,
            energy_balance_residual_kw=energy_res,
        )
        self.last_result = result
        return result

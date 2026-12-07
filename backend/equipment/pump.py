"""Liquid Pump mathematical model."""

from __future__ import annotations

from typing import Literal

from equipment.base import UnitOperation, UnitResult, register_equipment
from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import ThermoEngine

GRAVITY = 9.80665  # m / s^2


@register_equipment("Pump")
class Pump(UnitOperation):
    """Isentropic-efficiency liquid pump model."""

    def __init__(
        self,
        unit_id: str,
        name: str,
        inlet_stream_id: str,
        outlet_stream_id: str,
        energy_stream_id: str | None = None,
        calc_mode: Literal["OutletPressure", "DeltaP"] = "OutletPressure",
        P_out_pa: float | None = None,
        delta_p_pa: float | None = None,
        isentropic_efficiency: float = 0.75,
    ) -> None:
        super().__init__(unit_id, name)
        self.inlet_stream_id = inlet_stream_id
        self.outlet_stream_id = outlet_stream_id
        self.energy_stream_id = energy_stream_id
        self.calc_mode = calc_mode
        self.P_out_pa = P_out_pa
        self.delta_p_pa = delta_p_pa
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
            errors.append(f"Pump '{self.name}' missing inlet or outlet stream.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if inlet.state is None or inlet.mass_flow_kg_s is None:
            errors.append(f"Pump '{self.name}' inlet stream '{inlet.name}' is not solved.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        eta = float(self.isentropic_efficiency)
        if not (0.0 < eta <= 1.0):
            errors.append(f"Pump '{self.name}' efficiency must be in (0, 1], got {eta}.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        p_in = inlet.state.P_pa
        if self.calc_mode == "OutletPressure":
            if self.P_out_pa is None:
                errors.append(f"Pump '{self.name}' requires P_out_pa.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            p_out = float(self.P_out_pa)
        elif self.calc_mode == "DeltaP":
            if self.delta_p_pa is None:
                errors.append(f"Pump '{self.name}' requires delta_p_pa.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            p_out = p_in + float(self.delta_p_pa)
        else:
            errors.append(f"Unsupported Pump calc_mode '{self.calc_mode}'.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if p_out < p_in - 1.0:
            errors.append(
                f"Pump '{self.name}': outlet pressure ({p_out/101325:.4f} atm) is below inlet pressure ({p_in/101325:.4f} atm)."
            )
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        if inlet.state.vapor_fraction > 1e-4:
            warnings.append(
                f"Pump '{self.name}' inlet contains vapor (VF={inlet.state.vapor_fraction:.4f}); cavitation risk."
            )

        z = inlet.composition_mol
        h_in = inlet.state.h_j_kg
        s_in = inlet.state.s_j_kg_k
        m_dot = inlet.mass_flow_kg_s

        # Isentropic compression state at P_out, s_in
        isentropic_state = thermo.flash_ps(p_out, s_in, z)
        h_out_isen = isentropic_state.h_j_kg

        # Real enthalpy: eta_p = (h_out_s - h_in) / (h_out - h_in)
        h_out_real = h_in + (h_out_isen - h_in) / eta
        real_state = thermo.flash_ph(p_out, h_out_real, z)

        power_kw = m_dot * (real_state.h_j_kg - h_in) / 1000.0
        isentropic_power_kw = m_dot * (h_out_isen - h_in) / 1000.0
        head_m = (p_out - p_in) / (inlet.state.rho_kg_m3 * GRAVITY)

        outlet.set_from_state(real_state, m_dot, z)
        if self.energy_stream_id and self.energy_stream_id in energy_streams:
            es = energy_streams[self.energy_stream_id]
            es.power_kw = power_kw
            es.status = "calculated"

        mass_res = abs(inlet.mass_flow_kg_s - (outlet.mass_flow_kg_s or 0.0))
        energy_res = abs(
            (outlet.energy_flow_kw or 0.0) - (inlet.energy_flow_kw or 0.0) - power_kw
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
                "head_m": head_m,
                "P_in_pa": p_in,
                "P_out_pa": p_out,
                "delta_p_pa": p_out - p_in,
                "T_in_c": inlet.state.T_k - 273.15,
                "T_out_c": real_state.T_k - 273.15,
                "T_out_isentropic_c": isentropic_state.T_k - 273.15,
                "h_in_kj_kg": h_in / 1000.0,
                "h_out_isentropic_kj_kg": h_out_isen / 1000.0,
                "h_out_real_kj_kg": real_state.h_j_kg / 1000.0,
                "vapor_fraction_out": real_state.vapor_fraction,
            },
            warnings=warnings,
            errors=errors,
            mass_balance_residual_kg_s=mass_res,
            energy_balance_residual_kw=energy_res,
        )
        self.last_result = result
        return result

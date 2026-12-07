"""Two-stream indirect Heat Exchanger model with pinch & temperature-cross checking."""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
from scipy.optimize import brentq

from equipment.base import UnitOperation, UnitResult, register_equipment
from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import ThermoEngine, ThermoState


@register_equipment("HeatExchanger")
class HeatExchanger(UnitOperation):
    """Two-circuit indirect heat exchanger (no stream mixing) with internal pinch profile."""

    def __init__(
        self,
        unit_id: str,
        name: str,
        inlet1_id: str,
        outlet1_id: str,
        inlet2_id: str,
        outlet2_id: str,
        calc_mode: Literal[
            "OutletVaporFraction1",
            "OutletVaporFraction2",
            "OutletTemp1",
            "OutletTemp2",
            "HeatDuty",
            "Design_UA",
        ] = "OutletVaporFraction1",
        flow_direction: Literal["CounterCurrent", "CoCurrent"] = "CounterCurrent",
        target_vapor_fraction1: float | None = None,
        target_vapor_fraction2: float | None = None,
        target_temp1_k: float | None = None,
        target_temp2_k: float | None = None,
        heat_duty_kw: float | None = None,
        U_w_m2k: float | None = None,
        area_m2: float | None = None,
        delta_p1_pa: float = 0.0,
        delta_p2_pa: float = 0.0,
        lmtd_correction_factor: float = 1.0,
        min_approach_k: float = 1.0,
        n_profile_segments: int = 20,
    ) -> None:
        super().__init__(unit_id, name)
        self.inlet1_id = inlet1_id
        self.outlet1_id = outlet1_id
        self.inlet2_id = inlet2_id
        self.outlet2_id = outlet2_id
        self.calc_mode = calc_mode
        self.flow_direction = flow_direction
        self.target_vapor_fraction1 = target_vapor_fraction1
        self.target_vapor_fraction2 = target_vapor_fraction2
        self.target_temp1_k = target_temp1_k
        self.target_temp2_k = target_temp2_k
        self.heat_duty_kw = heat_duty_kw
        self.U_w_m2k = U_w_m2k
        self.area_m2 = area_m2
        self.delta_p1_pa = delta_p1_pa
        self.delta_p2_pa = delta_p2_pa
        self.lmtd_correction_factor = lmtd_correction_factor
        self.min_approach_k = min_approach_k
        self.n_profile_segments = n_profile_segments

    @staticmethod
    def _compute_lmtd(
        t_h_in: float,
        t_h_out: float,
        t_c_in: float,
        t_c_out: float,
        flow_direction: str,
    ) -> tuple[float | None, bool]:
        if flow_direction == "CounterCurrent":
            dt1 = t_h_in - t_c_out
            dt2 = t_h_out - t_c_in
        else:
            dt1 = t_h_in - t_c_in
            dt2 = t_h_out - t_c_out

        if dt1 <= 0.0 or dt2 <= 0.0:
            return None, True
        if abs(dt1 - dt2) < 1e-6:
            return 0.5 * (dt1 + dt2), False
        return (dt1 - dt2) / math.log(dt1 / dt2), False

    def _compute_internal_profile(
        self,
        thermo: ThermoEngine,
        in_hot: MaterialStream,
        out_hot_state: ThermoState,
        in_cold: MaterialStream,
        out_cold_state: ThermoState,
        q_kw: float,
    ) -> dict:
        """Discretize Q into segments to compute T_hot(x), T_cold(x), and minimum pinch."""
        n = max(5, int(self.n_profile_segments))
        fracs = np.linspace(0.0, 1.0, n + 1)
        p_h_in, p_h_out = in_hot.state.P_pa, out_hot_state.P_pa
        p_c_in, p_c_out = in_cold.state.P_pa, out_cold_state.P_pa
        h_h_in, h_h_out = in_hot.state.h_j_kg, out_hot_state.h_j_kg
        h_c_in, h_c_out = in_cold.state.h_j_kg, out_cold_state.h_j_kg
        z_h = in_hot.composition_mol
        z_c = in_cold.composition_mol

        q_fracs: list[float] = []
        q_vals_kw: list[float] = []
        t_hot_c: list[float] = []
        t_cold_c: list[float] = []
        delta_t_k: list[float] = []

        for f in fracs:
            # Position x=0 is hot inlet; x=1 is hot outlet.
            h_h = h_h_in + f * (h_h_out - h_h_in)
            p_h = p_h_in + f * (p_h_out - p_h_in)
            st_h = thermo.flash_ph(p_h, float(h_h), z_h)

            if self.flow_direction == "CounterCurrent":
                # Hot in (f=0) meets cold out; hot out (f=1) meets cold in
                f_cold = 1.0 - f
            else:
                # Co-current: hot in (f=0) meets cold in
                f_cold = f
            h_c = h_c_in + f_cold * (h_c_out - h_c_in)
            p_c = p_c_in + f_cold * (p_c_out - p_c_in)
            st_c = thermo.flash_ph(p_c, float(h_c), z_c)

            dt = st_h.T_k - st_c.T_k
            q_fracs.append(float(f))
            q_vals_kw.append(float(f * q_kw))
            t_hot_c.append(st_h.T_k - 273.15)
            t_cold_c.append(st_c.T_k - 273.15)
            delta_t_k.append(dt)

        pinch_k = float(min(delta_t_k))
        return {
            "q_fraction": q_fracs,
            "q_cumulative_kw": q_vals_kw,
            "T_hot_c": t_hot_c,
            "T_cold_c": t_cold_c,
            "delta_T_k": delta_t_k,
            "pinch_k": pinch_k,
            "temperature_cross": pinch_k <= 0.0,
        }

    def solve(
        self,
        thermo: ThermoEngine,
        material_streams: dict[str, MaterialStream],
        energy_streams: dict[str, EnergyStream],
    ) -> UnitResult:
        warnings: list[str] = []
        errors: list[str] = []

        in1 = material_streams.get(self.inlet1_id)
        out1 = material_streams.get(self.outlet1_id)
        in2 = material_streams.get(self.inlet2_id)
        out2 = material_streams.get(self.outlet2_id)

        if any(s is None for s in (in1, out1, in2, out2)):
            errors.append(f"HeatExchanger '{self.name}' is missing one or more stream connections.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        assert in1 and out1 and in2 and out2
        if in1.state is None or in1.mass_flow_kg_s is None or in2.state is None or in2.mass_flow_kg_s is None:
            errors.append(f"HeatExchanger '{self.name}' inlet streams are not solved.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        p_out1 = in1.state.P_pa - float(self.delta_p1_pa)
        p_out2 = in2.state.P_pa - float(self.delta_p2_pa)
        if p_out1 <= 0.0 or p_out2 <= 0.0:
            errors.append(f"HeatExchanger '{self.name}' outlet pressure became non-positive.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        m1 = in1.mass_flow_kg_s
        m2 = in2.mass_flow_kg_s
        h1_in = in1.state.h_j_kg
        h2_in = in2.state.h_j_kg
        z1 = in1.composition_mol
        z2 = in2.composition_mol

        # Determine Q_1_to_2 (heat transferred FROM side 1 TO side 2, kW)
        st_out1: ThermoState
        st_out2: ThermoState

        if self.calc_mode == "OutletVaporFraction1":
            if self.target_vapor_fraction1 is None:
                errors.append(f"HeatExchanger '{self.name}' requires target_vapor_fraction1.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            st_out1 = thermo.flash_pv(p_out1, float(self.target_vapor_fraction1), z1)
            q_1to2_kw = m1 * (h1_in - st_out1.h_j_kg) / 1000.0
            h2_out = h2_in + (q_1to2_kw * 1000.0) / m2
            st_out2 = thermo.flash_ph(p_out2, h2_out, z2)
        elif self.calc_mode == "OutletVaporFraction2":
            if self.target_vapor_fraction2 is None:
                errors.append(f"HeatExchanger '{self.name}' requires target_vapor_fraction2.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            st_out2 = thermo.flash_pv(p_out2, float(self.target_vapor_fraction2), z2)
            q_1to2_kw = m2 * (st_out2.h_j_kg - h2_in) / 1000.0
            h1_out = h1_in - (q_1to2_kw * 1000.0) / m1
            st_out1 = thermo.flash_ph(p_out1, h1_out, z1)
        elif self.calc_mode == "OutletTemp1":
            if self.target_temp1_k is None:
                errors.append(f"HeatExchanger '{self.name}' requires target_temp1_k.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            st_out1 = thermo.flash_tp(float(self.target_temp1_k), p_out1, z1)
            q_1to2_kw = m1 * (h1_in - st_out1.h_j_kg) / 1000.0
            h2_out = h2_in + (q_1to2_kw * 1000.0) / m2
            st_out2 = thermo.flash_ph(p_out2, h2_out, z2)
        elif self.calc_mode == "OutletTemp2":
            if self.target_temp2_k is None:
                errors.append(f"HeatExchanger '{self.name}' requires target_temp2_k.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            st_out2 = thermo.flash_tp(float(self.target_temp2_k), p_out2, z2)
            q_1to2_kw = m2 * (st_out2.h_j_kg - h2_in) / 1000.0
            h1_out = h1_in - (q_1to2_kw * 1000.0) / m1
            st_out1 = thermo.flash_ph(p_out1, h1_out, z1)
        elif self.calc_mode == "HeatDuty":
            if self.heat_duty_kw is None:
                errors.append(f"HeatExchanger '{self.name}' requires heat_duty_kw.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            # Signed heat duty transferred from side 1 to side 2 (or magnitude directed from hot to cold)
            sign = 1.0 if in1.state.T_k >= in2.state.T_k else -1.0
            q_1to2_kw = sign * abs(float(self.heat_duty_kw))
            st_out1 = thermo.flash_ph(p_out1, h1_in - (q_1to2_kw * 1000.0) / m1, z1)
            st_out2 = thermo.flash_ph(p_out2, h2_in + (q_1to2_kw * 1000.0) / m2, z2)
        elif self.calc_mode == "Design_UA":
            if self.U_w_m2k is None or self.area_m2 is None or self.U_w_m2k <= 0 or self.area_m2 <= 0:
                errors.append(f"HeatExchanger '{self.name}' requires positive U and Area for Design_UA mode.")
                return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)
            ua_kw_k = (float(self.U_w_m2k) * float(self.area_m2) * float(self.lmtd_correction_factor)) / 1000.0
            hot_is_1 = in1.state.T_k >= in2.state.T_k
            t_hot_in = in1.state.T_k if hot_is_1 else in2.state.T_k
            t_cold_in = in2.state.T_k if hot_is_1 else in1.state.T_k
            # Max thermodynamic heat exchange when hot cools to t_cold_in OR cold heats to t_hot_in
            if hot_is_1:
                q_max_h = m1 * (h1_in - thermo.flash_tp(t_cold_in, p_out1, z1).h_j_kg) / 1000.0
                q_max_c = m2 * (thermo.flash_tp(t_hot_in, p_out2, z2).h_j_kg - h2_in) / 1000.0
            else:
                q_max_h = m2 * (h2_in - thermo.flash_tp(t_cold_in, p_out2, z2).h_j_kg) / 1000.0
                q_max_c = m1 * (thermo.flash_tp(t_hot_in, p_out1, z1).h_j_kg - h1_in) / 1000.0
            q_upper = max(1e-3, min(q_max_h, q_max_c) * 0.999)

            def ua_residual(q_mag: float) -> float:
                q_signed = q_mag if hot_is_1 else -q_mag
                s1 = thermo.flash_ph(p_out1, h1_in - (q_signed * 1000.0) / m1, z1)
                s2 = thermo.flash_ph(p_out2, h2_in + (q_signed * 1000.0) / m2, z2)
                th_out = s1.T_k if hot_is_1 else s2.T_k
                tc_out = s2.T_k if hot_is_1 else s1.T_k
                lmtd_val, crossed = self._compute_lmtd(t_hot_in, th_out, t_cold_in, tc_out, self.flow_direction)
                if crossed or lmtd_val is None:
                    return -1e6
                return ua_kw_k * lmtd_val - q_mag

            q_sol = float(brentq(ua_residual, 1e-4, q_upper, xtol=1e-4))
            q_1to2_kw = q_sol if hot_is_1 else -q_sol
            st_out1 = thermo.flash_ph(p_out1, h1_in - (q_1to2_kw * 1000.0) / m1, z1)
            st_out2 = thermo.flash_ph(p_out2, h2_in + (q_1to2_kw * 1000.0) / m2, z2)
        else:
            errors.append(f"Unsupported HeatExchanger calc_mode '{self.calc_mode}'.")
            return UnitResult(self.id, self.name, self.unit_type, False, errors=errors)

        out1.set_from_state(st_out1, m1, z1)
        out2.set_from_state(st_out2, m2, z2)

        # Identify hot and cold sides based on actual inlet temperatures
        if in1.state.T_k >= in2.state.T_k:
            in_hot, out_hot_st = in1, st_out1
            in_cold, out_cold_st = in2, st_out2
            q_duty_kw = q_1to2_kw
        else:
            in_hot, out_hot_st = in2, st_out2
            in_cold, out_cold_st = in1, st_out1
            q_duty_kw = -q_1to2_kw

        if q_duty_kw < -1e-6:
            warnings.append(
                f"HeatExchanger '{self.name}': negative heat duty ({q_duty_kw:.2f} kW) violates spontaneous heat flow from hot to cold."
            )

        lmtd_k, terminal_cross = self._compute_lmtd(
            in_hot.state.T_k,
            out_hot_st.T_k,
            in_cold.state.T_k,
            out_cold_st.T_k,
            self.flow_direction,
        )
        profile = self._compute_internal_profile(thermo, in_hot, out_hot_st, in_cold, out_cold_st, abs(q_duty_kw))
        pinch_k = profile["pinch_k"]
        if terminal_cross or profile["temperature_cross"]:
            warnings.append(
                f"HeatExchanger '{self.name}': TEMPERATURE CROSS detected (minimum ΔT = {pinch_k:.3f} K <= 0 K)."
            )
        elif pinch_k < self.min_approach_k:
            warnings.append(
                f"HeatExchanger '{self.name}': pinch approach ΔT_min = {pinch_k:.3f} K is below threshold {self.min_approach_k:.2f} K."
            )

        ua_required_w_k = (
            (abs(q_duty_kw) * 1000.0) / (self.lmtd_correction_factor * lmtd_k)
            if (lmtd_k is not None and lmtd_k > 0)
            else None
        )
        assumed_u = self.U_w_m2k if (self.U_w_m2k and self.U_w_m2k > 0) else 1500.0
        area_estimated_m2 = (
            self.area_m2
            if (self.calc_mode == "Design_UA" and self.area_m2)
            else ((ua_required_w_k / assumed_u) if ua_required_w_k is not None else None)
        )

        # Energy balance checks
        q_hot_kw = in_hot.mass_flow_kg_s * (in_hot.state.h_j_kg - out_hot_st.h_j_kg) / 1000.0
        q_cold_kw = in_cold.mass_flow_kg_s * (out_cold_st.h_j_kg - in_cold.state.h_j_kg) / 1000.0
        mass_res = abs(in1.mass_flow_kg_s - (out1.mass_flow_kg_s or 0.0)) + abs(
            in2.mass_flow_kg_s - (out2.mass_flow_kg_s or 0.0)
        )
        energy_res = abs(q_hot_kw - q_cold_kw)

        result = UnitResult(
            unit_id=self.id,
            unit_name=self.name,
            unit_type=self.unit_type,
            converged=True,
            metrics={
                "heat_duty_kw": abs(q_duty_kw),
                "q_hot_kw": q_hot_kw,
                "q_cold_kw": q_cold_kw,
                "hot_inlet_stream": in_hot.name,
                "cold_inlet_stream": in_cold.name,
                "T_hot_in_c": in_hot.state.T_k - 273.15,
                "T_hot_out_c": out_hot_st.T_k - 273.15,
                "T_cold_in_c": in_cold.state.T_k - 273.15,
                "T_cold_out_c": out_cold_st.T_k - 273.15,
                "lmtd_k": lmtd_k,
                "pinch_k": pinch_k,
                "temperature_cross": bool(terminal_cross or profile["temperature_cross"]),
                "ua_required_w_k": ua_required_w_k,
                "assumed_U_w_m2k": assumed_u,
                "estimated_area_m2": area_estimated_m2,
                "flow_direction": self.flow_direction,
                "calc_mode": self.calc_mode,
                "profile": profile,
            },
            warnings=warnings,
            errors=errors,
            mass_balance_residual_kg_s=mass_res,
            energy_balance_residual_kw=energy_res,
        )
        self.last_result = result
        return result

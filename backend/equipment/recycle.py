"""Recycle Block mathematical model with direct substitution, relaxation, and Wegstein."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from equipment.base import UnitOperation, UnitResult, register_equipment
from streams.models import EnergyStream, MaterialStream
from thermodynamics.engine import ThermoEngine


@dataclass
class RecycleStepInfo:
    iteration: int
    err_T_k: float
    err_P_pa: float
    err_mass_flow_kg_s: float
    err_vapor_fraction: float
    err_h_j_kg: float
    max_normalized_error: float


@register_equipment("Recycle")
class RecycleBlock(UnitOperation):
    """Tear-stream convergence block connecting calculated outlet back to loop inlet."""

    def __init__(
        self,
        unit_id: str,
        name: str,
        inlet_stream_id: str,
        outlet_stream_id: str,
        method: Literal["Direct", "Relaxation", "Wegstein"] = "Relaxation",
        relaxation_factor: float = 0.7,
        max_iterations: int = 50,
        tol_T_k: float = 0.05,
        tol_P_pa: float = 500.0,
        tol_mass_flow_kg_s: float = 1e-4,
        tol_vapor_fraction: float = 1e-4,
        tol_h_j_kg: float = 50.0,
    ) -> None:
        super().__init__(unit_id, name)
        self.inlet_stream_id = inlet_stream_id
        self.outlet_stream_id = outlet_stream_id
        self.method = method
        self.relaxation_factor = relaxation_factor
        self.max_iterations = max_iterations
        self.tol_T_k = tol_T_k
        self.tol_P_pa = tol_P_pa
        self.tol_mass_flow_kg_s = tol_mass_flow_kg_s
        self.tol_vapor_fraction = tol_vapor_fraction
        self.tol_h_j_kg = tol_h_j_kg

        self.history: list[RecycleStepInfo] = []
        self._prev_x: tuple[float, float, float] | None = None
        self._prev_gx: tuple[float, float, float] | None = None

    def reset_state(self) -> None:
        self.history.clear()
        self._prev_x = None
        self._prev_gx = None

    def evaluate_and_update(
        self,
        thermo: ThermoEngine,
        material_streams: dict[str, MaterialStream],
        iteration: int,
    ) -> tuple[bool, bool, RecycleStepInfo]:
        """Compare tear inlet (calculated) vs outlet (current guess), check convergence, and update guess.

        Returns (converged, diverged, step_info).
        """
        inlet = material_streams[self.inlet_stream_id]
        outlet = material_streams[self.outlet_stream_id]
        if inlet.state is None or outlet.state is None:
            raise ValueError(f"Recycle '{self.name}' requires both inlet and outlet stream states.")
        if inlet.mass_flow_kg_s is None or outlet.mass_flow_kg_s is None:
            raise ValueError(f"Recycle '{self.name}' requires mass flows on both streams.")

        err_t = abs(inlet.state.T_k - outlet.state.T_k)
        err_p = abs(inlet.state.P_pa - outlet.state.P_pa)
        err_m = abs(inlet.mass_flow_kg_s - outlet.mass_flow_kg_s)
        err_vf = abs(inlet.state.vapor_fraction - outlet.state.vapor_fraction)
        err_h = abs(inlet.state.h_j_kg - outlet.state.h_j_kg)

        norm_err = max(
            err_t / max(self.tol_T_k, 1e-12),
            err_p / max(self.tol_P_pa, 1e-12),
            err_m / max(self.tol_mass_flow_kg_s, 1e-12),
            err_vf / max(self.tol_vapor_fraction, 1e-12),
            err_h / max(self.tol_h_j_kg, 1e-12),
        )

        info = RecycleStepInfo(
            iteration=iteration,
            err_T_k=err_t,
            err_P_pa=err_p,
            err_mass_flow_kg_s=err_m,
            err_vapor_fraction=err_vf,
            err_h_j_kg=err_h,
            max_normalized_error=norm_err,
        )
        self.history.append(info)

        converged = norm_err <= 1.0
        diverged = False
        if len(self.history) >= 5:
            last5 = [s.max_normalized_error for s in self.history[-5:]]
            if all(last5[i] > last5[i - 1] * 1.15 for i in range(1, 5)) and last5[-1] > 100.0:
                diverged = True

        if not converged and not diverged:
            # Update tear outlet stream (P, h, mass_flow) using selected acceleration
            x_cur = (outlet.state.P_pa, outlet.state.h_j_kg, outlet.mass_flow_kg_s)
            gx_cur = (inlet.state.P_pa, inlet.state.h_j_kg, inlet.mass_flow_kg_s)

            if self.method == "Direct":
                omega = (1.0, 1.0, 1.0)
                new_vals = gx_cur
            elif self.method == "Wegstein" and self._prev_x is not None and self._prev_gx is not None:
                vals = []
                for x0, gx0, x1, gx1 in zip(self._prev_x, self._prev_gx, x_cur, gx_cur):
                    dx = x1 - x0
                    if abs(dx) > 1e-12:
                        s = (gx1 - gx0) / dx
                        q = s / (s - 1.0) if abs(s - 1.0) > 1e-9 else 0.0
                        w = float(max(0.2, min(1.5, 1.0 - q)))
                    else:
                        w = self.relaxation_factor
                    vals.append(w * gx1 + (1.0 - w) * x1)
                new_vals = (vals[0], vals[1], vals[2])
            else:
                w = float(max(0.05, min(1.0, self.relaxation_factor)))
                new_vals = (
                    w * gx_cur[0] + (1.0 - w) * x_cur[0],
                    w * gx_cur[1] + (1.0 - w) * x_cur[1],
                    w * gx_cur[2] + (1.0 - w) * x_cur[2],
                )

            self._prev_x = x_cur
            self._prev_gx = gx_cur

            new_p, new_h, new_m = new_vals
            new_state = thermo.flash_ph(new_p, new_h, inlet.composition_mol)
            outlet.set_from_state(new_state, new_m, inlet.composition_mol)

        return converged, diverged, info

    def solve(
        self,
        thermo: ThermoEngine,
        material_streams: dict[str, MaterialStream],
        energy_streams: dict[str, EnergyStream],
    ) -> UnitResult:
        """Compute summary UnitResult based on current recycle tear residual."""
        inlet = material_streams.get(self.inlet_stream_id)
        outlet = material_streams.get(self.outlet_stream_id)
        if inlet is None or outlet is None:
            return UnitResult(
                self.id,
                self.name,
                self.unit_type,
                False,
                errors=[f"Recycle '{self.name}' missing inlet or outlet stream."],
            )
        if not self.history:
            return UnitResult(self.id, self.name, self.unit_type, False)

        last = self.history[-1]
        converged = last.max_normalized_error <= 1.0
        mass_res = abs((inlet.mass_flow_kg_s or 0.0) - (outlet.mass_flow_kg_s or 0.0))
        energy_res = abs((inlet.energy_flow_kw or 0.0) - (outlet.energy_flow_kw or 0.0))
        result = UnitResult(
            unit_id=self.id,
            unit_name=self.name,
            unit_type=self.unit_type,
            converged=converged,
            metrics={
                "iterations": len(self.history),
                "method": self.method,
                "relaxation_factor": self.relaxation_factor,
                "err_T_k": last.err_T_k,
                "err_P_pa": last.err_P_pa,
                "err_mass_flow_kg_s": last.err_mass_flow_kg_s,
                "err_vapor_fraction": last.err_vapor_fraction,
                "err_h_j_kg": last.err_h_j_kg,
                "max_normalized_error": last.max_normalized_error,
                "history": [
                    {
                        "iteration": h.iteration,
                        "err_T_k": h.err_T_k,
                        "err_P_pa": h.err_P_pa,
                        "err_h_j_kg": h.err_h_j_kg,
                        "max_normalized_error": h.max_normalized_error,
                    }
                    for h in self.history
                ],
            },
            mass_balance_residual_kg_s=mass_res,
            energy_balance_residual_kw=energy_res,
        )
        self.last_result = result
        return result

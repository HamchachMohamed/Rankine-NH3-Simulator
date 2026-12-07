"""Real sequential-modular flowsheet solver with recycle tear convergence and balance checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from equipment.base import UnitResult
from flowsheet.graph import CompiledFlowsheet, compile_flowsheet
from flowsheet.schema import FlowsheetDocument
from thermodynamics.engine import ThermoEngine, ThermoPackPREngine, get_default_thermo_engine


@dataclass
class SimulationOutput:
    converged: bool
    status: str  # "converged" | "converged_with_warnings" | "diverged" | "failed"
    iterations: int
    streams: dict[str, dict[str, Any]]
    energy_streams: dict[str, dict[str, Any]]
    equipment: dict[str, dict[str, Any]]
    performance: dict[str, Any]
    balances: dict[str, Any]
    dof_report: dict[str, dict]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    diagrams: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "converged": self.converged,
            "status": self.status,
            "iterations": self.iterations,
            "streams": self.streams,
            "energy_streams": self.energy_streams,
            "equipment": self.equipment,
            "performance": self.performance,
            "balances": self.balances,
            "dof_report": self.dof_report,
            "errors": self.errors,
            "warnings": self.warnings,
            "diagrams": self.diagrams,
        }


def _select_engine(doc: FlowsheetDocument) -> ThermoEngine:
    if (
        abs(doc.kij_nh3_h2o - (-0.2533)) < 1e-9
        and doc.use_volume_translation is True
    ):
        return get_default_thermo_engine()
    return ThermoPackPREngine(
        kij_nh3_h2o=doc.kij_nh3_h2o,
        use_volume_translation=doc.use_volume_translation,
    )


def solve_flowsheet(
    doc: FlowsheetDocument,
    thermo: ThermoEngine | None = None,
    include_diagrams: bool = True,
) -> SimulationOutput:
    """Solve the compiled flowsheet sequentially with iterative recycle convergence."""
    engine = thermo or _select_engine(doc)
    compiled: CompiledFlowsheet = compile_flowsheet(doc)

    errors: list[str] = list(compiled.topology_errors)
    warnings: list[str] = list(compiled.topology_warnings)

    if errors:
        return SimulationOutput(
            converged=False,
            status="failed",
            iterations=0,
            streams={s.id: s.to_result_dict() for s in compiled.material_streams.values()},
            energy_streams={e.id: e.to_result_dict() for e in compiled.energy_streams.values()},
            equipment={},
            performance={},
            balances={},
            dof_report=compiled.dof_report,
            errors=errors,
            warnings=warnings,
        )

    # 1. Clear calculated streams and flash all source / initial-guess tear streams
    for ms in compiled.material_streams.values():
        ms.clear_calculated()

    for sid in compiled.source_stream_ids:
        ms = compiled.material_streams[sid]
        try:
            ms.flash(engine, origin="specified")
        except Exception as exc:
            errors.append(f"Flash failed on input stream '{ms.name}': {exc}")

    if errors:
        return SimulationOutput(
            converged=False,
            status="failed",
            iterations=0,
            streams={s.id: s.to_result_dict() for s in compiled.material_streams.values()},
            energy_streams={e.id: e.to_result_dict() for e in compiled.energy_streams.values()},
            equipment={},
            performance={},
            balances={},
            dof_report=compiled.dof_report,
            errors=errors,
            warnings=warnings,
        )

    # 2. Sequential modular execution loop (with Recycle convergence)
    max_iters = 1
    if compiled.recycles:
        max_iters = max(r.max_iterations for r in compiled.recycles.values())
        for r in compiled.recycles.values():
            r.reset_state()

    unit_results: dict[str, UnitResult] = {}
    converged = False
    diverged = False
    iters_done = 0

    for it in range(1, max_iters + 1):
        iters_done = it
        unit_results.clear()

        for uid in compiled.execution_order:
            unit = compiled.units[uid]
            try:
                ures = unit.solve(engine, compiled.material_streams, compiled.energy_streams)
            except Exception as exc:
                errors.append(f"Equipment '{unit.name}' raised exception: {exc}")
                return SimulationOutput(
                    converged=False,
                    status="failed",
                    iterations=it,
                    streams={s.id: s.to_result_dict() for s in compiled.material_streams.values()},
                    energy_streams={e.id: e.to_result_dict() for e in compiled.energy_streams.values()},
                    equipment={},
                    performance={},
                    balances={},
                    dof_report=compiled.dof_report,
                    errors=errors,
                    warnings=warnings,
                )
            unit_results[uid] = ures
            if not ures.converged or ures.errors:
                errors.extend(ures.errors)
                return SimulationOutput(
                    converged=False,
                    status="failed",
                    iterations=it,
                    streams={s.id: s.to_result_dict() for s in compiled.material_streams.values()},
                    energy_streams={e.id: e.to_result_dict() for e in compiled.energy_streams.values()},
                    equipment={
                        u.unit_id: {
                            "name": u.unit_name,
                            "type": u.unit_type,
                            "converged": u.converged,
                            "metrics": u.metrics,
                            "warnings": u.warnings,
                            "errors": u.errors,
                        }
                        for u in unit_results.values()
                    },
                    performance={},
                    balances={},
                    dof_report=compiled.dof_report,
                    errors=errors,
                    warnings=warnings,
                )

        if not compiled.recycles:
            converged = True
            break

        all_rec_conv = True
        for rid, rec in compiled.recycles.items():
            try:
                r_conv, r_div, _ = rec.evaluate_and_update(engine, compiled.material_streams, it)
            except Exception as exc:
                errors.append(f"Recycle '{rec.name}' update failed: {exc}")
                diverged = True
                break
            if r_div:
                diverged = True
                errors.append(f"Recycle '{rec.name}' diverged at iteration {it}.")
                break
            if not r_conv:
                all_rec_conv = False

        if diverged:
            break
        if all_rec_conv:
            converged = True
            break

    if not converged and not diverged and not errors:
        errors.append(
            f"Recycle loop did not converge within {max_iters} iterations."
        )

    # Finalize Recycle UnitResults and collect warnings
    for rid, rec in compiled.recycles.items():
        r_res = rec.solve(engine, compiled.material_streams, compiled.energy_streams)
        unit_results[rid] = r_res

    for ures in unit_results.values():
        warnings.extend(ures.warnings)

    # Check if any external stream has non-physical NH3 contamination warning when named Water
    for ms in compiled.material_streams.values():
        if "WATER" in ms.name.upper() and ms.composition_mol[0] > 1e-6:
            warnings.append(
                f"Stream '{ms.name}' contains {ms.composition_mol[0]*100:.1f} mol% NH3 (non-pure water anomaly)."
            )

    # 3. Compute overall Rankine performance & global mass/energy conservation balances
    w_turbine_kw = sum(
        u.metrics.get("power_kw", 0.0)
        for u in unit_results.values()
        if u.unit_type == "Turbine"
    )
    w_pump_kw = sum(
        u.metrics.get("power_kw", 0.0)
        for u in unit_results.values()
        if u.unit_type == "Pump"
    )
    w_net_kw = w_turbine_kw - w_pump_kw

    # Heat absorbed vs heat rejected across Heat Exchangers
    q_absorbed_kw = 0.0
    q_rejected_kw = 0.0
    hx_list = [u for u in unit_results.values() if u.unit_type == "HeatExchanger"]
    for hx in hx_list:
        hot_name = str(hx.metrics.get("hot_inlet_stream", "")).upper()
        cold_name = str(hx.metrics.get("cold_inlet_stream", "")).upper()
        q_val = float(hx.metrics.get("heat_duty_kw", 0.0))
        if "SURFACE" in hot_name:
            q_absorbed_kw += q_val
        elif "DEPTH" in cold_name:
            q_rejected_kw += q_val
        else:
            # Generic fallback: if cold side is Ammonia, it absorbs heat
            q_absorbed_kw += q_val

    eta_cycle = (w_net_kw / q_absorbed_kw) if q_absorbed_kw > 1e-9 else 0.0
    carnot_max = None
    # Estimate Carnot bound between Surface Water In and Depth Water In if present
    sw_in = next((s for s in compiled.material_streams.values() if "SURFACE WATER IN" in s.name.upper()), None)
    dw_in = next((s for s in compiled.material_streams.values() if "DEPTH WATER IN" in s.name.upper()), None)
    if sw_in and sw_in.T_k and dw_in and dw_in.T_k and sw_in.T_k > dw_in.T_k:
        carnot_max = 1.0 - (dw_in.T_k / sw_in.T_k)

    # Global open-system mass & energy conservation (all boundary inlets vs outlets + work)
    # Identify external boundary inlets (not produced by a unit or recycle) & external outlets (not consumed by a unit or recycle)
    consumed_ids: set[str] = set()
    produced_ids: set[str] = set()
    for e in doc.edges:
        if e.edge_type == "material":
            if e.source in compiled.material_streams:
                consumed_ids.add(e.source)
            if e.target in compiled.material_streams:
                produced_ids.add(e.target)

    boundary_inlets = [s for sid, s in compiled.material_streams.items() if sid not in produced_ids]
    boundary_outlets = [s for sid, s in compiled.material_streams.items() if sid not in consumed_ids]

    mass_in_total = sum(s.mass_flow_kg_s or 0.0 for s in boundary_inlets)
    mass_out_total = sum(s.mass_flow_kg_s or 0.0 for s in boundary_outlets)
    global_mass_residual = abs(mass_in_total - mass_out_total)

    # Energy balance over open boundaries + closed cycle residual
    h_flow_in = sum(s.energy_flow_kw or 0.0 for s in boundary_inlets)
    h_flow_out = sum(s.energy_flow_kw or 0.0 for s in boundary_outlets)
    global_energy_residual_kw = abs((h_flow_in + w_pump_kw) - (h_flow_out + w_turbine_kw))

    # Closed ammonia loop residual: Q_in + W_pump - W_turbine - Q_out - recycle_tear_delta
    tear_energy_delta = sum(u.energy_balance_residual_kw for u in unit_results.values() if u.unit_type == "Recycle")
    cycle_energy_residual_kw = abs(q_absorbed_kw + w_pump_kw - w_turbine_kw - q_rejected_kw)

    max_unit_mass_res = max((u.mass_balance_residual_kg_s for u in unit_results.values()), default=0.0)
    max_unit_energy_res = max((u.energy_balance_residual_kw for u in unit_results.values()), default=0.0)

    # Physical & numerical convergence criteria (strict!)
    balances_ok = (
        global_mass_residual < 1e-4
        and max_unit_mass_res < 1e-4
        and global_energy_residual_kw < 0.5
        and max_unit_energy_res < 0.5
    )

    if not converged or errors:
        status = "diverged" if diverged else "failed"
        final_converged = False
    elif not balances_ok:
        final_converged = False
        status = "failed"
        errors.append(
            f"Conservation check failed: global_mass_res={global_mass_residual:.3e} kg/s, "
            f"global_energy_res={global_energy_residual_kw:.3e} kW."
        )
    elif warnings:
        final_converged = True
        status = "converged_with_warnings"
    else:
        final_converged = True
        status = "converged"

    diagrams: dict[str, Any] = {}
    if include_diagrams and final_converged:
        diagrams = _build_thermodynamic_diagrams(engine, compiled, unit_results)

    return SimulationOutput(
        converged=final_converged,
        status=status,
        iterations=iters_done,
        streams={s.id: s.to_result_dict() for s in compiled.material_streams.values()},
        energy_streams={e.id: e.to_result_dict() for e in compiled.energy_streams.values()},
        equipment={
            u.unit_id: {
                "name": u.unit_name,
                "type": u.unit_type,
                "converged": u.converged,
                "metrics": u.metrics,
                "warnings": u.warnings,
                "errors": u.errors,
                "mass_balance_residual_kg_s": u.mass_balance_residual_kg_s,
                "energy_balance_residual_kw": u.energy_balance_residual_kw,
            }
            for u in unit_results.values()
        },
        performance={
            "w_turbine_kw": w_turbine_kw,
            "w_pump_kw": w_pump_kw,
            "w_net_kw": w_net_kw,
            "q_absorbed_kw": q_absorbed_kw,
            "q_rejected_kw": q_rejected_kw,
            "thermal_efficiency": eta_cycle,
            "thermal_efficiency_pct": eta_cycle * 100.0,
            "carnot_efficiency_pct": (carnot_max * 100.0) if carnot_max is not None else None,
            "back_work_ratio_pct": (w_pump_kw / w_turbine_kw * 100.0) if w_turbine_kw > 1e-9 else None,
            "thermo_model": engine.model_name,
        },
        balances={
            "boundary_mass_in_kg_s": mass_in_total,
            "boundary_mass_out_kg_s": mass_out_total,
            "global_mass_residual_kg_s": global_mass_residual,
            "global_energy_residual_kw": global_energy_residual_kw,
            "cycle_energy_residual_kw": cycle_energy_residual_kw,
            "tear_energy_delta_kw": tear_energy_delta,
            "max_unit_mass_residual_kg_s": max_unit_mass_res,
            "max_unit_energy_residual_kw": max_unit_energy_res,
            "balances_satisfied": balances_ok,
        },
        dof_report=compiled.dof_report,
        errors=errors,
        warnings=warnings,
        diagrams=diagrams,
    )


def _build_thermodynamic_diagrams(
    engine: ThermoEngine,
    compiled: CompiledFlowsheet,
    unit_results: dict[str, UnitResult],
) -> dict[str, Any]:
    """Compute real T-s, P-h, and HX profile datasets from calculated ThermoStates."""
    # Saturation dome for NH3 from -20 C to near critical
    sat = engine.saturation_curve("NH3", t_min_k=253.15, t_max_k=404.0, n_points=60)

    # Ordered cycle path if standard Rankine stream names exist
    by_name = {s.name: s for s in compiled.material_streams.values()}
    cycle_order = ["1", "2", "3", "4", "1A"]
    cycle_points: list[dict[str, Any]] = []
    for cname in cycle_order:
        s = by_name.get(cname)
        if s and s.state:
            cycle_points.append(
                {
                    "name": s.name,
                    "T_c": s.state.T_k - 273.15,
                    "P_atm": s.state.P_pa / 101325.0,
                    "P_bar": s.state.P_pa / 1e5,
                    "h_kj_kg": s.state.h_j_kg / 1000.0,
                    "s_kj_kg_k": s.state.s_j_kg_k / 1000.0,
                    "vapor_fraction": s.state.vapor_fraction,
                }
            )

    # Add intermediate isobaric saturation points along HX-2 (4 -> 1A) so P-h and T-s curves show phase change
    hx2_path: list[dict[str, Any]] = []
    s4 = by_name.get("4")
    s1a = by_name.get("1A")
    if s4 and s4.state and s1a and s1a.state:
        for frac in [i / 20.0 for i in range(21)]:
            h_i = s4.state.h_j_kg + frac * (s1a.state.h_j_kg - s4.state.h_j_kg)
            p_i = s4.state.P_pa + frac * (s1a.state.P_pa - s4.state.P_pa)
            st_i = engine.flash_ph(p_i, h_i, s4.composition_mol)
            hx2_path.append(
                {
                    "T_c": st_i.T_k - 273.15,
                    "P_atm": st_i.P_pa / 101325.0,
                    "h_kj_kg": st_i.h_j_kg / 1000.0,
                    "s_kj_kg_k": st_i.s_j_kg_k / 1000.0,
                }
            )

    hx3_path: list[dict[str, Any]] = []
    s2 = by_name.get("2")
    s3 = by_name.get("3")
    if s2 and s2.state and s3 and s3.state:
        for frac in [i / 20.0 for i in range(21)]:
            h_i = s2.state.h_j_kg + frac * (s3.state.h_j_kg - s2.state.h_j_kg)
            p_i = s2.state.P_pa + frac * (s3.state.P_pa - s2.state.P_pa)
            st_i = engine.flash_ph(p_i, h_i, s2.composition_mol)
            hx3_path.append(
                {
                    "T_c": st_i.T_k - 273.15,
                    "P_atm": st_i.P_pa / 101325.0,
                    "h_kj_kg": st_i.h_j_kg / 1000.0,
                    "s_kj_kg_k": st_i.s_j_kg_k / 1000.0,
                }
            )

    hx_profiles = {
        u.unit_name: u.metrics.get("profile")
        for u in unit_results.values()
        if u.unit_type == "HeatExchanger" and "profile" in u.metrics
    }

    return {
        "nh3_saturation": sat,
        "cycle_points": cycle_points,
        "hx2_isobar_path": hx2_path,
        "hx3_isobar_path": hx3_path,
        "hx_profiles": hx_profiles,
    }

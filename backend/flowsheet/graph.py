"""Flowsheet graph builder, degrees-of-freedom checker, and topological execution sorter."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from equipment.base import UnitOperation
from equipment.heat_exchanger import HeatExchanger
from equipment.pump import Pump
from equipment.recycle import RecycleBlock
from equipment.turbine import Turbine
from flowsheet.schema import FlowsheetDocument, FlowsheetEdge, FlowsheetNode
from streams.models import EnergyStream, MaterialStream


@dataclass
class CompiledFlowsheet:
    """Validated, executable representation of a flowsheet graph."""

    document: FlowsheetDocument
    material_streams: dict[str, MaterialStream]
    energy_streams: dict[str, EnergyStream]
    units: dict[str, UnitOperation]
    recycles: dict[str, RecycleBlock]
    source_stream_ids: list[str]
    tear_stream_ids: list[str]
    execution_order: list[str]
    dof_report: dict[str, dict] = field(default_factory=dict)
    topology_errors: list[str] = field(default_factory=list)
    topology_warnings: list[str] = field(default_factory=list)


def _node_by_id(nodes: list[FlowsheetNode]) -> dict[str, FlowsheetNode]:
    return {n.id: n for n in nodes}


def _edges_for_node(edges: list[FlowsheetEdge]) -> tuple[dict[str, list[FlowsheetEdge]], dict[str, list[FlowsheetEdge]]]:
    incoming: dict[str, list[FlowsheetEdge]] = defaultdict(list)
    outgoing: dict[str, list[FlowsheetEdge]] = defaultdict(list)
    for e in edges:
        outgoing[e.source].append(e)
        incoming[e.target].append(e)
    return incoming, outgoing


def compile_flowsheet(doc: FlowsheetDocument) -> CompiledFlowsheet:
    """Compile a FlowsheetDocument into executable streams, units, and topological order."""
    nodes = _node_by_id(doc.nodes)
    incoming, outgoing = _edges_for_node(doc.edges)

    material_streams: dict[str, MaterialStream] = {}
    energy_streams: dict[str, EnergyStream] = {}
    units: dict[str, UnitOperation] = {}
    recycles: dict[str, RecycleBlock] = {}
    topology_errors: list[str] = []
    topology_warnings: list[str] = []
    dof_report: dict[str, dict] = {}

    # Validate every edge before compiling equipment so invalid references and
    # incompatible stream/port directions fail before any thermodynamic work.
    node_types = {n.id: n.type for n in doc.nodes}
    seen_edge_ids: set[str] = set()
    for edge in doc.edges:
        if edge.id in seen_edge_ids:
            topology_errors.append(f"Connection '{edge.id}' is duplicated.")
        seen_edge_ids.add(edge.id)
        if edge.source not in nodes or edge.target not in nodes:
            topology_errors.append(
                f"Connection '{edge.id}' references missing node(s): "
                f"{edge.source if edge.source not in nodes else ''} "
                f"{edge.target if edge.target not in nodes else ''}.".strip()
            )
            continue
        source_type, target_type = node_types[edge.source], node_types[edge.target]
        if edge.edge_type == "material":
            if source_type not in ("MaterialStream", "Recycle", "Turbine", "Pump", "HeatExchanger") or target_type not in ("MaterialStream", "Recycle", "Turbine", "Pump", "HeatExchanger"):
                topology_errors.append(f"Connection '{edge.id}' has invalid material endpoints ({source_type} -> {target_type}).")
        elif edge.edge_type == "energy":
            if not ((source_type == "EnergyStream" and target_type in ("Pump", "Turbine")) or (target_type == "EnergyStream" and source_type in ("Pump", "Turbine"))):
                topology_errors.append(f"Connection '{edge.id}' has invalid energy endpoints ({source_type} -> {target_type}).")
        else:
            topology_errors.append(f"Connection '{edge.id}' has unsupported type '{edge.edge_type}'.")

    for n in doc.nodes:
        if n.type not in ("MaterialStream", "EnergyStream"):
            inc = incoming.get(n.id, [])
            out = outgoing.get(n.id, [])
            if not inc:
                topology_errors.append(f"Equipment '{n.name}' ({n.type}) has no incoming connection.")
            if not out:
                topology_errors.append(f"Equipment '{n.name}' ({n.type}) has no outgoing connection.")

    # 1. Instantiate streams
    for n in doc.nodes:
        p = n.params
        if n.type == "MaterialStream":
            comp = p.get("composition_mol", {"NH3": 1.0, "H2O": 0.0})
            z = (float(comp.get("NH3", 1.0)), float(comp.get("H2O", 0.0)))
            T_c = p.get("T_c")
            T_k = p.get("T_k")
            if T_k is None and T_c is not None:
                T_k = float(T_c) + 273.15
            P_pa = p.get("P_pa")
            if P_pa is None and p.get("P_atm") is not None:
                P_pa = float(p["P_atm"]) * 101325.0
            elif P_pa is None and p.get("P_bar") is not None:
                P_pa = float(p["P_bar"]) * 1e5
            elif P_pa is None and p.get("P_kpa") is not None:
                P_pa = float(p["P_kpa"]) * 1000.0

            mass_flow = p.get("mass_flow_kg_s")
            if mass_flow is None and p.get("mass_flow_g_s") is not None:
                mass_flow = float(p["mass_flow_g_s"]) / 1000.0

            spec_type = p.get("spec_type", "CALCULATED")
            # If stream has an incoming edge from a unit (other than Recycle), it is CALCULATED
            inc_edges = incoming.get(n.id, [])
            if inc_edges:
                upstream_node = nodes.get(inc_edges[0].source)
                if upstream_node and upstream_node.type != "Recycle":
                    spec_type = "CALCULATED"

            ms = MaterialStream(
                id=n.id,
                name=n.name,
                spec_type=spec_type,
                composition_mol=z,
                mass_flow_kg_s=float(mass_flow) if mass_flow is not None else None,
                T_k=float(T_k) if T_k is not None else None,
                P_pa=float(P_pa) if P_pa is not None else None,
                vapor_fraction=float(p["vapor_fraction"]) if p.get("vapor_fraction") is not None else None,
                h_j_kg=float(p["h_j_kg"]) if p.get("h_j_kg") is not None else None,
                s_j_kg_k=float(p["s_j_kg_k"]) if p.get("s_j_kg_k") is not None else None,
            )
            material_streams[n.id] = ms

        elif n.type == "EnergyStream":
            energy_streams[n.id] = EnergyStream(
                id=n.id,
                name=n.name,
                power_kw=float(p["power_kw"]) if p.get("power_kw") is not None else None,
            )

    # 2. Identify tear streams (outlets of Recycle blocks) and source streams
    tear_stream_ids: list[str] = []
    source_stream_ids: list[str] = []

    for n in doc.nodes:
        if n.type == "Recycle":
            out_e = outgoing.get(n.id, [])
            in_e = incoming.get(n.id, [])
            if not in_e or not out_e:
                topology_errors.append(f"Recycle '{n.name}' must have both an inlet and outlet stream.")
                continue
            in_id = in_e[0].source
            out_id = out_e[0].target
            tear_stream_ids.append(out_id)
            p = n.params
            rec = RecycleBlock(
                unit_id=n.id,
                name=n.name,
                inlet_stream_id=in_id,
                outlet_stream_id=out_id,
                method=p.get("method", "Relaxation"),
                relaxation_factor=float(p.get("relaxation_factor", 0.7)),
                max_iterations=int(p.get("max_iterations", 50)),
                tol_T_k=float(p.get("tol_T_k", 0.05)),
                tol_P_pa=float(p.get("tol_P_pa", 500.0)),
                tol_mass_flow_kg_s=float(p.get("tol_mass_flow_kg_s", 1e-4)),
                tol_vapor_fraction=float(p.get("tol_vapor_fraction", 1e-4)),
                tol_h_j_kg=float(p.get("tol_h_j_kg", 50.0)),
            )
            recycles[n.id] = rec
            dof_report[n.name] = {"type": "Recycle", "dof": 0, "status": "ok"}

    for sid, ms in material_streams.items():
        if not incoming.get(sid) or sid in tear_stream_ids:
            source_stream_ids.append(sid)
            # Check DOF on source/tear stream
            missing = []
            if ms.mass_flow_kg_s is None or ms.mass_flow_kg_s <= 0:
                missing.append("mass_flow")
            if ms.spec_type == "TP":
                if ms.T_k is None:
                    missing.append("T")
                if ms.P_pa is None:
                    missing.append("P")
            elif ms.spec_type == "TV":
                if ms.T_k is None:
                    missing.append("T")
                if ms.vapor_fraction is None:
                    missing.append("vapor_fraction")
            elif ms.spec_type == "PV":
                if ms.P_pa is None:
                    missing.append("P")
                if ms.vapor_fraction is None:
                    missing.append("vapor_fraction")
            else:
                missing.append(f"valid spec_type (got {ms.spec_type})")

            if missing:
                topology_errors.append(
                    f"Source/tear stream '{ms.name}' is underspecified (missing: {', '.join(missing)})."
                )
            dof_report[ms.name] = {
                "type": "MaterialStream",
                "spec_type": ms.spec_type,
                "missing": missing,
                "status": "ok" if not missing else "underspecified",
            }

    # 3. Instantiate unit operations (Turbine, Pump, HeatExchanger)
    for n in doc.nodes:
        p = n.params
        inc = incoming.get(n.id, [])
        out = outgoing.get(n.id, [])

        if n.type == "Turbine":
            mat_in = [e for e in inc if e.edge_type == "material" and e.source in material_streams]
            mat_out = [e for e in out if e.edge_type == "material" and e.target in material_streams]
            eng_out = [e for e in out if e.edge_type == "energy" and e.target in energy_streams]
            if not mat_in or not mat_out:
                topology_errors.append(f"Turbine '{n.name}' requires 1 material inlet and 1 material outlet.")
                continue
            p_out_pa = p.get("P_out_pa")
            if p_out_pa is None and p.get("P_out_atm") is not None:
                p_out_pa = float(p["P_out_atm"]) * 101325.0
            elif p_out_pa is None and p.get("P_out_bar") is not None:
                p_out_pa = float(p["P_out_bar"]) * 1e5
            elif p_out_pa is None and p.get("P_out_kpa") is not None:
                p_out_pa = float(p["P_out_kpa"]) * 1000.0
            units[n.id] = Turbine(
                unit_id=n.id,
                name=n.name,
                inlet_stream_id=mat_in[0].source,
                outlet_stream_id=mat_out[0].target,
                energy_stream_id=eng_out[0].target if eng_out else None,
                calc_mode=p.get("calc_mode", "OutletPressure"),
                P_out_pa=float(p_out_pa) if p_out_pa is not None else None,
                delta_p_pa=float(p["delta_p_pa"]) if p.get("delta_p_pa") is not None else None,
                pressure_ratio=float(p["pressure_ratio"]) if p.get("pressure_ratio") is not None else None,
                isentropic_efficiency=float(p.get("isentropic_efficiency", 0.75)),
            )
            dof_report[n.name] = {"type": "Turbine", "calc_mode": p.get("calc_mode", "OutletPressure"), "status": "ok"}

        elif n.type == "Pump":
            mat_in = [e for e in inc if e.edge_type == "material" and e.source in material_streams]
            mat_out = [e for e in out if e.edge_type == "material" and e.target in material_streams]
            eng_in = [e for e in inc if e.edge_type == "energy" and e.source in energy_streams]
            if not mat_in or not mat_out:
                topology_errors.append(f"Pump '{n.name}' requires 1 material inlet and 1 material outlet.")
                continue
            p_out_pa = p.get("P_out_pa")
            if p_out_pa is None and p.get("P_out_atm") is not None:
                p_out_pa = float(p["P_out_atm"]) * 101325.0
            elif p_out_pa is None and p.get("P_out_bar") is not None:
                p_out_pa = float(p["P_out_bar"]) * 1e5
            elif p_out_pa is None and p.get("P_out_kpa") is not None:
                p_out_pa = float(p["P_out_kpa"]) * 1000.0
            units[n.id] = Pump(
                unit_id=n.id,
                name=n.name,
                inlet_stream_id=mat_in[0].source,
                outlet_stream_id=mat_out[0].target,
                energy_stream_id=eng_in[0].source if eng_in else None,
                calc_mode=p.get("calc_mode", "OutletPressure"),
                P_out_pa=float(p_out_pa) if p_out_pa is not None else None,
                delta_p_pa=float(p["delta_p_pa"]) if p.get("delta_p_pa") is not None else None,
                isentropic_efficiency=float(p.get("isentropic_efficiency", 0.75)),
            )
            dof_report[n.name] = {"type": "Pump", "calc_mode": p.get("calc_mode", "OutletPressure"), "status": "ok"}

        elif n.type == "HeatExchanger":
            mat_in = [e for e in inc if e.edge_type == "material" and e.source in material_streams]
            mat_out = [e for e in out if e.edge_type == "material" and e.target in material_streams]
            if len(mat_in) != 2 or len(mat_out) != 2:
                topology_errors.append(
                    f"HeatExchanger '{n.name}' requires 2 inlet streams (in1, in2) and 2 outlet streams (out1, out2)."
                )
                continue

            # Map by handle name (in1/in2, out1/out2) if present, else order
            in1_e = next((e for e in mat_in if e.target_handle in ("in1", "side1-in")), mat_in[0])
            in2_e = next((e for e in mat_in if e is not in1_e), mat_in[1])
            out1_e = next((e for e in mat_out if e.source_handle in ("out1", "side1-out")), mat_out[0])
            out2_e = next((e for e in mat_out if e is not out1_e), mat_out[1])
            if in1_e.source == in2_e.source or out1_e.target == out2_e.target:
                topology_errors.append(f"HeatExchanger '{n.name}' connections must use distinct inlet and outlet streams.")
                continue

            t1_k = p.get("target_temp1_k")
            if t1_k is None and p.get("target_temp1_c") is not None:
                t1_k = float(p["target_temp1_c"]) + 273.15
            t2_k = p.get("target_temp2_k")
            if t2_k is None and p.get("target_temp2_c") is not None:
                t2_k = float(p["target_temp2_c"]) + 273.15

            units[n.id] = HeatExchanger(
                unit_id=n.id,
                name=n.name,
                inlet1_id=in1_e.source,
                outlet1_id=out1_e.target,
                inlet2_id=in2_e.source,
                outlet2_id=out2_e.target,
                calc_mode=p.get("calc_mode", "OutletVaporFraction1"),
                flow_direction=p.get("flow_direction", "CounterCurrent"),
                target_vapor_fraction1=(
                    float(p["target_vapor_fraction1"]) if p.get("target_vapor_fraction1") is not None else None
                ),
                target_vapor_fraction2=(
                    float(p["target_vapor_fraction2"]) if p.get("target_vapor_fraction2") is not None else None
                ),
                target_temp1_k=float(t1_k) if t1_k is not None else None,
                target_temp2_k=float(t2_k) if t2_k is not None else None,
                heat_duty_kw=float(p["heat_duty_kw"]) if p.get("heat_duty_kw") is not None else None,
                U_w_m2k=float(p["U_w_m2k"]) if p.get("U_w_m2k") is not None else None,
                area_m2=float(p["area_m2"]) if p.get("area_m2") is not None else None,
                delta_p1_pa=float(p.get("delta_p1_pa", 0.0)),
                delta_p2_pa=float(p.get("delta_p2_pa", 0.0)),
                lmtd_correction_factor=float(p.get("lmtd_correction_factor", 1.0)),
                min_approach_k=float(p.get("min_approach_k", 1.0)),
            )
            dof_report[n.name] = {"type": "HeatExchanger", "calc_mode": p.get("calc_mode", "OutletVaporFraction1"), "status": "ok"}

    # 4. Build topological order of unit operations (ignoring Recycle output edges to break loops)
    unit_deps: dict[str, set[str]] = {uid: set() for uid in units}
    stream_producer: dict[str, str] = {}
    for uid, unit in units.items():
        if isinstance(unit, (Turbine, Pump)):
            stream_producer[unit.outlet_stream_id] = uid
        elif isinstance(unit, HeatExchanger):
            stream_producer[unit.outlet1_id] = uid
            stream_producer[unit.outlet2_id] = uid

    for uid, unit in units.items():
        inlets: list[str] = []
        if isinstance(unit, (Turbine, Pump)):
            inlets = [unit.inlet_stream_id]
        elif isinstance(unit, HeatExchanger):
            inlets = [unit.inlet1_id, unit.inlet2_id]
        for sid in inlets:
            prod = stream_producer.get(sid)
            if prod and prod != uid:
                unit_deps[uid].add(prod)

    indeg = {uid: len(deps) for uid, deps in unit_deps.items()}
    rev_deps: dict[str, list[str]] = defaultdict(list)
    for uid, deps in unit_deps.items():
        for d in deps:
            rev_deps[d].append(uid)

    q = deque([uid for uid, deg in indeg.items() if deg == 0])
    execution_order: list[str] = []
    while q:
        cur = q.popleft()
        execution_order.append(cur)
        for nxt in rev_deps[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)

    if len(execution_order) != len(units):
        remaining = [units[uid].name for uid in units if uid not in execution_order]
        topology_errors.append(
            f"Flowsheet contains an unbreakable algebraic loop (missing Recycle block) involving: {', '.join(remaining)}."
        )

    return CompiledFlowsheet(
        document=doc,
        material_streams=material_streams,
        energy_streams=energy_streams,
        units=units,
        recycles=recycles,
        source_stream_ids=source_stream_ids,
        tear_stream_ids=tear_stream_ids,
        execution_order=execution_order,
        dof_report=dof_report,
        topology_errors=topology_errors,
        topology_warnings=topology_warnings,
    )

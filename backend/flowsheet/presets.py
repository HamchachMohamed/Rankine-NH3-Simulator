"""Pre-configured Rankine NH3 flowsheet presets based on Abstract_2.pdf and COMPLETE_FLOWSHEET.dwxmz."""

from __future__ import annotations

from flowsheet.schema import FlowsheetDocument, FlowsheetEdge, FlowsheetNode, Position


def build_rankine_flowsheet(
    *,
    project_id: str,
    name: str,
    description: str,
    depth_water_mass_flow_kg_s: float = 35.3563789201158,
    depth_water_composition: dict[str, float] | None = None,
    surface_water_mass_flow_kg_s: float = 180.7714591,
    ammonia_mass_flow_kg_s: float = 1.0,
    turbine_p_out_pa: float = 613144.93275,
    pump_p_out_pa: float = 854616.59325,
) -> FlowsheetDocument:
    """Build the Ammonia Rankine cycle flowsheet matching COMPLETE_FLOWSHEET.dwxmz topology."""
    dw_comp = depth_water_composition or {"NH3": 0.0, "H2O": 1.0}

    nodes = [
        # Ammonia working loop streams
        FlowsheetNode(
            id="S1",
            name="1",
            type="MaterialStream",
            position=Position(x=60, y=195),
            params={
                "spec_type": "TV",
                "T_c": 20.0,
                "vapor_fraction": 1.0,
                "mass_flow_kg_s": ammonia_mass_flow_kg_s,
                "composition_mol": {"NH3": 1.0, "H2O": 0.0},
                "fluid_role": "Ammonia",
            },
        ),
        FlowsheetNode(
            id="S2",
            name="2",
            type="MaterialStream",
            position=Position(x=370, y=195),
            params={"spec_type": "CALCULATED", "composition_mol": {"NH3": 1.0, "H2O": 0.0}},
        ),
        FlowsheetNode(
            id="S3",
            name="3",
            type="MaterialStream",
            position=Position(x=700, y=195),
            params={"spec_type": "CALCULATED", "composition_mol": {"NH3": 1.0, "H2O": 0.0}},
        ),
        FlowsheetNode(
            id="S4",
            name="4",
            type="MaterialStream",
            position=Position(x=1010, y=240),
            params={"spec_type": "CALCULATED", "composition_mol": {"NH3": 1.0, "H2O": 0.0}},
        ),
        FlowsheetNode(
            id="S1A",
            name="1A",
            type="MaterialStream",
            position=Position(x=780, y=420),
            params={"spec_type": "CALCULATED", "composition_mol": {"NH3": 1.0, "H2O": 0.0}},
        ),
        # Deep-water circuit
        FlowsheetNode(
            id="DW_IN",
            name="DEPTH WATER IN",
            type="MaterialStream",
            position=Position(x=400, y=30),
            params={
                "spec_type": "TP",
                "T_c": 5.0,
                "P_atm": 1.0,
                "mass_flow_kg_s": depth_water_mass_flow_kg_s,
                "composition_mol": dw_comp,
                "fluid_role": "Depth Water",
            },
        ),
        FlowsheetNode(
            id="DW_OUT",
            name="DEPTH WATER OUT",
            type="MaterialStream",
            position=Position(x=680, y=30),
            params={"spec_type": "CALCULATED", "composition_mol": dw_comp},
        ),
        # Surface-water circuit
        FlowsheetNode(
            id="SW_IN",
            name="SURFACE WATER IN",
            type="MaterialStream",
            position=Position(x=780, y=545),
            params={
                "spec_type": "TP",
                "T_c": 25.0,
                "P_atm": 1.0,
                "mass_flow_kg_s": surface_water_mass_flow_kg_s,
                "composition_mol": {"NH3": 0.0, "H2O": 1.0},
                "fluid_role": "Surface Water",
            },
        ),
        FlowsheetNode(
            id="SW_OUT",
            name="SURFACE WATER OUT",
            type="MaterialStream",
            position=Position(x=1130, y=545),
            params={"spec_type": "CALCULATED", "composition_mol": {"NH3": 0.0, "H2O": 1.0}},
        ),
        # Energy streams
        FlowsheetNode(
            id="E1",
            name="E1",
            type="EnergyStream",
            position=Position(x=220, y=325),
            params={},
        ),
        FlowsheetNode(
            id="E4",
            name="E4",
            type="EnergyStream",
            position=Position(x=855, y=315),
            params={},
        ),
        # Unit operations
        FlowsheetNode(
            id="X1",
            name="X-1",
            type="Turbine",
            position=Position(x=215, y=180),
            params={
                "calc_mode": "OutletPressure",
                "P_out_pa": turbine_p_out_pa,
                "isentropic_efficiency": 0.75,
            },
        ),
        FlowsheetNode(
            id="HX3",
            name="HX-3",
            type="HeatExchanger",
            position=Position(x=535, y=155),
            params={
                "calc_mode": "OutletVaporFraction1",
                "target_vapor_fraction1": 0.0,
                "flow_direction": "CounterCurrent",
                "delta_p1_pa": 0.0,
                "delta_p2_pa": 0.0,
                "lmtd_correction_factor": 1.0,
                "min_approach_k": 1.0,
            },
        ),
        FlowsheetNode(
            id="PUMP1",
            name="PUMP-1",
            type="Pump",
            position=Position(x=855, y=180),
            params={
                "calc_mode": "OutletPressure",
                "P_out_pa": pump_p_out_pa,
                "isentropic_efficiency": 0.75,
            },
        ),
        FlowsheetNode(
            id="HX2",
            name="HX-2",
            type="HeatExchanger",
            position=Position(x=965, y=380),
            params={
                "calc_mode": "OutletVaporFraction1",
                "target_vapor_fraction1": 1.0,
                "flow_direction": "CounterCurrent",
                "delta_p1_pa": 0.0,
                "delta_p2_pa": 0.0,
                "lmtd_correction_factor": 1.0,
                "min_approach_k": 1.0,
            },
        ),
        FlowsheetNode(
            id="R1",
            name="R-1",
            type="Recycle",
            position=Position(x=420, y=460),
            params={
                "method": "Relaxation",
                "relaxation_factor": 0.75,
                "max_iterations": 50,
                "tol_T_k": 0.05,
                "tol_P_pa": 500.0,
                "tol_mass_flow_kg_s": 1e-4,
                "tol_vapor_fraction": 1e-4,
                "tol_h_j_kg": 50.0,
            },
        ),
    ]

    edges = [
        # Ammonia loop
        FlowsheetEdge(id="e_s1_x1", source="S1", target="X1", target_handle="in1", edge_type="material"),
        FlowsheetEdge(id="e_x1_s2", source="X1", target="S2", source_handle="out1", edge_type="material"),
        FlowsheetEdge(id="e_x1_e1", source="X1", target="E1", source_handle="energy", edge_type="energy"),
        FlowsheetEdge(id="e_s2_hx3", source="S2", target="HX3", target_handle="in1", edge_type="material"),
        FlowsheetEdge(id="e_hx3_s3", source="HX3", target="S3", source_handle="out1", edge_type="material"),
        FlowsheetEdge(id="e_s3_p1", source="S3", target="PUMP1", target_handle="in1", edge_type="material"),
        FlowsheetEdge(id="e_e4_p1", source="E4", target="PUMP1", target_handle="energy", edge_type="energy"),
        FlowsheetEdge(id="e_p1_s4", source="PUMP1", target="S4", source_handle="out1", edge_type="material"),
        FlowsheetEdge(id="e_s4_hx2", source="S4", target="HX2", target_handle="in1", edge_type="material"),
        FlowsheetEdge(id="e_hx2_s1a", source="HX2", target="S1A", source_handle="out1", edge_type="material"),
        FlowsheetEdge(id="e_s1a_r1", source="S1A", target="R1", target_handle="in1", edge_type="material"),
        FlowsheetEdge(id="e_r1_s1", source="R1", target="S1", source_handle="out1", edge_type="material"),
        # Deep water through HX-3 (side 2)
        FlowsheetEdge(id="e_dwin_hx3", source="DW_IN", target="HX3", target_handle="in2", edge_type="material"),
        FlowsheetEdge(id="e_hx3_dwout", source="HX3", target="DW_OUT", source_handle="out2", edge_type="material"),
        # Surface water through HX-2 (side 2)
        FlowsheetEdge(id="e_swin_hx2", source="SW_IN", target="HX2", target_handle="in2", edge_type="material"),
        FlowsheetEdge(id="e_hx2_swout", source="HX2", target="SW_OUT", source_handle="out2", edge_type="material"),
    ]

    return FlowsheetDocument(
        project_id=project_id,
        name=name,
        description=description,
        thermodynamic_package="Peng-Robinson",
        kij_nh3_h2o=-0.2533,
        use_volume_translation=True,
        nodes=nodes,
        edges=edges,
    )


def get_reference_preset() -> FlowsheetDocument:
    """Default Reference Cycle: exact PDF/DWSIM operating inputs with physical pure water (100% H2O)."""
    return build_rankine_flowsheet(
        project_id="rankine-nh3-reference",
        name="Cycle de Rankine NH3 — Référence PDF (Eau Pure)",
        description=(
            "Topologie et conditions opératoires de référence (Abstract_2.pdf / DWSIM 8.6.6.0) "
            "avec circuits d'eau pure (100% H2O). Met en évidence le pincement négatif de HX-3 au débit PDF."
        ),
        depth_water_mass_flow_kg_s=35.3563789201158,
        depth_water_composition={"NH3": 0.0, "H2O": 1.0},
    )


def get_optimized_pure_water_preset() -> FlowsheetDocument:
    """Physically consistent pure-water Rankine cycle with increased deep-water flow (85 kg/s)."""
    return build_rankine_flowsheet(
        project_id="rankine-nh3-optimized",
        name="Cycle de Rankine NH3 — Eau Pure Optimisée (85 kg/s)",
        description=(
            "Variante physiquement cohérente sans croisement thermique dans HX-3 : "
            "débit d'eau profonde pure porté à 85 kg/s (ΔT_pinch > 2 K)."
        ),
        depth_water_mass_flow_kg_s=85.0,
        depth_water_composition={"NH3": 0.0, "H2O": 1.0},
    )


def get_dwsim_anomaly_replay_preset() -> FlowsheetDocument:
    """Diagnostic preset replaying the 50/50 NH3/H2O depth-water anomaly found in COMPLETE_FLOWSHEET.dwxmz."""
    return build_rankine_flowsheet(
        project_id="rankine-nh3-dwsim-anomaly",
        name="Diagnostic DWSIM — Reproduction Anomalie 50/50 NH3/H2O",
        description=(
            "Reproduit exactement l'anomalie détectée dans COMPLETE_FLOWSHEET.dwxmz : "
            "DEPTH WATER IN laissé à 50% NH3 / 50% H2O (fraction vapeur 0.17 -> 0.19)."
        ),
        depth_water_mass_flow_kg_s=35.3563789201158,
        depth_water_composition={"NH3": 0.5, "H2O": 0.5},
    )


ALL_PRESETS = [
    get_reference_preset,
    get_optimized_pure_water_preset,
    get_dwsim_anomaly_replay_preset,
]

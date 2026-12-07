export type NodeType =
  | "MaterialStream"
  | "EnergyStream"
  | "Turbine"
  | "Pump"
  | "HeatExchanger"
  | "Recycle";

export interface FlowsheetNodeData {
  id: string;
  name: string;
  type: NodeType;
  position: { x: number; y: number };
  params: Record<string, any>;
}

export interface FlowsheetEdgeData {
  id: string;
  source: string;
  target: string;
  source_handle?: string | null;
  target_handle?: string | null;
  edge_type: "material" | "energy";
  label?: string | null;
}

export interface FlowsheetDocument {
  project_id?: string | null;
  name: string;
  description: string;
  thermodynamic_package: string;
  kij_nh3_h2o: number;
  use_volume_translation: boolean;
  nodes: FlowsheetNodeData[];
  edges: FlowsheetEdgeData[];
}

export interface StreamResult {
  id: string;
  name: string;
  spec_type: string;
  status: string;
  error_message?: string | null;
  T_k: number | null;
  T_c: number | null;
  P_pa: number | null;
  P_atm: number | null;
  P_bar: number | null;
  mass_flow_kg_s: number | null;
  mass_flow_g_s: number | null;
  molar_flow_mol_s: number | null;
  volumetric_flow_m3_s: number | null;
  enthalpy_kj_kg: number | null;
  entropy_kj_kg_k: number | null;
  density_kg_m3: number | null;
  molar_volume_m3_mol: number | null;
  z_factor: number | null;
  cp_kj_kg_k: number | null;
  vapor_fraction: number | null;
  phase: string | null;
  composition_mol: { NH3: number; H2O: number };
  composition_mass?: { NH3: number; H2O: number } | null;
  energy_flow_kw: number | null;
  variable_status: Record<string, "specified" | "calculated" | "unknown">;
}

export interface EnergyStreamResult {
  id: string;
  name: string;
  power_kw: number | null;
  power_kcal_h: number | null;
  status: string;
}

export interface EquipmentResult {
  name: string;
  type: string;
  converged: boolean;
  metrics: Record<string, any>;
  warnings: string[];
  errors: string[];
  mass_balance_residual_kg_s: number;
  energy_balance_residual_kw: number;
}

export interface SimulationResult {
  converged: boolean;
  status: "converged" | "converged_with_warnings" | "diverged" | "failed";
  iterations: number;
  streams: Record<string, StreamResult>;
  energy_streams: Record<string, EnergyStreamResult>;
  equipment: Record<string, EquipmentResult>;
  performance: {
    w_turbine_kw?: number;
    w_pump_kw?: number;
    w_net_kw?: number;
    q_absorbed_kw?: number;
    q_rejected_kw?: number;
    thermal_efficiency?: number;
    thermal_efficiency_pct?: number;
    carnot_efficiency_pct?: number | null;
    back_work_ratio_pct?: number | null;
    thermo_model?: string;
  };
  balances: {
    boundary_mass_in_kg_s?: number;
    boundary_mass_out_kg_s?: number;
    global_mass_residual_kg_s?: number;
    global_energy_residual_kw?: number;
    cycle_energy_residual_kw?: number;
    tear_energy_delta_kw?: number;
    max_unit_mass_residual_kg_s?: number;
    max_unit_energy_residual_kw?: number;
    balances_satisfied?: boolean;
  };
  dof_report: Record<string, any>;
  errors: string[];
  warnings: string[];
  diagrams: {
    nh3_saturation?: {
      T_C: number[];
      P_atm: number[];
      P_bar: number[];
      h_liq_kJ_kg: number[];
      h_vap_kJ_kg: number[];
      s_liq_kJ_kgK: number[];
      s_vap_kJ_kgK: number[];
    };
    cycle_points?: Array<{
      name: string;
      T_c: number;
      P_atm: number;
      P_bar: number;
      h_kj_kg: number;
      s_kj_kg_k: number;
      vapor_fraction: number;
    }>;
    hx2_isobar_path?: Array<{ T_c: number; P_atm: number; h_kj_kg: number; s_kj_kg_k: number }>;
    hx3_isobar_path?: Array<{ T_c: number; P_atm: number; h_kj_kg: number; s_kj_kg_k: number }>;
    hx_profiles?: Record<
      string,
      {
        q_fraction: number[];
        q_cumulative_kw: number[];
        T_hot_c: number[];
        T_cold_c: number[];
        delta_T_k: number[];
        pinch_k: number;
        temperature_cross: boolean;
      }
    >;
  };
}

export interface ValidationRow {
  stream: string;
  property: string;
  unit: string;
  reference: number;
  calculated: number;
  abs_error: number;
  rel_error_pct: number | null;
  status: "validated" | "deviation" | "reference_anomaly";
  note?: string;
}

export interface ValidationResult {
  stream_comparisons: ValidationRow[];
  equipment_comparisons: ValidationRow[];
  anomalies: Array<{
    id: string;
    severity: string;
    title: string;
    description: string;
  }>;
}

export interface SimulateResponse {
  simulation: SimulationResult;
  validation: ValidationResult;
}

export interface ProjectSummary {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  flowsheet: FlowsheetDocument;
  last_result: SimulateResponse | null;
}

export interface ScenarioRecord {
  id: string;
  project_id: string;
  name: string;
  notes: string;
  flowsheet: FlowsheetDocument;
  result: SimulationResult | null;
  created_at: string;
}

import React, { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { FlowsheetNodeData, SimulationResult } from "../types/simulator";

interface InspectorPanelProps {
  node: FlowsheetNodeData | null;
  simulationResult: SimulationResult | null;
  onUpdateNode: (nodeId: string, name: string, params: Record<string, any>) => void;
  collapsed: boolean;
  onToggleCollapsed: () => void;
}

const PRESSURE_FACTORS: Record<string, number> = {
  Pa: 1,
  kPa: 1000,
  bar: 100000,
  atm: 101325,
};

export const InspectorPanel: React.FC<InspectorPanelProps> = ({
  node,
  simulationResult,
  onUpdateNode,
  collapsed,
  onToggleCollapsed,
}) => {
  const [pUnit, setPUnit] = useState<"atm" | "bar" | "kPa" | "Pa">("atm");
  const [tUnit, setTUnit] = useState<"°C" | "K">("°C");

  if (!node) {
    return (
      <aside className={`dw-inspector ${collapsed ? "is-collapsed" : ""}`}>
        <div className="dw-panel-header dw-side-panel-header">
          <span className="dw-panel-title">Zone 3 — Paramètres</span>
          <span className="dw-panel-collapsed-title">ZONE 3</span>
          <button
            type="button"
            className="dw-panel-toggle"
            onClick={onToggleCollapsed}
            aria-label={collapsed ? "Développer le panneau paramètres" : "Réduire le panneau paramètres"}
            title={collapsed ? "Développer" : "Réduire"}
          >
            {collapsed ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
          </button>
        </div>
        {!collapsed && (
          <div className="dw-panel-scroll p-4 text-xs text-slate-500">
            Sélectionnez un équipement ou un courant sur le flowsheet pour inspecter et modifier ses paramètres thermodynamiques et opératoires.
          </div>
        )}
      </aside>
    );
  }

  const p = node.params || {};
  const setParam = (key: string, val: any) => {
    onUpdateNode(node.id, node.name, { ...p, [key]: val });
  };

  const getPressureDisplay = (paVal: number | undefined, fallbackAtm = 1.0): number => {
    const pa = paVal ?? (p.P_atm !== undefined ? p.P_atm * 101325 : fallbackAtm * 101325);
    return Number((pa / PRESSURE_FACTORS[pUnit]).toFixed(5));
  };

  const setPressureFromDisplay = (keyPa: string, displayVal: number, legacyAtmKey?: string) => {
    const pa = displayVal * PRESSURE_FACTORS[pUnit];
    const next = { ...p, [keyPa]: pa };
    if (legacyAtmKey && legacyAtmKey in next) {
      delete next[legacyAtmKey];
    }
    onUpdateNode(node.id, node.name, next);
  };

  const getTempDisplay = (tC: number | undefined, tK: number | undefined, fallbackC = 20): number => {
    const c = tK !== undefined ? tK - 273.15 : tC ?? fallbackC;
    return tUnit === "°C" ? Number(c.toFixed(4)) : Number((c + 273.15).toFixed(4));
  };

  const streamRes = simulationResult?.streams?.[node.id];
  const eqRes = simulationResult?.equipment?.[node.id];
  const engRes = simulationResult?.energy_streams?.[node.id];

  return (
    <aside className={`dw-inspector ${collapsed ? "is-collapsed" : ""}`}>
      <div className="dw-panel-header dw-side-panel-header">
        <span className="dw-panel-title">Zone 3 — Paramètres</span>
        <span className="dw-panel-collapsed-title">ZONE 3</span>
        {!collapsed && (
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-100 text-blue-800 font-semibold">
            {node.type}
          </span>
        )}
        <button
          type="button"
          className="dw-panel-toggle"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? "Développer le panneau paramètres" : "Réduire le panneau paramètres"}
          title={collapsed ? "Développer" : "Réduire"}
        >
          {collapsed ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
        </button>
      </div>

      {!collapsed && <div className="dw-panel-scroll p-3 space-y-3 text-xs">
        <div>
          <label className="dw-label">Identifiant / Tag</label>
          <input
            type="text"
            className="dw-input"
            value={node.name}
            onChange={(e) => onUpdateNode(node.id, e.target.value, p)}
          />
        </div>

        {(node.type === "MaterialStream" || node.type === "Turbine" || node.type === "Pump" || node.type === "HeatExchanger") && (
          <div className="grid grid-cols-2 gap-2 bg-slate-50 p-2 rounded border border-slate-200">
            <div>
              <label className="text-[10px] text-slate-500 block">Unité P</label>
              <select
                className="dw-input py-1"
                value={pUnit}
                onChange={(e) => setPUnit(e.target.value as any)}
              >
                <option value="atm">atm</option>
                <option value="bar">bar</option>
                <option value="kPa">kPa</option>
                <option value="Pa">Pa</option>
              </select>
            </div>
            <div>
              <label className="text-[10px] text-slate-500 block">Unité T</label>
              <select
                className="dw-input py-1"
                value={tUnit}
                onChange={(e) => setTUnit(e.target.value as any)}
              >
                <option value="°C">°C</option>
                <option value="K">K</option>
              </select>
            </div>
          </div>
        )}

        {node.type === "MaterialStream" && (
          <>
            <div>
              <label className="dw-label">Spécification du courant</label>
              <select
                className="dw-input"
                value={p.spec_type || "CALCULATED"}
                onChange={(e) => setParam("spec_type", e.target.value)}
              >
                <option value="TP">Température & Pression (T, P)</option>
                <option value="TV">Température & Fraction vapeur (T, VF)</option>
                <option value="PV">Pression & Fraction vapeur (P, VF)</option>
                <option value="CALCULATED">Calculé par équipement amont</option>
              </select>
            </div>

            {p.spec_type !== "CALCULATED" && (
              <>
                {(p.spec_type === "TP" || p.spec_type === "TV") && (
                  <div>
                    <label className="dw-label">Température ({tUnit})</label>
                    <input
                      type="number"
                      step="0.1"
                      className="dw-input"
                      value={getTempDisplay(p.T_c, p.T_k, 20)}
                      onChange={(e) => {
                        const val = parseFloat(e.target.value);
                        if (!Number.isNaN(val)) {
                          const c = tUnit === "°C" ? val : val - 273.15;
                          onUpdateNode(node.id, node.name, { ...p, T_c: c, T_k: c + 273.15 });
                        }
                      }}
                    />
                  </div>
                )}

                {(p.spec_type === "TP" || p.spec_type === "PV") && (
                  <div>
                    <label className="dw-label">Pression ({pUnit})</label>
                    <input
                      type="number"
                      step="0.01"
                      className="dw-input"
                      value={getPressureDisplay(p.P_pa, 1.0)}
                      onChange={(e) => {
                        const val = parseFloat(e.target.value);
                        if (!Number.isNaN(val)) setPressureFromDisplay("P_pa", val, "P_atm");
                      }}
                    />
                  </div>
                )}

                {(p.spec_type === "TV" || p.spec_type === "PV") && (
                  <div>
                    <label className="dw-label">Fraction vapeur (0 – 1)</label>
                    <input
                      type="number"
                      min="0"
                      max="1"
                      step="0.01"
                      className="dw-input"
                      value={p.vapor_fraction ?? 1.0}
                      onChange={(e) => setParam("vapor_fraction", parseFloat(e.target.value) || 0)}
                    />
                  </div>
                )}

                <div>
                  <label className="dw-label">Débit massique (kg/s)</label>
                  <input
                    type="number"
                    min="0.001"
                    step="0.1"
                    className="dw-input"
                    value={p.mass_flow_kg_s ?? 1.0}
                    onChange={(e) => setParam("mass_flow_kg_s", parseFloat(e.target.value) || 0)}
                  />
                </div>

                <div className="border-t border-slate-200 pt-2">
                  <label className="dw-label">Composition molaire</label>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <span className="text-[10px] text-slate-500">NH3</span>
                      <input
                        type="number"
                        min="0"
                        max="1"
                        step="0.05"
                        className="dw-input"
                        value={p.composition_mol?.NH3 ?? 1.0}
                        onChange={(e) => {
                          const nh3 = Math.min(1, Math.max(0, parseFloat(e.target.value) || 0));
                          setParam("composition_mol", { NH3: nh3, H2O: Number((1 - nh3).toFixed(6)) });
                        }}
                      />
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500">H2O</span>
                      <input
                        type="number"
                        min="0"
                        max="1"
                        step="0.05"
                        className="dw-input"
                        value={p.composition_mol?.H2O ?? 0.0}
                        onChange={(e) => {
                          const h2o = Math.min(1, Math.max(0, parseFloat(e.target.value) || 0));
                          setParam("composition_mol", { NH3: Number((1 - h2o).toFixed(6)), H2O: h2o });
                        }}
                      />
                    </div>
                  </div>
                </div>
              </>
            )}

            {streamRes && (
              <div className="bg-blue-50/70 border border-blue-200 rounded p-2 space-y-1">
                <div className="font-semibold text-blue-900">État calculé ({streamRes.phase || "—"})</div>
                <div className="grid grid-cols-2 gap-x-2 text-[11px]">
                  <span>T :</span>
                  <span className="text-right font-mono">{streamRes.T_c?.toFixed(3)} °C</span>
                  <span>P :</span>
                  <span className="text-right font-mono">{streamRes.P_atm?.toFixed(4)} atm</span>
                  <span>h :</span>
                  <span className="text-right font-mono">{streamRes.enthalpy_kj_kg?.toFixed(2)} kJ/kg</span>
                  <span>s :</span>
                  <span className="text-right font-mono">{streamRes.entropy_kj_kg_k?.toFixed(4)} kJ/kg·K</span>
                  <span>ρ :</span>
                  <span className="text-right font-mono">{streamRes.density_kg_m3?.toFixed(2)} kg/m³</span>
                  <span>VF :</span>
                  <span className="text-right font-mono">{streamRes.vapor_fraction?.toFixed(4)}</span>
                </div>
              </div>
            )}
          </>
        )}

        {node.type === "Turbine" && (
          <>
            <div>
              <label className="dw-label">Mode de calcul</label>
              <select
                className="dw-input"
                value={p.calc_mode || "OutletPressure"}
                onChange={(e) => setParam("calc_mode", e.target.value)}
              >
                <option value="OutletPressure">Pression de sortie</option>
                <option value="DeltaP">Chute de pression (ΔP)</option>
                <option value="PressureRatio">Rapport de détente (Pin/Pout)</option>
              </select>
            </div>
            {(p.calc_mode || "OutletPressure") === "OutletPressure" && (
              <div>
                <label className="dw-label">Pression de sortie ({pUnit})</label>
                <input
                  type="number"
                  step="0.05"
                  className="dw-input"
                  value={getPressureDisplay(p.P_out_pa, 6.05)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) setPressureFromDisplay("P_out_pa", v);
                  }}
                />
              </div>
            )}
            {p.calc_mode === "DeltaP" && (
              <div>
                <label className="dw-label">ΔP ({pUnit})</label>
                <input
                  type="number"
                  step="0.05"
                  className="dw-input"
                  value={getPressureDisplay(p.delta_p_pa, 2.3)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) setPressureFromDisplay("delta_p_pa", v);
                  }}
                />
              </div>
            )}
            {p.calc_mode === "PressureRatio" && (
              <div>
                <label className="dw-label">Rapport de pression</label>
                <input
                  type="number"
                  step="0.05"
                  min="1"
                  className="dw-input"
                  value={p.pressure_ratio ?? 1.4}
                  onChange={(e) => setParam("pressure_ratio", parseFloat(e.target.value) || 1.4)}
                />
              </div>
            )}
            <div>
              <label className="dw-label">Rendement isentropique (%)</label>
              <input
                type="number"
                min="1"
                max="100"
                step="1"
                className="dw-input"
                value={Number(((p.isentropic_efficiency ?? 0.75) * 100).toFixed(2))}
                onChange={(e) =>
                  setParam(
                    "isentropic_efficiency",
                    Math.min(1, Math.max(0.01, (parseFloat(e.target.value) || 75) / 100))
                  )
                }
              />
            </div>
            {eqRes && (
              <div className="bg-blue-50/70 border border-blue-200 rounded p-2 text-[11px] space-y-1">
                <div className="font-semibold text-blue-900">Résultats Turbine</div>
                <div>Puissance : <b>{eqRes.metrics.power_kw?.toFixed(3)} kW</b></div>
                <div>T sortie : {eqRes.metrics.T_out_c?.toFixed(3)} °C</div>
                <div>VF sortie : {eqRes.metrics.vapor_fraction_out?.toFixed(4)}</div>
              </div>
            )}
          </>
        )}

        {node.type === "Pump" && (
          <>
            <div>
              <label className="dw-label">Mode de calcul</label>
              <select
                className="dw-input"
                value={p.calc_mode || "OutletPressure"}
                onChange={(e) => setParam("calc_mode", e.target.value)}
              >
                <option value="OutletPressure">Pression de sortie</option>
                <option value="DeltaP">Élévation de pression (ΔP)</option>
              </select>
            </div>
            {(p.calc_mode || "OutletPressure") === "OutletPressure" ? (
              <div>
                <label className="dw-label">Pression de refoulement ({pUnit})</label>
                <input
                  type="number"
                  step="0.05"
                  className="dw-input"
                  value={getPressureDisplay(p.P_out_pa, 8.43)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) setPressureFromDisplay("P_out_pa", v);
                  }}
                />
              </div>
            ) : (
              <div>
                <label className="dw-label">ΔP ({pUnit})</label>
                <input
                  type="number"
                  step="0.05"
                  className="dw-input"
                  value={getPressureDisplay(p.delta_p_pa, 2.38)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) setPressureFromDisplay("delta_p_pa", v);
                  }}
                />
              </div>
            )}
            <div>
              <label className="dw-label">Rendement isentropique (%)</label>
              <input
                type="number"
                min="1"
                max="100"
                step="1"
                className="dw-input"
                value={Number(((p.isentropic_efficiency ?? 0.75) * 100).toFixed(2))}
                onChange={(e) =>
                  setParam(
                    "isentropic_efficiency",
                    Math.min(1, Math.max(0.01, (parseFloat(e.target.value) || 75) / 100))
                  )
                }
              />
            </div>
            {eqRes && (
              <div className="bg-emerald-50/70 border border-emerald-200 rounded p-2 text-[11px] space-y-1">
                <div className="font-semibold text-emerald-900">Résultats Pompe</div>
                <div>Puissance : <b>{eqRes.metrics.power_kw?.toFixed(4)} kW</b></div>
                <div>Hauteur manom. : {eqRes.metrics.head_m?.toFixed(2)} m</div>
                <div>T sortie : {eqRes.metrics.T_out_c?.toFixed(3)} °C</div>
              </div>
            )}
          </>
        )}

        {node.type === "HeatExchanger" && (
          <>
            <div>
              <label className="dw-label">Spécification indépendante</label>
              <select
                className="dw-input"
                value={p.calc_mode || "OutletVaporFraction1"}
                onChange={(e) => setParam("calc_mode", e.target.value)}
              >
                <option value="OutletVaporFraction1">Fraction vapeur sortie circuit 1</option>
                <option value="OutletVaporFraction2">Fraction vapeur sortie circuit 2</option>
                <option value="OutletTemp1">Température sortie circuit 1</option>
                <option value="OutletTemp2">Température sortie circuit 2</option>
                <option value="HeatDuty">Puissance thermique Q (kW)</option>
                <option value="Design_UA">Dimensionnement (U et A)</option>
              </select>
            </div>

            {p.calc_mode === "OutletVaporFraction1" && (
              <div>
                <label className="dw-label">Fraction vapeur cible (circuit 1)</label>
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  className="dw-input"
                  value={p.target_vapor_fraction1 ?? 1.0}
                  onChange={(e) => setParam("target_vapor_fraction1", parseFloat(e.target.value) || 0)}
                />
              </div>
            )}
            {p.calc_mode === "OutletVaporFraction2" && (
              <div>
                <label className="dw-label">Fraction vapeur cible (circuit 2)</label>
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.05"
                  className="dw-input"
                  value={p.target_vapor_fraction2 ?? 0.0}
                  onChange={(e) => setParam("target_vapor_fraction2", parseFloat(e.target.value) || 0)}
                />
              </div>
            )}
            {p.calc_mode === "OutletTemp1" && (
              <div>
                <label className="dw-label">Température sortie circuit 1 ({tUnit})</label>
                <input
                  type="number"
                  step="0.5"
                  className="dw-input"
                  value={getTempDisplay(p.target_temp1_c, p.target_temp1_k, 20)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) {
                      const c = tUnit === "°C" ? v : v - 273.15;
                      onUpdateNode(node.id, node.name, { ...p, target_temp1_c: c, target_temp1_k: c + 273.15 });
                    }
                  }}
                />
              </div>
            )}
            {p.calc_mode === "OutletTemp2" && (
              <div>
                <label className="dw-label">Température sortie circuit 2 ({tUnit})</label>
                <input
                  type="number"
                  step="0.5"
                  className="dw-input"
                  value={getTempDisplay(p.target_temp2_c, p.target_temp2_k, 10)}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!Number.isNaN(v)) {
                      const c = tUnit === "°C" ? v : v - 273.15;
                      onUpdateNode(node.id, node.name, { ...p, target_temp2_c: c, target_temp2_k: c + 273.15 });
                    }
                  }}
                />
              </div>
            )}
            {p.calc_mode === "HeatDuty" && (
              <div>
                <label className="dw-label">Puissance thermique Q (kW)</label>
                <input
                  type="number"
                  min="0"
                  step="10"
                  className="dw-input"
                  value={p.heat_duty_kw ?? 1200}
                  onChange={(e) => setParam("heat_duty_kw", parseFloat(e.target.value) || 0)}
                />
              </div>
            )}
            {p.calc_mode === "Design_UA" && (
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="dw-label">U (W/m²·K)</label>
                  <input
                    type="number"
                    min="1"
                    step="50"
                    className="dw-input"
                    value={p.U_w_m2k ?? 1500}
                    onChange={(e) => setParam("U_w_m2k", parseFloat(e.target.value) || 1500)}
                  />
                </div>
                <div>
                  <label className="dw-label">Surface A (m²)</label>
                  <input
                    type="number"
                    min="0.1"
                    step="5"
                    className="dw-input"
                    value={p.area_m2 ?? 100}
                    onChange={(e) => setParam("area_m2", parseFloat(e.target.value) || 100)}
                  />
                </div>
              </div>
            )}

            <div>
              <label className="dw-label">Configuration d'écoulement</label>
              <select
                className="dw-input"
                value={p.flow_direction || "CounterCurrent"}
                onChange={(e) => setParam("flow_direction", e.target.value)}
              >
                <option value="CounterCurrent">Contre-courant</option>
                <option value="CoCurrent">Co-courant</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="dw-label">ΔP1 (Pa)</label>
                <input
                  type="number"
                  min="0"
                  className="dw-input"
                  value={p.delta_p1_pa ?? 0}
                  onChange={(e) => setParam("delta_p1_pa", parseFloat(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="dw-label">ΔP2 (Pa)</label>
                <input
                  type="number"
                  min="0"
                  className="dw-input"
                  value={p.delta_p2_pa ?? 0}
                  onChange={(e) => setParam("delta_p2_pa", parseFloat(e.target.value) || 0)}
                />
              </div>
            </div>

            <div>
              <label className="dw-label">Pincement minimal requis (K)</label>
              <input
                type="number"
                min="0"
                step="0.5"
                className="dw-input"
                value={p.min_approach_k ?? 1.0}
                onChange={(e) => setParam("min_approach_k", parseFloat(e.target.value) || 0)}
              />
            </div>

            {eqRes && (
              <div
                className={`border rounded p-2 text-[11px] space-y-1 ${
                  eqRes.metrics.temperature_cross
                    ? "bg-red-50 border-red-300 text-red-900"
                    : "bg-sky-50/70 border-sky-200 text-sky-900"
                }`}
              >
                <div className="font-semibold">Résultats Échangeur</div>
                <div>Q : <b>{eqRes.metrics.heat_duty_kw?.toFixed(2)} kW</b></div>
                <div>LMTD : {eqRes.metrics.lmtd_k !== null ? `${eqRes.metrics.lmtd_k?.toFixed(3)} K` : "Invalide (croisement)"}</div>
                <div>Pincement min : <b>{eqRes.metrics.pinch_k?.toFixed(3)} K</b></div>
                <div>Surface est. (U=1500) : {eqRes.metrics.estimated_area_m2?.toFixed(1) ?? "—"} m²</div>
              </div>
            )}
          </>
        )}

        {node.type === "Recycle" && (
          <>
            <div>
              <label className="dw-label">Méthode d'accélération</label>
              <select
                className="dw-input"
                value={p.method || "Relaxation"}
                onChange={(e) => setParam("method", e.target.value)}
              >
                <option value="Relaxation">Relaxation</option>
                <option value="Direct">Substitution directe</option>
                <option value="Wegstein">Wegstein</option>
              </select>
            </div>
            <div>
              <label className="dw-label">Facteur de relaxation (0.05 – 1.0)</label>
              <input
                type="number"
                min="0.05"
                max="1.0"
                step="0.05"
                className="dw-input"
                value={p.relaxation_factor ?? 0.75}
                onChange={(e) => setParam("relaxation_factor", parseFloat(e.target.value) || 0.75)}
              />
            </div>
            <div>
              <label className="dw-label">Itérations maximales</label>
              <input
                type="number"
                min="1"
                max="200"
                className="dw-input"
                value={p.max_iterations ?? 50}
                onChange={(e) => setParam("max_iterations", parseInt(e.target.value, 10) || 50)}
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="dw-label">Tol. T (K)</label>
                <input
                  type="number"
                  step="0.01"
                  className="dw-input"
                  value={p.tol_T_k ?? 0.05}
                  onChange={(e) => setParam("tol_T_k", parseFloat(e.target.value) || 0.05)}
                />
              </div>
              <div>
                <label className="dw-label">Tol. P (Pa)</label>
                <input
                  type="number"
                  step="50"
                  className="dw-input"
                  value={p.tol_P_pa ?? 500}
                  onChange={(e) => setParam("tol_P_pa", parseFloat(e.target.value) || 500)}
                />
              </div>
            </div>
            {eqRes && (
              <div className="bg-green-50/70 border border-green-200 rounded p-2 text-[11px] space-y-1">
                <div className="font-semibold text-green-900">Convergence Recyclage</div>
                <div>Itérations : <b>{eqRes.metrics.iterations}</b></div>
                <div>Erreur norm. : {eqRes.metrics.max_normalized_error?.toExponential(2)}</div>
                <div>ΔT résiduel : {eqRes.metrics.err_T_k?.toExponential(2)} K</div>
              </div>
            )}
          </>
        )}

        {node.type === "EnergyStream" && (
          <div className="bg-amber-50 border border-amber-200 rounded p-2.5 text-[11px] space-y-1">
            <div className="font-semibold text-amber-900">Courant énergétique</div>
            <div>Puissance : <b>{engRes?.power_kw?.toFixed(4) ?? "—"} kW</b></div>
            <div>Flux thermique : {engRes?.power_kcal_h?.toFixed(2) ?? "—"} kcal/h</div>
          </div>
        )}
      </div>}
    </aside>
  );
};

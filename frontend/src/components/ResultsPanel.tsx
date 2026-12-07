import React, { useMemo, useState } from "react";
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import {
  AlertTriangle,
  CheckCircle2,
  XCircle,
  ChevronDown,
  ChevronUp,
} from "lucide-react";

const Plot = createPlotlyComponent(Plotly);
import type {
  ScenarioRecord,
  SimulationResult,
  ValidationResult,
} from "../types/simulator";

interface ResultsPanelProps {
  simulation: SimulationResult | null;
  validation: ValidationResult | null;
  scenarios: ScenarioRecord[];
  collapsed: boolean;
  onToggleCollapsed: () => void;
}

type TabKey = "streams" | "equipment" | "performance" | "charts" | "validation";

const fmt = (v: number | null | undefined, d = 4) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(d);

export const ResultsPanel: React.FC<ResultsPanelProps> = ({
  simulation,
  validation,
  scenarios,
  collapsed,
  onToggleCollapsed,
}) => {
  const [activeTab, setActiveTab] = useState<TabKey>("streams");
  const [chartType, setChartType] = useState<"ts" | "ph" | "hx" | "props" | "scenarios">("ts");

  const streamsList = useMemo(
    () => (simulation ? Object.values(simulation.streams) : []),
    [simulation]
  );
  const equipmentList = useMemo(
    () => (simulation ? Object.values(simulation.equipment) : []),
    [simulation]
  );

  if (!simulation) {
    return (
      <section className={`dw-results ${collapsed ? "is-collapsed" : ""}`}>
        <div className="dw-results-topbar dw-results-empty-header">
          <span className="font-semibold text-xs text-slate-800">Zone 4 — Résultats et messages</span>
          <button
            type="button"
            className="dw-panel-toggle"
            onClick={onToggleCollapsed}
            aria-label={collapsed ? "Développer les résultats" : "Réduire les résultats"}
            title={collapsed ? "Développer" : "Réduire"}
          >
            {collapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>
        </div>
        {!collapsed && (
          <div className="dw-panel-scroll p-4 text-xs text-slate-500">
            Cliquez sur <b>Run Simulation</b> pour exécuter le solveur Python ThermoPack (Peng-Robinson) et afficher les bilans, graphiques et comparaisons DWSIM.
          </div>
        )}
      </section>
    );
  }

  const statusBadge = () => {
    if (simulation.status === "converged") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold">
          <CheckCircle2 className="w-3.5 h-3.5" /> Convergé ({simulation.iterations} itér.)
        </span>
      );
    }
    if (simulation.status === "converged_with_warnings") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
          <AlertTriangle className="w-3.5 h-3.5" /> Convergé avec avertissements ({simulation.iterations} itér.)
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-red-100 text-red-800 font-semibold">
        <XCircle className="w-3.5 h-3.5" /> Échec / Non convergé
      </span>
    );
  };

  const renderChart = () => {
    const diag = simulation.diagrams || {};
    const sat = diag.nh3_saturation;
    const pts = diag.cycle_points || [];

    if (chartType === "ts" && sat) {
      const hx2 = diag.hx2_isobar_path || [];
      const hx3 = diag.hx3_isobar_path || [];
      const p1 = pts.find((x) => x.name === "1");
      const p2 = pts.find((x) => x.name === "2");
      const p3 = pts.find((x) => x.name === "3");
      const p4 = pts.find((x) => x.name === "4");

      const cycleS: number[] = [];
      const cycleT: number[] = [];
      if (p1 && p2) {
        cycleS.push(p1.s_kj_kg_k, p2.s_kj_kg_k);
        cycleT.push(p1.T_c, p2.T_c);
      }
      hx3.forEach((pt) => {
        cycleS.push(pt.s_kj_kg_k);
        cycleT.push(pt.T_c);
      });
      if (p3 && p4) {
        cycleS.push(p3.s_kj_kg_k, p4.s_kj_kg_k);
        cycleT.push(p3.T_c, p4.T_c);
      }
      hx2.forEach((pt) => {
        cycleS.push(pt.s_kj_kg_k);
        cycleT.push(pt.T_c);
      });

      return (
        <Plot
          data={[
            {
              x: [...sat.s_liq_kJ_kgK, ...[...sat.s_vap_kJ_kgK].reverse()],
              y: [...sat.T_C, ...[...sat.T_C].reverse()],
              type: "scatter",
              mode: "lines",
              name: "Enveloppe saturation NH3 (PR)",
              line: { color: "#94a3b8", dash: "dash" },
            },
            {
              x: cycleS,
              y: cycleT,
              type: "scatter",
              mode: "lines",
              name: "Cycle de Rankine NH3",
              line: { color: "#1d4ed8", width: 2.5 },
            },
            {
              x: pts.map((p) => p.s_kj_kg_k),
              y: pts.map((p) => p.T_c),
              text: pts.map((p) => p.name),
              textposition: "top center",
              type: "scatter",
              mode: "markers+text",
              name: "États courants",
              marker: { color: "#dc2626", size: 8 },
            },
          ]}
          layout={{
            title: { text: "Diagramme T-s de l'Ammoniac (NH3)" },
            xaxis: { title: { text: "Entropie spécifique s (kJ/(kg·K))" } },
            yaxis: { title: { text: "Température (°C)" } },
            height: 290,
            margin: { l: 55, r: 20, t: 38, b: 45 },
          }}
          style={{ width: "100%" }}
          config={{ responsive: true }}
        />
      );
    }

    if (chartType === "ph" && sat) {
      const closedPts = pts.length >= 4 ? [...pts.slice(0, 4), pts[0]] : pts;
      return (
        <Plot
          data={[
            {
              x: [...sat.h_liq_kJ_kg, ...[...sat.h_vap_kJ_kg].reverse()],
              y: [...sat.P_atm, ...[...sat.P_atm].reverse()],
              type: "scatter",
              mode: "lines",
              name: "Courbe de saturation NH3 (PR)",
              line: { color: "#94a3b8", dash: "dash" },
            },
            {
              x: closedPts.map((p) => p.h_kj_kg),
              y: closedPts.map((p) => p.P_atm),
              type: "scatter",
              mode: "lines",
              name: "Cycle de Rankine NH3",
              line: { color: "#0369a1", width: 2.5 },
            },
            {
              x: pts.map((p) => p.h_kj_kg),
              y: pts.map((p) => p.P_atm),
              text: pts.map((p) => p.name),
              textposition: "top right",
              type: "scatter",
              mode: "markers+text",
              name: "États courants",
              marker: { color: "#dc2626", size: 8 },
            },
          ]}
          layout={{
            title: { text: "Diagramme P-h de l'Ammoniac (NH3)" },
            xaxis: { title: { text: "Enthalpie spécifique h (kJ/kg)" } },
            yaxis: { title: { text: "Pression (atm)" }, type: "log" },
            height: 290,
            margin: { l: 55, r: 20, t: 38, b: 45 },
          }}
          style={{ width: "100%" }}
          config={{ responsive: true }}
        />
      );
    }

    if (chartType === "hx" && diag.hx_profiles) {
      const names = Object.keys(diag.hx_profiles);
      return (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {names.map((hxName) => {
            const prof = diag.hx_profiles![hxName];
            return (
              <Plot
                key={hxName}
                data={[
                  {
                    x: prof.q_cumulative_kw,
                    y: prof.T_hot_c,
                    type: "scatter",
                    mode: "lines",
                    name: "Fluide chaud",
                    line: { color: "#dc2626", width: 2.5 },
                  },
                  {
                    x: prof.q_cumulative_kw,
                    y: prof.T_cold_c,
                    type: "scatter",
                    mode: "lines",
                    name: "Fluide froid",
                    line: { color: "#2563eb", width: 2.5 },
                  },
                ]}
                layout={{
                  title: { text: `Profil thermique ${hxName} (ΔT_min = ${prof.pinch_k.toFixed(2)} K)` },
                  xaxis: { title: { text: "Chaleur échangée Q (kW)" } },
                  yaxis: { title: { text: "Température (°C)" } },
                  height: 270,
                  margin: { l: 50, r: 15, t: 38, b: 42 },
                }}
                style={{ width: "100%" }}
                config={{ responsive: true }}
              />
            );
          })}
        </div>
      );
    }

    if (chartType === "props") {
      return (
        <Plot
          data={[
            {
              x: streamsList.map((s) => s.name),
              y: streamsList.map((s) => s.T_c ?? 0),
              type: "bar",
              name: "Température (°C)",
              marker: { color: "#2563eb" },
            },
            {
              x: streamsList.map((s) => s.name),
              y: streamsList.map((s) => s.P_atm ?? 0),
              type: "bar",
              name: "Pression (atm)",
              marker: { color: "#059669" },
            },
          ]}
          layout={{
            title: { text: "Évolution des propriétés T & P par courant" },
            barmode: "group",
            height: 280,
            margin: { l: 50, r: 20, t: 38, b: 60 },
          }}
          style={{ width: "100%" }}
          config={{ responsive: true }}
        />
      );
    }

    if (chartType === "scenarios") {
      if (!scenarios.length) {
        return (
          <div className="p-4 text-xs text-slate-500">
            Aucun scénario sauvegardé pour ce projet. Enregistrez un scénario depuis la barre d'outils pour comparer plusieurs jeux de paramètres.
          </div>
        );
      }
      return (
        <Plot
          data={[
            {
              x: scenarios.map((sc) => sc.name),
              y: scenarios.map((sc) => sc.result?.performance?.w_net_kw ?? 0),
              type: "bar",
              name: "Wnet (kW)",
              marker: { color: "#1d4ed8" },
            },
            {
              x: scenarios.map((sc) => sc.name),
              y: scenarios.map((sc) => sc.result?.performance?.thermal_efficiency_pct ?? 0),
              type: "bar",
              name: "Rendement (%)",
              marker: { color: "#0d9488" },
            },
          ]}
          layout={{
            title: { text: "Comparaison des scénarios sauvegardés" },
            barmode: "group",
            height: 280,
            margin: { l: 50, r: 20, t: 38, b: 60 },
          }}
          style={{ width: "100%" }}
          config={{ responsive: true }}
        />
      );
    }

    return <div className="p-3 text-xs text-slate-500">Données graphiques indisponibles.</div>;
  };

  return (
    <section className={`dw-results ${collapsed ? "is-collapsed" : ""}`}>
      <div className="dw-results-topbar">
        {collapsed ? (
          <span className="font-semibold text-xs text-slate-800">Zone 4 — Résultats</span>
        ) : (
          <>
            <div className="flex items-center gap-3 flex-wrap min-w-0">
              <span className="font-semibold text-xs text-slate-800">Zone 4 — Résultats</span>
              {statusBadge()}
              <span className="text-[11px] text-slate-500 font-mono">
                Résidu masse: {simulation.balances?.global_mass_residual_kg_s?.toExponential(2) ?? "—"} kg/s | Résidu énergie: {" "}
                {simulation.balances?.global_energy_residual_kw?.toExponential(2) ?? "—"} kW
              </span>
            </div>
            <div className="flex gap-1 items-center">
              {(
                [
                  ["streams", "1. Streams"],
                  ["equipment", "2. Équipements"],
                  ["performance", "3. Performance globale"],
                  ["charts", "4. Graphiques"],
                  ["validation", "5. Validation DWSIM"],
                ] as Array<[TabKey, string]>
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setActiveTab(key)}
                  className={`dw-tab-btn ${activeTab === key ? "dw-tab-active" : ""}`}
                >
                  {label}
                </button>
              ))}
            </div>
          </>
        )}
        <button
          type="button"
          className="dw-panel-toggle"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? "Développer les résultats" : "Réduire les résultats"}
          title={collapsed ? "Développer" : "Réduire"}
        >
          {collapsed ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
      </div>

      {!collapsed && <>
      {(simulation.errors.length > 0 || simulation.warnings.length > 0) && (
        <div className="px-3 py-1.5 bg-slate-50 border-b border-slate-200 space-y-1 max-h-20 overflow-y-auto">
          {simulation.errors.map((err, i) => (
            <div key={`e-${i}`} className="text-[11px] text-red-700 font-medium">
              ✖ {err}
            </div>
          ))}
          {simulation.warnings.map((w, i) => (
            <div key={`w-${i}`} className="text-[11px] text-amber-800">
              ⚠ {w}
            </div>
          ))}
        </div>
      )}

      <div className="dw-results-body p-3 text-xs">
        {activeTab === "streams" && (
          <table className="dw-table">
            <thead>
              <tr>
                <th>Courant</th>
                <th>Phase</th>
                <th>T (°C)</th>
                <th>P (atm)</th>
                <th>Débit (kg/s)</th>
                <th>Débit mol (mol/s)</th>
                <th>Débit vol (m³/s)</th>
                <th>h (kJ/kg)</th>
                <th>s (kJ/kg·K)</th>
                <th>ρ (kg/m³)</th>
                <th>Frac. Vap.</th>
                <th>Comp. (NH3/H2O)</th>
              </tr>
            </thead>
            <tbody>
              {streamsList.map((s) => (
                <tr key={s.id}>
                  <td className="font-semibold text-slate-900">{s.name}</td>
                  <td>{s.phase || "—"}</td>
                  <td className="font-mono text-right">{fmt(s.T_c, 3)}</td>
                  <td className="font-mono text-right">{fmt(s.P_atm, 4)}</td>
                  <td className="font-mono text-right">{fmt(s.mass_flow_kg_s, 3)}</td>
                  <td className="font-mono text-right">{fmt(s.molar_flow_mol_s, 2)}</td>
                  <td className="font-mono text-right">{fmt(s.volumetric_flow_m3_s, 4)}</td>
                  <td className="font-mono text-right">{fmt(s.enthalpy_kj_kg, 2)}</td>
                  <td className="font-mono text-right">{fmt(s.entropy_kj_kg_k, 4)}</td>
                  <td className="font-mono text-right">{fmt(s.density_kg_m3, 2)}</td>
                  <td className="font-mono text-right">{fmt(s.vapor_fraction, 4)}</td>
                  <td className="font-mono text-center">
                    {(s.composition_mol.NH3 * 100).toFixed(0)}% / {(s.composition_mol.H2O * 100).toFixed(0)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {activeTab === "equipment" && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {equipmentList.map((eq) => (
              <div key={eq.name} className="border border-slate-200 rounded p-2.5 bg-white shadow-xs">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="font-bold text-slate-900">{eq.name}</span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                    {eq.type}
                  </span>
                </div>
                {eq.type === "Turbine" && (
                  <div className="space-y-0.5 text-[11px]">
                    <div>Puissance produite : <b>{fmt(eq.metrics.power_kw, 3)} kW</b></div>
                    <div>Rendement isentropique : {(eq.metrics.isentropic_efficiency * 100).toFixed(1)} %</div>
                    <div>T sortie : {fmt(eq.metrics.T_out_c, 3)} °C | VF : {fmt(eq.metrics.vapor_fraction_out, 4)}</div>
                  </div>
                )}
                {eq.type === "Pump" && (
                  <div className="space-y-0.5 text-[11px]">
                    <div>Puissance consommée : <b>{fmt(eq.metrics.power_kw, 4)} kW</b></div>
                    <div>Rendement : {(eq.metrics.isentropic_efficiency * 100).toFixed(1)} %</div>
                    <div>Hauteur : {fmt(eq.metrics.head_m, 2)} m | T sortie : {fmt(eq.metrics.T_out_c, 3)} °C</div>
                  </div>
                )}
                {eq.type === "HeatExchanger" && (
                  <div className="space-y-0.5 text-[11px]">
                    <div>Puissance thermique Q : <b>{fmt(eq.metrics.heat_duty_kw, 2)} kW</b></div>
                    <div>
                      LMTD : {eq.metrics.lmtd_k !== null ? `${fmt(eq.metrics.lmtd_k, 3)} K` : "Croisement"} | Pinch :{" "}
                      <b className={eq.metrics.temperature_cross ? "text-red-700" : ""}>
                        {fmt(eq.metrics.pinch_k, 3)} K
                      </b>
                    </div>
                    <div>
                      Chaud : {fmt(eq.metrics.T_hot_in_c, 2)} → {fmt(eq.metrics.T_hot_out_c, 2)} °C | Froid :{" "}
                      {fmt(eq.metrics.T_cold_in_c, 2)} → {fmt(eq.metrics.T_cold_out_c, 2)} °C
                    </div>
                  </div>
                )}
                {eq.type === "Recycle" && (
                  <div className="space-y-0.5 text-[11px]">
                    <div>Statut : <b>{eq.converged ? "Convergé" : "Non convergé"}</b> ({eq.metrics.iterations} itér.)</div>
                    <div>Méthode : {eq.metrics.method}</div>
                    <div>Erreur norm. max : {eq.metrics.max_normalized_error?.toExponential(2)}</div>
                  </div>
                )}
                <div className="mt-1.5 pt-1 border-t border-slate-100 text-[10px] text-slate-400 font-mono">
                  Res. masse: {eq.mass_balance_residual_kg_s.toExponential(1)} | Res. énergie:{" "}
                  {eq.energy_balance_residual_kw.toExponential(1)} kW
                </div>
              </div>
            ))}
          </div>
        )}

        {activeTab === "performance" && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-2.5">
              <div className="dw-kpi">
                <span>W_turbine</span>
                <b>{fmt(simulation.performance.w_turbine_kw, 3)} kW</b>
              </div>
              <div className="dw-kpi">
                <span>W_pompe</span>
                <b>{fmt(simulation.performance.w_pump_kw, 4)} kW</b>
              </div>
              <div className="dw-kpi dw-kpi-primary">
                <span>W_net = Wt − Wp</span>
                <b>{fmt(simulation.performance.w_net_kw, 3)} kW</b>
              </div>
              <div className="dw-kpi">
                <span>Q absorbé (HX-2)</span>
                <b>{fmt(simulation.performance.q_absorbed_kw, 2)} kW</b>
              </div>
              <div className="dw-kpi">
                <span>Q rejeté (HX-3)</span>
                <b>{fmt(simulation.performance.q_rejected_kw, 2)} kW</b>
              </div>
              <div className="dw-kpi dw-kpi-primary">
                <span>Rendement η_cycle</span>
                <b>{fmt(simulation.performance.thermal_efficiency_pct, 3)} %</b>
              </div>
            </div>

            <div className="border border-slate-200 rounded p-3 bg-slate-50 grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px]">
              <div>
                <div className="font-semibold text-slate-800 mb-1">Bilans de conservation</div>
                <div>Débit massique entrant total : {fmt(simulation.balances.boundary_mass_in_kg_s, 4)} kg/s</div>
                <div>Débit massique sortant total : {fmt(simulation.balances.boundary_mass_out_kg_s, 4)} kg/s</div>
                <div>Résidu bilan matière global : {simulation.balances.global_mass_residual_kg_s?.toExponential(3)} kg/s</div>
                <div>Résidu bilan énergie global : {simulation.balances.global_energy_residual_kw?.toExponential(3)} kW</div>
                <div>Fermeture cycle NH3 (Qabs + Wp − Wt − Qrej) : {simulation.balances.cycle_energy_residual_kw?.toExponential(3)} kW</div>
              </div>
              <div>
                <div className="font-semibold text-slate-800 mb-1">Indicateurs thermodynamiques</div>
                <div>Modèle EOS : {simulation.performance.thermo_model}</div>
                <div>Rendement de Carnot théorique : {fmt(simulation.performance.carnot_efficiency_pct, 2)} %</div>
                <div>Back-Work Ratio (Wp / Wt) : {fmt(simulation.performance.back_work_ratio_pct, 2)} %</div>
                <div>Écart résiduel boucle recyclage : {simulation.balances.tear_energy_delta_kw?.toExponential(3)} kW</div>
              </div>
            </div>
          </div>
        )}

        {activeTab === "charts" && (
          <div className="space-y-2">
            <div className="flex gap-1.5 flex-wrap">
              {(
                [
                  ["ts", "Diagramme T-s"],
                  ["ph", "Diagramme P-h"],
                  ["hx", "Profils échangeurs HX"],
                  ["props", "Propriétés des courants"],
                  ["scenarios", "Comparaison scénarios"],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setChartType(k)}
                  className={`px-2.5 py-1 rounded text-xs font-medium border ${
                    chartType === k
                      ? "bg-blue-700 text-white border-blue-700"
                      : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            {renderChart()}
          </div>
        )}

        {activeTab === "validation" && validation && (
          <div className="space-y-3">
            {validation.anomalies.map((anom) => (
              <div
                key={anom.id}
                className={`p-2.5 rounded border text-xs ${
                  anom.severity === "critical_reference_anomaly"
                    ? "bg-amber-50 border-amber-300 text-amber-950"
                    : "bg-blue-50 border-blue-200 text-blue-950"
                }`}
              >
                <div className="font-bold">{anom.title}</div>
                <div className="mt-0.5 text-[11px]">{anom.description}</div>
              </div>
            ))}

            <div className="font-semibold text-slate-800">Comparaison Équipements & Cycle vs DWSIM 8.6.6.0</div>
            <table className="dw-table">
              <thead>
                <tr>
                  <th>Cible</th>
                  <th>Grandeur</th>
                  <th>Unité</th>
                  <th>Référence DWSIM</th>
                  <th>Calculé (ThermoPack)</th>
                  <th>Erreur abs.</th>
                  <th>Erreur rel. (%)</th>
                  <th>État</th>
                </tr>
              </thead>
              <tbody>
                {validation.equipment_comparisons.map((row, idx) => (
                  <tr key={`eq-${idx}`}>
                    <td className="font-semibold">{row.stream}</td>
                    <td>{row.property}</td>
                    <td>{row.unit}</td>
                    <td className="font-mono text-right">{fmt(row.reference, 4)}</td>
                    <td className="font-mono text-right">{fmt(row.calculated, 4)}</td>
                    <td className="font-mono text-right">{fmt(row.abs_error, 4)}</td>
                    <td className="font-mono text-right">{row.rel_error_pct !== null ? `${row.rel_error_pct.toFixed(2)}%` : "—"}</td>
                    <td>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                          row.status === "validated"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {row.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="font-semibold text-slate-800 pt-2">Comparaison Courants vs Abstract_2.pdf</div>
            <table className="dw-table">
              <thead>
                <tr>
                  <th>Courant</th>
                  <th>Propriété</th>
                  <th>Unité</th>
                  <th>Référence PDF</th>
                  <th>Calculé</th>
                  <th>Erreur abs.</th>
                  <th>Erreur rel. (%)</th>
                  <th>État</th>
                </tr>
              </thead>
              <tbody>
                {validation.stream_comparisons.map((row, idx) => (
                  <tr key={`st-${idx}`}>
                    <td className="font-semibold">{row.stream}</td>
                    <td>{row.property}</td>
                    <td>{row.unit}</td>
                    <td className="font-mono text-right">{fmt(row.reference, 4)}</td>
                    <td className="font-mono text-right">{fmt(row.calculated, 4)}</td>
                    <td className="font-mono text-right">{fmt(row.abs_error, 4)}</td>
                    <td className="font-mono text-right">{row.rel_error_pct !== null ? `${row.rel_error_pct.toFixed(2)}%` : "—"}</td>
                    <td>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                          row.status === "validated"
                            ? "bg-emerald-100 text-emerald-800"
                            : row.status === "reference_anomaly"
                            ? "bg-red-100 text-red-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {row.status === "reference_anomaly" ? "Anomalie PDF" : row.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      </>}
    </section>
  );
};

import React from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import type {
  EnergyStreamResult,
  EquipmentResult,
  StreamResult,
} from "../types/simulator";

export interface CustomNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  params: Record<string, any>;
  streamResult?: StreamResult;
  energyResult?: EnergyStreamResult;
  equipmentResult?: EquipmentResult;
}

const fmt = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(d);

export const TurbineNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const power = d.equipmentResult?.metrics?.power_kw as number | undefined;
  const eta = ((d.params?.isentropic_efficiency ?? 0.75) * 100).toFixed(0);
  return (
    <div
      className={`dw-unit-node ${selected ? "dw-selected" : ""}`}
      title="Turbine / Expander"
    >
      <Handle type="target" position={Position.Left} id="in1" className="dw-handle" />
      <Handle type="source" position={Position.Right} id="out1" className="dw-handle" />
      <Handle
        type="source"
        position={Position.Bottom}
        id="energy"
        className="dw-handle dw-handle-energy"
      />
      <svg width="74" height="50" viewBox="0 0 74 50" className="mx-auto">
        <polygon
          points="8,12 66,3 66,47 8,38"
          fill="#eef4ff"
          stroke="#1e40af"
          strokeWidth="2"
        />
        <line x1="20" y1="10" x2="20" y2="40" stroke="#93c5fd" strokeWidth="1.2" />
        <line x1="38" y1="7" x2="38" y2="43" stroke="#93c5fd" strokeWidth="1.2" />
        <line x1="54" y1="5" x2="54" y2="45" stroke="#93c5fd" strokeWidth="1.2" />
      </svg>
      <div className="dw-unit-title">{d.label}</div>
      <div className="dw-unit-sub">
        η={eta}% {power !== undefined ? `| ${fmt(power, 2)} kW` : ""}
      </div>
    </div>
  );
};

export const PumpNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const power = d.equipmentResult?.metrics?.power_kw as number | undefined;
  const eta = ((d.params?.isentropic_efficiency ?? 0.75) * 100).toFixed(0);
  return (
    <div className={`dw-unit-node ${selected ? "dw-selected" : ""}`} title="Pump">
      <Handle type="target" position={Position.Left} id="in1" className="dw-handle" />
      <Handle type="source" position={Position.Right} id="out1" className="dw-handle" />
      <Handle
        type="target"
        position={Position.Bottom}
        id="energy"
        className="dw-handle dw-handle-energy"
      />
      <svg width="68" height="52" viewBox="0 0 68 52" className="mx-auto">
        <circle cx="34" cy="28" r="19" fill="#ecfdf5" stroke="#047857" strokeWidth="2" />
        <polygon points="24,18 48,28 24,38" fill="#a7f3d0" stroke="#047857" strokeWidth="1.5" />
        <line x1="34" y1="9" x2="58" y2="9" stroke="#047857" strokeWidth="2.5" />
      </svg>
      <div className="dw-unit-title">{d.label}</div>
      <div className="dw-unit-sub">
        η={eta}% {power !== undefined ? `| ${fmt(power, 2)} kW` : ""}
      </div>
    </div>
  );
};

export const HeatExchangerNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const q = d.equipmentResult?.metrics?.heat_duty_kw as number | undefined;
  const tempCross = d.equipmentResult?.metrics?.temperature_cross as boolean | undefined;
  return (
    <div
      className={`dw-unit-node dw-hx-node ${selected ? "dw-selected" : ""} ${
        tempCross ? "dw-warn-border" : ""
      }`}
      title="Indirect Heat Exchanger (2 circuits)"
    >
      {/* Circuit 1: Left -> Right */}
      <Handle
        type="target"
        position={Position.Left}
        id="in1"
        style={{ top: "38%" }}
        className="dw-handle"
      />
      <Handle
        type="source"
        position={Position.Right}
        id="out1"
        style={{ top: "38%" }}
        className="dw-handle"
      />
      {/* Circuit 2: Top/Left-bottom -> Bottom/Right-bottom */}
      <Handle
        type="target"
        position={Position.Top}
        id="in2"
        style={{ left: "30%" }}
        className="dw-handle dw-handle-cold"
      />
      <Handle
        type="source"
        position={Position.Top}
        id="out2"
        style={{ left: "70%" }}
        className="dw-handle dw-handle-cold"
      />
      <svg width="88" height="52" viewBox="0 0 88 52" className="mx-auto">
        <rect
          x="6"
          y="8"
          width="76"
          height="36"
          rx="14"
          fill={tempCross ? "#fef2f2" : "#f0f9ff"}
          stroke={tempCross ? "#dc2626" : "#0369a1"}
          strokeWidth="2"
        />
        <polyline
          points="14,26 24,15 34,37 44,15 54,37 64,15 74,26"
          fill="none"
          stroke={tempCross ? "#dc2626" : "#0284c7"}
          strokeWidth="2"
        />
      </svg>
      <div className="dw-unit-title">
        {d.label} {tempCross ? "⚠" : ""}
      </div>
      <div className="dw-unit-sub">
        {q !== undefined ? `Q=${fmt(q, 1)} kW` : d.params?.calc_mode ?? "HX"}
      </div>
    </div>
  );
};

export const RecycleNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const iters = d.equipmentResult?.metrics?.iterations as number | undefined;
  const conv = d.equipmentResult?.converged;
  return (
    <div className={`dw-unit-node ${selected ? "dw-selected" : ""}`} title="Recycle Block">
      <Handle type="target" position={Position.Right} id="in1" className="dw-handle" />
      <Handle type="source" position={Position.Left} id="out1" className="dw-handle" />
      <svg width="48" height="48" viewBox="0 0 48 48" className="mx-auto">
        <circle
          cx="24"
          cy="24"
          r="18"
          fill={conv === false ? "#fef2f2" : "#ecfdf5"}
          stroke={conv === false ? "#dc2626" : "#15803d"}
          strokeWidth="2.2"
        />
        <text
          x="24"
          y="29"
          textAnchor="middle"
          fontSize="15"
          fontWeight="bold"
          fill={conv === false ? "#dc2626" : "#15803d"}
        >
          R
        </text>
      </svg>
      <div className="dw-unit-title">{d.label}</div>
      <div className="dw-unit-sub">
        {iters !== undefined ? `iter: ${iters}` : d.params?.method ?? "Relaxation"}
      </div>
    </div>
  );
};

export const MaterialStreamNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const sr = d.streamResult;
  const nh3Frac = sr?.composition_mol?.NH3 ?? d.params?.composition_mol?.NH3 ?? 1;
  const isWater = nh3Frac < 0.05;
  const isMixedAnomaly = nh3Frac >= 0.05 && nh3Frac <= 0.95;

  const T_c = sr?.T_c ?? d.params?.T_c;
  const P_atm = sr?.P_atm ?? d.params?.P_atm;
  const vf = sr?.vapor_fraction ?? d.params?.vapor_fraction;
  const m = sr?.mass_flow_kg_s ?? d.params?.mass_flow_kg_s;

  const badgeClass = isMixedAnomaly
    ? "dw-stream-anomaly"
    : isWater
    ? "dw-stream-water"
    : "dw-stream-nh3";

  return (
    <div className={`dw-stream-node ${badgeClass} ${selected ? "dw-selected" : ""}`}>
      <Handle type="target" position={Position.Left} id="in" className="dw-handle dw-handle-sm" />
      <Handle type="source" position={Position.Right} id="out" className="dw-handle dw-handle-sm" />
      <div className="dw-stream-header">
        <span className="dw-stream-dot" />
        <span className="dw-stream-name">{d.label}</span>
      </div>
      <div className="dw-stream-metrics">
        <span>T: {fmt(T_c, 2)} °C</span>
        <span>P: {fmt(P_atm, 2)} atm</span>
        <span>ṁ: {fmt(m, 2)} kg/s</span>
        {vf !== null && vf !== undefined && <span>VF: {fmt(vf, 3)}</span>}
      </div>
    </div>
  );
};

export const EnergyStreamNode: React.FC<NodeProps> = ({ data, selected }) => {
  const d = data as CustomNodeData;
  const er = d.energyResult;
  const kw = er?.power_kw ?? d.params?.power_kw;
  return (
    <div className={`dw-energy-node ${selected ? "dw-selected" : ""}`}>
      <Handle type="target" position={Position.Top} id="in" className="dw-handle dw-handle-energy" />
      <Handle type="source" position={Position.Top} id="out" className="dw-handle dw-handle-energy" />
      <div className="dw-energy-title">⚡ {d.label}</div>
      <div className="dw-energy-val">
        {kw !== null && kw !== undefined ? `${fmt(kw, 3)} kW` : "— kW"}
      </div>
      {er?.power_kcal_h !== null && er?.power_kcal_h !== undefined && (
        <div className="dw-energy-sub">{fmt(er.power_kcal_h, 1)} kcal/h</div>
      )}
    </div>
  );
};

export const FLOWSHEET_NODE_TYPES = {
  Turbine: TurbineNode,
  Pump: PumpNode,
  HeatExchanger: HeatExchangerNode,
  Recycle: RecycleNode,
  MaterialStream: MaterialStreamNode,
  EnergyStream: EnergyStreamNode,
};

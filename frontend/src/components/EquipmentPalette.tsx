import React from "react";
import {
  ArrowRightCircle,
  ChevronLeft,
  ChevronRight,
  Droplets,
  Flame,
  RefreshCw,
  Trash2,
  Wind,
  Zap,
} from "lucide-react";
import type { NodeType } from "../types/simulator";

interface EquipmentPaletteProps {
  onAddNode: (type: NodeType) => void;
  onDeleteSelected: () => void;
  hasSelection: boolean;
  collapsed: boolean;
  onToggleCollapsed: () => void;
}

const ITEMS: Array<{
  type: NodeType;
  label: string;
  subtitle: string;
  icon: React.ReactNode;
}> = [
  {
    type: "Turbine",
    label: "Turbine / Expander",
    subtitle: "Détente adiabatique",
    icon: <Wind className="w-4 h-4 text-blue-700" />,
  },
  {
    type: "Pump",
    label: "Pompe",
    subtitle: "Compression liquide",
    icon: <Droplets className="w-4 h-4 text-emerald-700" />,
  },
  {
    type: "HeatExchanger",
    label: "Échangeur thermique",
    subtitle: "2 circuits séparés",
    icon: <Flame className="w-4 h-4 text-sky-700" />,
  },
  {
    type: "Recycle",
    label: "Recycle Block",
    subtitle: "Convergence boucle",
    icon: <RefreshCw className="w-4 h-4 text-green-700" />,
  },
  {
    type: "MaterialStream",
    label: "Courant matériel",
    subtitle: "NH3 / H2O",
    icon: <ArrowRightCircle className="w-4 h-4 text-indigo-700" />,
  },
  {
    type: "EnergyStream",
    label: "Courant énergétique",
    subtitle: "Travail / Chaleur",
    icon: <Zap className="w-4 h-4 text-amber-600" />,
  },
];

export const EquipmentPalette: React.FC<EquipmentPaletteProps> = ({
  onAddNode,
  onDeleteSelected,
  hasSelection,
  collapsed,
  onToggleCollapsed,
}) => {
  const onDragStart = (event: React.DragEvent, nodeType: NodeType) => {
    event.dataTransfer.setData("application/rankine-node", nodeType);
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <aside className={`dw-palette ${collapsed ? "is-collapsed" : ""}`}>
      <div className="dw-panel-header dw-side-panel-header">
        <span className="dw-panel-title">Zone 1 — Équipements</span>
        <span className="dw-panel-collapsed-title">ZONE 1</span>
        <button
          type="button"
          className="dw-panel-toggle"
          onClick={onToggleCollapsed}
          aria-label={collapsed ? "Développer le panneau équipements" : "Réduire le panneau équipements"}
          title={collapsed ? "Développer" : "Réduire"}
        >
          {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
        </button>
      </div>
      {!collapsed && <>
        <div className="p-2.5 text-[11px] text-slate-500 border-b border-slate-200 bg-slate-50">
          Glissez-déposez sur le flowsheet ou cliquez pour ajouter. Reliez les ports avec la souris.
        </div>
        <div className="dw-panel-scroll p-2 flex flex-col gap-1.5 flex-1">
        {ITEMS.map((item) => (
          <button
            key={item.type}
            type="button"
            draggable
            onDragStart={(e) => onDragStart(e, item.type)}
            onClick={() => onAddNode(item.type)}
            className="dw-palette-item"
          >
            <div className="dw-palette-icon">{item.icon}</div>
            <div className="text-left">
              <div className="text-xs font-semibold text-slate-800">{item.label}</div>
              <div className="text-[11px] text-slate-500">{item.subtitle}</div>
            </div>
          </button>
        ))}

        <div className="mt-4 pt-3 border-t border-slate-200">
          <button
            type="button"
            disabled={!hasSelection}
            onClick={onDeleteSelected}
            className="w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded text-xs font-medium border border-red-200 text-red-700 bg-red-50 hover:bg-red-100 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Supprimer la sélection
          </button>
        </div>
        </div>
      </>}
    </aside>
  );
};

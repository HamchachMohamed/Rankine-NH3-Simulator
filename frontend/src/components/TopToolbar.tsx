import React from "react";
import {
  BookmarkPlus,
  Download,
  FileSpreadsheet,
  FileText,
  FolderPlus,
  Play,
  Save,
} from "lucide-react";
import type { ProjectSummary } from "../types/simulator";

interface TopToolbarProps {
  projects: ProjectSummary[];
  activeProjectId: string | null;
  isSimulating: boolean;
  hasResults: boolean;
  onSelectProject: (projectId: string) => void;
  onNewProject: () => void;
  onSaveProject: () => void;
  onSaveScenario: () => void;
  onRunSimulation: () => void;
  onExport: (format: "csv" | "excel" | "pdf") => void;
}

export const TopToolbar: React.FC<TopToolbarProps> = ({
  projects,
  activeProjectId,
  isSimulating,
  hasResults,
  onSelectProject,
  onNewProject,
  onSaveProject,
  onSaveScenario,
  onRunSimulation,
  onExport,
}) => {
  return (
    <header className="dw-toolbar">
      <div className="flex items-center gap-2.5">
        <div className="w-7 h-7 rounded bg-blue-700 text-white font-bold flex items-center justify-center text-xs shadow-xs">
          NH₃
        </div>
        <div>
          <div className="text-sm font-bold text-slate-900 leading-tight">
            Rankine NH3 Process Simulator
          </div>
          <div className="text-[10px] text-slate-500 leading-tight">
            Moteur Peng-Robinson (ThermoPack) • Inspiré DWSIM
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <select
          className="px-2 py-1 text-xs border border-slate-300 rounded bg-white text-slate-800 max-w-[270px]"
          value={activeProjectId || ""}
          onChange={(e) => onSelectProject(e.target.value)}
        >
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>

        <button type="button" onClick={onNewProject} className="dw-btn-secondary" title="Nouveau projet">
          <FolderPlus className="w-3.5 h-3.5" /> Nouveau
        </button>

        <button type="button" onClick={onSaveProject} className="dw-btn-secondary" title="Sauvegarder le projet">
          <Save className="w-3.5 h-3.5" /> Sauvegarder
        </button>

        <button
          type="button"
          onClick={onSaveScenario}
          disabled={!hasResults}
          className="dw-btn-secondary disabled:opacity-40"
          title="Enregistrer comme scénario pour comparaison"
        >
          <BookmarkPlus className="w-3.5 h-3.5" /> Scénario
        </button>

        <button
          type="button"
          onClick={onRunSimulation}
          disabled={isSimulating}
          className="dw-btn-run"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {isSimulating ? "Simulation en cours..." : "Run Simulation"}
        </button>

        <div className="h-5 w-px bg-slate-300 mx-0.5" />

        <button
          type="button"
          disabled={!hasResults}
          onClick={() => onExport("csv")}
          className="dw-btn-secondary disabled:opacity-40"
          title="Exporter CSV"
        >
          <Download className="w-3.5 h-3.5" /> CSV
        </button>
        <button
          type="button"
          disabled={!hasResults}
          onClick={() => onExport("excel")}
          className="dw-btn-secondary disabled:opacity-40"
          title="Exporter Excel (.xlsx)"
        >
          <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-700" /> Excel
        </button>
        <button
          type="button"
          disabled={!hasResults}
          onClick={() => onExport("pdf")}
          className="dw-btn-secondary disabled:opacity-40"
          title="Exporter Rapport PDF"
        >
          <FileText className="w-3.5 h-3.5 text-red-700" /> PDF
        </button>
      </div>
    </header>
  );
};

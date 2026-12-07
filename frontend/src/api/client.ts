import type {
  FlowsheetDocument,
  ProjectDetail,
  ProjectSummary,
  ScenarioRecord,
  SimulateResponse,
  SimulationResult,
  ValidationResult,
} from "../types/simulator";

const BASE = "/api";

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error (${res.status}): ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => jsonFetch<{ status: string; thermo_model: string }>("/health"),
  listProjects: () => jsonFetch<ProjectSummary[]>("/projects"),
  getProject: (id: string) => jsonFetch<ProjectDetail>(`/projects/${encodeURIComponent(id)}`),
  createProject: (name: string, description: string, flowsheet: FlowsheetDocument) =>
    jsonFetch<ProjectDetail>("/projects", {
      method: "POST",
      body: JSON.stringify({ name, description, flowsheet }),
    }),
  updateProject: (id: string, name: string, description: string, flowsheet: FlowsheetDocument) =>
    jsonFetch<ProjectDetail>(`/projects/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify({ name, description, flowsheet }),
    }),
  deleteProject: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/projects/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listPresets: () => jsonFetch<FlowsheetDocument[]>("/presets"),
  listScenarios: (projectId: string) =>
    jsonFetch<ScenarioRecord[]>(`/projects/${encodeURIComponent(projectId)}/scenarios`),
  saveScenario: (
    projectId: string,
    name: string,
    notes: string,
    flowsheet: FlowsheetDocument,
    simulationResult: SimulationResult | null
  ) =>
    jsonFetch<ScenarioRecord>(`/projects/${encodeURIComponent(projectId)}/scenarios`, {
      method: "POST",
      body: JSON.stringify({ name, notes, flowsheet, simulation_result: simulationResult }),
    }),
  deleteScenario: (scenarioId: string) =>
    jsonFetch<{ deleted: boolean }>(`/scenarios/${encodeURIComponent(scenarioId)}`, { method: "DELETE" }),
  simulate: (flowsheet: FlowsheetDocument, includeDiagrams = true) =>
    jsonFetch<SimulateResponse>("/simulate", {
      method: "POST",
      body: JSON.stringify({ flowsheet, include_diagrams: includeDiagrams }),
    }),
  async downloadExport(
    format: "csv" | "excel" | "pdf",
    projectName: string,
    simulationResult: SimulationResult,
    validationResult: ValidationResult | null
  ): Promise<void> {
    const res = await fetch(`${BASE}/export/${format}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_name: projectName,
        simulation_result: simulationResult,
        validation_result: validationResult,
      }),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const ext = format === "excel" ? "xlsx" : format;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `rankine_nh3_${format === "pdf" ? "report" : "results"}.${ext}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

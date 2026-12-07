import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addEdge,
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
  type ReactFlowInstance,
} from "@xyflow/react";
import { api } from "./api/client";
import { EquipmentPalette } from "./components/EquipmentPalette";
import { FLOWSHEET_NODE_TYPES, type CustomNodeData } from "./components/FlowsheetNodes";
import { InspectorPanel } from "./components/InspectorPanel";
import { ResultsPanel } from "./components/ResultsPanel";
import { TopToolbar } from "./components/TopToolbar";
import type {
  FlowsheetDocument,
  FlowsheetEdgeData,
  FlowsheetNodeData,
  NodeType,
  ProjectSummary,
  ScenarioRecord,
  SimulationResult,
  ValidationResult,
} from "./types/simulator";

function defaultParamsForType(type: NodeType): Record<string, any> {
  switch (type) {
    case "MaterialStream":
      return {
        spec_type: "TP",
        T_c: 20.0,
        P_atm: 1.0,
        mass_flow_kg_s: 1.0,
        composition_mol: { NH3: 1.0, H2O: 0.0 },
      };
    case "Turbine":
      return {
        calc_mode: "OutletPressure",
        P_out_pa: 613144.93,
        isentropic_efficiency: 0.75,
      };
    case "Pump":
      return {
        calc_mode: "OutletPressure",
        P_out_pa: 854616.59,
        isentropic_efficiency: 0.75,
      };
    case "HeatExchanger":
      return {
        calc_mode: "OutletVaporFraction1",
        target_vapor_fraction1: 1.0,
        flow_direction: "CounterCurrent",
        delta_p1_pa: 0,
        delta_p2_pa: 0,
        min_approach_k: 1.0,
      };
    case "Recycle":
      return {
        method: "Relaxation",
        relaxation_factor: 0.75,
        max_iterations: 50,
        tol_T_k: 0.05,
        tol_P_pa: 500,
      };
    default:
      return {};
  }
}

function toReactFlowNodes(
  docNodes: FlowsheetNodeData[],
  sim: SimulationResult | null
): Node<CustomNodeData>[] {
  return docNodes.map((n) => ({
    id: n.id,
    type: n.type,
    position: n.position,
    data: {
      label: n.name,
      nodeType: n.type,
      params: n.params,
      streamResult: sim?.streams?.[n.id],
      energyResult: sim?.energy_streams?.[n.id],
      equipmentResult: sim?.equipment?.[n.id],
    },
  }));
}

function toReactFlowEdges(docEdges: FlowsheetEdgeData[]): Edge[] {
  return docEdges.map((e) => {
    const isEnergy = e.edge_type === "energy";
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.source_handle || undefined,
      targetHandle: e.target_handle || undefined,
      animated: !isEnergy,
      style: {
        stroke: isEnergy ? "#d97706" : "#2563eb",
        strokeWidth: isEnergy ? 1.8 : 2,
        strokeDasharray: isEnergy ? "5 4" : undefined,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: isEnergy ? "#d97706" : "#2563eb",
      },
      data: { edge_type: e.edge_type },
    };
  });
}

function createNodeIdentity(type: NodeType, nodes: Node<CustomNodeData>[]) {
  const existingIds = new Set(nodes.map((node) => node.id));
  const prefix = type.slice(0, 3).toUpperCase();
  let suffix = 1;
  while (existingIds.has(`${prefix}_${suffix}`)) suffix += 1;
  const labels = new Set(nodes.filter((node) => node.data.nodeType === type).map((node) => node.data.label));
  const labelPrefix: Record<NodeType, string> = {
    Turbine: "X", Pump: "PUMP", HeatExchanger: "HX", Recycle: "R", MaterialStream: "S", EnergyStream: "E",
  };
  let labelIndex = 1;
  while (labels.has(`${labelPrefix[type]}-${labelIndex}`)) labelIndex += 1;
  return { id: `${prefix}_${suffix}`, label: `${labelPrefix[type]}-${labelIndex}` };
}

const SimulatorWorkspace: React.FC = () => {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [flowsheetDoc, setFlowsheetDoc] = useState<FlowsheetDocument | null>(null);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [historicalSimulation, setHistoricalSimulation] = useState<SimulationResult | null>(null);
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioRecord[]>([]);

  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<Node<CustomNodeData>>([]);
  const [rfEdges, setRfEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [isSimulating, setIsSimulating] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [paletteWidth, setPaletteWidth] = useState(220);
  const [inspectorWidth, setInspectorWidth] = useState(290);
  const [resultsHeight, setResultsHeight] = useState(310);
  const [paletteCollapsed, setPaletteCollapsed] = useState(false);
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [resultsCollapsed, setResultsCollapsed] = useState(false);
  const resizeCleanupRef = useRef<(() => void) | null>(null);
  const rfInstance = useRef<ReactFlowInstance<Node<CustomNodeData>, Edge> | null>(null);

  useEffect(() => () => resizeCleanupRef.current?.(), []);

  const beginPanelResize = (
    panel: "palette" | "inspector" | "results",
    event: React.PointerEvent<HTMLDivElement>
  ) => {
    event.preventDefault();
    resizeCleanupRef.current?.();

    const startCoordinate = panel === "results" ? event.clientY : event.clientX;
    const initialSize = panel === "palette" ? paletteWidth : panel === "inspector" ? inspectorWidth : resultsHeight;
    const onPointerMove = (moveEvent: PointerEvent) => {
      const delta = (panel === "results" ? moveEvent.clientY : moveEvent.clientX) - startCoordinate;
      if (panel === "palette") {
        setPaletteWidth(Math.min(420, Math.max(150, initialSize + delta)));
      } else if (panel === "inspector") {
        setInspectorWidth(Math.min(500, Math.max(210, initialSize - delta)));
      } else {
        setResultsHeight(Math.min(Math.round(window.innerHeight * 0.72), Math.max(120, initialSize - delta)));
      }
    };
    const cleanup = () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", cleanup);
      window.removeEventListener("pointercancel", cleanup);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      if (resizeCleanupRef.current === cleanup) resizeCleanupRef.current = null;
    };

    document.body.style.cursor = panel === "results" ? "row-resize" : "col-resize";
    document.body.style.userSelect = "none";
    resizeCleanupRef.current = cleanup;
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", cleanup);
    window.addEventListener("pointercancel", cleanup);
  };

  const resizeSeparatorKeyDown = (panel: "palette" | "inspector" | "results", event: React.KeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 30 : 10;
    if (panel === "palette" && (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
      event.preventDefault();
      setPaletteWidth((value) => Math.min(420, Math.max(150, value + (event.key === "ArrowRight" ? step : -step))));
    } else if (panel === "inspector" && (event.key === "ArrowLeft" || event.key === "ArrowRight")) {
      event.preventDefault();
      setInspectorWidth((value) => Math.min(500, Math.max(210, value + (event.key === "ArrowLeft" ? step : -step))));
    } else if (panel === "results" && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      setResultsHeight((value) => Math.min(Math.round(window.innerHeight * 0.72), Math.max(120, value + (event.key === "ArrowUp" ? step : -step))));
    }
  };

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3500);
  };

  const loadProject = useCallback(async (projectId: string, autoRun = false) => {
    const detail = await api.getProject(projectId);
    setActiveProjectId(detail.id);
    setFlowsheetDoc(detail.flowsheet);
    const cachedSim = detail.last_result?.simulation ?? null;
    const cachedVal = detail.last_result?.validation ?? null;
    const failedHistory = cachedSim?.status === "failed" || cachedSim?.status === "diverged" ? cachedSim : null;
    setHistoricalSimulation(failedHistory);
    setSimulation(failedHistory ? null : cachedSim);
    setValidation(failedHistory ? null : cachedVal);
    setRfNodes(toReactFlowNodes(detail.flowsheet.nodes, failedHistory ? null : cachedSim));
    setRfEdges(toReactFlowEdges(detail.flowsheet.edges));
    setSelectedNodeId(null);

    const scens = await api.listScenarios(detail.id);
    setScenarios(scens);

    if (autoRun && (failedHistory || !cachedSim)) {
      setIsSimulating(true);
      try {
        const res = await api.simulate(detail.flowsheet, true);
        setSimulation(res.simulation);
        setHistoricalSimulation(res.simulation.status === "failed" || res.simulation.status === "diverged" ? res.simulation : null);
        setValidation(res.validation);
        setRfNodes(toReactFlowNodes(detail.flowsheet.nodes, res.simulation));
      } finally {
        setIsSimulating(false);
      }
    }
  }, [setRfEdges, setRfNodes]);

  const initializedRef = useRef(false);
  useEffect(() => {
    if (initializedRef.current) return;
    initializedRef.current = true;
    (async () => {
      try {
        const list = await api.listProjects();
        setProjects(list);
        const preferred =
          list.find((p) => p.id === "rankine-nh3-reference") || list[0];
        if (preferred) {
          await loadProject(preferred.id, true);
        }
      } catch (err: any) {
        showToast(`Erreur chargement API: ${err.message}`);
      }
    })();
  }, [loadProject]);

  // Keep flowsheetDoc synced with React Flow node positions & edges
  const buildCurrentDoc = useCallback((): FlowsheetDocument | null => {
    if (!flowsheetDoc) return null;
    const nodes: FlowsheetNodeData[] = rfNodes.map((n) => ({
      id: n.id,
      name: n.data.label,
      type: n.data.nodeType as NodeType,
      position: { x: n.position.x, y: n.position.y },
      params: n.data.params,
    }));
    const edges: FlowsheetEdgeData[] = rfEdges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      source_handle: e.sourceHandle ?? null,
      target_handle: e.targetHandle ?? null,
      edge_type: (e.data?.edge_type as "material" | "energy") || "material",
    }));
    return { ...flowsheetDoc, nodes, edges };
  }, [flowsheetDoc, rfEdges, rfNodes]);

  const handleRunSimulation = async () => {
    const doc = buildCurrentDoc();
    if (!doc) return;
    setFlowsheetDoc(doc);
    setIsSimulating(true);
    try {
      const res = await api.simulate(doc, true);
      setSimulation(res.simulation);
      setHistoricalSimulation(res.simulation.status === "failed" || res.simulation.status === "diverged" ? res.simulation : null);
      setValidation(res.validation);
      setRfNodes(toReactFlowNodes(doc.nodes, res.simulation));
      showToast(
        res.simulation.converged
          ? `Simulation terminée (${res.simulation.iterations} itér.)`
          : "Simulation non convergée — consultez Zone 4"
      );
    } catch (err: any) {
      showToast(`Erreur solveur: ${err.message}`);
    } finally {
      setIsSimulating(false);
    }
  };

  const handleUpdateNode = (nodeId: string, name: string, params: Record<string, any>) => {
    setRfNodes((nds) =>
      nds.map((n) =>
        n.id === nodeId ? { ...n, data: { ...n.data, label: name, params } } : n
      )
    );
    setFlowsheetDoc((prev) =>
      prev
        ? {
            ...prev,
            nodes: prev.nodes.map((n) => (n.id === nodeId ? { ...n, name, params } : n)),
          }
        : prev
    );
  };

  const handleAddNode = (type: NodeType, position?: { x: number; y: number }) => {
    const { id, label } = createNodeIdentity(type, rfNodes);
    const pos = position || { x: 250 + (rfNodes.length % 5) * 45, y: 240 + (rfNodes.length % 4) * 35 };
    const params = defaultParamsForType(type);
    const newNode: Node<CustomNodeData> = {
      id,
      type,
      position: pos,
      data: { label, nodeType: type, params },
    };
    setRfNodes((nds) => {
      const identity = createNodeIdentity(type, nds);
      newNode.id = identity.id;
      newNode.data.label = identity.label;
      return [...nds, newNode];
    });
    setSelectedNodeId(id);
  };

  const handleDeleteSelected = () => {
    if (selectedNodeId) {
      setRfNodes((nds) => nds.filter((n) => n.id !== selectedNodeId));
      setRfEdges((eds) =>
        eds.filter((e) => e.source !== selectedNodeId && e.target !== selectedNodeId)
      );
      setSelectedNodeId(null);
    } else if (selectedEdgeId) {
      setRfEdges((eds) => eds.filter((e) => e.id !== selectedEdgeId));
      setSelectedEdgeId(null);
    }
  };

  const onConnect = useCallback(
    (conn: Connection) => {
      const srcNode = rfNodes.find((n) => n.id === conn.source);
      const tgtNode = rfNodes.find((n) => n.id === conn.target);
      const isEnergy =
        srcNode?.data.nodeType === "EnergyStream" ||
        tgtNode?.data.nodeType === "EnergyStream" ||
        conn.sourceHandle === "energy" ||
        conn.targetHandle === "energy";
      const newEdge: Edge = {
        ...conn,
        id: `e_${conn.source}_${conn.target}_${Date.now()}`,
        animated: !isEnergy,
        style: {
          stroke: isEnergy ? "#d97706" : "#2563eb",
          strokeWidth: isEnergy ? 1.8 : 2,
          strokeDasharray: isEnergy ? "5 4" : undefined,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isEnergy ? "#d97706" : "#2563eb",
        },
        data: { edge_type: isEnergy ? "energy" : "material" },
      };
      setRfEdges((eds) => addEdge(newEdge, eds));
    },
    [rfNodes, setRfEdges]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const type = event.dataTransfer.getData("application/rankine-node") as NodeType;
      if (!type || !rfInstance.current) return;
      const pos = rfInstance.current.screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      });
      handleAddNode(type, pos);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rfNodes.length]
  );

  const handleSaveProject = async () => {
    const doc = buildCurrentDoc();
    if (!doc) return;
    if (activeProjectId) {
      const updated = await api.updateProject(activeProjectId, doc.name, doc.description, doc);
      setFlowsheetDoc(updated.flowsheet);
      setProjects(await api.listProjects());
      showToast("Projet sauvegardé dans SQLite.");
    }
  };

  const handleNewProject = async () => {
    const title = window.prompt("Nom du nouveau projet :", "Nouveau Cycle Rankine NH3");
    if (!title) return;
    const base = buildCurrentDoc();
    if (!base) return;
    const clone: FlowsheetDocument = { ...base, project_id: null, name: title };
    const created = await api.createProject(title, "Projet créé par l'utilisateur", clone);
    setProjects(await api.listProjects());
    await loadProject(created.id, true);
    showToast(`Projet "${title}" créé.`);
  };

  const handleSaveScenario = async () => {
    const doc = buildCurrentDoc();
    if (!doc || !activeProjectId || !simulation) return;
    const name = window.prompt("Nom du scénario :", `Scénario ${scenarios.length + 1}`);
    if (!name) return;
    await api.saveScenario(activeProjectId, name, "", doc, simulation);
    setScenarios(await api.listScenarios(activeProjectId));
    showToast(`Scénario "${name}" enregistré.`);
  };

  const selectedDocNode: FlowsheetNodeData | null = useMemo(() => {
    if (!selectedNodeId) return null;
    const found = rfNodes.find((n) => n.id === selectedNodeId);
    if (!found) return null;
    return {
      id: found.id,
      name: found.data.label,
      type: found.data.nodeType as NodeType,
      position: found.position,
      params: found.data.params,
    };
  }, [rfNodes, selectedNodeId]);

  return (
    <div
      className="dw-app"
      style={{
        "--palette-width": paletteCollapsed ? "44px" : `${paletteWidth}px`,
        "--inspector-width": inspectorCollapsed ? "44px" : `${inspectorWidth}px`,
        "--results-height": resultsCollapsed ? "42px" : `${resultsHeight}px`,
      } as React.CSSProperties}
    >
      <TopToolbar
        projects={projects}
        activeProjectId={activeProjectId}
        isSimulating={isSimulating}
        hasResults={Boolean(simulation)}
        onSelectProject={(id) => loadProject(id, true)}
        onNewProject={handleNewProject}
        onSaveProject={handleSaveProject}
        onSaveScenario={handleSaveScenario}
        onRunSimulation={handleRunSimulation}
        onExport={(fmt) => {
          if (simulation) {
            api.downloadExport(fmt, flowsheetDoc?.name || "Rankine NH3", simulation, validation);
          }
        }}
      />

      {toast && (
        <div className="fixed top-14 right-4 z-50 bg-slate-900 text-white text-xs px-3 py-2 rounded shadow-lg">
          {toast}
        </div>
      )}

      <div className="dw-main-grid">
        <EquipmentPalette
          onAddNode={(t) => handleAddNode(t)}
          onDeleteSelected={handleDeleteSelected}
          hasSelection={Boolean(selectedNodeId || selectedEdgeId)}
          collapsed={paletteCollapsed}
          onToggleCollapsed={() => setPaletteCollapsed((value) => !value)}
        />

        <div
          className="dw-resizer dw-resizer-vertical"
          role="separator"
          aria-orientation="vertical"
          aria-label="Redimensionner le panneau équipements"
          tabIndex={0}
          onPointerDown={(event) => beginPanelResize("palette", event)}
          onKeyDown={(event) => resizeSeparatorKeyDown("palette", event)}
        />

        <main
          className="dw-canvas-wrap"
          onDragOver={(e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = "move";
          }}
          onDrop={onDrop}
        >
          <div className="absolute top-2 left-2 z-10 bg-white/90 backdrop-blur px-2.5 py-1 rounded border border-slate-200 text-[11px] font-semibold text-slate-700 shadow-xs">
            Zone 2 — Flowsheet : {flowsheetDoc?.name || "Chargement..."}
          </div>
          <ReactFlow
            nodes={rfNodes}
            edges={rfEdges}
            nodeTypes={FLOWSHEET_NODE_TYPES}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onInit={(inst) => {
              rfInstance.current = inst;
            }}
            onNodeClick={(_, n) => {
              setSelectedNodeId(n.id);
              setSelectedEdgeId(null);
            }}
            onEdgeClick={(_, e) => {
              setSelectedEdgeId(e.id);
              setSelectedNodeId(null);
            }}
            onPaneClick={() => {
              setSelectedNodeId(null);
              setSelectedEdgeId(null);
            }}
            fitView
            fitViewOptions={{ padding: 0.16 }}
            deleteKeyCode={["Delete", "Backspace"]}
          >
            <Background color="#cbd5e1" gap={18} />
            <Controls />
            <MiniMap zoomable pannable style={{ height: 95, width: 140 }} />
          </ReactFlow>
        </main>

        <div
          className="dw-resizer dw-resizer-vertical"
          role="separator"
          aria-orientation="vertical"
          aria-label="Redimensionner le panneau paramètres"
          tabIndex={0}
          onPointerDown={(event) => beginPanelResize("inspector", event)}
          onKeyDown={(event) => resizeSeparatorKeyDown("inspector", event)}
        />

        <InspectorPanel
          node={selectedDocNode}
          simulationResult={simulation}
          onUpdateNode={handleUpdateNode}
          collapsed={inspectorCollapsed}
          onToggleCollapsed={() => setInspectorCollapsed((value) => !value)}
        />
      </div>

      <div
        className="dw-resizer dw-resizer-horizontal"
        role="separator"
        aria-orientation="horizontal"
        aria-label="Redimensionner la zone des résultats"
        tabIndex={0}
        onPointerDown={(event) => beginPanelResize("results", event)}
        onKeyDown={(event) => resizeSeparatorKeyDown("results", event)}
      />

      <ResultsPanel
        simulation={simulation}
        validation={validation}
        scenarios={scenarios}
        collapsed={resultsCollapsed}
        onToggleCollapsed={() => setResultsCollapsed((value) => !value)}
      />
    </div>
  );
};

export default function App() {
  return (
    <ReactFlowProvider>
      <SimulatorWorkspace />
    </ReactFlowProvider>
  );
}

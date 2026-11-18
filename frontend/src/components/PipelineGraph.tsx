import { Background, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { memo, useMemo } from "react";
import { STATUS_LABEL, takenEdges, type FlowStage, type StageKey, type StageStatus } from "../lib/flow";

const STYLE: Record<StageStatus, { box: string; dot: string; pill: string }> = {
  pending: { box: "border-slate-300 bg-white", dot: "bg-slate-300", pill: "bg-slate-100 text-slate-600" },
  processing: { box: "border-sky-500 bg-sky-50 shadow-[0_0_0_4px_rgba(14,165,233,0.25)] animate-[pulse_1.6s_ease-in-out_infinite]", dot: "bg-sky-500 animate-ping", pill: "bg-sky-600 text-white" },
  completed: { box: "border-emerald-500 bg-emerald-50", dot: "bg-emerald-500", pill: "bg-emerald-600 text-white" },
  escalated: { box: "border-amber-500 bg-amber-50", dot: "bg-amber-500", pill: "bg-amber-500 text-navy-950" },
  awaiting: { box: "border-amber-500 bg-amber-50 border-dashed", dot: "bg-amber-500 animate-pulse", pill: "bg-amber-500 text-navy-950" },
  skipped: { box: "border-slate-200 bg-slate-50 opacity-60", dot: "bg-slate-300", pill: "bg-slate-200 text-slate-500" },
  error: { box: "border-red-500 bg-red-50", dot: "bg-red-500", pill: "bg-red-600 text-white" },
};

const ICON: Record<string, string> = {
  input: "✉", pii: "◐", screening: "⚡", intent: "⑂", specialist: "🔍", judge: "⚖", human: "👤", dismissed: "✓", triage: "⚑",
};

type StageNodeData = { stage: FlowStage; index?: number; selected: boolean; branch?: boolean };

const StageNode = memo(function StageNode({ data }: NodeProps<Node<StageNodeData>>) {
  const { stage, selected, branch, index } = data;
  const s = STYLE[stage.status];
  return (
    <div className={`w-[176px] rounded-xl border-2 px-3 py-2 text-left transition-all duration-500 ${s.box} ${selected ? "ring-2 ring-navy-700 ring-offset-2" : ""}`}
      role="button" aria-label={`${stage.title}: ${STATUS_LABEL[stage.status]}`}>
      <Handle type="target" position={branch ? Position.Top : Position.Left} className="!h-1.5 !w-1.5 !border-0 !bg-slate-400" />
      <div className="flex items-center gap-2">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-900 text-sm text-white" aria-hidden>{ICON[stage.stage]}</span>
        <div className="min-w-0">
          {index !== undefined && <p className="text-[9px] font-semibold uppercase tracking-wider text-slate-500">Stage {index}</p>}
          <p className="truncate text-[12px] font-semibold leading-tight text-navy-900">{stage.title}</p>
        </div>
      </div>
      <div className="mt-1.5 flex items-center justify-between gap-1">
        <span className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${s.pill}`}>
          <span className={`relative h-1.5 w-1.5 rounded-full ${s.dot}`} />{STATUS_LABEL[stage.status]}
        </span>
        {stage.duration_ms !== null && stage.status !== "skipped" && (
          <span className="num text-[10px] text-slate-500">{stage.duration_ms < 1000 ? `${Math.round(stage.duration_ms)} ms` : `${(stage.duration_ms / 1000).toFixed(1)} s`}</span>
        )}
      </div>
      {stage.summary && stage.status !== "pending" && <p className="mt-1 line-clamp-2 text-[10px] leading-snug text-slate-600">{stage.summary}</p>}
      <Handle type="source" position={Position.Right} className="!h-1.5 !w-1.5 !border-0 !bg-slate-400" />
      <Handle id="bottom" type="source" position={Position.Bottom} className="!h-1.5 !w-1.5 !border-0 !bg-slate-400" />
    </div>
  );
});

const PlannedNode = memo(function PlannedNode({ data }: NodeProps<Node<{ planned: string[] }>>) {
  return (
    <div className="w-[176px] rounded-xl border-2 border-dashed border-slate-300 bg-white/70 px-3 py-2">
      <Handle type="target" position={Position.Left} className="!h-1.5 !w-1.5 !border-0 !bg-slate-300" />
      <p className="text-[9px] font-semibold uppercase tracking-wider text-slate-400">Planned specialists</p>
      <ul className="mt-1 space-y-0.5 text-[10px] text-slate-500">
        {data.planned.map((p) => <li key={p}>○ {p.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase())} agent</li>)}
      </ul>
    </div>
  );
});

const nodeTypes = { stage: StageNode, planned: PlannedNode };

const X = 200;
const POS: Record<StageKey, { x: number; y: number }> = {
  input: { x: 0, y: 60 }, pii: { x: X, y: 60 }, screening: { x: 2 * X, y: 60 }, intent: { x: 3 * X, y: 60 },
  specialist: { x: 4 * X, y: 60 }, judge: { x: 5 * X, y: 60 }, human: { x: 6 * X, y: 60 },
  dismissed: { x: 2 * X, y: 230 }, triage: { x: 3 * X, y: 230 },
};

/** Pre-declared handle positions so edges draw before/without DOM measurement (measured values replace them). */
function stageHandles(branch: boolean) {
  return [
    branch ? { type: "target" as const, position: Position.Top, x: 88, y: 0, width: 1, height: 1 }
           : { type: "target" as const, position: Position.Left, x: 0, y: 50, width: 1, height: 1 },
    { type: "source" as const, position: Position.Right, x: 176, y: 50, width: 1, height: 1 },
    { id: "bottom", type: "source" as const, position: Position.Bottom, x: 88, y: 100, width: 1, height: 1 },
  ];
}

export function buildGraph(stages: Partial<Record<StageKey, FlowStage>>, selected: StageKey | null, planned: string[]) {
  const nodes: Node[] = [];
  const order: StageKey[] = ["input", "pii", "screening", "intent", "specialist", "judge", "human", "dismissed", "triage"];
  order.forEach((k, i) => {
    const st = stages[k];
    if (!st) return;
    // initialWidth/Height let React Flow lay out and show nodes before (or without) DOM measurement
    const branch = k === "dismissed" || k === "triage";
    nodes.push({ id: k, type: "stage", position: POS[k], initialWidth: 176, initialHeight: 100, handles: stageHandles(branch), data: { stage: st, selected: selected === k, branch, index: i < 7 ? i + 1 : undefined }, draggable: false });
  });
  if (planned.length) nodes.push({ id: "planned", type: "planned", position: { x: 4 * X + 30, y: 230 }, initialWidth: 176, initialHeight: 90,
    handles: [{ type: "target", position: Position.Left, x: 0, y: 40, width: 1, height: 1 }], data: { planned }, draggable: false, selectable: false });
  const taken = takenEdges(stages);
  const mk = (a: StageKey | "planned", b: StageKey | "planned", label?: string, sourceHandle?: string): Edge => {
    const id = `${a}-${b}`;
    const on = taken.has(id);
    const target = stages[b as StageKey];
    const active = on && target?.status === "processing";
    const color = !on ? "#cbd5e1" : target?.status === "error" ? "#dc2626" : ["escalated", "awaiting"].includes(target?.status ?? "") ? "#d97706" : "#5a287d";
    return {
      id, source: a, target: b, sourceHandle, label, animated: active || (on && b !== "planned"),
      style: { stroke: color, strokeWidth: on ? 3 : 1.5, strokeDasharray: on ? undefined : "5 5" },
      labelStyle: { fontSize: 10, fill: on ? "#3c1053" : "#94a3b8", fontWeight: 600 },
      labelBgStyle: { fill: "#f8fafc" },
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
    };
  };
  const edges: Edge[] = [
    mk("input", "pii"), mk("pii", "screening"), mk("screening", "intent", "escalate"), mk("intent", "specialist", "route"),
    mk("specialist", "judge"), mk("judge", "human", "review"), mk("screening", "dismissed", "dismiss", "bottom"),
    mk("intent", "triage", "unsupported", "bottom"), mk("triage", "human"),
  ];
  if (planned.length) edges.push({ ...mk("intent", "planned", "future", "bottom"), animated: false, style: { stroke: "#e2e8f0", strokeDasharray: "3 4" } });
  return { nodes, edges };
}

export function PipelineGraph({ stages, selected, onSelect, planned }: {
  stages: Partial<Record<StageKey, FlowStage>>; selected: StageKey | null; onSelect: (k: StageKey) => void; planned: string[];
}) {
  const { nodes, edges } = useMemo(() => buildGraph(stages, selected, planned), [stages, selected, planned]);
  return (
    <div className="h-[340px] w-full overflow-hidden rounded-xl border border-slate-200 bg-gradient-to-b from-slate-50 to-white" data-testid="pipeline">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.06 }}
        nodesDraggable={false} nodesConnectable={false} zoomOnScroll={false} panOnScroll={false} preventScrolling={false}
        proOptions={{ hideAttribution: true }} minZoom={0.3}
        onNodeClick={(_, n) => { if (n.id !== "planned") onSelect(n.id as StageKey); }}>
        <Background gap={20} size={1} color="#e2e8f0" />
      </ReactFlow>
    </div>
  );
}

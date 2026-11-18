import { parseNdjson, takenEdges, type FlowStage, type StageKey } from "../lib/flow";
import { buildGraph } from "../components/PipelineGraph";

const st = (stage: StageKey, status: FlowStage["status"]): FlowStage => ({
  stage, title: stage, status, started_at: null, finished_at: null, duration_ms: null, summary: "", input_summary: {},
  model_output: null, decision_rule: null, output: {}, metrics: {}, model: null, error: null,
});
const map = (pairs: [StageKey, FlowStage["status"]][]) => Object.fromEntries(pairs.map(([k, s]) => [k, st(k, s)])) as Partial<Record<StageKey, FlowStage>>;

test("parses NDJSON across chunk boundaries", () => {
  const [a, rest] = parseNdjson('{"type":"run_started","run_id":"R"}\n{"type":"sta');
  expect(a).toHaveLength(1);
  const [b] = parseNdjson(rest + 'ge","run_id":"R"}\n');
  expect(b[0].type).toBe("stage");
});

test("benign path: edges stop at dismissal, downstream untouched", () => {
  const e = takenEdges(map([["input", "completed"], ["pii", "completed"], ["screening", "completed"], ["dismissed", "completed"],
    ["intent", "skipped"], ["specialist", "skipped"], ["judge", "skipped"], ["human", "skipped"], ["triage", "skipped"]]));
  expect([...e].sort()).toEqual(["input-pii", "pii-screening", "screening-dismissed"]);
});

test("confidentiality path traverses specialist and judge to human review", () => {
  const e = takenEdges(map([["input", "completed"], ["pii", "completed"], ["screening", "escalated"], ["intent", "completed"],
    ["specialist", "escalated"], ["judge", "escalated"], ["human", "awaiting"], ["dismissed", "skipped"], ["triage", "skipped"]]));
  expect(e.has("judge-human") && e.has("intent-specialist")).toBe(true);
  expect(e.has("screening-dismissed") || e.has("intent-triage") || e.has("specialist-human")).toBe(false);
});

test("unsupported intent branches to triage, not the specialist", () => {
  const e = takenEdges(map([["input", "completed"], ["pii", "completed"], ["screening", "escalated"], ["intent", "escalated"],
    ["specialist", "skipped"], ["judge", "skipped"], ["triage", "awaiting"], ["human", "awaiting"], ["dismissed", "skipped"]]));
  expect(e.has("intent-triage") && e.has("triage-human")).toBe(true);
  expect(e.has("intent-specialist") || e.has("judge-human")).toBe(false);
});

test("graph marks untaken edges dashed and active edge animated", () => {
  const { nodes, edges } = buildGraph(map([["input", "completed"], ["pii", "processing"], ["screening", "pending"]]), "pii", ["FRAUD"]);
  expect(nodes.find((n) => n.id === "pii")?.data).toMatchObject({ selected: true });
  const active = edges.find((x) => x.id === "input-pii")!;
  expect(active.animated).toBe(true);
  expect(edges.find((x) => x.id === "pii-screening")!.style?.strokeDasharray).toBe("5 5");
  expect(nodes.some((n) => n.id === "planned")).toBe(true);
});

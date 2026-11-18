// Interactive investigation flow: types, streaming client and pure helpers.
import { session } from "../api";

export type StageStatus = "pending" | "processing" | "completed" | "escalated" | "skipped" | "error" | "awaiting";
export type StageKey = "input" | "pii" | "screening" | "intent" | "specialist" | "judge" | "human" | "dismissed" | "triage";

export interface FlowStage {
  stage: StageKey;
  title: string;
  status: StageStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  summary: string;
  input_summary: Record<string, unknown>;
  model_output: Record<string, any> | null;
  decision_rule: Record<string, any> | null;
  output: Record<string, any>;
  metrics: Record<string, any>;
  model: Record<string, any> | null;
  error: string | null;
}

export interface FlowFinal {
  outcome?: string;
  headline?: string;
  risk_level?: string;
  human_review_required?: boolean;
  reason?: string;
  ai_recommendation?: string;
  stages_executed?: string[];
  stages_skipped?: string[];
  decision_path?: string[];
  evidence?: { quote: string; why_it_matters: string; evidence_type: string }[];
  total_ms?: number;
  execution_ms?: number;
  human_review_status?: string;
}

export interface FlowRun {
  run_id: string;
  mode: "DEMO" | "LIVE";
  created_at: string | null;
  masked: { subject: string; sender: string; recipients: string[]; body: string };
  stages: FlowStage[];
  final: FlowFinal;
  review_status: string;
  total_ms: number;
  reviews: { reviewer: string; decision: string; explanation: string; ai_recommendation: string; agrees_with_ai: boolean; created_at: string }[];
}

export interface FlowEvent {
  type: "run_started" | "stage" | "run_completed";
  run_id: string;
  mode: "DEMO" | "LIVE";
  ts: string;
  stage?: FlowStage;
  stages?: FlowStage[];
  run?: FlowRun;
}

export interface FlowSample { id: string; label: string; expected_path: string; subject: string; sender: string; recipients: string; body: string }

export const MAIN_STAGES: StageKey[] = ["input", "pii", "screening", "intent", "specialist", "judge", "human"];

/** Split an NDJSON chunk stream into complete events; returns [events, remainder]. */
export function parseNdjson(buffer: string): [FlowEvent[], string] {
  const lines = buffer.split("\n");
  const rest = lines.pop() ?? "";
  const events: FlowEvent[] = [];
  for (const l of lines) {
    const t = l.trim();
    if (!t) continue;
    try { events.push(JSON.parse(t) as FlowEvent); } catch { /* ignore malformed line */ }
  }
  return [events, rest];
}

export async function runInvestigation(
  body: { subject: string; sender: string; recipients: string; body: string },
  onEvent: (e: FlowEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/flow/run", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Reviewer": session.reviewer },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    let msg = `Investigation failed to start (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch { /* ignore */ }
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const [events, rest] = parseNdjson(buf);
    buf = rest;
    events.forEach(onEvent);
  }
  const [events] = parseNdjson(buf + "\n");
  events.forEach(onEvent);
}

/** Which edges were actually traversed, derived from real stage statuses. */
export function takenEdges(stages: Partial<Record<StageKey, FlowStage>>): Set<string> {
  const ran = (k: StageKey) => {
    const s = stages[k]?.status;
    return !!s && s !== "pending" && s !== "skipped";
  };
  const edges = new Set<string>();
  const pairs: [StageKey, StageKey][] = [
    ["input", "pii"], ["pii", "screening"], ["screening", "intent"], ["intent", "specialist"],
    ["specialist", "judge"], ["judge", "human"], ["screening", "dismissed"], ["intent", "triage"], ["triage", "human"],
    ["pii", "triage"], ["specialist", "human"],
  ];
  for (const [a, b] of pairs) if (ran(a) && ran(b)) edges.add(`${a}-${b}`);
  // privacy-gate / specialist-failure shortcuts only count when the normal predecessor did not run
  if (edges.has("pii-triage") && ran("screening")) edges.delete("pii-triage");
  if (edges.has("specialist-human") && ran("judge")) edges.delete("specialist-human");
  if (edges.has("judge-human") && ran("triage")) edges.delete("judge-human");
  return edges;
}

export const STATUS_LABEL: Record<StageStatus, string> = {
  pending: "Pending", processing: "Processing", completed: "Completed", escalated: "Escalated",
  skipped: "Skipped", error: "Error", awaiting: "Awaiting review",
};

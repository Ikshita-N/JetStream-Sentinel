import type {
  BatchResponse, CostSummary, DashboardMetrics, EmailDetail, EmailSummary, EvaluationReport,
  IngestResponse, Investigation, PipelineEvent, ReviewDecision, SystemInfo,
} from "./types";

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";
const TOKEN_KEY = "sentinel.token";
const REVIEWER_KEY = "sentinel.reviewer";

function store(): Storage | null {
  try { return window.sessionStorage; } catch { return null; }
}

export const session = {
  get token(): string | null { return store()?.getItem(TOKEN_KEY) ?? null; },
  get reviewer(): string { return store()?.getItem(REVIEWER_KEY) ?? "demo-reviewer"; },
  set(token: string, reviewer: string) {
    try { store()?.setItem(TOKEN_KEY, token); store()?.setItem(REVIEWER_KEY, reviewer); } catch { /* storage unavailable */ }
  },
  clear() { try { store()?.removeItem(TOKEN_KEY); } catch { /* ignore */ } },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Demo-Token": session.token ?? "", "X-Reviewer": session.reviewer };
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } });
  } catch {
    throw new ApiError(0, "Cannot reach the backend. Is it running on port 8000?");
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      const d = j.detail;
      if (typeof d === "string") msg = d;
      else if (Array.isArray(d)) msg = d.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`).join("; ");
      else if (d && typeof d === "object" && "message" in d) msg = String((d as { message: string }).message);
    } catch { /* non-JSON */ }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export interface EmailFilters {
  q?: string; category?: string; severity?: string; status?: string; case_state?: string;
  review_status?: string; min_risk?: number; max_risk?: number; sort?: "priority" | "risk" | "timestamp";
}

export const api = {
  health: () => request<{ status: string; mode: string }>("/health"),
  systemInfo: () => request<SystemInfo>("/api/system/info"),
  metrics: () => request<DashboardMetrics>("/api/dashboard/metrics"),
  costs: () => request<CostSummary>("/api/dashboard/costs"),
  evaluation: () => request<EvaluationReport>("/api/evaluation"),
  emails: (f: EmailFilters = {}) => {
    const p = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => { if (v !== undefined && v !== "" && v !== null) p.set(k, String(v)); });
    p.set("limit", "1000");
    return request<{ total: number; items: EmailSummary[] }>(`/api/emails?${p.toString()}`);
  },
  email: (id: string) => request<EmailDetail>(`/api/emails/${encodeURIComponent(id)}`),
  run: (id: string) => request<Investigation>(`/api/investigations/${encodeURIComponent(id)}/run`, { method: "POST" }),
  review: (id: string, decision: ReviewDecision, notes: string) =>
    request<Investigation>(`/api/investigations/${encodeURIComponent(id)}/review`, { method: "POST", body: JSON.stringify({ decision, notes }) }),
  ingest: (body: { sender: string; recipients: string[]; subject: string; body: string; department?: string }) =>
    request<IngestResponse>("/api/emails/ingest", { method: "POST", body: JSON.stringify({ ...body, process: true }) }),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<BatchResponse>("/api/emails/upload?process=true", { method: "POST", body: fd });
  },
  processPending: () => request<{ processed: number; failed: number }>("/api/emails/process-pending", { method: "POST" }),
  events: (q: { email_id?: string; stage?: string; status?: string; limit?: number } = {}) => {
    const p = new URLSearchParams();
    Object.entries(q).forEach(([k, v]) => { if (v !== undefined && v !== "") p.set(k, String(v)); });
    return request<{ status_counts: Record<string, number>; items: PipelineEvent[] }>(`/api/pipeline/events?${p.toString()}`);
  },
  reviews: () => request<{ email_id: string; investigation_id: string; reviewer: string; decision: string; notes: string; created_at: string }[]>("/api/reviews"),
  resetDemo: () => request<{ seeded: number }>("/api/admin/reset-demo", { method: "POST" }),
};

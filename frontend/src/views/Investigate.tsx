import { useEffect, useRef, useState, type FormEvent } from "react";
import { session } from "../api";
import { PipelineGraph } from "../components/PipelineGraph";
import { MaskedText, PiiComparison, StageDetail } from "../components/StageDetail";
import { Card, ErrorBox, ReviewerField } from "../components/ui";
import { MAIN_STAGES, runInvestigation, type FlowEvent, type FlowRun, type FlowSample, type FlowStage, type StageKey } from "../lib/flow";
import { dateTime, humanize } from "../lib/format";

type Stages = Partial<Record<StageKey, FlowStage>>;
interface FlowConfig { mode: "DEMO" | "LIVE"; mode_note: string; models: Record<string, { model: string; tier: string }>; specialists: { planned: string[] } }

async function get<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, { ...init, headers: { "Content-Type": "application/json", "X-Reviewer": session.reviewer, ...(init?.headers ?? {}) } });
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: { msg: string }) => d.msg).join("; ") : msg; } catch { /* */ }
    throw new Error(msg);
  }
  return r.json();
}

const OUTCOME_STYLE: Record<string, string> = {
  SCREENED_AND_DISMISSED: "from-emerald-600 to-emerald-500", DISMISSED_AFTER_INVESTIGATION: "from-emerald-600 to-teal-500",
  HUMAN_REVIEW_REQUIRED: "from-amber-500 to-amber-400", MANUAL_TRIAGE: "from-amber-600 to-orange-400",
  HIGH_PRIORITY_ESCALATION: "from-red-700 to-red-500", ERROR: "from-red-800 to-red-600",
};

function narrative(s: FlowStage): string | null {
  if (s.status === "processing") return `${s.title} is running…`;
  if (s.status === "skipped" || s.status === "pending") return null;
  return `${s.title}: ${s.summary}`;
}

export function ReviewPanel({ run, onSaved }: { run: FlowRun; onSaved: (r: FlowRun) => void }) {
  const [decision, setDecision] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const done = run.review_status !== "PENDING_REVIEW";
  const submit = async () => {
    if (!decision) return;
    setBusy(true); setErr(null);
    try { onSaved(await get<FlowRun>(`/api/flow/runs/${run.run_id}/review`, { method: "POST", body: JSON.stringify({ decision, explanation: text }) })); setText(""); }
    catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
  };
  const judge = run.stages.find((s) => s.stage === "judge");
  const spec = run.stages.find((s) => s.stage === "specialist");
  const opts = [
    { k: "CONFIRM_ESCALATION", label: "Confirm escalation", cls: "border-red-600 text-red-700", on: "bg-red-600 text-white" },
    { k: "DISMISS_FALSE_POSITIVE", label: "Dismiss as false positive", cls: "border-emerald-600 text-emerald-700", on: "bg-emerald-600 text-white" },
    { k: "REQUEST_FURTHER_INVESTIGATION", label: "Request further investigation", cls: "border-amber-500 text-amber-700", on: "bg-amber-500 text-navy-950" },
  ];
  return (
    <Card title="Human-in-the-loop review" subtitle="AI output is advisory. No disciplinary or regulatory action is taken automatically.">
      <div className="grid gap-3 md:grid-cols-2">
        <div className="space-y-2 text-sm">
          <p><span className="text-slate-500">Reason for escalation:</span> {run.final.reason}</p>
          {spec?.model_output && <p><span className="text-slate-500">Suspected violation:</span>{" "}
            {spec.model_output.label === "fraud"
              ? <strong>{spec.model_output.category} · {spec.model_output.category_name} ({spec.model_output.severity})</strong>
              : "None under the knowledge base (legitimate)"}</p>}
          {judge?.model_output && (
            <>
              <p><span className="text-slate-500">Judge recommendation:</span> <strong>{humanize(judge.model_output.judgment)}</strong> (confidence {judge.model_output.confidence.toFixed(2)})</p>
              <p className="text-xs text-slate-600"><span className="text-slate-500">Uncertainty:</span> {(judge.model_output.uncertainties ?? []).join("; ") || "—"}</p>
            </>
          )}
          {(run.final.evidence ?? []).length > 0 && (
            <ul className="space-y-1">{run.final.evidence!.slice(0, 4).map((e, i) => <li key={i} className="border-l-2 border-amber-400 pl-2 text-xs italic">“{e.quote}”</li>)}</ul>
          )}
        </div>
        <div>
          {done && <p className="mb-2 rounded bg-teal-50 px-2 py-1 text-sm text-teal-800">Decision recorded: <strong>{humanize(run.review_status)}</strong>. You can add another decision below.</p>}
          <fieldset>
            <legend className="text-xs font-medium text-slate-600">Reviewer decision</legend>
            <div className="mt-1 flex flex-col gap-1.5">
              {opts.map((o) => (
                <button key={o.k} type="button" aria-pressed={decision === o.k} onClick={() => setDecision(o.k)}
                  className={`rounded-lg border-2 px-3 py-1.5 text-left text-sm font-semibold transition ${decision === o.k ? o.on : `bg-white ${o.cls}`}`}>{o.label}</button>
              ))}
            </div>
          </fieldset>
          <div className="mt-2"><ReviewerField /></div>
          <label className="mt-2 block text-xs font-medium text-slate-600">Explanation (required, min 10 characters)
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={4000} className="mt-1 w-full rounded-md border border-slate-300 p-2 text-sm" placeholder="Why you reached this decision…" />
          </label>
          <button disabled={busy || !decision || text.trim().length < 10} onClick={submit}
            className="mt-2 rounded-full bg-navy-700 px-5 py-2 text-sm font-semibold text-white hover:bg-navy-900 disabled:opacity-40">{busy ? "Saving…" : "Record decision"}</button>
          {err && <p role="alert" className="mt-1 text-sm text-red-700">{err}</p>}
        </div>
      </div>
      {run.reviews.length > 0 && (
        <div className="mt-3 border-t border-slate-100 pt-2">
          <h4 className="text-xs font-semibold uppercase text-slate-500">Review history</h4>
          <ul className="mt-1 space-y-1 text-xs">
            {run.reviews.slice().reverse().map((r, i) => (
              <li key={i}><strong>{humanize(r.decision)}</strong> by {r.reviewer} · {dateTime(r.created_at)} · AI recommended {humanize(r.ai_recommendation)} ·{" "}
                <span className={r.agrees_with_ai ? "text-teal-700" : "text-amber-700"}>{r.agrees_with_ai ? "agrees with AI" : "overrides AI"}</span> — {r.explanation}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

export function Investigate() {
  const [cfg, setCfg] = useState<FlowConfig | null>(null);
  const [samples, setSamples] = useState<FlowSample[]>([]);
  const [form, setForm] = useState({ subject: "", sender: "", recipients: "", body: "" });
  const [original, setOriginal] = useState("");
  const [stages, setStages] = useState<Stages>({});
  const [selected, setSelected] = useState<StageKey | null>(null);
  const [run, setRun] = useState<FlowRun | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [log, setLog] = useState<{ ts: string; text: string; status: string }[]>([]);
  const [history, setHistory] = useState<{ run_id: string; created_at: string; mode: string; subject: string; headline: string; risk_level: string; review_status: string; total_ms: number }[]>([]);
  const abort = useRef<AbortController | null>(null);

  const loadHistory = () => get<typeof history>("/api/flow/runs?limit=12").then(setHistory).catch(() => {});
  useEffect(() => {
    get<FlowConfig>("/api/flow/config").then(setCfg).catch((e) => setErr(e.message));
    get<FlowSample[]>("/api/flow/samples").then((s) => { setSamples(s); if (s[1]) setForm({ subject: s[1].subject, sender: s[1].sender, recipients: s[1].recipients, body: s[1].body }); }).catch(() => {});
    loadHistory();
    return () => abort.current?.abort();
  }, []);

  const onEvent = (e: FlowEvent) => {
    if (e.type === "run_started" && e.stages) {
      const init: Stages = {};
      e.stages.forEach((s) => { init[s.stage] = s; });
      setStages(init);
    } else if (e.type === "stage" && e.stage) {
      const s = e.stage;
      setStages((prev) => ({ ...prev, [s.stage]: s }));
      if (s.status === "processing" || s.status === "awaiting") setSelected(s.stage);
      const line = narrative(s);
      if (line) setLog((l) => (l.length && l[l.length - 1].text === line ? l : [...l, { ts: e.ts, text: line, status: s.status }]));
    } else if (e.type === "run_completed" && e.run) {
      setRun(e.run);
      const st: Stages = {};
      e.run.stages.forEach((s) => { st[s.stage] = s; });
      setStages(st);
    }
  };

  const submit = async (ev?: FormEvent) => {
    ev?.preventDefault();
    if (running || !form.body.trim()) return;
    setRunning(true); setErr(null); setRun(null); setLog([]); setSelected(null); setOriginal(form.body);
    abort.current = new AbortController();
    try { await runInvestigation(form, onEvent, abort.current.signal); loadHistory(); }
    catch (e) { if ((e as Error).name !== "AbortError") setErr((e as Error).message); }
    finally { setRunning(false); }
  };

  const openRun = async (id: string) => {
    try {
      const r = await get<FlowRun>(`/api/flow/runs/${id}`);
      setRun(r); setOriginal(""); setLog([]);
      const st: Stages = {};
      r.stages.forEach((s) => { st[s.stage] = s; });
      setStages(st); setSelected("pii");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) { setErr((e as Error).message); }
  };

  const sel = selected ? stages[selected] : undefined;
  const field = "mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:border-teal-500";
  const final = run?.final;
  const evidence = final?.evidence ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-navy-900">Live investigation</h1>
          <p className="text-sm text-slate-500">Paste a communication and watch it move through the multi-stage AI investigation. Every node reflects real execution state.</p>
        </div>
      </div>

      {/* ---------------- Section A: input */}
      <Card title="A · Communication input" subtitle="Synthetic content only. Raw text stays on this machine; AI agents receive the masked version."
        actions={<div className="flex flex-wrap gap-1">{samples.map((s) => (
          <button key={s.id} type="button" title={s.expected_path} disabled={running}
            onClick={() => setForm({ subject: s.subject, sender: s.sender, recipients: s.recipients, body: s.body })}
            className="rounded-full border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-navy-800 hover:border-teal-500 hover:text-teal-700 disabled:opacity-50">{s.label}</button>
        ))}</div>}>
        <form onSubmit={submit} className="grid gap-3 lg:grid-cols-3">
          <div className="space-y-2">
            <label className="block text-xs font-medium text-slate-600">Subject (optional)<input value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} className={field} /></label>
            <label className="block text-xs font-medium text-slate-600">Sender (optional)<input value={form.sender} onChange={(e) => setForm({ ...form, sender: e.target.value })} className={field} placeholder="Name <name@bank.example>" /></label>
            <label className="block text-xs font-medium text-slate-600">Recipient(s) (optional)<input value={form.recipients} onChange={(e) => setForm({ ...form, recipients: e.target.value })} className={field} placeholder="comma separated" /></label>
            <button disabled={running || !form.body.trim()} className="mt-1 w-full rounded-full bg-navy-700 py-3 text-base font-bold text-white shadow-md transition hover:bg-navy-900 disabled:opacity-50">
              {running ? "Investigation running…" : "▶ Run Investigation"}
            </button>
            {running && <button type="button" onClick={() => abort.current?.abort()} className="w-full text-xs text-slate-500 hover:underline">Cancel</button>}
          </div>
          <label className="block text-xs font-medium text-slate-600 lg:col-span-2">Email body (required)
            <textarea required value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} rows={11} maxLength={20000} className={`${field} font-mono text-[13px] leading-relaxed`} />
          </label>
        </form>
      </Card>
      {err && <ErrorBox message={err} />}

      {/* ---------------- Section B: live pipeline */}
      <Card title="B · Live investigation pipeline" subtitle="Click any stage for its input, output, reasoning, metrics and timing."
        actions={<div className="flex flex-wrap gap-2 text-[10px]">
          {[["bg-slate-300", "Pending"], ["bg-sky-500", "Processing"], ["bg-emerald-500", "Completed"], ["bg-amber-500", "Escalated"], ["bg-slate-200", "Skipped"], ["bg-red-500", "Error"]].map(([c, l]) => (
            <span key={l} className="flex items-center gap-1"><span className={`h-2 w-2 rounded-full ${c}`} />{l}</span>))}
        </div>}>
        {Object.keys(stages).length === 0 ? (
          <div className="flex h-[200px] items-center justify-center rounded-xl border border-dashed border-slate-300 text-sm text-slate-500">Choose a sample or paste an email, then press Run Investigation.</div>
        ) : (
          <div className="space-y-4">
            <PipelineGraph stages={stages} selected={selected} onSelect={setSelected} planned={cfg?.specialists.planned ?? []} />
            <div className="grid gap-4 xl:grid-cols-[minmax(320px,1fr)_minmax(0,1.6fr)]">
              <div aria-live="polite" className="h-fit rounded-lg border border-slate-200 bg-slate-50 p-3">
                <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Decision path</h3>
                <ol className="mt-1 space-y-0.5 text-xs">
                  {log.map((l, i) => (
                    <li key={i} className="flex gap-2">
                      <span className={l.status === "processing" ? "text-sky-600" : l.status === "error" ? "text-red-600" : ["escalated", "awaiting"].includes(l.status) ? "text-amber-600" : "text-emerald-600"}>●</span>
                      <span>{l.text}</span>
                    </li>
                  ))}
                  {!log.length && run && <li className="text-slate-500">{(final?.decision_path ?? []).join(" → ")}</li>}
                </ol>
              </div>
              <aside className="max-h-[680px] overflow-auto rounded-xl border border-slate-200 bg-white p-4" aria-label="Stage details">
                {sel ? <StageDetail stage={sel} original={original} /> : <p className="text-sm text-slate-500">Select a stage to see its details.</p>}
              </aside>
            </div>
          </div>
        )}
      </Card>

      {/* ---------------- Section C: results */}
      {run && final && (
        <div className="space-y-4">
          <section className={`overflow-hidden rounded-xl bg-gradient-to-r ${OUTCOME_STYLE[final.outcome ?? ""] ?? "from-navy-800 to-navy-600"} p-5 text-white shadow-md`}>
            <p className="text-[11px] font-semibold uppercase tracking-widest opacity-80">C · Investigation result · {run.run_id}</p>
            <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
              <h2 className="text-3xl font-bold">{final.headline}</h2>
              <div className="flex gap-4 text-sm">
                <div><p className="text-[10px] uppercase opacity-80">Overall risk</p><p className="text-xl font-bold">{final.risk_level}</p></div>
                <div><p className="text-[10px] uppercase opacity-80">Processing time</p><p className="num text-xl font-bold">{((final.execution_ms ?? 0) / 1000).toFixed(2)} s</p></div>
                <div><p className="text-[10px] uppercase opacity-80">Human review</p><p className="text-xl font-bold">{humanize(run.review_status)}</p></div>
              </div>
            </div>
            <p className="mt-2 max-w-4xl text-sm opacity-95">{final.reason}</p>
          </section>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Stages executed / skipped">
              <ol className="space-y-0.5 text-sm">{(final.stages_executed ?? []).map((s) => <li key={s}>✓ {s}</li>)}</ol>
              {(final.stages_skipped ?? []).length > 0 && <ol className="mt-2 space-y-0.5 text-sm text-slate-400">{final.stages_skipped!.map((s) => <li key={s}>– {s} (skipped)</li>)}</ol>}
            </Card>
            <Card title={`Evidence identified (${evidence.length})`} className="lg:col-span-2">
              {evidence.length ? (
                <ul className="space-y-1.5">{evidence.map((e, i) => (
                  <li key={i} className="text-sm"><span className={`mr-1 rounded px-1 text-[10px] font-bold ${e.evidence_type === "DIRECT" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-800"}`}>{humanize(e.evidence_type)}</span>
                    <q className="font-medium">{e.quote}</q> <span className="text-xs text-slate-500">— {e.why_it_matters}</span></li>))}</ul>
              ) : <p className="text-sm text-slate-500">{final.outcome === "SCREENED_AND_DISMISSED" ? "No material risk indicators detected at screening." : "No verifiable evidence quotes."}</p>}
            </Card>
          </div>
          {stages.pii && original && <Card title="PII masking — original vs masked"><PiiComparison stage={stages.pii} original={original} /></Card>}
          {!original && run.masked.body && <Card title="Masked communication"><MaskedText text={run.masked.body} /></Card>}
          {final.human_review_required && <ReviewPanel run={run} onSaved={(r) => { setRun(r); const st: Stages = {}; r.stages.forEach((s) => { st[s.stage] = s; }); setStages(st); loadHistory(); }} />}
        </div>
      )}

      <Card title="Investigation history" subtitle="Stored locally (masked content only)">
        {history.length === 0 ? <p className="text-sm text-slate-500">No investigations yet.</p> : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">When</th><th>Subject (masked)</th><th>Result</th><th>Risk</th><th>Review</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {history.map((h) => (
                  <tr key={h.run_id} className="cursor-pointer hover:bg-teal-50/40" onClick={() => openRun(h.run_id)}>
                    <td className="whitespace-nowrap py-1 pr-3 text-xs text-slate-500">{dateTime(h.created_at)}</td>
                    <td className="max-w-xs truncate pr-3">{h.subject || "(no subject)"}</td>
                    <td className="pr-3">{h.headline}</td><td className="pr-3">{h.risk_level}</td>
                    <td className="pr-3 text-xs">{humanize(h.review_status)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="text-xs text-slate-400">Stages: {MAIN_STAGES.length} core + 2 branch outcomes. Decision support only — outputs are advisory leads for authorised compliance investigators.</p>
    </div>
  );
}

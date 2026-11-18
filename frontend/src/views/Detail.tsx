import { useState } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, KV, Pill, RiskBar, SeverityBadge, Spinner, StateBadge } from "../components/ui";
import { agentLabel, dateTime, humanize, ms, num, score, usd } from "../lib/format";
import { segments } from "../lib/highlight";
import { useApi } from "../lib/useApi";
import type { AgentRun, EmailDetail, Investigation, ReviewDecision } from "../types";

const FINDING_TONE: Record<string, string> = {
  POTENTIAL_CONCERN: "border-red-300 bg-red-50", NEEDS_CONTEXT: "border-amber-300 bg-amber-50",
  NO_CONCERN: "border-emerald-300 bg-emerald-50", ABSTAIN: "border-slate-300 bg-slate-50",
};

export function HighlightedBody({ body, evidence, active, onSelect }: { body: string; evidence: Investigation["consolidated_evidence"]; active: number | null; onSelect: (i: number) => void }) {
  return (
    <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-slate-800">
      {segments(body, evidence).map((s, i) =>
        s.span ? (
          <mark key={i} title={s.span.label} tabIndex={0} onFocus={() => onSelect(s.span!.index)} onMouseEnter={() => onSelect(s.span!.index)}
            className={`${s.span.type === "DIRECT" ? "ev-direct" : "ev-circ"} ${active === s.span.index ? "ev-active" : ""}`}>
            {s.text}
          </mark>
        ) : <span key={i}>{s.text}</span>,
      )}
    </pre>
  );
}

function AgentCard({ run }: { run: AgentRun }) {
  const f = run.finding;
  if (!f)
    return (
      <div className="rounded-lg border border-red-300 bg-red-50 p-4" role="alert">
        <div className="flex items-center justify-between"><h3 className="font-semibold text-red-900">{agentLabel(run.agent)}</h3><Pill tone="red">{run.status}</Pill></div>
        <p className="mt-1 text-sm text-red-800">No result after {run.attempts} attempt(s): {run.error}</p>
        <p className="mt-1 text-xs text-red-700">This partial result is surfaced to the reviewer; nothing was silently dropped.</p>
      </div>
    );
  return (
    <div className={`rounded-lg border p-4 ${FINDING_TONE[f.finding] ?? "border-slate-200"}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-navy-900">{agentLabel(run.agent)}</h3>
        <div className="flex items-center gap-2">
          <Pill tone="navy">{humanize(f.finding)}</Pill>
          <SeverityBadge severity={f.severity} />
          <span className="num text-xs text-slate-600" title="Strength of textual indicators, not probability of misconduct">indicator conf. {score(f.confidence)}</span>
        </div>
      </div>
      <p className="mt-1 text-xs text-slate-500">Assessed {humanize(f.suspected_violation)} · recommendation {humanize(f.recommendation)} · {run.model} · {run.prompt_version} · {ms(run.latency_ms)} · {run.attempts} attempt(s)</p>
      {f.rationale && <p className="mt-2 text-sm text-slate-700">{f.rationale}</p>}
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Evidence ({f.evidence.length})</h4>
          {f.evidence.length === 0 ? <p className="text-sm text-slate-500">None cited.</p> : (
            <ul className="mt-1 space-y-1 text-sm">
              {f.evidence.map((e, i) => (
                <li key={i}>
                  <Pill tone={e.evidence_type === "DIRECT" ? "red" : "amber"}>{e.evidence_type === "DIRECT" ? "Direct" : "Circumstantial"}</Pill>{" "}
                  <q className="font-medium">{e.text}</q> <span className="text-slate-500">— {e.reason}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="space-y-2">
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Innocent alternative explanations</h4>
            {f.alternative_explanations.length ? <ul className="ml-4 list-disc text-sm">{f.alternative_explanations.map((a, i) => <li key={i}>{a}</li>)}</ul> : <p className="text-sm text-slate-500">None identified in the text.</p>}
          </div>
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Missing context</h4>
            {f.missing_context.length ? <ul className="ml-4 list-disc text-sm">{f.missing_context.map((a, i) => <li key={i}>{a}</li>)}</ul> : <p className="text-sm text-slate-500">—</p>}
          </div>
          {f.policy_references.length > 0 && <p className="text-xs text-slate-600">Synthetic criteria: {f.policy_references.join(", ")}</p>}
        </div>
      </div>
      {(run.validation_notes.length > 0 || run.rejected_evidence.length > 0) && (
        <p className="mt-2 text-xs text-slate-600">Validator: {run.validation_notes.join("; ")} {run.rejected_evidence.length ? `(${run.rejected_evidence.length} item(s) rejected)` : ""}</p>
      )}
    </div>
  );
}

export function ReviewPanel({ inv, onDone }: { inv: Investigation; onDone: (i: Investigation) => void }) {
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState<ReviewDecision | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const submit = async (d: ReviewDecision) => {
    setBusy(d); setErr(null); setMsg(null);
    try {
      const r = await api.review(inv.email_id, d, notes);
      onDone(r);
      setNotes("");
      setMsg(`Recorded: ${humanize(d)}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to record decision");
    } finally { setBusy(null); }
  };
  const btn = "rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-50";
  return (
    <Card title="Human compliance review" subtitle={`Status: ${humanize(inv.review_status)} · AI output is decision support only`}>
      <label htmlFor="notes" className="text-xs font-medium text-slate-600">Reviewer notes</label>
      <textarea id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} rows={3} maxLength={4000}
        className="mt-1 w-full rounded-md border border-slate-300 p-2 text-sm" placeholder="Rationale, context obtained, next steps…" />
      <div className="mt-3 flex flex-wrap gap-2">
        <button disabled={!!busy} onClick={() => submit("CONFIRM_CONCERN")} className={`${btn} bg-red-700 text-white hover:bg-red-800`}>{busy === "CONFIRM_CONCERN" ? "Saving…" : "Confirm concern"}</button>
        <button disabled={!!busy} onClick={() => submit("DISMISS_CONCERN")} className={`${btn} bg-emerald-700 text-white hover:bg-emerald-800`}>{busy === "DISMISS_CONCERN" ? "Saving…" : "Dismiss concern"}</button>
        <button disabled={!!busy} onClick={() => submit("REQUEST_MORE_INFO")} className={`${btn} bg-amber-500 text-navy-950 hover:bg-amber-600`}>{busy === "REQUEST_MORE_INFO" ? "Saving…" : "Request more information"}</button>
        <button disabled={!!busy || !notes.trim()} onClick={() => submit("ADD_NOTE")} className={`${btn} border border-slate-300 bg-white hover:bg-slate-50`}>Add note only</button>
      </div>
      <div aria-live="polite" className="mt-2 text-sm">
        {msg && <p className="text-teal-700">{msg}</p>}
        {err && <p className="text-red-700">{err}</p>}
      </div>
      <p className="mt-2 text-xs text-slate-500">"Confirm concern" escalates an investigative lead for authorised follow-up; it is not a finding of guilt or a disciplinary action.</p>
      {inv.reviews.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Review history</h3>
          <ul className="mt-1 space-y-1 text-sm">
            {inv.reviews.slice().reverse().map((r, i) => (
              <li key={i}><span className="font-medium">{humanize(r.decision)}</span> by {r.reviewer} · <span className="text-slate-500">{dateTime(r.created_at)}</span>{r.notes && <> — {r.notes}</>}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

export function Detail({ id, go }: { id: string; go: (h: string) => void }) {
  const { data, error, loading, reload, setData } = useApi(() => api.email(id), [id]);
  const [active, setActive] = useState<number | null>(null);
  const [running, setRunning] = useState(false);
  const [runErr, setRunErr] = useState<string | null>(null);
  if (loading && !data) return <Spinner label="Loading case" />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;
  const e: EmailDetail = data;
  const inv = e.investigation;
  const rerun = async () => {
    setRunning(true); setRunErr(null);
    try { await api.run(e.email_id); await reload(); } catch (x) { setRunErr(x instanceof Error ? x.message : "Run failed"); } finally { setRunning(false); }
  };
  const so = inv?.screening?.output;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <button onClick={() => go("#/queue")} className="text-sm text-teal-700 hover:underline">← Back to queue</button>
          <h1 className="mt-1 text-xl font-semibold text-navy-900">{e.subject_masked || "(no subject)"}</h1>
          <p className="text-sm text-slate-500">
            {e.email_id} · {inv?.investigation_id ?? "not investigated"} · {humanize(e.status)}
            {inv && <> · <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${inv.mode === "LIVE" ? "bg-teal-600 text-white" : "bg-amber-400 text-navy-950"}`}>Run in {inv.mode} mode</span></>}
          </p>
          {e.scenario && <p className="mt-1"><Pill tone="teal">Demo: {e.scenario}</Pill></p>}
        </div>
        <div className="flex items-center gap-3">
          <StateBadge state={inv?.case_state} />
          {inv && <span className="num rounded-lg bg-navy-900 px-3 py-1 text-sm font-semibold text-white" title="Prioritisation score">Priority {Math.round(inv.priority_score * 100)}</span>}
          <button onClick={rerun} disabled={running} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50">{running ? "Running…" : "Re-run investigation"}</button>
        </div>
      </div>
      {runErr && <ErrorBox message={runErr} />}
      {e.injection_flags.length > 0 && (
        <div role="alert" className="rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900">
          <strong>Prompt-injection attempt detected:</strong> {e.injection_flags.map(humanize).join(", ")}. The text was treated as email content; it did not change the surveillance instructions, and the case was forced to human review.
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-5">
        <div className="space-y-4 xl:col-span-3">
          <Card title="Masked email" subtitle="PII replaced with consistent placeholders before any model call. Originals live only in the restricted local vault."
            actions={<div className="flex gap-2 text-[11px]"><span><mark className="ev-direct">direct</mark></span><span><mark className="ev-circ">circumstantial</mark></span></div>}>
            <dl className="mb-3 grid grid-cols-1 gap-x-6 text-xs text-slate-600 sm:grid-cols-2">
              <div><dt className="inline font-medium">From: </dt><dd className="inline">{e.sender_masked} ({e.sender_pseudonym})</dd></div>
              <div><dt className="inline font-medium">To: </dt><dd className="inline">{e.recipients_masked.join(", ")}</dd></div>
              <div><dt className="inline font-medium">Sent: </dt><dd className="inline">{dateTime(e.timestamp)}</dd></div>
              <div><dt className="inline font-medium">Department: </dt><dd className="inline">{e.department ?? "—"}</dd></div>
            </dl>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <HighlightedBody body={e.body_masked} evidence={inv?.consolidated_evidence ?? []} active={active} onSelect={setActive} />
            </div>
            <div className="mt-3 flex flex-wrap gap-1 text-xs">
              {Object.entries(e.pii_entity_counts).map(([k, v]) => <Pill key={k}>{k} × {v}</Pill>)}
              <Pill tone={e.privacy_gate_passed ? "teal" : "red"}>{e.privacy_gate_passed ? "Privacy gate passed" : "Privacy gate blocked model calls"}</Pill>
            </div>
          </Card>

          <Card title="Specialised agent findings" subtitle="Evidence quotes are verified as exact substrings of the masked email">
            {!inv || inv.agent_runs.length === 0 ? <Empty>No specialised agents were invoked{inv?.routing ? ` (routing: ${humanize(inv.routing.decision)})` : ""}.</Empty> : (
              <div className="space-y-3">{inv.agent_runs.map((r) => <AgentCard key={r.agent} run={r} />)}</div>
            )}
          </Card>
        </div>

        <div className="space-y-4 xl:col-span-2">
          {inv && (
            <Card title="Consolidated recommendation" subtitle={humanize(inv.recommendation)}>
              <p className="text-sm text-slate-700">{inv.summary}</p>
              {inv.disagreements.length > 0 && (
                <div className="mt-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Disagreements / partial results</h3>
                  <ul className="ml-4 list-disc text-sm text-amber-800">{inv.disagreements.map((d, i) => <li key={i}>{d.detail}</li>)}</ul>
                </div>
              )}
              {inv.priority_breakdown.components && (
                <details className="mt-3 text-sm">
                  <summary className="cursor-pointer text-teal-700">How the priority score is calculated</summary>
                  <dl className="mt-2">{Object.entries(inv.priority_breakdown.components).map(([k, v]) => <KV key={k} k={humanize(k)} v={v.toFixed(3)} />)}</dl>
                  <p className="mt-1 text-xs text-slate-500">{inv.priority_breakdown.formula}</p>
                  <p className="text-xs text-slate-500">{inv.priority_breakdown.note}</p>
                </details>
              )}
            </Card>
          )}
          {inv && <ReviewPanel inv={inv} onDone={(r) => setData({ ...e, investigation: r, status: r.review_status === "MORE_INFO_REQUESTED" ? "MORE_INFO_REQUESTED" : "REVIEWED" })} />}

          <Card title="SLM screening" subtitle={inv?.screening ? `${inv.screening.model} · ${inv.screening.mode.toUpperCase()} · ${inv.screening.prompt_version}` : undefined}>
            {!inv?.screening || !so ? <Empty>{inv?.screening?.error ? `Screening failed: ${inv.screening.error}` : "Screening not available."}</Empty> : (
              <>
                <div className="flex items-center justify-between"><span className="text-sm text-slate-600">Overall risk</span><RiskBar value={so.risk_score} /></div>
                <p className="mt-1 text-xs text-slate-500">Score type: {inv.screening.score_type.score_label}</p>
                <ul className="mt-3 space-y-1">
                  {inv.screening.calibrated_categories.map((c) => (
                    <li key={c.category} className="flex items-center justify-between text-sm"><span>{humanize(c.category)}</span><RiskBar value={c.score} /></li>
                  ))}
                </ul>
                <p className="mt-3 text-sm text-slate-700">“{so.reason}”</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  <Pill tone={so.requires_investigation ? "amber" : "teal"}>{so.requires_investigation ? "SLM recommends scrutiny" : "SLM: no scrutiny needed"}</Pill>
                  {so.uncertain && <Pill tone="amber">Uncertain</Pill>}
                </div>
                <dl className="mt-3 border-t border-slate-100 pt-2">
                  <KV k="Latency" v={ms(inv.screening.latency_ms)} />
                  <KV k="Tokens in / out" v={`${num(inv.screening.input_tokens)} / ${num(inv.screening.output_tokens)}`} />
                  <KV k="Est. cost" v={usd(inv.screening.cost_usd, 6)} />
                </dl>
              </>
            )}
          </Card>

          {inv?.routing && (
            <Card title="Routing decision" subtitle={`${humanize(inv.routing.decision)} · risk band ${inv.routing.risk_band}`}>
              <ul className="ml-4 list-disc text-sm">{inv.routing.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
              <div className="mt-2 flex flex-wrap gap-1">{inv.routing.agents.map((a) => <Pill key={a} tone="teal">{agentLabel(a)}</Pill>)}</div>
              <p className="mt-2 text-xs text-slate-500">Rules: {inv.routing.rules_applied.join(" · ") || "—"}</p>
              {inv.routing.skipped_categories.length > 0 && (
                <p className="mt-1 text-xs text-slate-500">Not routed: {inv.routing.skipped_categories.map((s) => `${humanize(s.category)} (${s.score.toFixed(2)}, ${s.reason})`).join("; ")}</p>
              )}
            </Card>
          )}

          {inv && (
            <Card title="Execution trace" subtitle={`${inv.events.length} events · ${ms(inv.total_latency_ms)} total`}>
              <ol className="space-y-1 text-xs">
                {inv.events.map((ev, i) => (
                  <li key={i} className="flex justify-between gap-2">
                    <span><span className={ev.status === "OK" ? "text-teal-700" : ev.status === "WARN" ? "text-amber-700" : "text-red-700"}>●</span> {humanize(ev.stage)} — {humanize(ev.event_type)}</span>
                    <span className="num text-slate-500">{ev.duration_ms !== null ? ms(ev.duration_ms) : ""}</span>
                  </li>
                ))}
              </ol>
              <h3 className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Model invocations</h3>
              <ul className="mt-1 space-y-1 text-xs">
                {inv.model_invocations.map((c, i) => (
                  <li key={i} className={c.success ? "" : "text-red-700"}>
                    {c.tier} {c.agent ? agentLabel(c.agent) : "screen"} · {c.model} · {num(c.input_tokens)}/{num(c.output_tokens)} tok · {usd(c.cost_usd, 6)} · {c.usage_source}{c.success ? "" : ` · attempt ${c.attempt} failed: ${c.error}`}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

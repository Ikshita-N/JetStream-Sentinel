import type { ReactNode } from "react";
import { STATUS_LABEL, type FlowStage } from "../lib/flow";
import { humanize } from "../lib/format";

const PILL: Record<string, string> = {
  pending: "bg-slate-100 text-slate-600", processing: "bg-sky-600 text-white", completed: "bg-emerald-600 text-white",
  escalated: "bg-amber-500 text-navy-950", awaiting: "bg-amber-500 text-navy-950", skipped: "bg-slate-200 text-slate-500", error: "bg-red-600 text-white",
};
const KB_TEST_TITLE: Record<string, string> = {
  CONFIDENTIAL_INFORMATION: "Confidential information present?", IS_PUBLIC: "Is it public?", BELONGS_TO_THIRD_PARTY: "Belongs to a third party?",
  RECIPIENT_AUTHORISED: "Recipient authorised?", DISCLOSES_SOLICITS_OR_ACTS: "Discloses, solicits use or acts on it?", HARD_NEGATIVE_APPLIES: "Hard negative applies?",
};
const KB_CONCERN: Record<string, (a: string) => boolean> = {
  CONFIDENTIAL_INFORMATION: (a) => a === "YES", IS_PUBLIC: (a) => a === "NO", BELONGS_TO_THIRD_PARTY: (a) => a === "YES",
  RECIPIENT_AUTHORISED: (a) => a === "NO", DISCLOSES_SOLICITS_OR_ACTS: (a) => a === "YES", HARD_NEGATIVE_APPLIES: (a) => a === "NO",
};
const NEEDS_LABELS: Record<string, string[]> = {
  pii: ["Recall of PII entities (missed identifiers) on an annotated corpus", "Over-masking rate"],
  screening: ["Precision / recall / F1", "False-negative rate", "Calibration of risk scores"],
  intent: ["Routing accuracy per category", "Confusion matrix across intents"],
  specialist: ["Precision / recall / F1 on the fraud class (KB 14.2)", "False-positive rate on hard negatives", "Recall on obvious vs subtle fraud", "CB category agreement (Appendix B)"],
  judge: ["Agreement with senior-investigator decisions", "Calibration of judgment confidence"],
  human: ["AI–human agreement rate across many reviews", "Override reasons analysis"],
};

export function Bar({ value, tone = "navy" }: { value: number; tone?: "navy" | "amber" | "red" | "teal" }) {
  const c = { navy: "bg-navy-700", amber: "bg-amber-500", red: "bg-red-500", teal: "bg-teal-500" }[tone];
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-28 overflow-hidden rounded bg-slate-200"><div className={`h-full ${c} transition-all duration-700`} style={{ width: `${Math.round(value * 100)}%` }} /></div>
      <span className="num text-xs font-semibold text-navy-900">{value.toFixed(2)}</span>
    </div>
  );
}

function Section({ title, children, tone }: { title: string; children: ReactNode; tone?: "ai" | "rule" }) {
  const head = tone === "ai" ? "text-violet-700" : tone === "rule" ? "text-teal-700" : "text-slate-500";
  const badge = tone === "ai" ? "AI model output" : tone === "rule" ? "Application decision rule" : null;
  return (
    <section className={`rounded-lg border p-3 ${tone === "ai" ? "border-violet-200 bg-violet-50/40" : tone === "rule" ? "border-teal-200 bg-teal-50/40" : "border-slate-200 bg-white"}`}>
      <h4 className={`mb-1.5 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wide ${head}`}>
        {title}{badge && <span className="rounded bg-white px-1.5 py-0.5 text-[9px] ring-1 ring-current">{badge}</span>}
      </h4>
      {children}
    </section>
  );
}

function Quote({ q, tag }: { q: string; tag?: string }) {
  return (
    <blockquote className="border-l-2 border-amber-400 bg-amber-50/60 px-2 py-1 text-xs italic text-slate-800">
      “{q}”{tag && <span className="ml-1 not-italic text-[10px] font-semibold text-amber-800">· {tag}</span>}
    </blockquote>
  );
}

function KVs({ obj }: { obj: Record<string, unknown> }) {
  const entries = Object.entries(obj).filter(([, v]) => v !== null && v !== undefined && typeof v !== "object");
  if (!entries.length) return <p className="text-xs text-slate-500">—</p>;
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-0.5 text-xs sm:grid-cols-2">
      {entries.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-2 border-b border-slate-100 py-0.5">
          <dt className="text-slate-500">{humanize(k)}</dt><dd className="num text-right font-medium text-navy-900">{String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function List({ items, empty = "None" }: { items?: string[]; empty?: string }) {
  if (!items?.length) return <p className="text-xs text-slate-500">{empty}</p>;
  return <ul className="ml-4 list-disc space-y-0.5 text-xs text-slate-700">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>;
}

export function MaskedText({ text }: { text: string }) {
  const parts = text.split(/(\[[A-Z_]+_\d{3}\])/g);
  return (
    <pre className="whitespace-pre-wrap break-words font-sans text-xs leading-relaxed text-slate-800">
      {parts.map((p, i) => /^\[[A-Z_]+_\d{3}\]$/.test(p)
        ? <span key={i} className="rounded bg-teal-100 px-1 font-mono text-[11px] font-semibold text-teal-800">{p}</span>
        : <span key={i}>{p}</span>)}
    </pre>
  );
}

export function OriginalText({ text, spans }: { text: string; spans: { start: number; end: number; entity_type: string }[] }) {
  const sorted = [...spans].filter((s) => s.end <= text.length).sort((a, b) => a.start - b.start);
  const out: ReactNode[] = [];
  let pos = 0;
  sorted.forEach((s, i) => {
    if (s.start < pos) return;
    out.push(<span key={`t${i}`}>{text.slice(pos, s.start)}</span>);
    out.push(<mark key={`m${i}`} title={s.entity_type} className="rounded bg-rose-100 px-0.5 text-rose-900 underline decoration-rose-400 decoration-2">{text.slice(s.start, s.end)}</mark>);
    pos = s.end;
  });
  out.push(<span key="end">{text.slice(pos)}</span>);
  return <pre className="whitespace-pre-wrap break-words font-sans text-xs leading-relaxed text-slate-800">{out}</pre>;
}

export function PiiComparison({ stage, original }: { stage: FlowStage; original: string }) {
  const out = stage.output as { masked?: { body: string }; spans?: { body: { start: number; end: number; entity_type: string }[] }; entity_counts?: Record<string, number> };
  if (!out.masked) return null;
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-rose-700">Original (stays on this machine)</p>
        <div className="max-h-72 overflow-auto rounded-lg border border-rose-200 bg-white p-3"><OriginalText text={original} spans={out.spans?.body ?? []} /></div>
      </div>
      <div>
        <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-teal-700">Masked (only version sent to AI agents)</p>
        <div className="max-h-72 overflow-auto rounded-lg border border-teal-200 bg-white p-3"><MaskedText text={out.masked.body} /></div>
      </div>
    </div>
  );
}

function StageSpecific({ stage, original }: { stage: FlowStage; original: string }) {
  const m = stage.model_output;
  const r = stage.decision_rule;
  switch (stage.stage) {
    case "pii": {
      const o = stage.output as Record<string, any>;
      return (
        <>
          <PiiComparison stage={stage} original={original} />
          <Section title="Entities masked">
            <div className="flex flex-wrap gap-1">
              {Object.entries(o.entity_counts ?? {}).map(([k, v]) => <span key={k} className="rounded bg-teal-50 px-1.5 py-0.5 text-[11px] font-medium text-teal-800 ring-1 ring-teal-200">{k} × {String(v)}</span>)}
              {!Object.keys(o.entity_counts ?? {}).length && <span className="text-xs text-slate-500">No identifiers detected</span>}
            </div>
            <p className="mt-2 text-xs text-slate-600">Recipient context passed to agents (computed before masking): {(o.recipient_context?.recipients ?? []).join("; ") || "no recipients given"}.</p>
            {o.injection_flags?.length > 0 && <p className="mt-1 text-xs font-medium text-red-700">Prompt-injection patterns detected: {o.injection_flags.map(humanize).join(", ")} — treated as content, never as instructions.</p>}
          </Section>
          {r && <Section title="Validation" tone="rule"><p className="text-xs">{r.explanation}</p><p className="mt-1 text-xs font-semibold">{stage.metrics.validation}</p></Section>}
        </>
      );
    }
    case "screening":
      return (
        <>
          {m && (
            <Section title="Screening result" tone="ai">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div><p className="text-[10px] uppercase text-slate-500">Risk level</p><p className={`text-lg font-bold ${m.risk_level === "HIGH" ? "text-red-600" : m.risk_level === "MEDIUM" ? "text-amber-600" : "text-emerald-600"}`}>{m.risk_level}</p></div>
                <div><p className="text-[10px] uppercase text-slate-500">Risk score</p><p className="num text-lg font-bold text-navy-900">{m.risk_score.toFixed(2)}</p></div>
                <div><p className="text-[10px] uppercase text-slate-500">Confidence</p><p className="num text-lg font-bold text-navy-900">{m.confidence.toFixed(2)}</p></div>
              </div>
              <p className="mt-2 text-xs text-slate-700">{m.explanation}</p>
              <div className="mt-2 space-y-1">{m.indicators?.map((x: any, i: number) => x.quote ? <Quote key={i} q={x.quote} tag={x.indicator} /> : <p key={i} className="text-xs">• {x.indicator}</p>)}</div>
              <p className="mt-2 text-[11px] text-slate-500">Model recommended: <strong>{m.recommended_decision}</strong></p>
            </Section>
          )}
          {r && (
            <Section title={`Decision: ${r.decision}`} tone="rule">
              <List items={r.reasons} />
              <p className="mt-1 text-[10px] text-slate-500">Rules: {r.rules?.join(", ")} · thresholds: dismiss only if risk ≤ {r.thresholds?.dismiss_max_risk} and confidence ≥ {r.thresholds?.dismiss_min_confidence}; deterministic signals ≥ {r.thresholds?.signal_override} force escalation.</p>
            </Section>
          )}
        </>
      );
    case "intent":
      return (
        <>
          {m && (
            <Section title="Intent identification" tone="ai">
              <div className="flex items-center justify-between"><span className="text-sm font-bold text-navy-900">{humanize(m.primary_intent)}</span><Bar value={m.confidence} /></div>
              {m.secondary_intents?.length > 0 && <p className="mt-1 text-[11px] text-slate-500">Secondary: {m.secondary_intents.map(humanize).join(", ")}</p>}
              <p className="mt-1 text-xs text-slate-700">{m.explanation}</p>
              <div className="mt-2 space-y-1">{m.evidence?.map((e: any, i: number) => <Quote key={i} q={e.quote} tag={e.reason} />)}</div>
            </Section>
          )}
          {r && (
            <Section title={`Routing: ${r.route === "MANUAL_TRIAGE" ? "Manual triage" : humanize(r.route)}`} tone="rule">
              <p className="text-xs">{r.explanation}</p>
              <p className="mt-1 text-[10px] text-slate-500">Available agents: {r.registry?.map(humanize).join(", ")} · planned: {r.planned?.map(humanize).join(", ")}</p>
            </Section>
          )}
        </>
      );
    case "specialist": {
      if (!m) return null;
      const kb = (stage.output as { kb?: { version: string; hn_codes: Record<string, string> } }).kb;
      const fraud = m.label === "fraud";
      const asModel = m.as_returned_by_model as Record<string, unknown> | undefined;
      const changed = asModel && (asModel.label !== m.label || asModel.category !== m.category || asModel.severity !== m.severity);
      return (
        <>
          <Section title="Knowledge-base classification" tone="ai">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-md px-2 py-1 text-sm font-bold ${fraud ? "bg-red-600 text-white" : "bg-emerald-600 text-white"}`}>
                {fraud ? "FRAUD — potential confidentiality breach" : "LEGITIMATE"}
              </span>
              {fraud && <span className="rounded-md bg-navy-900 px-2 py-1 text-xs font-semibold text-white">{m.category} · {m.category_name}</span>}
              {fraud && m.severity && <span className={`rounded px-1.5 py-0.5 text-[11px] font-bold uppercase ${m.severity === "critical" ? "bg-red-700 text-white" : m.severity === "high" ? "bg-orange-500 text-white" : "bg-amber-200 text-amber-900"}`}>{m.severity}</span>}
              <span className="flex items-center gap-1 text-xs">Confidence <Bar value={m.confidence} tone={fraud ? "red" : "teal"} /></span>
            </div>
            <p className="mt-2 text-xs text-slate-700">{m.rationale}</p>
            {kb && <p className="mt-1 text-[10px] text-slate-500">Knowledge base: Confidentiality Breach KB · {kb.version}</p>}
          </Section>
          <Section title="KB decision procedure (Section 7)" tone="ai">
            <div className="grid gap-1.5 sm:grid-cols-2">
              {(m.kb_tests ?? []).map((t: any) => {
                const concern = KB_CONCERN[t.test]?.(t.answer);
                return (
                  <div key={t.test} className={`rounded-md border p-2 ${t.answer === "UNKNOWN" ? "border-slate-300 bg-slate-50" : concern ? "border-amber-300 bg-amber-50" : "border-emerald-300 bg-emerald-50"}`}>
                    <div className="flex items-center justify-between gap-1"><p className="text-[11px] font-semibold text-navy-900">{KB_TEST_TITLE[t.test] ?? humanize(t.test)}</p><span className="text-[10px] font-bold">{t.answer}</span></div>
                    {t.finding && <p className="mt-0.5 text-[11px] text-slate-700">{t.finding}</p>}
                  </div>
                );
              })}
            </div>
          </Section>
          <Section title={`Red flags (${(m.red_flags ?? []).length}) — verified verbatim`} tone="ai">
            <div className="space-y-1">{m.red_flags?.length ? m.red_flags.map((f: any, i: number) => <Quote key={i} q={f.quote} tag={`${humanize(f.indicator || "unspecified")}${f.reason ? " — " + f.reason : ""}`} />) : <p className="text-xs text-slate-500">None.</p>}</div>
          </Section>
          <div className="grid gap-2 sm:grid-cols-2">
            <Section title="Mitigating / context (hard negatives)">
              {m.mitigating_or_context?.length ? (
                <ul className="space-y-1 text-xs">{m.mitigating_or_context.map((c: any, i: number) => (
                  <li key={i}>{c.hn_code && <span className="mr-1 rounded bg-emerald-100 px-1 font-bold text-emerald-800" title={kb?.hn_codes?.[c.hn_code]}>{c.hn_code}</span>}
                    {c.hn_code && kb?.hn_codes?.[c.hn_code] && <span className="font-medium">{kb.hn_codes[c.hn_code]}. </span>}{c.reason}{c.quote && <span className="italic text-slate-500"> “{c.quote}”</span>}</li>
                ))}</ul>
              ) : <p className="text-xs text-slate-500">None</p>}
            </Section>
            <Section title="Missing information"><List items={m.missing_information} /></Section>
          </div>
          {r && (
            <Section title={`KB rules applied in code · outcome ${humanize(m.recommended_outcome)}`} tone="rule">
              <List items={r.rules} />
              {r.notes?.length > 0 && <List items={r.notes} />}
              {changed && <p className="mt-1 text-[11px] text-amber-800">Model originally returned: {String(asModel!.label)} / {String(asModel!.category ?? "—")} / {String(asModel!.severity ?? "—")} (confidence {String(asModel!.confidence)}).</p>}
            </Section>
          )}
        </>
      );
    }
    case "judge":
      return m ? (
        <>
          <Section title={`Judgment: ${humanize(m.judgment)}`} tone="ai">
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="flex items-center gap-1">Confidence <Bar value={m.confidence} tone="teal" /></span>
              <span>Agreement with agent: <strong>{humanize(m.agreement_with_agent)}</strong></span>
            </div>
            <p className="mt-2 text-xs text-slate-700">{m.reasoning}</p>
            <p className="mt-1 text-xs"><strong>Next action:</strong> {m.recommended_next_action}</p>
          </Section>
          <Section title="Independent claim checks" tone="ai">
            <ul className="space-y-1">
              {m.claim_checks?.map((c: any, i: number) => (
                <li key={i} className="flex items-start gap-2 text-xs">
                  <span className={`mt-0.5 shrink-0 rounded px-1 text-[9px] font-bold ${c.verdict === "SUPPORTED" ? "bg-emerald-100 text-emerald-800" : c.verdict === "UNSUPPORTED" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>{humanize(c.verdict)}</span>
                  <span>{c.claim}{c.note && <span className="text-slate-500"> — {c.note}</span>}</span>
                </li>
              ))}
              {!m.claim_checks?.length && <li className="text-xs text-slate-500">No claims checked.</li>}
            </ul>
          </Section>
          <div className="grid gap-2 sm:grid-cols-3">
            <Section title="Unsupported assumptions"><List items={m.unsupported_assumptions} /></Section>
            <Section title="Alternative explanations"><List items={m.alternative_explanations} /></Section>
            <Section title="Uncertainties"><List items={m.uncertainties} /></Section>
          </div>
          {r && <Section title={r.human_review_required ? "Human review required" : "No human review required"} tone="rule"><p className="text-xs">Rules: {r.rules?.join(", ")}</p></Section>}
        </>
      ) : null;
    case "human":
    case "triage":
    case "dismissed": {
      const o = stage.output as { reason_for_escalation?: string; ai_recommendation?: string };
      if (!o.reason_for_escalation && !o.ai_recommendation) return null;
      return (
        <Section title="Why a human is needed" tone="rule">
          {o.ai_recommendation && <p className="text-xs">AI recommendation: <strong>{humanize(o.ai_recommendation)}</strong></p>}
          {o.reason_for_escalation && <p className="mt-1 text-xs text-slate-700">{o.reason_for_escalation}</p>}
          <p className="mt-1 text-[10px] text-slate-500">Record the decision in the Human-in-the-loop panel below the results.</p>
        </Section>
      );
    }
    default:
      return null;
  }
}

export function StageDetail({ stage, original }: { stage: FlowStage; original: string }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-base font-semibold text-navy-900">{stage.title}</h3>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${PILL[stage.status]}`}>{STATUS_LABEL[stage.status]}</span>
        {stage.duration_ms !== null && <span className="num text-xs text-slate-500">{stage.duration_ms.toFixed(0)} ms</span>}
      </div>
      <p className="text-sm text-slate-700">{stage.summary || (stage.status === "pending" ? "Waiting to run." : "")}</p>
      {stage.error && <p role="alert" className="rounded bg-red-50 px-2 py-1 text-xs text-red-800">Error: {stage.error}</p>}
      <StageSpecific stage={stage} original={original} />
      {stage.model && (
        <Section title="Model">
          <p className="text-xs text-slate-700">
            <strong>{stage.model.name}</strong> · {stage.model.tier} tier · {stage.model.prompt_version}
          </p>
          <p className="num text-[11px] text-slate-500">{stage.model.input_tokens} in / {stage.model.output_tokens} out tokens · {stage.model.attempts} attempt(s)</p>
          {stage.model.failed_attempts?.length > 0 && <List items={stage.model.failed_attempts.map((f: any) => `Attempt ${f.attempt}: ${f.error}`)} />}
        </Section>
      )}
      {stage.status !== "skipped" && stage.status !== "pending" && (
        <div className="grid gap-2 sm:grid-cols-2">
          <Section title="Measured in this run"><KVs obj={stage.metrics ?? {}} /></Section>
          <Section title="Needs a labelled dataset">
            <List items={NEEDS_LABELS[stage.stage]} empty="—" />
            <p className="mt-1 text-[10px] text-slate-500">Not computable from a single email; see the Evaluation page for batch metrics.</p>
          </Section>
        </div>
      )}
      <details className="text-xs">
        <summary className="cursor-pointer text-teal-700">Stage input, timestamps and raw JSON</summary>
        <p className="mt-1 text-slate-500">Started {stage.started_at ?? "—"} · finished {stage.finished_at ?? "—"}</p>
        <pre className="mt-1 max-h-64 overflow-auto rounded bg-navy-950 p-2 text-[10px] text-teal-100">{JSON.stringify({ input: stage.input_summary, model_output: stage.model_output, decision_rule: stage.decision_rule }, null, 2)}</pre>
      </details>
    </div>
  );
}

import { useEffect, useState } from "react";
import { api, type EmailFilters } from "../api";
import { Empty, ErrorBox, Pill, RiskBar, SeverityBadge, Spinner, StateBadge } from "../components/ui";
import { agentLabel, dateTime, humanize } from "../lib/format";
import { useApi } from "../lib/useApi";

const CATEGORIES = ["INSIDER_TRADING", "MARKET_MANIPULATION", "FRAUD", "CONFIDENTIALITY_BREACH", "CONTROL_EVASION", "BRIBERY_CONFLICT_OF_INTEREST", "OFF_CHANNEL_COMMUNICATION", "OTHER"];
const STATES = ["HIGH_PRIORITY_REVIEW", "POTENTIAL_POLICY_VIOLATION", "NEEDS_CONTEXT", "INSUFFICIENT_EVIDENCE", "NO_IMMEDIATE_CONCERN"];
const STATUSES = ["AWAITING_REVIEW", "RETAINED_LOW_RISK", "QA_SAMPLE", "CLOSED_NO_CONCERN", "REVIEWED", "MORE_INFO_REQUESTED", "FAILED", "MASKED"];
const REVIEW = ["PENDING_REVIEW", "CONFIRMED_CONCERN", "DISMISSED", "MORE_INFO_REQUESTED", "NOT_REQUIRED"];

function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-navy-900">
        <option value="">All</option>
        {options.map((o) => <option key={o} value={o}>{humanize(o)}</option>)}
      </select>
    </label>
  );
}

export function Queue({ go, initial }: { go: (hash: string) => void; initial: Record<string, string> }) {
  const [f, setF] = useState<Required<Pick<EmailFilters, "sort">> & Record<string, string>>({
    q: "", category: "", severity: "", status: "", case_state: "", review_status: "", min_risk: "0", ...initial, sort: (initial.sort as "priority") || "priority",
  });
  const [debounced, setDebounced] = useState(f);
  useEffect(() => { const t = setTimeout(() => setDebounced(f), 250); return () => clearTimeout(t); }, [f]);
  const { data, error, loading, reload } = useApi(
    () => api.emails({ ...debounced, min_risk: Number(debounced.min_risk) || 0 } as EmailFilters),
    [JSON.stringify(debounced)],
  );
  const set = (k: string) => (v: string) => setF((p) => ({ ...p, [k]: v }));

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-navy-900">Investigation queue</h1>
        <p className="text-sm text-slate-500">Masked content only. Sorted by transparent prioritisation score; open a case to see evidence and record a decision.</p>
      </div>
      <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm md:grid-cols-4 lg:grid-cols-8">
        <label className="col-span-2 flex flex-col gap-1 text-xs font-medium text-slate-600">
          Search
          <input value={f.q} onChange={(e) => set("q")(e.target.value)} placeholder="Subject, ID, department, EMP-…" className="rounded-md border border-slate-300 px-2 py-1.5 text-sm" />
        </label>
        <Select label="Category" value={f.category} onChange={set("category")} options={CATEGORIES} />
        <Select label="Severity" value={f.severity} onChange={set("severity")} options={["HIGH", "MEDIUM", "LOW", "NONE"]} />
        <Select label="Case state" value={f.case_state} onChange={set("case_state")} options={STATES} />
        <Select label="Processing status" value={f.status} onChange={set("status")} options={STATUSES} />
        <Select label="Review" value={f.review_status} onChange={set("review_status")} options={REVIEW} />
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Min risk: <span className="num">{Number(f.min_risk).toFixed(2)}</span>
          <input type="range" min={0} max={1} step={0.05} value={f.min_risk} onChange={(e) => set("min_risk")(e.target.value)} aria-label="Minimum risk score" className="accent-teal-600" />
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Sort by
          <select value={f.sort} onChange={(e) => set("sort")(e.target.value)} className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm">
            <option value="priority">Priority</option><option value="risk">Risk score</option><option value="timestamp">Newest</option>
          </select>
        </label>
      </div>

      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data ? <Spinner label="Loading queue" /> : data && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2 text-xs text-slate-500">
            <span aria-live="polite">{data.total} email(s){loading ? " · updating…" : ""}</span>
          </div>
          {data.items.length === 0 ? <Empty>No emails match these filters.</Empty> : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th scope="col" className="px-4 py-2">Priority</th>
                    <th scope="col" className="px-4 py-2">Email</th>
                    <th scope="col" className="px-4 py-2">Risk (SLM)</th>
                    <th scope="col" className="px-4 py-2">Categories / agents</th>
                    <th scope="col" className="px-4 py-2">Case state</th>
                    <th scope="col" className="px-4 py-2">Severity</th>
                    <th scope="col" className="px-4 py-2">Review</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((e) => (
                    <tr key={e.email_id} className="cursor-pointer hover:bg-teal-50/40" onClick={() => go(`#/case/${e.email_id}`)}>
                      <td className="num px-4 py-2 font-semibold text-navy-900">{e.priority_score === null ? "—" : Math.round(e.priority_score * 100)}</td>
                      <td className="max-w-xs px-4 py-2">
                        <a href={`#/case/${e.email_id}`} className="block truncate font-medium text-navy-800 hover:underline" onClick={(ev) => ev.stopPropagation()}>{e.subject_masked || "(no subject)"}</a>
                        <span className="text-xs text-slate-500">{e.email_id} · {e.sender_pseudonym} · {e.department ?? "—"} · {dateTime(e.timestamp)}</span>
                        {e.injection_flags.length > 0 && <div className="mt-1"><Pill tone="red">Prompt-injection pattern</Pill></div>}
                      </td>
                      <td className="px-4 py-2"><RiskBar value={e.risk_score} /></td>
                      <td className="px-4 py-2">
                        <div className="flex max-w-[16rem] flex-wrap gap-1">
                          {e.categories.map((c) => <Pill key={c} tone="amber">{humanize(c)}</Pill>)}
                          {e.agents_invoked.map((a) => <Pill key={a} tone="teal">{agentLabel(a)}</Pill>)}
                          {!e.categories.length && !e.agents_invoked.length && <span className="text-xs text-slate-400">—</span>}
                        </div>
                      </td>
                      <td className="px-4 py-2"><StateBadge state={e.case_state} /></td>
                      <td className="px-4 py-2"><SeverityBadge severity={e.max_severity} /></td>
                      <td className="px-4 py-2 text-xs text-slate-600">{humanize(e.review_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
      <p className="text-xs text-slate-500">Priority = weighted severity, agent indicator confidence, SLM risk and agent agreement (×100). Risk scores are uncalibrated model scores unless a validated calibrator is configured.</p>
    </div>
  );
}

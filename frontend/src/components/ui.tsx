import { useState, type ReactNode } from "react";
import { session } from "../api";
import { humanize } from "../lib/format";

export function Card({ title, subtitle, children, actions, className = "" }: { title?: ReactNode; subtitle?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <div>
            {title && <h2 className="text-sm font-semibold text-navy-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, tone = "default" }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "default" | "teal" | "amber" | "red" }) {
  const toneCls = { default: "text-navy-900", teal: "text-teal-700", amber: "text-amber-700", red: "text-red-700" }[tone];
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`num mt-1 text-2xl font-semibold ${toneCls}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const STATE_STYLE: Record<string, string> = {
  HIGH_PRIORITY_REVIEW: "bg-red-100 text-red-800 ring-red-300",
  POTENTIAL_POLICY_VIOLATION: "bg-orange-100 text-orange-800 ring-orange-300",
  NEEDS_CONTEXT: "bg-amber-100 text-amber-800 ring-amber-300",
  INSUFFICIENT_EVIDENCE: "bg-slate-200 text-slate-700 ring-slate-300",
  NO_IMMEDIATE_CONCERN: "bg-emerald-100 text-emerald-800 ring-emerald-300",
};

export function StateBadge({ state }: { state: string | null | undefined }) {
  const cls = state ? STATE_STYLE[state] ?? "bg-slate-100 text-slate-700 ring-slate-300" : "bg-slate-100 text-slate-500 ring-slate-200";
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${cls}`}>{state ? humanize(state) : "Not processed"}</span>;
}

const SEV_STYLE: Record<string, string> = {
  HIGH: "bg-red-600 text-white", MEDIUM: "bg-amber-500 text-white", LOW: "bg-sky-100 text-sky-800", NONE: "bg-slate-100 text-slate-500",
};

export function SeverityBadge({ severity }: { severity: string | null | undefined }) {
  const s = severity ?? "NONE";
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-[11px] font-semibold ${SEV_STYLE[s] ?? SEV_STYLE.NONE}`}>{s === "NONE" ? "No severity" : s}</span>;
}

export function Pill({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "teal" | "navy" | "red" | "amber" }) {
  const cls = {
    slate: "bg-slate-100 text-slate-700", teal: "bg-teal-50 text-teal-800 ring-1 ring-teal-200", navy: "bg-navy-800 text-white",
    red: "bg-red-50 text-red-700 ring-1 ring-red-200", amber: "bg-amber-50 text-amber-800 ring-1 ring-amber-200",
  }[tone];
  return <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-medium ${cls}`}>{children}</span>;
}

export function RiskBar({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) return <span className="text-xs text-slate-400">—</span>;
  const color = value >= 0.7 ? "bg-red-500" : value >= 0.35 ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div className="flex items-center gap-2" aria-label={`Risk score ${value.toFixed(2)}`}>
      <div className="h-1.5 w-16 overflow-hidden rounded bg-slate-200"><div className={`h-full ${color}`} style={{ width: `${Math.round(value * 100)}%` }} /></div>
      <span className="num text-xs text-slate-700">{value.toFixed(2)}</span>
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-teal-500 border-t-transparent" />
      {label}…
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      <span>{message}</span>
      {onRetry && <button onClick={onRetry} className="rounded border border-red-300 bg-white px-3 py-1 text-xs font-medium hover:bg-red-100">Retry</button>}
    </div>
  );
}

export function ModeBanner({ mode }: { mode: "MOCK" | "LIVE" | null }) {
  if (!mode) return null;
  if (mode === "MOCK")
    return (
      <div role="note" className="flex items-center gap-2 bg-amber-400 px-4 py-1.5 text-xs font-semibold text-navy-950">
        <span className="rounded bg-navy-950 px-1.5 py-0.5 text-[10px] tracking-wider text-amber-300">MOCK MODE</span>
        Simulated, deterministic model responses — no language model is being called. Synthetic data only.
      </div>
    );
  return (
    <div role="note" className="flex items-center gap-2 bg-teal-600 px-4 py-1.5 text-xs font-semibold text-white">
      <span className="rounded bg-navy-950 px-1.5 py-0.5 text-[10px] tracking-wider text-teal-300">LIVE MODE</span>
      Configured models are invoked for real. Failures are shown, never replaced with simulated output. Synthetic data only.
    </div>
  );
}

export function KV({ k, v }: { k: ReactNode; v: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1 text-sm">
      <dt className="text-slate-500">{k}</dt>
      <dd className="num text-right font-medium text-navy-900">{v}</dd>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-500">{children}</p>;
}

export function ReviewerField() {
  const [name, setName] = useState(session.reviewer);
  return (
    <label className="block text-xs font-medium text-slate-600">Reviewer name
      <input value={name} maxLength={64} onChange={(e) => { setName(e.target.value); session.setReviewer(e.target.value); }}
        className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" />
    </label>
  );
}

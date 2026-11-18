import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Card, ErrorBox, KV, Spinner, Stat } from "../components/ui";
import { agentLabel, num, pct, usd } from "../lib/format";
import { useApi } from "../lib/useApi";

export function Costs() {
  const { data: c, error, loading, reload } = useApi(api.costs);
  if (loading && !c) return <Spinner label="Loading cost analysis" />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!c) return null;
  const o = c.optimized, b = c.baseline;
  const compare = [
    { name: "A: LLM-only (hypothetical)", SLM: 0, LLM: b.total_cost_usd },
    { name: "B: SLM + selective agents", SLM: o.slm.cost_usd, LLM: o.llm_agents.cost_usd },
  ];
  const calls = [
    { name: "A: LLM-only", "SLM calls": 0, "LLM calls": b.llm_invocations },
    { name: "B: Optimised", "SLM calls": o.slm.invocations, "LLM calls": o.llm_agents.invocations },
  ];
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-navy-900">Cost optimisation</h1>
        <p className="text-sm text-slate-500">Architecture A sends every email to a large LLM. Architecture B screens every email with a small model and invokes specialised agents only where routing requires.</p>
      </div>
      <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
        <strong>Basis:</strong> Architecture B figure is <em>{o.cost_basis}</em>. Architecture A is a <em>hypothetical estimate</em> — no baseline calls were made. {c.comparison.caveat}
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Optimised cost (B)" value={usd(o.total_cost_usd)} hint={`${usd(o.cost_per_email_usd, 6)} per email`} tone="teal" />
        <Stat label="Baseline estimate (A)" value={usd(b.total_cost_usd)} hint={`${usd(b.cost_per_email_usd, 6)} per email`} />
        <Stat label="Estimated reduction" value={pct(c.comparison.cost_reduction_pct)} hint={c.comparison.formula} tone="teal" />
        <Stat label="Emails bypassing LLM" value={pct(c.comparison.bypass_pct)} hint={`${num(c.comparison.emails_bypassing_llm)} of ${num(o.emails)} · ${num(c.comparison.llm_invocations_avoided)} LLM calls avoided`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Total cost by architecture (USD)">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={compare}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={11} />
                <YAxis fontSize={11} tickFormatter={(v: number) => `$${v.toFixed(2)}`} />
                <Tooltip formatter={(v: number) => usd(v, 6)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="SLM" stackId="a" fill="#14b8a6" name="SLM screening" />
                <Bar dataKey="LLM" stackId="a" fill="#172b57" name="Large LLM" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Model invocations">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={calls}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={11} />
                <YAxis fontSize={11} allowDecimals={false} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="SLM calls" fill="#14b8a6" />
                <Bar dataKey="LLM calls" fill="#172b57" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Stage: SLM screening" subtitle={o.slm.models.join(", ")}>
          <dl>
            <KV k="Invocations (failed attempts)" v={`${num(o.slm.invocations)} (${o.slm.failed_attempts})`} />
            <KV k="Input tokens" v={num(o.slm.input_tokens)} />
            <KV k="Output tokens" v={num(o.slm.output_tokens)} />
            <KV k="Cost" v={usd(o.slm.cost_usd, 6)} />
            <KV k="Avg latency" v={o.slm.avg_latency_ms === null ? "—" : `${o.slm.avg_latency_ms} ms`} />
            <KV k="Usage source" v={Object.entries(o.slm.usage_sources).map(([k, v]) => `${k}: ${v}`).join(", ") || "—"} />
          </dl>
        </Card>
        <Card title="Stage: specialised LLM agents" subtitle={o.llm_agents.models.join(", ") || "none invoked"}>
          <dl>
            <KV k="Invocations (failed attempts)" v={`${num(o.llm_agents.invocations)} (${o.llm_agents.failed_attempts})`} />
            <KV k="Input tokens" v={num(o.llm_agents.input_tokens)} />
            <KV k="Output tokens" v={num(o.llm_agents.output_tokens)} />
            <KV k="Cost" v={usd(o.llm_agents.cost_usd, 6)} />
            <KV k="Avg latency" v={o.llm_agents.avg_latency_ms === null ? "—" : `${o.llm_agents.avg_latency_ms} ms`} />
          </dl>
          <h3 className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Per agent</h3>
          <ul className="text-sm">{Object.entries(o.per_agent).map(([a, v]) => <li key={a} className="flex justify-between"><span>{agentLabel(a)}</span><span className="num">{v.invocations} · {usd(v.cost_usd, 5)}</span></li>)}</ul>
        </Card>
        <Card title="Baseline assumptions (A)" subtitle="Hypothetical — edit via environment variables">
          <dl>
            <KV k="Emails" v={num(b.emails)} />
            <KV k="Prompt overhead tokens / email" v={num(b.assumptions.prompt_overhead_tokens)} />
            <KV k="Output tokens / email" v={num(b.assumptions.output_tokens_per_email)} />
            <KV k="Total input tokens (est.)" v={num(b.input_tokens)} />
            <KV k="Total output tokens (est.)" v={num(b.output_tokens)} />
          </dl>
          <h3 className="mt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Configured pricing (USD / 1M tokens)</h3>
          <dl>
            <KV k={`SLM ${c.pricing.slm.model}`} v={`${c.pricing.slm.input_per_m} in / ${c.pricing.slm.output_per_m} out`} />
            <KV k={`LLM ${c.pricing.llm.model}`} v={`${c.pricing.llm.input_per_m} in / ${c.pricing.llm.output_per_m} out`} />
          </dl>
          <p className="mt-2 text-xs text-slate-500">{c.pricing.note} All-time incl. re-runs: {num(c.all_time_including_reruns.invocations)} invocations, {usd(c.all_time_including_reruns.cost_usd)}.</p>
        </Card>
      </div>
    </div>
  );
}

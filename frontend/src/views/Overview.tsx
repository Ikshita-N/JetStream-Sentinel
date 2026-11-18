import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Card, ErrorBox, Spinner, Stat } from "../components/ui";
import { humanize, ms, num, pct, usd } from "../lib/format";
import { useApi } from "../lib/useApi";

const STATE_COLORS: Record<string, string> = {
  HIGH_PRIORITY_REVIEW: "#dc2626", POTENTIAL_POLICY_VIOLATION: "#ea580c", NEEDS_CONTEXT: "#d97706",
  INSUFFICIENT_EVIDENCE: "#64748b", NO_IMMEDIATE_CONCERN: "#0d9488",
};
const ROUTE_COLORS: Record<string, string> = { RETAIN_LOW_RISK: "#0d9488", QA_SAMPLE: "#5eead4", INVESTIGATE: "#172b57", HUMAN_REVIEW: "#d97706" };

export function Overview({ go }: { go: (hash: string) => void }) {
  const { data: m, error, loading, reload } = useApi(api.metrics);
  if (loading && !m) return <Spinner label="Loading metrics" />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!m) return null;
  const states = Object.entries(m.case_states).map(([k, v]) => ({ name: humanize(k), key: k, value: v }));
  const routes = Object.entries(m.routing_decisions).map(([k, v]) => ({ name: humanize(k), key: k, value: v }));
  const cats = Object.entries(m.category_distribution).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ name: humanize(k), value: v }));
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-navy-900">Executive overview</h1>
          <p className="text-sm text-slate-500">All figures computed live from stored pipeline records ({m.mode === "MOCK" ? "simulated model responses" : "live model responses"}).</p>
        </div>
        <button onClick={reload} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">Refresh</button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Emails processed" value={num(m.processed)} hint={`${num(m.total_emails)} ingested · ${num(m.pii_entities_masked)} PII entities masked`} />
        <Stat label="Filtered by SLM" value={num(m.filtered_by_slm)} hint={`${pct(m.bypass_pct)} retained without LLM · ${m.qa_sampled} QA-sampled`} tone="teal" />
        <Stat label="Escalated to agents" value={num(m.escalated_to_agents)} hint={`+${m.routed_to_human_review_only} direct to human review`} />
        <Stat label="Potential policy violations" value={num(m.potential_policy_violations)} hint={`${m.high_priority} high priority · leads, not determinations`} tone="red" />
        <button onClick={() => go("#/queue?review_status=PENDING_REVIEW")} className="text-left">
          <Stat label="Awaiting human review" value={num(m.awaiting_review)} hint={`${m.reviewed} reviewed · open queue →`} tone="amber" />
        </button>
        <Stat label="Avg processing latency" value={ms(m.avg_processing_latency_ms)} hint="end-to-end per email" />
        <Stat label="Estimated model cost" value={usd(m.estimated_cost_usd)} hint={m.mode === "MOCK" ? "simulated estimate, no real spend" : "API-reported usage × configured price"} />
        <button onClick={() => go("#/costs")} className="text-left">
          <Stat label="Est. saving vs LLM-only" value={pct(m.cost_reduction_pct)} hint={`baseline ${usd(m.baseline_cost_usd)} is hypothetical →`} tone="teal" />
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Case states" subtitle="Latest investigation per email">
          <div className="h-64">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={states} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85} paddingAngle={2}>
                  {states.map((s) => <Cell key={s.key} fill={STATE_COLORS[s.key] ?? "#94a3b8"} />)}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Routing decisions" subtitle="Deterministic router output">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={routes} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" allowDecimals={false} fontSize={11} />
                <YAxis type="category" dataKey="name" width={110} fontSize={11} />
                <Tooltip />
                <Bar dataKey="value" name="Emails">{routes.map((r) => <Cell key={r.key} fill={ROUTE_COLORS[r.key] ?? "#64748b"} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Suspected categories" subtitle="On cases with concerns or above-threshold screening">
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={cats} layout="vertical" margin={{ left: 30 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" allowDecimals={false} fontSize={11} />
                <YAxis type="category" dataKey="name" width={140} fontSize={10} />
                <Tooltip />
                <Bar dataKey="value" name="Cases" fill="#14b8a6" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="SLM risk score distribution" subtitle="Uncalibrated model scores, not probabilities">
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={m.risk_histogram}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="bucket" fontSize={10} />
                <YAxis allowDecimals={false} fontSize={11} />
                <Tooltip />
                <Bar dataKey="count" name="Emails" fill="#22396d" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Daily volume" subtitle="By email timestamp (UTC)">
          <div className="h-56">
            <ResponsiveContainer>
              <LineChart data={m.daily_volume}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" fontSize={10} tickFormatter={(d: string) => d.slice(5)} />
                <YAxis allowDecimals={false} fontSize={11} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line dataKey="processed" stroke="#22396d" strokeWidth={2} dot={false} name="Processed" />
                <Line dataKey="escalated" stroke="#d97706" strokeWidth={2} dot={false} name="Escalated" />
                <Line dataKey="concerns" stroke="#dc2626" strokeWidth={2} dot={false} name="Potential violations" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      {(m.failed_investigations > 0 || m.partial_investigations > 0 || m.pending_processing > 0) && (
        <p className="text-sm text-amber-700">
          {m.pending_processing} email(s) not yet processed · {m.failed_investigations} failed · {m.partial_investigations} partial investigations (see Pipeline view).
        </p>
      )}
    </div>
  );
}

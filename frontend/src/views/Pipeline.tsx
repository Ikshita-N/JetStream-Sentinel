import { useState } from "react";
import { api } from "../api";
import { Card, Empty, ErrorBox, KV, Pill, Spinner } from "../components/ui";
import { agentLabel, dateTime, humanize, ms, num } from "../lib/format";
import { useApi } from "../lib/useApi";

const STAGES = [
  { key: "INGESTION", title: "Email ingestion", desc: "CSV / JSON / single / batch / seed" },
  { key: "PII_MASKING", title: "PII masking", desc: "Regex + checksum + heuristics (Presidio optional), privacy gate" },
  { key: "SLM_SCREENING", title: "SLM screening", desc: "Small model, multi-label, uncalibrated scores" },
  { key: "ROUTING", title: "Risk-based routing", desc: "Deterministic thresholds & category→agent map" },
  { key: "AGENT_INVESTIGATION", title: "Specialised agents", desc: "Concurrent, retries, evidence validation" },
  { key: "AGGREGATION", title: "Aggregation", desc: "Case state, priority, disagreements" },
  { key: "HUMAN_REVIEW", title: "Human review", desc: "Confirm / dismiss / request info" },
];

export function Pipeline() {
  const info = useApi(api.systemInfo);
  const metrics = useApi(api.metrics);
  const [stage, setStage] = useState("");
  const [status, setStatus] = useState("");
  const events = useApi(() => api.events({ stage, status, limit: 300 }), [stage, status]);
  if (info.loading && !info.data) return <Spinner label="Loading architecture" />;
  if (info.error) return <ErrorBox message={info.error} onRetry={info.reload} />;
  const si = info.data!;
  const lat = metrics.data?.avg_stage_latency_ms ?? {};
  const counts = events.data?.status_counts ?? {};
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-navy-900">Architecture &amp; observability</h1>
        <p className="text-sm text-slate-500">{si.mode_note}</p>
      </div>

      <Card title="Pipeline stages" subtitle="Average measured duration per stage across all recorded events">
        <ol className="grid gap-2 md:grid-cols-4 xl:grid-cols-7">
          {STAGES.map((s, i) => (
            <li key={s.key}>
              <button onClick={() => setStage(stage === s.key ? "" : s.key)}
                className={`h-full w-full rounded-lg border p-3 text-left transition ${stage === s.key ? "border-teal-500 bg-teal-50" : "border-slate-200 bg-white hover:border-teal-300"}`}>
                <span className="text-[10px] font-semibold text-teal-700">STAGE {i + 1}</span>
                <span className="block text-sm font-semibold text-navy-900">{s.title}</span>
                <span className="block text-xs text-slate-500">{s.desc}</span>
                <span className="num mt-1 block text-xs font-medium text-navy-700">{lat[s.key] !== undefined ? `avg ${ms(lat[s.key])}` : "—"}</span>
              </button>
            </li>
          ))}
        </ol>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Models" subtitle={`Mode: ${si.mode}`}>
          <dl>
            <KV k="SLM in use" v={`${si.slm.model} (${si.slm.provider})`} />
            <KV k="SLM configured for LIVE" v={si.slm.configured_live_model} />
            <KV k="LLM in use" v={`${si.llm.model} (${si.llm.provider})`} />
            <KV k="LLM configured for LIVE" v={si.llm.configured_live_model} />
            <KV k="Credentials set" v={`SLM ${si.credentials.slm_key_set ? "yes" : "no"} · LLM ${si.credentials.llm_key_set ? "yes" : "no"}`} />
            <KV k="Score calibration" v={si.calibration.calibrated ? si.calibration.name : "none (uncalibrated)"} />
            <KV k="PII engine" v={si.pii.presidio} />
          </dl>
        </Card>
        <Card title="Routing configuration">
          <dl>
            <KV k="High-risk threshold" v={si.thresholds.high} />
            <KV k="Medium-risk threshold" v={si.thresholds.medium} />
            <KV k="Category route threshold" v={si.thresholds.category} />
            <KV k="Uncertain band" v={si.thresholds.uncertain_band.join(" – ")} />
            <KV k="QA sample rate (low risk)" v={`${Math.round(si.thresholds.qa_sample_rate * 100)}%`} />
          </dl>
          <ul className="mt-3 space-y-0.5 text-xs">{Object.entries(si.routing_table).map(([c, a]) => <li key={c}>{humanize(c)} → <span className="font-medium">{agentLabel(a)}</span></li>)}</ul>
        </Card>
        <Card title="Investigation agents" subtitle="Each cites only synthetic criteria IDs">
          <ul className="space-y-2 text-sm">
            {si.agents.map((a) => (
              <li key={a.name}><span className="font-medium text-navy-900">{agentLabel(a.name)}</span> <span className="text-xs text-slate-500">({a.prompt_version})</span><br /><span className="text-xs text-slate-600">{a.mission}</span></li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Pipeline event log" subtitle="Timestamped audit events. Details contain IDs, counts and timings — never raw email content."
        actions={
          <div className="flex items-center gap-2 text-xs">
            {Object.entries(counts).map(([k, v]) => <Pill key={k} tone={k === "OK" ? "teal" : k === "ERROR" ? "red" : "amber"}>{k} {num(v)}</Pill>)}
            <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)} className="rounded border border-slate-300 px-1 py-0.5">
              <option value="">All statuses</option><option>OK</option><option>WARN</option><option>RETRY</option><option>ERROR</option>
            </select>
          </div>}>
        {events.error ? <ErrorBox message={events.error} onRetry={events.reload} /> : events.loading && !events.data ? <Spinner /> : !events.data?.items.length ? <Empty>No events for this filter (failures and retries appear here when they occur).</Empty> : (
          <div className="max-h-[28rem] overflow-auto">
            <table className="min-w-full text-xs">
              <thead className="sticky top-0 bg-slate-50 text-left uppercase text-slate-500">
                <tr><th className="px-2 py-1">Time</th><th className="px-2 py-1">Stage</th><th className="px-2 py-1">Event</th><th className="px-2 py-1">Status</th><th className="px-2 py-1">Email / Investigation</th><th className="px-2 py-1">Duration</th><th className="px-2 py-1">Detail</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap px-2 py-1 text-slate-500">{dateTime(e.timestamp)}</td>
                    <td className="px-2 py-1">{humanize(e.stage)}</td>
                    <td className="px-2 py-1">{humanize(e.event_type)}</td>
                    <td className={`px-2 py-1 font-semibold ${e.status === "OK" ? "text-teal-700" : e.status === "ERROR" ? "text-red-700" : "text-amber-700"}`}>{e.status}</td>
                    <td className="px-2 py-1">{e.email_id && <a className="text-teal-700 hover:underline" href={`#/case/${e.email_id}`}>{e.email_id}</a>}<br /><span className="text-slate-400">{e.investigation_id}</span></td>
                    <td className="num px-2 py-1">{e.duration_ms !== null ? ms(e.duration_ms) : ""}</td>
                    <td className="max-w-md truncate px-2 py-1 font-mono text-[10px] text-slate-600" title={JSON.stringify(e.detail)}>{JSON.stringify(e.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

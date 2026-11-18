import { api } from "../api";
import { Card, Empty, ErrorBox, KV, Spinner } from "../components/ui";
import { humanize, ms, usd } from "../lib/format";
import { useApi } from "../lib/useApi";
import type { BinaryMetrics } from "../types";

const f = (v: number | null) => (v === null ? "—" : v.toFixed(3));

function Confusion({ m, title }: { m: BinaryMetrics; title: string }) {
  const c = m.confusion_matrix;
  const cell = "num rounded-md p-3 text-center text-lg font-semibold";
  return (
    <Card title={title} subtitle={m.definition}>
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <table className="w-full text-sm" aria-label={`${title} confusion matrix`}>
            <thead><tr><th /><th className="pb-1 text-xs text-slate-500">Truth +</th><th className="pb-1 text-xs text-slate-500">Truth −</th></tr></thead>
            <tbody>
              <tr><th className="pr-2 text-right text-xs text-slate-500">Pred +</th><td className="p-1"><div className={`${cell} bg-teal-100 text-teal-900`}>{c.tp}<span className="block text-[10px] font-normal">TP</span></div></td><td className="p-1"><div className={`${cell} bg-amber-100 text-amber-900`}>{c.fp}<span className="block text-[10px] font-normal">FP</span></div></td></tr>
              <tr><th className="pr-2 text-right text-xs text-slate-500">Pred −</th><td className="p-1"><div className={`${cell} bg-red-100 text-red-900`}>{c.fn}<span className="block text-[10px] font-normal">FN</span></div></td><td className="p-1"><div className={`${cell} bg-slate-100 text-slate-800`}>{c.tn}<span className="block text-[10px] font-normal">TN</span></div></td></tr>
            </tbody>
          </table>
        </div>
        <dl>
          <KV k="Precision" v={f(m.precision)} />
          <KV k="Recall" v={f(m.recall)} />
          <KV k="F1" v={f(m.f1)} />
          <KV k="False-negative rate" v={f(m.false_negative_rate)} />
          <KV k="False-positive rate" v={f(m.false_positive_rate)} />
          <KV k="Predicted-positive rate" v={f(m.predicted_positive_rate)} />
        </dl>
      </div>
      {m.false_negative_ids.length > 0 && (
        <p className="mt-3 text-xs text-slate-600">Missed (false negatives): {m.false_negative_ids.map((id) => <a key={id} href={`#/case/${id}`} className="mr-1 text-teal-700 hover:underline">{id}</a>)}</p>
      )}
    </Card>
  );
}

export function Evaluation() {
  const { data, error, loading, reload } = useApi(api.evaluation);
  if (loading && !data) return <Spinner label="Computing evaluation" />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return null;
  if (!data.available) return <Empty>{data.reason}</Empty>;
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-navy-900">Evaluation on synthetic labels</h1>
        <p className="text-sm text-slate-500">{data.n} labelled emails · {Object.entries(data.label_distribution).map(([k, v]) => `${humanize(k)} ${v}`).join(" · ")}</p>
      </div>
      <div role="note" className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900"><strong>Caveat:</strong> Synthetic labelled dataset written by the project team. These metrics are not evidence of real-world performance and are not validated for regulatory use.</div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Confusion m={data.screening_stage} title="Stage 1 · SLM screening + routing" />
        <Confusion m={data.case_stage} title="Stage 2 · final case state" />
      </div>
      <Card title="Per-category screening (multi-label)">
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">Category</th><th className="text-right">Precision</th><th className="text-right">Recall</th><th className="text-right">F1</th><th className="text-right">Support</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {Object.entries(data.per_category_screening).map(([k, v]) => (
                <tr key={k}><td className="py-1">{humanize(k)}</td><td className="num text-right">{f(v.precision)}</td><td className="num text-right">{f(v.recall)}</td><td className="num text-right">{f(v.f1)}</td><td className="num text-right">{v.support}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs text-slate-500">Avg latency {ms(data.avg_latency_ms)} · avg cost {usd(data.avg_cost_usd_per_email, 6)} per email (estimated).</p>
      </Card>
    </div>
  );
}

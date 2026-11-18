import { useEffect, useState, type FormEvent } from "react";
import { api, session } from "./api";
import { ModeBanner } from "./components/ui";
import { Costs } from "./views/Costs";
import { Detail } from "./views/Detail";
import { Evaluation } from "./views/Evaluation";
import { Ingest } from "./views/Ingest";
import { Overview } from "./views/Overview";
import { Pipeline } from "./views/Pipeline";
import { Queue } from "./views/Queue";

const NAV = [
  { hash: "#/overview", label: "Overview" },
  { hash: "#/queue", label: "Investigation queue" },
  { hash: "#/ingest", label: "Ingest emails" },
  { hash: "#/costs", label: "Cost analysis" },
  { hash: "#/pipeline", label: "Architecture & audit" },
  { hash: "#/evaluation", label: "Evaluation" },
];

function useHash() {
  const [hash, setHash] = useState(window.location.hash || "#/overview");
  useEffect(() => {
    const on = () => setHash(window.location.hash || "#/overview");
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export function Shield({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M16 2 4 7v8c0 7 5 12 12 15 7-3 12-8 12-15V7z" fill="#14b8a6" />
      <path d="M9 17c4-1 7-4 9-8m-6 12c4-1 8-4 11-9" stroke="#0a1630" strokeWidth="2" fill="none" strokeLinecap="round" />
    </svg>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [token, setToken] = useState("jetstream-demo");
  const [name, setName] = useState("Compliance Analyst");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    session.set(token, name);
    try { await api.systemInfo(); onDone(); } catch (x) { session.clear(); setErr(x instanceof Error ? x.message : "Sign-in failed"); } finally { setBusy(false); }
  };
  return (
    <main className="flex min-h-screen items-center justify-center bg-navy-950 p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center gap-2"><Shield /><div><p className="text-lg font-semibold text-navy-900">JetStream Sentinel</p><p className="text-xs text-slate-500">Intelligent Financial Crime Surveillance and Investigation</p></div></div>
        <p className="mt-4 rounded bg-amber-50 p-2 text-xs text-amber-900">Demo-only access control (shared code). Prototype with synthetic data — not a production or NatWest system.</p>
        <label className="mt-4 block text-xs font-medium text-slate-600">Reviewer name<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={64} className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" /></label>
        <label className="mt-3 block text-xs font-medium text-slate-600">Demo access code<input type="password" value={token} onChange={(e) => setToken(e.target.value)} required className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" /></label>
        {err && <p role="alert" className="mt-2 text-sm text-red-700">{err}</p>}
        <button disabled={busy} className="mt-4 w-full rounded-lg bg-teal-600 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-50">{busy ? "Checking…" : "Enter dashboard"}</button>
      </form>
    </main>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(!!session.token);
  const [mode, setMode] = useState<"MOCK" | "LIVE" | null>(null);
  const hash = useHash();
  useEffect(() => {
    // Re-check regularly: the backend may be restarted in a different mode, and the banner must never be stale.
    const check = () => api.health().then((h) => setMode(h.mode as "MOCK" | "LIVE")).catch(() => setMode(null));
    void check();
    const t = window.setInterval(check, 5000);
    window.addEventListener("focus", check);
    return () => { window.clearInterval(t); window.removeEventListener("focus", check); };
  }, []);
  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  const go = (h: string) => { window.location.hash = h; };
  const [path, query] = hash.slice(1).split("?");
  const params = Object.fromEntries(new URLSearchParams(query ?? ""));
  let view;
  if (path.startsWith("/case/")) view = <Detail id={decodeURIComponent(path.slice(6))} go={go} />;
  else if (path === "/queue") view = <Queue go={go} initial={params} key={query ?? ""} />;
  else if (path === "/ingest") view = <Ingest go={go} />;
  else if (path === "/costs") view = <Costs />;
  else if (path === "/pipeline") view = <Pipeline />;
  else if (path === "/evaluation") view = <Evaluation />;
  else view = <Overview go={go} />;
  const activeHash = path.startsWith("/case/") ? "#/queue" : "#" + path;

  return (
    <div className="min-h-screen">
      <ModeBanner mode={mode} />
      <div className="flex min-h-[calc(100vh-30px)] flex-col lg:flex-row">
        <aside className="bg-navy-900 text-slate-200 lg:w-60 lg:shrink-0">
          <div className="flex items-center gap-2 px-4 py-4">
            <Shield />
            <div><p className="font-semibold text-white">JetStream Sentinel</p><p className="text-[10px] uppercase tracking-wider text-teal-300">Team Jet Stream</p></div>
          </div>
          <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-2 lg:flex-col lg:overflow-visible">
            {NAV.map((n) => (
              <a key={n.hash} href={n.hash} aria-current={activeHash === n.hash ? "page" : undefined}
                className={`whitespace-nowrap rounded-md px-3 py-2 text-sm ${activeHash === n.hash ? "bg-teal-600 font-medium text-white" : "hover:bg-navy-700"}`}>{n.label}</a>
            ))}
          </nav>
          <div className="hidden px-4 py-4 text-[11px] text-slate-400 lg:block">
            <p>Signed in as <span className="text-slate-200">{session.reviewer}</span></p>
            <button className="mt-1 text-teal-300 hover:underline" onClick={() => { session.clear(); setAuthed(false); }}>Sign out</button>
            <p className="mt-4 leading-relaxed">Decision support only. AI output is an investigative lead and never a determination of misconduct.</p>
          </div>
        </aside>
        <main className="min-w-0 flex-1 p-4 md:p-6">{view}</main>
      </div>
    </div>
  );
}

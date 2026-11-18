import { useEffect, useState } from "react";
import { Costs } from "./views/Costs";
import { Detail } from "./views/Detail";
import { Evaluation } from "./views/Evaluation";
import { Ingest } from "./views/Ingest";
import { Investigate } from "./views/Investigate";
import { Overview } from "./views/Overview";
import { Pipeline } from "./views/Pipeline";
import { Queue } from "./views/Queue";

const NAV = [
  { hash: "#/investigate", label: "Live investigation" },
  { hash: "#/overview", label: "Overview" },
  { hash: "#/queue", label: "Investigation queue" },
  { hash: "#/ingest", label: "Ingest emails" },
  { hash: "#/costs", label: "Cost analysis" },
  { hash: "#/pipeline", label: "Architecture & audit" },
  { hash: "#/evaluation", label: "Evaluation" },
];

function useHash() {
  const [hash, setHash] = useState(window.location.hash || "#/investigate");
  useEffect(() => {
    const on = () => setHash(window.location.hash || "#/investigate");
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

/** Original prototype mark (not a bank logo). */
export function Shield({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <path d="M16 2 4 7v8c0 7 5 12 12 15 7-3 12-8 12-15V7z" fill="#ffffff" />
      <path d="M9 17c4-1 7-4 9-8m-6 12c4-1 8-4 11-9" stroke="#5a287d" strokeWidth="2.4" fill="none" strokeLinecap="round" />
    </svg>
  );
}

/** NatWest logo (negative/white horizontal version, from natwest.com) shown beside the app name.
 *  The version query avoids a stale cached response; if the file is missing, nothing is shown. */
const BRAND_LOGO = "/brand/natwest-logo.svg?v=1";

function BrandLogo() {
  const [ok, setOk] = useState(true);
  if (!ok) return null;
  return (
    <span className="flex items-center gap-3">
      <img src={BRAND_LOGO} alt="NatWest" className="h-10 w-auto max-w-[150px] object-contain" onError={() => setOk(false)} />
      <span className="h-8 w-px bg-white/40" aria-hidden />
    </span>
  );
}

export default function App() {
  const hash = useHash();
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
  else if (path === "/overview") view = <Overview go={go} />;
  else view = <Investigate />;
  const activeHash = path.startsWith("/case/") ? "#/queue" : path === "" || path === "/" ? "#/investigate" : "#" + path;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 shadow-md">
        <div className="bg-[#3c1053] text-[11px] text-white/80">
          <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-3 px-4 py-1.5 md:px-8">
            <span>Prototype · Synthetic data only · Decision support, not a determination of misconduct</span>
            <span className="hidden font-semibold tracking-wide text-white sm:inline">Team Jet Stream</span>
          </div>
        </div>
        <div className="bg-[#5a287d] text-white">
          <div className="mx-auto flex max-w-[1440px] flex-col gap-1 px-4 md:px-8 lg:flex-row lg:items-center lg:gap-8">
            <a href="#/investigate" className="flex shrink-0 items-center gap-3 py-3" aria-label="InterCom home">
              <BrandLogo />
              <Shield />
              <span className="leading-tight">
                <span className="block text-lg font-bold tracking-tight">InterCom</span>
                <span className="block text-[11px] text-white/75">Financial crime surveillance &amp; investigation</span>
              </span>
            </a>
            <nav aria-label="Main" className="-mx-4 flex overflow-x-auto px-4 lg:mx-0 lg:px-0">
              {NAV.map((n) => {
                const on = activeHash === n.hash;
                return (
                  <a key={n.hash} href={n.hash} aria-current={on ? "page" : undefined}
                    className={`relative whitespace-nowrap px-3 py-3 text-sm transition lg:py-5 ${on ? "font-bold text-white" : "text-white/80 hover:text-white"}`}>
                    {n.label}
                    <span className={`absolute inset-x-3 bottom-0 h-1 rounded-t ${on ? "bg-white" : "bg-transparent"}`} />
                  </a>
                );
              })}
            </nav>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 md:px-8">{view}</main>
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-[1440px] px-4 py-4 text-xs text-slate-500 md:px-8">
          InterCom is an independent hackathon prototype using synthetic data. It is not a NatWest product or service.
        </div>
      </footer>
    </div>
  );
}

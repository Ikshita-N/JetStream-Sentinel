"""Run the five demo scenarios through the configured models (uses backend/.env).

    python scripts/live_smoke.py            # respects APP_MODE from .env
Prints routing, findings, evidence, validator notes, tokens and latency per scenario.
"""
import pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.main import app

H = {"X-Demo-Token": __import__("app.config", fromlist=["settings"]).settings.demo_access_token}
with TestClient(app) as c:
    info = c.get("/api/system/info", headers=H).json()
    print("MODE", info["mode"], "| SLM", info["slm"]["model"], "| LLM", info["llm"]["model"])
    for i in range(1, 6):
        eid = f"DEMO-00{i}"
        t = time.time()
        r = c.post(f"/api/investigations/{eid}/run", headers=H)
        if r.status_code != 200:
            print(f"\n== {eid} HTTP {r.status_code}: {r.text[:300]}"); continue
        inv = r.json()
        s = inv["screening"]
        print(f"\n== {eid} ({time.time()-t:.1f}s) screening={s['status']} model={s['model']} err={s['error']}")
        if s.get("output"):
            o = s["output"]
            print(f"   risk={o['risk_score']} uncertain={o['uncertain']} cats={[(x['category'], x['confidence']) for x in o['categories']]}")
            print(f"   reason={o['reason'][:160]!r}")
        print(f"   route={inv['routing']['decision']} agents={inv['routing']['agents']} rules={inv['routing']['rules_applied']}")
        for a in inv["agent_runs"]:
            f = a["finding"]
            if f:
                print(f"   {a['agent']}: {f['finding']} sev={f['severity']} conf={f['confidence']} attempts={a['attempts']} {a['latency_ms']/1000:.1f}s")
                for e in f["evidence"]:
                    print(f"      [{e['evidence_type'][:4]}] {e['text']!r}")
                if a["validation_notes"]:
                    print(f"      validator: {a['validation_notes'][:4]}")
            else:
                print(f"   {a['agent']}: {a['status']} attempts={a['attempts']} err={a['error']}")
        toks = sum(m["input_tokens"] + m["output_tokens"] for m in inv["model_invocations"])
        srcs = {m["usage_source"] for m in inv["model_invocations"]}
        print(f"   STATE={inv['case_state']} review={inv['review_status']} priority={inv['priority_score']} tokens={toks} usage={srcs}")

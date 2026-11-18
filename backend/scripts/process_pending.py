"""Process every ingested email that has no investigation yet, printing progress.

    python scripts/process_pending.py [--prefix REAL-]
Uses APP_MODE and models from backend/.env. Safe to stop and re-run (only pending emails).
"""
import argparse, asyncio, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Email, Investigation
from app.pipeline import process_email

ap = argparse.ArgumentParser(); ap.add_argument("--prefix", default=""); a = ap.parse_args()
init_db()
db = SessionLocal()
ids = [e for e in db.execute(select(Email.email_id).where(Email.latest_investigation_id.is_(None)).order_by(Email.email_id)).scalars() if e.startswith(a.prefix)]
print(f"Mode {settings.mode.upper()} | SLM {settings.slm.model} | LLM {settings.llm.model} | pending: {len(ids)}", flush=True)
t0 = time.time()
for n, eid in enumerate(ids, 1):
    t = time.time()
    try:
        inv_id = asyncio.run(process_email(eid))
        db.expire_all()
        inv = db.get(Investigation, inv_id)
        print(f"[{n}/{len(ids)}] {eid} {inv.routing.get('decision'):16s} agents={len(inv.routing.get('agents', []))} "
              f"{inv.case_state} ({time.time()-t:.0f}s, elapsed {(time.time()-t0)/60:.1f}m)", flush=True)
    except Exception as exc:
        print(f"[{n}/{len(ids)}] {eid} FAILED {type(exc).__name__}: {str(exc)[:120]}", flush=True)
print(f"Done in {(time.time()-t0)/60:.1f} min", flush=True)

"""Offline evaluation on the synthetic labelled dataset.

Runs the full pipeline against an isolated temporary database and reports precision,
recall, F1, confusion matrices, false-negative rate, latency and cost.

    python scripts/evaluate.py                     # mock mode (default)
    python scripts/evaluate.py --live              # real configured models (costs money)
    python scripts/evaluate.py --fit-calibration data/calibration.json

Results are written to ../docs/evaluation_report.json. Metrics are only as meaningful
as the dataset: it is synthetic and written by the same team as the mock rules.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="use APP_MODE=live (invokes real models)")
    ap.add_argument("--fit-calibration", metavar="PATH", help="fit Platt calibration on results and save JSON")
    ap.add_argument("--qa-rate", type=float, default=0.0, help="QA sample rate during evaluation (default 0)")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="sentinel-eval-")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/eval.db"
    os.environ["PII_VAULT_DATABASE_URL"] = f"sqlite:///{tmp}/vault.db"
    os.environ["APP_MODE"] = "live" if args.live else "mock"
    os.environ["QA_SAMPLE_RATE"] = str(args.qa_rate)
    os.environ["SEED_ON_STARTUP"] = "false"
    sys.path.insert(0, str(ROOT))

    from app.config import settings
    from app.database import SessionLocal, init_db
    from app.metrics import cost_summary, evaluation, latest_pairs
    from app.pipeline import ingest_email, process_many
    from app.schemas import EmailIn
    from app.seed_data import build_dataset

    init_db()
    db = SessionLocal()
    ids = []
    for row in build_dataset():
        gt = row.pop("ground_truth")
        ingest_email(db, EmailIn(**row), source="seed", ground_truth=gt)
        ids.append(row["email_id"])
    db.commit()
    asyncio.run(process_many(ids))
    db.expire_all()
    report = evaluation(db, settings)
    report["costs"] = cost_summary(db, settings)

    s, c = report["screening_stage"], report["case_stage"]
    print(f"\nMode: {report['mode']}   emails: {report['n']}   labels: {report['label_distribution']}")
    print("\nStage 1 - SLM screening + routing (escalate vs. retain)")
    print(f"  precision {s['precision']}  recall {s['recall']}  F1 {s['f1']}  FNR {s['false_negative_rate']}  escalation rate {s['predicted_positive_rate']}")
    print(f"  confusion {s['confusion_matrix']}")
    print("\nStage 2 - final case state (potential violation vs. not) against MISCONDUCT label")
    print(f"  precision {c['precision']}  recall {c['recall']}  F1 {c['f1']}  FNR {c['false_negative_rate']}")
    print(f"  confusion {c['confusion_matrix']}")
    print("\nPer-category screening (multi-label):")
    for cat, m in report["per_category_screening"].items():
        print(f"  {cat:32s} P {m['precision']}  R {m['recall']}  F1 {m['f1']}  support {m['support']}")
    print(f"\nAvg latency/email: {report['avg_latency_ms']} ms   avg cost/email: ${report['avg_cost_usd_per_email']}")
    cs = report["costs"]
    print(f"Optimized cost ${cs['optimized']['total_cost_usd']} ({cs['optimized']['cost_basis']})")
    print(f"Baseline cost  ${cs['baseline']['total_cost_usd']} (hypothetical)   reduction {cs['comparison']['cost_reduction_pct']}%")
    print(f"\nCAVEAT: {report['caveat']}")

    if args.fit_calibration:
        from app.calibration import PlattCalibrator
        from app.config import RISK_CATEGORIES

        data = {}
        for cat in RISK_CATEGORIES:
            xs, ys = [], []
            for e, inv in latest_pairs(db):
                scores = {x["category"]: x["raw_confidence"] for x in ((inv.screening or {}).get("calibrated_categories") or [])}
                xs.append(scores.get(cat, 0.0))
                ys.append(1 if cat in (e.ground_truth or {}).get("categories", []) else 0)
            data[cat] = (xs, ys)
        cal = PlattCalibrator.fit(data, fitted_on=f"synthetic-seed-{report['mode'].lower()}")
        cal.save(args.fit_calibration)
        print(f"\nSaved calibration to {args.fit_calibration} (synthetic; demonstrates the mechanism only)")

    out = ROOT.parent / "docs" / "evaluation_report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    print(f"\nReport written to {out}")
    db.close()


if __name__ == "__main__":
    main()

"""Export the synthetic dataset to JSON and CSV (for upload demos and inspection)."""
import csv, json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.seed_data import build_dataset  # noqa: E402

rows = build_dataset()
out = ROOT / "data" / "synthetic"
out.mkdir(parents=True, exist_ok=True)
(out / "synthetic_emails_labelled.json").write_text(json.dumps(rows, indent=2))
with open(out / "synthetic_emails_unlabelled.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["email_id", "sender", "recipients", "subject", "body", "department", "timestamp", "thread_id"])
    for r in rows:
        w.writerow([f"UP-{r['email_id']}", r["sender"], ";".join(r["recipients"]), r["subject"], r["body"], r["department"], r["timestamp"], r["thread_id"] or ""])
print(f"Wrote {len(rows)} emails to {out}")

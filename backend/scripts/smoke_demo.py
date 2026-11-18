"""Quick smoke run of the 5 demo scenarios (mock mode)."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.main import app
H={"X-Demo-Token":"jetstream-demo"}
with TestClient(app) as c:
    m=c.get("/api/dashboard/metrics",headers=H).json()
    print({k:m[k] for k in ["mode","total_emails","processed","filtered_by_slm","escalated_to_agents","routed_to_human_review_only","potential_policy_violations","awaiting_review","cost_reduction_pct","bypass_pct"]})
    for i in range(1,6):
        d=c.get(f"/api/emails/DEMO-00{i}",headers=H).json(); inv=d["investigation"]
        print("\n==",d["email_id"],"|",d["subject_masked"]); print(d["body_masked"])
        so=inv["screening"]["output"]
        print("risk",so["risk_score"],"uncertain",so["uncertain"],[(x["category"],x["score"]) for x in inv["screening"]["calibrated_categories"]])
        print("route",inv["routing"]["decision"],inv["routing"]["agents"],"| state",inv["case_state"],inv["recommendation"],inv["review_status"],"prio",inv["priority_score"])
        for r in inv["agent_runs"]:
            f=r["finding"]; print("  ",r["agent"],r["status"],f["finding"],f["severity"],f["confidence"],[e["text"] for e in f["evidence"]])
    e=c.get("/api/evaluation",headers=H).json()
    s=e["screening_stage"]; print("\nEVAL screening",{k:s[k] for k in ["precision","recall","f1","confusion_matrix","false_negative_rate"]})
    print("FN",s["false_negative_ids"],"\nFP",s["false_positive_ids"])
    cs=e["case_stage"]; print("case",{k:cs[k] for k in ["precision","recall","f1","confusion_matrix"]})
    print("FN",cs["false_negative_ids"])

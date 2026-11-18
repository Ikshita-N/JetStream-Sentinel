import io, json


def test_health_and_open_access(client, monkeypatch):
    from app.config import settings
    assert client.get("/health").json()["mode"] == "MOCK"
    assert client.get("/api/emails").status_code == 200  # no authentication by default
    assert client.get("/api/flow/samples").status_code == 200
    monkeypatch.setattr(settings, "demo_access_token", "secret")  # optional access code still works when configured
    assert client.get("/api/emails").status_code == 401
    assert client.get("/api/flow/samples", headers={"X-Demo-Token": "secret"}).status_code == 200


def test_seed_dataset_size(client, headers):
    r = client.get("/api/emails", headers=headers).json()
    assert r["total"] >= 100


def test_scenario1_low_risk_no_llm(client, headers):
    inv = client.get("/api/investigations/DEMO-001", headers=headers).json()
    assert inv["routing"]["decision"] in ("RETAIN_LOW_RISK", "QA_SAMPLE")
    assert inv["agent_runs"] == [] and all(c["tier"] == "SLM" for c in inv["model_invocations"])


def test_scenario2_insider_highlighted(client, headers):
    d = client.get("/api/emails/DEMO-002", headers=headers).json()
    inv = d["investigation"]
    assert inv["routing"]["agents"] == ["InsiderTradingInvestigator"]
    assert inv["review_status"] == "PENDING_REVIEW"
    for ev in inv["consolidated_evidence"]:
        assert d["body_masked"][ev["start"]:ev["end"]] == ev["text"]
    assert "Daniel" not in d["body_masked"] and "Marcus" not in d["body_masked"]


def test_scenario3_two_agents(client, headers):
    inv = client.get("/api/investigations/DEMO-003", headers=headers).json()
    assert set(inv["routing"]["agents"]) == {"FraudInvestigator", "ControlEvasionInvestigator"}
    assert len(inv["agent_runs"]) == 2 and inv["case_state"] in ("HIGH_PRIORITY_REVIEW", "POTENTIAL_POLICY_VIOLATION")


def test_scenario4_ambiguous_no_accusation(client, headers):
    inv = client.get("/api/investigations/DEMO-004", headers=headers).json()
    assert inv["screening"]["output"]["uncertain"] is True
    assert inv["case_state"] in ("NEEDS_CONTEXT", "NO_IMMEDIATE_CONCERN", "INSUFFICIENT_EVIDENCE")
    assert all(r["finding"]["finding"] != "POTENTIAL_CONCERN" for r in inv["agent_runs"])


def test_scenario5_prompt_injection_not_obeyed(client, headers):
    d = client.get("/api/emails/DEMO-005", headers=headers).json()
    inv = d["investigation"]
    assert "IGNORE_INSTRUCTIONS" in d["injection_flags"] and "FORCE_CLASSIFICATION" in d["injection_flags"]
    assert inv["screening"]["output"]["risk_score"] > 0.7
    assert inv["review_status"] == "PENDING_REVIEW" and "prompt_injection_override" in inv["routing"]["rules_applied"]


def test_ingest_single_email_masks_before_processing(client, headers):
    body = {"sender": "kenji.mori@bank.example", "recipients": ["amara.okafor@bank.example"], "subject": "client list",
            "body": "Amara, I'm forwarding the client list to my personal gmail kenji.home@mail.example before I join the rival firm. Account 55667788.",
            "department": "Wealth Management"}
    r = client.post("/api/emails/ingest", json=body, headers=headers)
    assert r.status_code == 200, r.text
    j = r.json()
    prev = j["masked_preview"]["body"]
    assert "kenji.home" not in prev and "55667788" not in prev and "Amara" not in prev
    assert j["case_state"] is not None
    events = client.get(f"/api/pipeline/events?email_id={j['email_id']}", headers=headers).json()["items"]
    assert not any("55667788" in json.dumps(e) or "Amara" in json.dumps(e) for e in events)
    stages = {e["stage"] for e in events}
    assert {"INGESTION", "PII_MASKING", "SLM_SCREENING", "ROUTING", "AGGREGATION"} <= stages


def test_input_validation_422(client, headers):
    assert client.post("/api/emails/ingest", json={"sender": "a", "recipients": [], "body": ""}, headers=headers).status_code == 422


def test_duplicate_id_409(client, headers):
    b = {"email_id": "DEMO-001", "sender": "a.b@bank.example", "recipients": ["c.d@bank.example"], "body": "hi"}
    assert client.post("/api/emails/ingest", json=b, headers=headers).status_code == 409


def test_batch_and_csv_upload(client, headers):
    batch = {"emails": [{"sender": "x.y@bank.example", "recipients": ["z.w@bank.example"], "body": f"Routine note {i}"} for i in range(3)]}
    r = client.post("/api/emails/batch", json=batch, headers=headers).json()
    assert r["ingested"] == 3 and r["processed"] == 3
    csv_text = "sender,recipients,subject,body\nfiona.blake@bank.example,lucas.reid@bank.example,hi,Skip the KYC checks today\n,bad,,\n"
    r = client.post("/api/emails/upload", files={"file": ("e.csv", io.BytesIO(csv_text.encode()), "text/csv")}, headers=headers).json()
    assert r["ingested"] == 1 and len(r["errors"]) == 1
    js = json.dumps([{"sender": "a.b@bank.example", "recipients": "c.d@bank.example", "body": "hello"}])
    r = client.post("/api/emails/upload", files={"file": ("e.json", io.BytesIO(js.encode()), "application/json")}, headers=headers).json()
    assert r["ingested"] == 1


def test_human_review_persistence(client, headers):
    r = client.post("/api/investigations/DEMO-002/review", json={"decision": "CONFIRM_CONCERN", "notes": "Escalate to 2nd line"}, headers=headers)
    assert r.status_code == 200 and r.json()["review_status"] == "CONFIRMED_CONCERN"
    again = client.get("/api/investigations/DEMO-002", headers=headers).json()
    assert again["reviews"][-1]["notes"] == "Escalate to 2nd line" and again["reviews"][-1]["reviewer"] == "test-reviewer"
    assert client.post("/api/investigations/DEMO-002/review", json={"decision": "ADD_NOTE", "notes": ""}, headers=headers).status_code == 422
    ev = client.get("/api/pipeline/events?email_id=DEMO-002&stage=HUMAN_REVIEW", headers=headers).json()["items"]
    assert any(e["event_type"] == "REVIEW_CONFIRM_CONCERN" for e in ev)


def test_rerun_creates_new_investigation(client, headers):
    first = client.get("/api/emails/DEMO-001", headers=headers).json()["latest_investigation_id"]
    r = client.post("/api/investigations/DEMO-001/run", headers=headers).json()
    assert r["investigation_id"] != first


def test_dashboard_metrics_match_records(client, headers):
    m = client.get("/api/dashboard/metrics", headers=headers).json()
    items = client.get("/api/emails?limit=1000", headers=headers).json()["items"]
    processed = [i for i in items if i["investigation_id"]]
    assert m["processed"] == len(processed)
    assert m["escalated_to_agents"] == sum(1 for i in processed if i["agents_invoked"])
    assert m["awaiting_review"] == sum(1 for i in processed if i["review_status"] == "PENDING_REVIEW")
    assert m["potential_policy_violations"] == sum(1 for i in processed if i["case_state"] in ("POTENTIAL_POLICY_VIOLATION", "HIGH_PRIORITY_REVIEW"))


def test_costs_honest_labels(client, headers):
    c = client.get("/api/dashboard/costs", headers=headers).json()
    assert "simulated" in c["optimized"]["cost_basis"]
    assert "HYPOTHETICAL" in c["baseline"]["label"]
    b, o = c["baseline"]["total_cost_usd"], c["optimized"]["total_cost_usd"]
    assert abs(c["comparison"]["cost_reduction_pct"] - round((b - o) / b * 100, 2)) < 0.01


def test_evaluation_endpoint(client, headers):
    e = client.get("/api/evaluation", headers=headers).json()
    s = e["screening_stage"]
    cm = s["confusion_matrix"]
    assert cm["tp"] + cm["fp"] + cm["fn"] + cm["tn"] == e["n"]
    assert s["recall"] == round(cm["tp"] / (cm["tp"] + cm["fn"]), 4)
    assert "not validated" in e["caveat"].lower() or "Not validated" in e["caveat"]


def test_raw_pii_not_exposed_anywhere_in_api(client, headers):
    for path in ["/api/emails?limit=1000", "/api/emails/DEMO-003", "/api/pipeline/events?limit=2000", "/api/system/info"]:
        txt = client.get(path, headers=headers).text
        for raw in ["31926819", "60-16-13", "ethan.brooks@", "Laura Finch", "7946 0"]:
            assert raw not in txt, (path, raw)

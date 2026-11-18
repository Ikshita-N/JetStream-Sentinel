from app.aggregator import aggregate
from app.config import settings
from app.providers import cost_usd
from app.config import ModelEndpoint


def f(agent, finding, sev="HIGH", conf=0.9, cat="FRAUD", ev=None):
    return {"agent": agent, "status": "COMPLETED", "error": None, "finding": {
        "agent": agent, "finding": finding, "severity": sev, "confidence": conf, "suspected_violation": cat,
        "evidence": ev or [{"text": "abc", "start": 0, "end": 3, "reason": "r", "evidence_type": "DIRECT"}]}}


SCR = {"risk_score": 0.9, "uncertain": False, "categories": [{"category": "FRAUD", "score": 0.9}, {"category": "CONTROL_EVASION", "score": 0.8}]}
ROUTE = {"decision": "INVESTIGATE", "agents": ["FraudInvestigator", "ControlEvasionInvestigator"], "general_review": False}


def agg(runs, scr=SCR, route=ROUTE, inj=None):
    return aggregate(screening=scr, routing=route, agent_runs=runs, body="abcdef", injection_flags=inj or [], cfg=settings)


def test_high_priority_state():
    a = agg([f("FraudInvestigator", "POTENTIAL_CONCERN"), f("ControlEvasionInvestigator", "POTENTIAL_CONCERN", cat="CONTROL_EVASION")])
    assert a["case_state"] == "HIGH_PRIORITY_REVIEW" and a["review_status"] == "PENDING_REVIEW"
    assert len(a["consolidated_evidence"]) == 1 and len(a["consolidated_evidence"][0]["agents"]) == 2  # overlap merged
    assert "no determination of misconduct" in a["summary"]


def test_confidence_and_severity_distinct():
    a = agg([f("FraudInvestigator", "POTENTIAL_CONCERN", sev="MEDIUM", conf=0.95)])
    assert a["case_state"] == "POTENTIAL_POLICY_VIOLATION"
    comp = a["priority_breakdown"]["components"]
    assert comp["severity"] != comp["agent_confidence"]


def test_disagreement_and_partial_results():
    runs = [f("FraudInvestigator", "POTENTIAL_CONCERN", sev="MEDIUM"), f("ControlEvasionInvestigator", "NO_CONCERN", cat="CONTROL_EVASION"),
            {"agent": "X", "status": "TIMEOUT", "finding": None, "error": "timed out"}]
    a = agg(runs)
    types = {d["type"] for d in a["disagreements"]}
    assert {"AGENT_VS_AGENT", "SLM_VS_AGENT", "PARTIAL_RESULT"} <= types


def test_all_failed_insufficient_evidence():
    a = agg([{"agent": "FraudInvestigator", "status": "FAILED", "finding": None, "error": "boom"}])
    assert a["case_state"] == "INSUFFICIENT_EVIDENCE" and a["review_status"] == "PENDING_REVIEW"


def test_no_concern_closes():
    low = {"risk_score": 0.4, "uncertain": True, "categories": [{"category": "FRAUD", "score": 0.4}]}
    a = agg([f("FraudInvestigator", "NO_CONCERN", sev="LOW", conf=0.6)], scr=low, route={"decision": "INVESTIGATE", "agents": ["FraudInvestigator"]})
    assert a["case_state"] == "NO_IMMEDIATE_CONCERN" and a["review_status"] == "NOT_REQUIRED"


def test_priority_formula_transparent():
    a = agg([f("FraudInvestigator", "POTENTIAL_CONCERN", sev="HIGH", conf=1.0)], route={"decision": "INVESTIGATE", "agents": ["FraudInvestigator"]})
    expected = settings.weight_severity * 0.85 + settings.weight_confidence * 1.0 + settings.weight_slm_risk * 0.9 + settings.weight_agent_agreement * 1.0
    assert abs(a["priority_score"] - round(min(1, expected), 4)) < 1e-6


def test_cost_calculation_accuracy():
    ep = ModelEndpoint(provider_label="p", base_url="u", model="m", price_input_per_m=2.0, price_output_per_m=8.0)
    assert cost_usd(1_000_000, 0, ep) == 2.0
    assert cost_usd(500_000, 250_000, ep) == 1.0 + 2.0
    assert cost_usd(1234, 567, ep) == round(1234 * 2 / 1e6 + 567 * 8 / 1e6, 8)

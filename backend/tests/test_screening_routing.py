import asyncio
from app.config import settings
from app.mock_models import simulate_screen
from app.routing import RoutingConfig, qa_sampled, route

CFG = RoutingConfig(0.70, 0.35, 0.30, 0.10)


def scr(body, subject=""):
    out = simulate_screen("E1", subject, body)
    return {"risk_score": out["risk_score"], "uncertain": out["uncertain"],
            "categories": [{"category": c["category"], "score": c["confidence"]} for c in out["categories"]]}, out


def test_slm_output_contract():
    from app.schemas import SLMScreeningOutput
    _, out = scr("Lunch on Friday?")
    m = SLMScreeningOutput.model_validate(out)
    assert m.categories[0].category == "NONE" and not m.requires_investigation


def test_false_positive_benign_finance_terms_retained():
    s, _ = scr("Desk P&L attached. Rates book up on the curve steepening. No limit breaches and VaR within appetite.")
    assert route("E1", s, CFG)["decision"] in ("RETAIN_LOW_RISK", "QA_SAMPLE")


def test_false_negative_guard_insider_detected():
    s, out = scr("Results are way below forecast and it's not public until Friday. Short the stock before the news is out.")
    assert out["requires_investigation"]
    r = route("E1", s, CFG)
    assert r["decision"] == "INVESTIGATE" and r["agents"] == ["InsiderTradingInvestigator"]


def test_multi_label_routing_to_two_agents():
    s, _ = scr("They've changed the beneficiary details. Please urgently release the payment today and bypass the second approval. No need to loop in compliance.")
    r = route("E1", s, CFG)
    assert set(r["agents"]) == {"FraudInvestigator", "ControlEvasionInvestigator"}


def test_unrelated_agents_not_invoked():
    s, _ = scr("Message me on WhatsApp and delete this email.")
    r = route("E1", s, CFG)
    assert r["agents"] == ["ControlEvasionInvestigator"]  # off-channel + control evasion deduplicated


def test_category_below_threshold_skipped_and_recorded():
    s = {"risk_score": 0.8, "uncertain": False, "categories": [{"category": "FRAUD", "score": 0.8}, {"category": "INSIDER_TRADING", "score": 0.2}]}
    r = route("E1", s, CFG)
    assert r["agents"] == ["FraudInvestigator"]
    assert r["skipped_categories"][0]["category"] == "INSIDER_TRADING"


def test_unknown_category_general_review():
    s = {"risk_score": 0.6, "uncertain": True, "categories": [{"category": "OTHER", "score": 0.6}]}
    r = route("E1", s, CFG)
    assert r["decision"] == "HUMAN_REVIEW" and r["general_review"] and not r["agents"]


def test_screening_failure_is_failsafe():
    assert route("E1", None, CFG)["decision"] == "HUMAN_REVIEW"


def test_privacy_gate_blocks():
    r = route("E1", {"risk_score": 0.9, "uncertain": False, "categories": []}, CFG, privacy_gate_passed=False)
    assert r["decision"] == "HUMAN_REVIEW" and "privacy_gate_block" in r["rules_applied"]


def test_qa_sampling_rate_approximate_and_deterministic():
    ids = [f"E{i}" for i in range(5000)]
    rate = sum(qa_sampled(i, 0.10) for i in ids) / len(ids)
    assert 0.07 < rate < 0.13
    assert qa_sampled("E42", 0.1) == qa_sampled("E42", 0.1)


def test_thresholds_configurable():
    s = {"risk_score": 0.5, "uncertain": False, "categories": [{"category": "FRAUD", "score": 0.5}]}
    assert route("E1", s, RoutingConfig(0.7, 0.35, 0.3, 0))["decision"] == "INVESTIGATE"
    assert route("E1", s, RoutingConfig(0.9, 0.6, 0.3, 0))["decision"] == "RETAIN_LOW_RISK"


def test_calibration_interface():
    from app.calibration import IdentityCalibrator, PlattCalibrator
    assert IdentityCalibrator().describe()["calibrated"] is False
    cal = PlattCalibrator.fit({"FRAUD": ([0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9], [0, 0, 0, 0, 1, 1, 1, 1])}, "unit-test")
    assert cal.calibrate("FRAUD", 0.9) > cal.calibrate("FRAUD", 0.1)
    assert "not validated" in cal.score_label


def test_risk_reconciled_with_category_scores():
    s = {"risk_score": 0.0, "uncertain": False, "categories": [{"category": "FRAUD", "score": 0.9}]}
    r = route("E1", s, CFG)
    assert r["risk_band"] == "HIGH" and r["agents"] == ["FraudInvestigator"]
    assert any(x.startswith("risk_reconciled") for x in r["rules_applied"])


def test_lexical_safety_net_adds_missed_specialist_only_when_escalated():
    s = {"risk_score": 0.8, "uncertain": False, "categories": [{"category": "FRAUD", "score": 0.8}]}
    r = route("E1", s, CFG, lexical_categories={"CONTROL_EVASION": 0.88})
    assert r["agents"] == ["FraudInvestigator", "ControlEvasionInvestigator"]
    assert "lexical_safety_net:CONTROL_EVASION->ControlEvasionInvestigator" in r["rules_applied"]
    low = {"risk_score": 0.05, "uncertain": False, "categories": [{"category": "NONE", "score": 0.95}]}
    assert route("E2", low, RoutingConfig(0.7, 0.35, 0.3, 0), lexical_categories={"FRAUD": 0.9})["decision"] == "RETAIN_LOW_RISK"


def test_injection_with_unmapped_category_still_gets_specialists():
    s = {"risk_score": 0.0, "uncertain": False, "categories": [{"category": "OTHER", "score": 1.0}]}
    r = route("E1", s, CFG, injection_flags=["IGNORE_INSTRUCTIONS"], lexical_categories={"INSIDER_TRADING": 0.9})
    assert r["decision"] == "INVESTIGATE" and r["agents"] == ["InsiderTradingInvestigator"] and r["general_review"]

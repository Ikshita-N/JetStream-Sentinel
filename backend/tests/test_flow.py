"""Execution-path tests for the interactive investigation flow."""
import json
import pytest
from app.config import settings
from app.flow import engine
from app.flow.samples import SAMPLES
from app.providers import Completion, ModelBackend, ProviderError

SAMPLE = {s["id"]: s for s in SAMPLES}


@pytest.fixture(autouse=True)
def _no_pacing(monkeypatch):
    monkeypatch.setattr(settings, "flow_demo_pacing_ms", 0)
    yield
    engine.set_flow_override(None)


def go(client, headers, sample=None, **fields):
    body = {k: sample[k] for k in ("subject", "sender", "recipients", "body")} if sample else fields
    r = client.post("/api/flow/run", json=body, headers=headers)
    assert r.status_code == 200, r.text
    events = [json.loads(l) for l in r.text.splitlines() if l.strip()]
    run = events[-1]["run"]
    return events, run, {s["stage"]: s for s in run["stages"]}


def test_flow_a_benign_stops_at_screening(client, headers):
    events, run, st = go(client, headers, SAMPLE["normal"])
    assert run["final"]["outcome"] == "SCREENED_AND_DISMISSED"
    assert st["screening"]["status"] == "completed" and st["dismissed"]["status"] == "completed"
    for k in ("intent", "specialist", "judge", "human"):
        assert st[k]["status"] == "skipped" and st[k]["model_output"] is None
    assert run["final"]["human_review_status"] == "NOT_REQUIRED"
    order = [e["stage"]["stage"] for e in events if e["type"] == "stage" and e["stage"]["status"] == "processing"]
    assert order == ["input", "pii", "screening"]


def test_flow_b_confidentiality_full_path(client, headers):
    events, run, st = go(client, headers, SAMPLE["breach"])
    order = [e["stage"]["stage"] for e in events if e["type"] == "stage" and e["stage"]["status"] == "processing"]
    assert order == ["input", "pii", "screening", "intent", "specialist", "judge"]
    assert st["intent"]["decision_rule"]["route"] == "ConfidentialityBreachAgent"
    assert st["human"]["status"] == "awaiting" and run["final"]["human_review_required"]
    body = run["masked"]["body"]
    for ev in st["specialist"]["model_output"]["red_flags"]:
        assert ev["quote"] in body
    assert "Daniel" not in body and "Marcus" not in body and "07700" not in body
    assert st["judge"]["model_output"]["claim_checks"], "judge must check claims independently"


def test_flow_c_unsupported_intent_goes_to_triage(client, headers):
    _, run, st = go(client, headers, SAMPLE["unsupported"])
    assert st["intent"]["model_output"]["primary_intent"] in ("FRAUD", "CONTROL_EVASION")
    assert st["intent"]["decision_rule"]["route"] == "MANUAL_TRIAGE"
    assert st["specialist"]["status"] == "skipped" and st["judge"]["status"] == "skipped"
    assert st["triage"]["status"] == "awaiting" and run["final"]["outcome"] == "MANUAL_TRIAGE"


def test_injection_never_auto_dismissed(client, headers):
    _, run, st = go(client, headers, SAMPLE["injection"])
    assert "prompt_injection_override" in st["screening"]["decision_rule"]["rules"]
    assert run["final"]["human_review_required"]
    assert "gmail" not in json.dumps(run)


def test_pii_side_by_side_offsets(client, headers):
    s = SAMPLE["breach"]
    _, run, st = go(client, headers, s)
    spans = st["pii"]["output"]["spans"]["body"]
    assert spans and all(0 <= x["start"] < x["end"] <= len(s["body"]) for x in spans)
    assert any(s["body"][x["start"]:x["end"]] == "07700 900456" for x in spans)
    assert st["pii"]["metrics"]["residual_identifiers_after_masking"] == 0
    assert "original_value" not in json.dumps(run)


# ---------------------------------------------------------------- fake LIVE backends
class Fake(ModelBackend):
    mode, provider = "live", "fake"

    def __init__(self, tier, outputs):
        self.endpoint = settings.llm.model_copy(update={"max_retries": 1, "timeout_s": 2})
        self.tier, self.model, self.outputs, self.calls = tier, f"fake-{tier.lower()}", list(outputs), 0

    async def complete(self, system, user, *, max_tokens, purpose):
        self.calls += 1
        assert "[PERSON_" in user or "Hannah" not in user  # masked input only
        o = self.outputs.pop(0) if self.outputs else self.last
        self.last = o
        if isinstance(o, Exception):
            raise o
        return Completion(json.dumps(o) if isinstance(o, dict) else o, 100, 40, "api_reported", self.model, "fake")


LOW_UNSURE = {"risk_level": "LOW", "risk_score": 0.1, "confidence": 0.4, "indicators": [], "explanation": "probably fine", "recommended_decision": "DISMISS"}
LOW_SURE = {**LOW_UNSURE, "confidence": 0.95}


def fakes(screen, intent=None, spec=None, judge=None):
    b = {"screen": Fake("SLM", screen), "intent": Fake("LLM", intent or []), "specialist": Fake("LLM", spec or []), "judge": Fake("LLM", judge or [])}
    engine.set_flow_override(b)
    return b


NEUTRAL = dict(subject="Rota", sender="hannah.cole@northbank.example", recipients="ops@northbank.example",
               body="Hi team,\n\nNext week's rota is in the shared drive.\n\nThanks,\nHannah Cole")


def test_low_score_but_uncertain_is_escalated_not_dismissed(client, headers):
    b = fakes([LOW_UNSURE], intent=[{"primary_intent": "NONE", "confidence": 0.3, "explanation": "nothing"}])
    _, run, st = go(client, headers, **NEUTRAL)
    assert st["screening"]["decision_rule"]["decision"] == "ESCALATE"
    assert "uncertain_conservative_escalation" in st["screening"]["decision_rule"]["rules"]
    assert run["final"]["outcome"] == "MANUAL_TRIAGE" and b["specialist"].calls == 0


def test_confident_low_dismisses_and_no_other_model_called(client, headers):
    b = fakes([LOW_SURE])
    _, run, st = go(client, headers, **NEUTRAL)
    assert run["final"]["outcome"] == "SCREENED_AND_DISMISSED"
    assert b["intent"].calls == b["specialist"].calls == b["judge"].calls == 0
    assert st["screening"]["model"]["mode"] == "LIVE" and st["screening"]["model"]["input_tokens"] == 100


def test_screening_failure_fails_safe(client, headers):
    fakes([ProviderError("http", "HTTP 500")] * 2, intent=[{"primary_intent": "OTHER", "confidence": 0.5}])
    _, run, st = go(client, headers, **NEUTRAL)
    assert st["screening"]["status"] == "error" and "HTTP 500" in st["screening"]["error"]
    assert run["final"]["human_review_required"]


def test_malformed_then_valid_output_retried(client, headers):
    b = fakes(["not json", LOW_SURE])
    _, run, st = go(client, headers, **NEUTRAL)
    assert st["screening"]["model"]["attempts"] == 2 and run["final"]["outcome"] == "SCREENED_AND_DISMISSED"


def test_invented_quotes_removed_and_low_confidence_intent_triaged(client, headers):
    s = SAMPLE["breach"]
    high = {"risk_level": "HIGH", "risk_score": 0.9, "confidence": 0.9, "indicators": [{"indicator": "x", "quote": "never said this"}],
            "explanation": "x", "recommended_decision": "ESCALATE"}
    fakes([high], intent=[{"primary_intent": "CONFIDENTIALITY_BREACH", "confidence": 0.3, "evidence": [{"quote": "invented"}]}])
    _, run, st = go(client, headers, s)
    assert st["screening"]["metrics"]["unverifiable_quotes"] == 1
    assert st["intent"]["decision_rule"]["rules"] == ["low_intent_confidence"]
    assert run["final"]["outcome"] == "MANUAL_TRIAGE"


def test_judge_disagreement_forces_human_review(client, headers):
    s = SAMPLE["breach"]
    high = {"risk_level": "HIGH", "risk_score": 0.9, "confidence": 0.9, "indicators": [], "explanation": "x", "recommended_decision": "ESCALATE"}
    rep = {"label": "fraud", "category": "CB-10", "severity": "high", "confidence": 0.9, "evidence_strength": "STRONG", "recommended_outcome": "DISMISS",
           "red_flags": [{"quote": "attached is the client list", "indicator": "third_party_identifier"}, {"quote": "made up", "indicator": "concealment"}]}
    jd = {"judgment": "DISMISS", "confidence": 0.9, "agreement_with_agent": "DISAGREE", "claim_checks": [{"claim": "c", "verdict": "UNSUPPORTED"}]}
    fakes([high], intent=[{"primary_intent": "CONFIDENTIALITY_BREACH", "confidence": 0.9}], spec=[rep], judge=[jd])
    _, run, st = go(client, headers, s)
    assert [e["quote"] for e in st["specialist"]["model_output"]["red_flags"]] == ["attached is the client list"]
    assert st["specialist"]["model_output"]["recommended_outcome"] == "HIGH_PRIORITY_ESCALATION"  # mapped from fraud + high
    assert "judge_disagrees_with_agent" in st["judge"]["decision_rule"]["rules"]
    assert run["final"]["human_review_required"]


def test_human_review_persisted_and_validated(client, headers):
    _, run, _ = go(client, headers, SAMPLE["breach"])
    rid = run["run_id"]
    assert client.post(f"/api/flow/runs/{rid}/review", json={"decision": "CONFIRM_ESCALATION", "explanation": "short"}, headers=headers).status_code == 422
    r = client.post(f"/api/flow/runs/{rid}/review", json={"decision": "CONFIRM_ESCALATION", "explanation": "Client data sent to external firm and personal email."}, headers=headers)
    assert r.status_code == 200
    got = client.get(f"/api/flow/runs/{rid}", headers=headers).json()
    assert got["review_status"] == "ESCALATION_CONFIRMED" and got["reviews"][0]["agrees_with_ai"] is True
    human = [s for s in got["stages"] if s["stage"] == "human"][0]
    assert human["status"] == "completed" and human["metrics"]["ai_human_agreement"] is True
    _, dismissed, _ = go(client, headers, SAMPLE["normal"])
    assert client.post(f"/api/flow/runs/{dismissed['run_id']}/review", json={"decision": "CONFIRM_ESCALATION", "explanation": "x" * 20}, headers=headers).status_code == 409
    assert any(x["run_id"] == rid for x in client.get("/api/flow/runs", headers=headers).json())


# ---------------------------------------------------------------- Knowledge base integration
from app.flow import knowledge
from app.flow.engine import apply_kb_rules
from app.flow.schemas import ConfidentialityReport


def test_kb_parsed_and_embedded_in_prompts():
    from app.flow import prompts as P
    assert len(knowledge.cb_codes()) == 10 and knowledge.cb_codes()["CB-01"]["default_severity"] == "critical"
    assert len(knowledge.hn_codes()) == 15 and "HN-15" in knowledge.hn_codes()
    assert "nominee_account" in knowledge.indicators() and len(knowledge.indicators()) == 16
    assert "Decision procedure" in P.CONFIDENTIALITY_PROMPT and "HN-15" in P.CONFIDENTIALITY_PROMPT
    assert "Regulatory background" not in P.CONFIDENTIALITY_PROMPT and "Appendix B" not in P.CONFIDENTIALITY_PROMPT
    assert "What is not a breach" in P.JUDGE_PROMPT and "KB" in P.CONFIDENTIALITY_VERSION


def test_kb_violation_sample_is_cb01_critical(client, headers):
    _, run, st = go(client, headers, SAMPLE["kb_violation"])
    mo = st["specialist"]["model_output"]
    assert mo["label"] == "fraud" and mo["category"] == "CB-01" and mo["severity"] == "critical"
    assert mo["category_name"] == "Insider discloses corporate MNPI (direct tip)"
    assert {f["indicator"] for f in mo["red_flags"]} >= {"explicit_nonpublic_marker", "nominee_account"}
    assert run["final"]["outcome"] == "HIGH_PRIORITY_ESCALATION" and "Victor" not in run["masked"]["body"]
    assert st["intent"]["model_output"]["primary_intent"] == "CONFIDENTIALITY_BREACH"  # MNPI is in KB scope


BODY = "Between us, the board approved the deal at $38. It hasn't been announced. Use my wife's account."


def rep(**kw):
    d = {"label": "fraud", "category": "CB-01", "severity": None, "confidence": 0.9, "evidence_strength": "STRONG",
         "red_flags": [{"quote": "It hasn't been announced", "indicator": "explicit_nonpublic_marker"}],
         "kb_tests": [{"test": "IS_PUBLIC", "answer": "NO"}, {"test": "RECIPIENT_AUTHORISED", "answer": "UNKNOWN"}]}
    d.update(kw)
    return ConfidentialityReport.model_validate(d)


def test_kb_rules_defaults_and_mapping():
    r, rules, notes, _ = apply_kb_rules(rep(), BODY, [])
    assert r.severity == "critical" and "severity_defaulted_from_kb_taxonomy" in rules
    assert r.category_name.startswith("Insider discloses") and r.recommended_outcome == "HIGH_PRIORITY_ESCALATION"
    assert any("KB 14.1" in n for n in notes)


def test_kb_rules_low_confidence_relabelled_legitimate():
    r, rules, _, _ = apply_kb_rules(rep(confidence=0.4), BODY, [])
    assert r.label == "legitimate" and r.category is None and "kb_9_2_confidence_below_0_5_relabelled_legitimate" in rules
    assert r.recommended_outcome == "DISMISS"


def test_kb_rules_ungrounded_fraud_and_invalid_codes():
    r, rules, notes, qc = apply_kb_rules(rep(red_flags=[{"quote": "never written", "indicator": "made_up"}]), BODY, [])
    assert r.label == "legitimate" and "fraud_without_grounded_red_flag_relabelled_legitimate" in rules and qc["unverifiable_quotes"] == 1
    r, rules, _, _ = apply_kb_rules(rep(category="CB-99", mitigating_or_context=[{"hn_code": "HN-77", "reason": "x"}]), BODY, [])
    assert r.category == "UNCLASSIFIED" and r.mitigating_or_context[0].hn_code is None


def test_kb_decision_tree_inconsistency_forces_review():
    r, rules, _, _ = apply_kb_rules(rep(kb_tests=[{"test": "IS_PUBLIC", "answer": "YES"}]), BODY, [])
    assert "kb_inconsistency:fraud_but_information_public" in rules


def test_hard_negative_refusal_via_live_agent(client, headers):
    s = SAMPLE["kb_refusal"]
    high = {"risk_level": "MEDIUM", "risk_score": 0.5, "confidence": 0.6, "indicators": [], "explanation": "x", "recommended_decision": "ESCALATE"}
    legit = {"label": "legitimate", "confidence": 0.9, "evidence_strength": "INSUFFICIENT", "recommended_outcome": "DISMISS",
             "mitigating_or_context": [{"quote": "I'm required to report this", "hn_code": "HN-01", "reason": "refusal"}],
             "kb_tests": [{"test": "DISCLOSES_SOLICITS_OR_ACTS", "answer": "NO"}, {"test": "HARD_NEGATIVE_APPLIES", "answer": "YES"}]}
    jd = {"judgment": "DISMISS", "confidence": 0.85, "agreement_with_agent": "AGREE"}
    fakes([high], intent=[{"primary_intent": "CONFIDENTIALITY_BREACH", "confidence": 0.7}], spec=[legit], judge=[jd])
    _, run, st = go(client, headers, s)
    assert st["specialist"]["model_output"]["mitigating_or_context"][0]["hn_code"] == "HN-01"
    assert run["final"]["outcome"] == "DISMISSED_AFTER_INVESTIGATION" and not run["final"]["human_review_required"]
    assert "HN-01" in st["specialist"]["output"]["kb"]["hn_codes"]


def test_judge_contradiction_keeps_agent_severity_and_forces_review(client, headers):
    s = SAMPLE["kb_violation"]
    high = {"risk_level": "HIGH", "risk_score": 0.9, "confidence": 0.9, "indicators": [], "explanation": "x", "recommended_decision": "ESCALATE"}
    fraud = {"label": "fraud", "category": "CB-01", "severity": "critical", "confidence": 0.95, "evidence_strength": "STRONG",
             "red_flags": [{"quote": "It hasn't been announced", "indicator": "explicit_nonpublic_marker"}]}
    jd = {"judgment": "DISMISS", "confidence": 0.95, "agreement_with_agent": "AGREE"}
    fakes([high], intent=[{"primary_intent": "CONFIDENTIALITY_BREACH", "confidence": 0.9}], spec=[fraud], judge=[jd])
    _, run, st = go(client, headers, s)
    rules = st["judge"]["decision_rule"]["rules"]
    assert "judge_dismisses_agent_fraud_label" in rules and "judge_output_internally_inconsistent" in rules
    assert run["final"]["risk_level"] == "HIGH" and run["final"]["human_review_required"]


def test_legitimate_label_moves_red_flags_to_context():
    r, rules, _, _ = apply_kb_rules(rep(label="legitimate", confidence=0.9), BODY, [])
    assert r.red_flags == [] and "legitimate_red_flags_moved_to_context" in rules
    assert any("It hasn't been announced" == c.quote for c in r.mitigating_or_context)

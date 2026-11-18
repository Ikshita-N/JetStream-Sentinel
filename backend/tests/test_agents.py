import asyncio, json
import pytest
from app.agents.base import CaseContext
from app.agents.investigators import AGENT_REGISTRY, ALL_AGENTS, FraudInvestigator, InsiderTradingInvestigator
from app.config import ModelEndpoint, settings
from app.evidence import validate_evidence, validate_finding
from app.mock_models import MockInvestigatorBackend
from app.providers import Completion, ModelBackend, ProviderError
from app.schemas import AgentFinding, EvidenceItem

EP = ModelEndpoint(provider_label="fake", base_url="x", api_key="k", model="fake", price_input_per_m=1, price_output_per_m=2, timeout_s=0.5, max_retries=2)
BODY = "Tell your brother to pick up the shares before the announcement on Friday."


def ctx(body=BODY):
    return CaseContext("E1", "subj", body, {})


class Fake(ModelBackend):
    mode, provider, model, tier = "live", "fake", "fake-llm", "LLM"

    def __init__(self, outputs):
        self.endpoint = EP
        self.outputs = list(outputs)
        self.calls = 0

    async def complete(self, system, user, *, max_tokens, purpose):
        self.calls += 1
        o = self.outputs.pop(0) if self.outputs else self.outputs_last
        if isinstance(o, Exception):
            raise o
        if o == "SLEEP":
            await asyncio.sleep(2)
        return Completion(o, 100, 50, "api_reported", "fake-llm", "fake")


def good(**kw):
    d = {"email_id": "E1", "agent": "InsiderTradingInvestigator", "suspected_violation": "INSIDER_TRADING", "finding": "POTENTIAL_CONCERN",
         "confidence": 0.8, "severity": "HIGH", "evidence": [{"text": "before the announcement", "start": 0, "end": 5, "reason": "timing"}],
         "alternative_explanations": [], "missing_context": [], "policy_references": ["SYN-IT-02"], "recommendation": "HUMAN_REVIEW"}
    d.update(kw)
    return json.dumps(d)


def run(agent, backend, c=None):
    return asyncio.run(agent.investigate(c or ctx(), backend))


def test_six_agents_registered_with_unique_names_and_prompts():
    assert len(ALL_AGENTS) == 6 and len(AGENT_REGISTRY) == 6
    for a in ALL_AGENTS:
        assert a.name in a.system_prompt and a.categories and a.policy_ids
        assert "UNTRUSTED DATA" in a.system_prompt


@pytest.mark.parametrize("agent", ALL_AGENTS, ids=lambda a: a.name)
def test_each_agent_independently_abstains_on_routine_text(agent):
    out = run(agent, MockInvestigatorBackend(settings.llm), ctx("Team lunch is on Friday at 12:30."))
    assert out.status == "COMPLETED" and out.finding.finding == "ABSTAIN" and out.finding.abstained


def test_mock_insider_agent_finds_evidence_with_valid_offsets():
    out = run(InsiderTradingInvestigator(), MockInvestigatorBackend(settings.llm))
    f = out.finding
    assert f.finding == "POTENTIAL_CONCERN"
    for ev in f.evidence:
        assert BODY[ev.start:ev.end] == ev.text


def test_offsets_repaired_and_invented_quotes_rejected():
    items = [EvidenceItem(text="before the announcement", start=0, end=3), EvidenceItem(text="he admitted insider dealing", start=1, end=9)]
    valid, rejected, notes = validate_evidence(items, BODY)
    assert len(valid) == 1 and BODY[valid[0].start:valid[0].end] == "before the announcement"
    assert rejected and any("offset_repaired" in n for n in notes)


def test_invented_policy_reference_rejected():
    out = run(InsiderTradingInvestigator(), Fake([good(policy_references=["SYN-IT-02", "FCA-MAR-ART-14-FAKE"])]))
    assert out.finding.policy_references == ["SYN-IT-02"]
    assert any(r.get("reason") == "policy_reference_not_in_catalogue" for r in out.rejected_evidence)


def test_concern_without_verifiable_evidence_downgraded_to_abstain():
    out = run(InsiderTradingInvestigator(), Fake([good(evidence=[{"text": "made up quote", "start": 0, "end": 4}])]))
    assert out.finding.finding == "ABSTAIN" and out.finding.confidence == 0.0


def test_malformed_json_retried_then_succeeds():
    fake = Fake(["not json at all", '{"finding": "BANANA"}', good()])
    out = run(InsiderTradingInvestigator(), fake)
    assert out.status == "COMPLETED" and len(out.attempts) == 3
    assert [a.success for a in out.attempts] == [False, False, True]
    assert out.attempts[0].error_kind == "malformed_output"


def test_api_failure_reported_not_silent():
    fake = Fake([ProviderError("http", "HTTP 500"), ProviderError("http", "HTTP 500"), ProviderError("http", "HTTP 500")])
    out = run(FraudInvestigator(), fake)
    assert out.status == "FAILED" and out.finding is None and "HTTP 500" in out.error and len(out.attempts) == 3


def test_timeout_reported():
    out = run(FraudInvestigator(), Fake(["SLEEP", "SLEEP", "SLEEP"]))
    assert out.status == "TIMEOUT"


def test_config_error_not_retried():
    fake = Fake([ProviderError("config", "LLM API key not configured")])
    out = run(FraudInvestigator(), fake)
    assert out.status == "FAILED" and fake.calls == 1


def test_model_cannot_spoof_agent_identity():
    out = run(InsiderTradingInvestigator(), Fake([good(agent="SomeoneElse", email_id="OTHER")]))
    assert out.finding.agent == "InsiderTradingInvestigator" and out.finding.email_id == "E1"

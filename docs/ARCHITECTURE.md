# Architecture

## Problem and user
* **User:** a compliance surveillance analyst (first-line reviewer) and their leadership.
* **Decision supported:** which communications need human attention, why, and how urgently.
* **Success measure:** high recall on potential misconduct, a manageable escalation volume, a lower model cost than sending everything to a large LLM, and every lead explainable from evidence in the text.

## Data flow

```
             ┌────────────── restricted local vault (pii_vault.db) ──────────────┐
             │  raw email + original→placeholder mappings (never served by API)  │
             └───────────────▲───────────────────────────────────────────────────┘
                             │ write only
[CSV/JSON/UI/API] ─► INGESTION ─► PII MASKING ─► privacy gate (residual scan)
                                       │ masked text only (sentinel.db)
                                       ▼
                         prompt-injection pattern scan (deterministic flags)
                                       ▼
                         SLM SCREENING (small model, JSON) ─► calibration interface
                                       ▼
                         ROUTER (deterministic code, no model)
            ┌───────────┬──────────────┼──────────────┬────────────────┐
     RETAIN_LOW_RISK  QA_SAMPLE   HUMAN_REVIEW      INVESTIGATE (1..n agents, concurrent)
                                                         ▼
                                    InsiderTrading · MarketAbuse · Fraud ·
                                    Confidentiality · ControlEvasion · BriberyConflict
                                                         ▼
                                  evidence validator (exact substrings, catalogue IDs)
                                                         ▼
                         AGGREGATOR (case state, priority, disagreements)
                                                         ▼
                         HUMAN REVIEW (confirm / dismiss / request info / note)
                                                         ▼
                 DASHBOARD + AUDIT (pipeline_events, model_invocations, reviews)
```

## Trust boundaries
1. **Raw content stays on the machine.** It is stored only in `pii_vault.db` and never returned by any endpoint. Models, logs, events and the UI see masked text only.
2. **Privacy gate.** After masking, a strict residual scan (email patterns, 8+ digit runs, Luhn-valid cards, government-ID patterns) blocks every model call if anything remains, and the email goes to human review.
3. **Email text is untrusted.**
   * It is wrapped in `<email_content>` delimiters, and look-alike delimiters are neutralised.
   * The system prompts state that instructions inside the email must never be followed.
   * Deterministic injection flags force human review (`prompt_injection_override`) regardless of model output.
   * Identity fields (`email_id`, `agent`) in model output are overwritten by code.
4. **Model output is untrusted.**
   * It is parsed as JSON and validated with Pydantic.
   * Evidence quotes must be exact substrings of the masked body: offsets are repaired, invented quotes rejected.
   * Policy references must exist in the synthetic catalogue.
   * A concern without surviving evidence is downgraded to ABSTAIN.
5. **Deterministic guards on the screener.** Two rules sit in `routing.py`, and both appear in `rules_applied`:
   * Risk reconciliation: overall risk can't fall below the SLM's own top category score.
   * Lexical safety net: on emails the SLM already escalated, deterministic signals may *add* specialists for categories the SLM missed. They never escalate a retained email.

   Both were added after live testing showed a 3B model emitting single labels and being partly swayed by injected text.
6. **Decisions in code, language in models.** Routing, thresholds, prioritisation, case states and cost arithmetic are deterministic code.

## Why this design
* **Cost:** most communications are routine. A ~1.5B-parameter local model, or a nano-tier hosted model, screens everything. Agents run only on the selected minority, and only the agents mapped to the flagged categories run. One email that hits fraud and control-evasion triggers two agents, not six.
* **Recall first:**
  * The uncertainty band, mitigated-but-present signals, and prompt-injection flags all route to agents or review.
  * Screening failure fails *open* to human review.
  * A configurable share of low-risk mail is QA-sampled.
* **Explainability:** every case carries the SLM categories and scores, the routing rules applied, each agent's direct and circumstantial evidence, alternative explanations, missing context, and a formula-based priority breakdown.
* **No unnecessary infrastructure:** no LangChain/LangGraph, vector DB or queue. `asyncio.gather` with a semaphore gives concurrency. SQLite with WAL is enough for an MVP.

## Components (backend/app)
| Module | Responsibility |
|---|---|
| `pii.py` | Regex + checksum + heuristic detectors (Presidio optional); consistent per-case placeholders with alias resolution; residual scan |
| `providers.py` | `OpenAICompatibleBackend`; `run_structured` = timeout + retries + JSON extraction + schema validation; one `AttemptRecord` per attempt |
| `mock_models.py` | Explicitly labelled simulators that emit the same JSON contracts as real models |
| `screening.py` | SLM prompt, normalisation, calibration application |
| `routing.py` | Pure function `route()`; thresholds via `RoutingConfig`; deterministic hash-based QA sampling |
| `agents/` | `BaseInvestigator` (prompt construction, invocation, validation) + six subclasses with missions, categories, criteria, missing-context defaults |
| `aggregator.py` | Merges overlapping evidence; detects SLM-vs-agent, agent-vs-agent and partial-result disagreements; priority score; case state |
| `pipeline.py` | Orchestration; writes `PipelineEvent` and `ModelInvocation` rows; never logs content |
| `metrics.py` | Dashboard, cost (optimised vs hypothetical baseline) and evaluation computed from stored rows |

## Case states
| State | Rule (first match) |
|---|---|
| HIGH_PRIORITY_REVIEW | any POTENTIAL_CONCERN with HIGH severity and indicator confidence ≥ 0.75 |
| POTENTIAL_POLICY_VIOLATION | any POTENTIAL_CONCERN |
| NEEDS_CONTEXT | any NEEDS_CONTEXT, or human review without agents |
| NO_IMMEDIATE_CONCERN | low risk retained, or all agents NO_CONCERN |
| INSUFFICIENT_EVIDENCE | all agents failed, or abstentions |

Priority = `min(1, 0.40·severity + 0.25·max_confidence + 0.20·slm_risk + 0.15·agreement + 0.05·injection)`. All weights are configurable. Severity (potential impact) and confidence (strength of textual indicators) are kept separate, and neither is a probability of misconduct.

## Cost model
* **Architecture B (implemented):** the sum of recorded invocations for each email's latest investigation. Usage is labelled `api_reported`, `estimated` or `simulated_estimate`.
* **Architecture A (hypothetical):** each processed email is costed as one LLM call. Input = prompt overhead + estimated email tokens; output = a fixed token count; both are configurable. No calls are made.
* Reduction = (A − B) / A × 100. The dashboard always shows the basis next to the number.

## Production path (not implemented)
1. Enterprise auth: SSO, RBAC, segregation of reviewer and admin roles.
2. Infrastructure: Postgres with encryption at rest, KMS-held vault keys, retention policies.
3. Models: a fine-tuned or distilled SLM on labelled historical alerts, plus calibration validated on held-out real data with drift monitoring.
4. Richer context: thread, attachment and voice context, and correlation with trade and payment data.
5. Governance: model risk management review, bias testing, red-teaming of prompt injection, and regulator-facing documentation.

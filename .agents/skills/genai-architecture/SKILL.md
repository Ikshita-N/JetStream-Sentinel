---
name: genai-architecture
description: Design or review end-to-end GenAI systems, including structured extraction, RAG, tool orchestration, evaluation, security, reliability, cost, and the path from prototype to production.
---

# GenAI architecture

Trace the current system before choosing an architecture. Read the brief and the repository's `docs/CODEBASE_STATE.md` when present, then verify affected entry points against source. Identify the user decision, data permissions, quality bar, acceptable latency and cost, available dependencies, and what happens if the model is wrong or offline.

1. Map the flow from user input through application API, data access, inference, validation, policy, persistence, and presentation. Identify trust boundaries, data ownership and where humans approve sensitive actions. Keep model credentials and tool permissions server-side.
2. Start with deterministic logic for well-defined tasks. Add one bounded, schema-validated model call for language interpretation. Choose retrieval when source grounding is required, tool calls when approved external capabilities are essential, and durable workflows when retries or long-running work span requests. Use [the architecture reference](references/architecture-review.md) for those designs or a production-readiness review.
3. Specify typed contracts, refusals and abstention, dependency timeouts, retry and failure behaviour, mock parity, and observable acceptance criteria. Size work against the hackathon schedule. Keep authoritative rules, numerical calculations, permissions and side effects in application code.
4. Deliver a short data-flow view, the decision and trade-offs, one implementable vertical slice, its evaluation cases, and the production gaps relevant to the brief. Mark assumed limits and distinguish measured results from targets. Use the existing `ai-workflows` skill for changes that focus on implementing structured extraction.

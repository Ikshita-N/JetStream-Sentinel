# GenAI architecture review

| Requirement | Architecture choice | Evidence to collect |
| --- | --- | --- |
| Interpret free text into a typed decision input | Structured inference with explicit unknowns, validators and provenance | Field-level match, abstention and invalid-output rates |
| Answer from an approved corpus | Retrieval with access filtering, versioned indexing, source links and an unsupported-answer state | Retrieval recall, grounded claims, citation accuracy and access isolation |
| Read through external tools | Server-owned operation allowlist, typed parameters, scoped identity, time and step limits | Authorization, tool failure, malformed results and latency |
| Track long-running or multi-step work | Explicit workflow state, durable job IDs, bounded retries, idempotency and resumable review | Duplicate, concurrent, partial-failure and replay cases |

## Data, inference and action boundaries

- Map input and retrieval sources, permissions, retention, redaction, region and permitted providers. Recheck access at retrieval and action time. Filter by tenant and document permissions before returning text. Treat retrieved text, tool results, user input and model output as untrusted. Keep source identity and version for externally grounded claims.
- For retrieval, define ingestion ownership, refresh and deletion, document-level permissions and how changes invalidate indexes and caches. Start with representative queries and labelled expected evidence. Tune chunking, lexical or vector retrieval, reranking and context size against retrieval and answer quality separately.
- Version prompts, schemas, model choices and eval data. Set token and output bounds, use structured validation and distinguish missing evidence from a confident answer. Route low-evidence or invalid results to an explicit abstention or review state. Keep secrets and raw request content out of logs by default.
- For tools, check each proposed operation and argument with deterministic code. A reviewer sees the exact proposed action and relevant evidence before approving anything sensitive. Use dry-run or simulated actions in this workspace. Retry only operations safe to repeat.

## Reliability, evaluation and rollout

- Set an end-to-end timeout and allocate time to retrieval, model inference and tools. Set retry limits with backoff for transient errors. Distinguish timeouts, quota failures, refusals, invalid responses and genuinely empty results. Mock mode should exercise the same user journey and declare its mode.
- Use versioned synthetic cases covering expected output, ambiguity, missing information, malicious instructions as data, inaccessible sources and dependency failure. Evaluate language quality separately from deterministic rules, tool authorization and user outcomes. Measure p50/p95 latency, input and output tokens, cost per completed workflow and fallback rate. Identify the largest bottleneck before adding caching or parallelism.
- Track a request ID, stage latency, mode, version and outcome without capturing sensitive payloads. For production designs, specify alerts, operational ownership, regression thresholds, gated rollout and rollback of model, prompt or index versions. Tie scaling, queues, caching and model tiers to measured demand or a stated capacity assumption.
- Estimate peak requests, concurrency and tokens per completed task, including retries and retrieval context. Set admission limits and backpressure before layering model calls. If streaming matters, surface progress while keeping partial output away from policy evaluation, persistence and actions until final validation.

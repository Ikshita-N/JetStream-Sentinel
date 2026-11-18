---
name: codebase-state
description: Reconcile docs/CODEBASE_STATE.md with repository changes so future Codex tasks start from current architecture, workflows, contracts, and verification evidence.
---

# Maintain codebase state

AGENTS.md calls this skill for each repository-changing task. At the start, read `docs/CODEBASE_STATE.md` and identify the likely affected components. Treat it as a map and use source as the authority.

Before finishing, reconcile the document against the final changed files, adjacent consumers, and verification results. Use Git status and diff when available. Otherwise use the task's edit record and inspect the affected paths directly. Follow the real flow across entry points, UI, APIs, schemas, inference, rules, storage, and launch or test scripts where relevant. Review whole-system relationships while keeping the update scoped to the actual change.

- Keep one concise current-state document. Update what changed in behaviour, boundaries, API and data contracts, operational commands, configuration names, or verification. Remove stale statements when responsibilities move. For a change that leaves the documented facts identical, review them and keep the document free of timestamp churn.
- Distinguish implemented capabilities, known gaps and future plans. Include actual test or browser evidence and say when a provider was only exercised through mocks. Use relative source links and never include secrets, user data, or environment file contents.
- Verify edited links against the filesystem and claims against source. Close the change with the document in sync. When returning from edits made outside Codex, inspect those edits at the next repository-changing task and reconcile any stale sections you find.

# FDE Hackathon Engineering Rules
Independent practice project, not NatWest-owned or an official design system.

## Stack
React + TypeScript + Vite frontend, FastAPI + Pydantic backend, pytest backend tests, Vitest frontend tests. Prefer no new dependencies.

## Skills during implementation

- For UI changes, use the [banking UI skill](.agents/skills/banking-ui/SKILL.md) for NatWest-inspired design and browser verification.
- For GenAI architecture decisions, use the [architecture skill](.agents/skills/genai-architecture/SKILL.md) before committing to an inference, retrieval, or orchestration design.
- Every Codex task that changes this workspace must load the [codebase state skill](.agents/skills/codebase-state/SKILL.md). Read [the living codebase document](docs/CODEBASE_STATE.md) before editing and reconcile it with the final source and verification results before finishing. Review it even for small changes and update it whenever a documented fact changes.

## Mandatory
- Clarify the actual business problem, user, inputs, outputs, risks and success measure before changing features.
- Use only synthetic data. Never invent real bank policies, approval thresholds or internal integrations.
- Never expose API keys to the browser; keep OPENAI_API_KEY server-side and out of commits.
- LLMs interpret language, deterministic code handles money and routing; human approval required for sensitive actions.
- Preserve mock mode as a fully working fallback. Never claim a live integration was verified unless tested.
- Before finishing, run backend tests, frontend tests, and frontend build. Report failures honestly.
- Build a minimal end-to-end vertical slice first. Avoid needless framework additions.
- Treat all inputs and LLM responses as untrusted; validate structured outputs.
- No real transfers, approvals, or banking transactions. Simulate sensitive actions in any challenge workflow.

## Day-of-event
The current app is a tooling smoke test. When the user supplies the event brief and asks to build, replace the demo's frontend and backend behavior with the app specified by the brief. Reuse the installed environment and any technical scaffolding permitted by the event rules. The demo's screens, scenarios and review queue are fixtures for the tooling check. Keep event data synthetic and sensitive actions simulated.

1. Read challenge and propose a 5-line MVP plan with acceptance criteria.
2. Identify which components are reusable and what must be changed.
3. Implement and test one complete flow before adding more features.
4. Preserve a working demo path and allow time to rehearse the pitch.
5. Verify event rules before reusing prebuilt code or AI assistance.

---
name: demo-resilience
description: Rehearse the starter offline and recover from provider or network failures during a hackathon demo.
---
# demo-resilience
- On Windows, start a rehearsal with `& ./scripts/start.ps1 -Mock` from the project root. It reuses installed dependencies and overrides the backend mode for the new process.
- For a tooling check, run the existing Software purchase fixture through the result and review queue. For the event app, rehearse the brief's core workflow with a challenge-specific synthetic example. Check that mock output is explicit and rendering needs only local services and assets.
- Live provider errors should surface as HTTP 503. If a provider call fails during the demo, stop the previous backend before restarting in mock mode and explain the switch. Capture a backup only if event rules permit it.

---
name: banking-ui
description: Design, implement, and visually verify NatWest-inspired React workflows for the hackathon, including responsive layouts, accessibility, and accurate AI and review states.
---
# NatWest-inspired banking UI

Start with the brief's user, task, and most important decision. Follow any organizer-supplied assets and design guidance that the event permits. Otherwise use the public design cues and browser checks in [the UI reference](references/design-and-rendering.md). The existing demo is a tooling fixture. Use the new brief to select screens and data.

1. Map the main path, decision evidence, next action, and recoverable failures before styling. Use a clear title and one primary action per step. Design for the judge viewing the core flow as well as the person operating it.
2. Reuse appropriate React primitives and define semantic CSS tokens for surfaces, text, controls, focus, and status. Keep operational data readable and use plain language. Use original prototype branding and a visible synthetic-data indicator where relevant.
3. Render only validated, supported states. Identify model suggestions, source evidence, reviewer decisions, and mock mode explicitly. Model output is untrusted text. Handle empty, loading, partial, success and error states at the component that owns them.
4. Use the browser checks in the reference before reporting that the UI renders correctly. Run the repository verification commands. Record the viewports, workflows, and accessibility checks actually exercised and any checks blocked by the environment.

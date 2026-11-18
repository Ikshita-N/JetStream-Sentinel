# Design and rendering reference

NatWest publicly documents a WCAG 2.2 AA approach, including meaningful link text, logical headings and tab order, labelled fields, and keyboard and assistive technology support. Use those as design inputs. The tonal choices below are prototype recommendations. [NatWest accessibility statement](https://www.natwest.com/accessibility/online-accessibility.html?id=2) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Visual hierarchy

- Use a restrained plum or deep purple accent, light neutral surfaces, strong text contrast, and clear section boundaries. Pick local token values and describe them as prototype choices. Use semantic colours for status with a text label. Avoid official logos and brand claims under the workspace rules.
- Use a readable sans-serif and tabular numerals for sortable numbers and amounts. Right-align comparable numeric columns. Format dates, amounts and currency with the brief's locale and known currency, using `Intl` where applicable. Display missing values explicitly. Never default an unknown amount to zero or guess a currency.
- Give each screen one purpose. Place the user's next decision and supporting facts near each other. Add navigation only when it leads to a real destination. Use a table for comparisons, a form for capture, and a details panel for sources or history if the workflow needs them.
- Keep the primary task usable on a projected laptop display and at mobile widths. Stack sections before crowding controls. Wrap long text and identifiers. Contain horizontal scrolling within dense data tables, and ensure essential row actions remain reachable.

## Interaction and accessible states

- Use native buttons, links, inputs and tables, with visible labels, accessible names, proper headings, labelled table headers and logical focus order. Keep focus visible and unobscured. Provide a keyboard path into and out of dialogs and return focus to the trigger. Use ordinary text for model output by default.
- Target WCAG 2.2 AA in the prototype. Check 4.5:1 text contrast for ordinary text, 3:1 for large text and relevant non-text visuals, and 24 × 24 CSS pixel pointer targets or the criterion's spacing and other exceptions. Test reflow at 320 CSS px and text resize at 200%. Honour reduced motion and preserve important meaning in forced colours.
- Render loading locally, preserve submitted input on a recoverable failure and prevent duplicate submission while a request runs. Associate errors with fields, explain recovery in plain language and announce asynchronous results through a suitable live region. Distinguish an unavailable queue from a genuinely empty one.
- Show inferred values as suggestions and display evidence only when present. Use an explicit unknown state for unexpected statuses. A generated recommendation never creates a success or approval state by itself. Use action labels such as “Send for review” only where the backend implements the action. Label simulated outcomes clearly.

## Browser review

1. Open the app with synthetic fixtures at roughly 1440 × 900 and 390 × 844, then test reflow at 320 CSS px. Inspect the full relevant screens and check zoom, overflow, clipped labels, fixed headers, table scrolling and long content. Verify key contrast pairs with available tooling.
2. Complete the core workflow with keyboard only. Check focus, tab order, labels, error recovery and announcements. Check headings, controls and status text in the accessibility tree when tooling exposes it.
3. Exercise loading, empty, failed and successful requests, missing fields, long model output, mock mode and any review state the brief implements. Confirm displayed values and action labels against the fixtures or actual API payloads.
4. Inspect console and network failures during the exercised paths. Fix defects in the changed flow and repeat the relevant checks. List unexercised checks explicitly. Passing tests and build alone are evidence of those checks only.

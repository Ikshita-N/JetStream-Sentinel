import { agentLabel, humanize, pct, score, usd } from "../lib/format";

test("formatters handle missing values explicitly", () => {
  expect(usd(null)).toBe("—");
  expect(pct(undefined)).toBe("—");
  expect(score(null)).toBe("—");
});

test("formatters", () => {
  expect(usd(1.5, 2)).toContain("1.50");
  expect(pct(61.666)).toBe("61.7%");
  expect(humanize("HIGH_PRIORITY_REVIEW")).toBe("High priority review");
  expect(agentLabel("InsiderTradingInvestigator")).toBe("Insider Trading");
});

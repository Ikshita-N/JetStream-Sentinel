import { segments } from "../lib/highlight";

const body = "Sell the shares before the announcement on Friday.";

test("splits text into highlighted and plain segments preserving content", () => {
  const segs = segments(body, [{ start: 0, end: 15, evidence_type: "DIRECT", text: "Sell the shares" }, { start: 16, end: 39, text: "before the announcement" }]);
  expect(segs.map((s) => s.text).join("")).toBe(body);
  expect(segs.filter((s) => s.span).map((s) => s.text)).toEqual(["Sell the shares", "before the announcement"]);
  expect(segs[0].span?.type).toBe("DIRECT");
  expect(segs[2].span?.type).toBe("CIRCUMSTANTIAL");
});

test("ignores out-of-range, overlapping and mismatched spans", () => {
  const segs = segments(body, [
    { start: 0, end: 15, text: "Sell the shares" },
    { start: 5, end: 20 },
    { start: 40, end: 999 },
    { start: 16, end: 22, text: "invented quote" },
  ]);
  expect(segs.filter((s) => s.span)).toHaveLength(1);
  expect(segs.map((s) => s.text).join("")).toBe(body);
});

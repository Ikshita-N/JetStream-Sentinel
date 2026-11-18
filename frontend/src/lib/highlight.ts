export interface Span { start: number; end: number; type: "DIRECT" | "CIRCUMSTANTIAL"; label: string; index: number }
export interface Segment { text: string; span?: Span }

/** Split text into plain / highlighted segments. Invalid or overlapping spans are skipped
 *  (the backend already validates offsets; the UI defends again and never invents text). */
export function segments(text: string, spans: { start: number; end: number; evidence_type?: string; text?: string; reasons?: string[]; reason?: string }[]): Segment[] {
  const valid = spans
    .map((s, i) => ({ ...s, i }))
    .filter((s) => Number.isInteger(s.start) && Number.isInteger(s.end) && s.start >= 0 && s.end <= text.length && s.start < s.end)
    .filter((s) => s.text === undefined || text.slice(s.start, s.end) === s.text || text.slice(s.start, s.end).includes(s.text))
    .sort((a, b) => a.start - b.start || b.end - a.end);
  const out: Segment[] = [];
  let pos = 0;
  for (const s of valid) {
    if (s.start < pos) continue;
    if (s.start > pos) out.push({ text: text.slice(pos, s.start) });
    out.push({
      text: text.slice(s.start, s.end),
      span: { start: s.start, end: s.end, type: s.evidence_type === "DIRECT" ? "DIRECT" : "CIRCUMSTANTIAL", label: (s.reasons ?? [s.reason ?? ""]).filter(Boolean).join("; "), index: s.i },
    });
    pos = s.end;
  }
  if (pos < text.length) out.push({ text: text.slice(pos) });
  return out;
}

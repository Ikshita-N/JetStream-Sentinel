import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ModeBanner, SeverityBadge, StateBadge } from "../components/ui";
import { HighlightedBody, ReviewPanel } from "../views/Detail";
import type { Investigation } from "../types";

test("mode banner labels mock mode explicitly", () => {
  render(<ModeBanner mode="MOCK" />);
  expect(screen.getByText("MOCK MODE")).toBeInTheDocument();
  expect(screen.getByText(/no language model is being called/i)).toBeInTheDocument();
});

test("mode banner labels live mode", () => {
  render(<ModeBanner mode="LIVE" />);
  expect(screen.getByText("LIVE MODE")).toBeInTheDocument();
});

test("state and severity badges render readable text", () => {
  render(<><StateBadge state="HIGH_PRIORITY_REVIEW" /><StateBadge state={null} /><SeverityBadge severity="HIGH" /></>);
  expect(screen.getByText("High priority review")).toBeInTheDocument();
  expect(screen.getByText("Not processed")).toBeInTheDocument();
  expect(screen.getByText("HIGH")).toBeInTheDocument();
});

test("evidence spans are highlighted as marks", () => {
  const body = "Please bypass the second approval today.";
  const { container } = render(
    <HighlightedBody body={body} active={null} onSelect={() => {}}
      evidence={[{ text: "bypass the second approval", start: 7, end: 33, reason: "bypass", evidence_type: "DIRECT", agents: ["X"], reasons: ["bypass"] }]} />,
  );
  const marks = container.querySelectorAll("mark");
  expect(marks).toHaveLength(1);
  expect(marks[0].textContent).toBe("bypass the second approval");
  expect(container.textContent).toBe(body);
});

const inv = {
  investigation_id: "INV-1", email_id: "E1", review_status: "PENDING_REVIEW", reviews: [],
} as unknown as Investigation;

test("review panel submits decision and shows confirmation", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...inv, review_status: "DISMISSED", reviews: [{ reviewer: "r", decision: "DISMISS_CONCERN", notes: "benign", created_at: "2026-11-18T10:00:00" }] }) });
  vi.stubGlobal("fetch", fetchMock);
  const onDone = vi.fn();
  render(<ReviewPanel inv={inv} onDone={onDone} />);
  fireEvent.change(screen.getByLabelText("Reviewer notes"), { target: { value: "benign" } });
  fireEvent.click(screen.getByRole("button", { name: "Dismiss concern" }));
  await waitFor(() => expect(onDone).toHaveBeenCalled());
  expect(screen.getByText("Recorded: Dismiss concern")).toBeInTheDocument();
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toContain("/api/investigations/E1/review");
  expect(JSON.parse(init.body)).toEqual({ decision: "DISMISS_CONCERN", notes: "benign" });
  vi.unstubAllGlobals();
});

test("review panel surfaces backend errors", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503, json: async () => ({ detail: "Backend unavailable" }) }));
  render(<ReviewPanel inv={inv} onDone={() => {}} />);
  fireEvent.click(screen.getByRole("button", { name: "Confirm concern" }));
  expect(await screen.findByText("Backend unavailable")).toBeInTheDocument();
  vi.unstubAllGlobals();
});

test("add note requires text", () => {
  render(<ReviewPanel inv={inv} onDone={() => {}} />);
  expect(screen.getByRole("button", { name: "Add note only" })).toBeDisabled();
});

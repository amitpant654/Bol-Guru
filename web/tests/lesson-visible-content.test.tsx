import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Block, Envelope, View } from "@/lib/lesson";
import Page from "@/app/student/lesson/[lessonId]/page";
import { CurrentQuestion } from "@/components/current-question";

const mocks = vi.hoisted(() => ({ api: vi.fn(), provider: null as null | ((type: string, event: Record<string, unknown>) => void), me: { role: "student" } }));
vi.mock("@/components/use-me", () => ({ useMe: () => mocks.me }));
vi.mock("next/navigation", () => ({ useParams: () => ({ lessonId: "fractions" }), useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/api", () => ({ api: mocks.api, errorMessage: String }));
vi.mock("@/lib/voice", async (original) => ({
  ...await original<typeof import("@/lib/voice")>(),
  VoiceCall: class {
    constructor(callback: typeof mocks.provider) { mocks.provider = callback; }
    async start() { return { view: initial }; }
    close() {}
  },
}));

const initial: View = {
  session_id: "session", lesson_id: "fractions", mode: "voice", locale: "en-IN", status: "active", phase: "QUESTION",
  tutor_mode: "TEACHING", awaiting: "answer", question_id: "q1", block_id: "q1", content_step: 0,
  kind: "lesson", route_lesson: null, return_lesson: null, seq: 1, state_version: 1, draft_badge: "Draft", test: null,
  messages: [{ kind: "question", text: null, item_kind: "practice_question", block_id: null, question_id: "q1", body: { prompt: "Write an equivalent fraction." }, is_draft: false }],
};
const example: Block = { block_id: "example", kind: "worked_example", title: "Equivalent fractions", text: "Multiply both parts by three.", steps: ["1/2 = 3/6"], caption: "Both bars show the same amount.", illustration_url: "/fraction.svg", illustration_alt: "Two equal shaded bars", is_draft: false };
class Events {
  static current: Events;
  onmessage: ((event: { data: string }) => void) | null = null;
  onopen: (() => void) | null = null;
  constructor() { Events.current = this; }
  close() {}
}
function publish(view: View) {
  const envelope: Envelope = { ...view, type: "step", payload: view };
  act(() => Events.current.onmessage?.({ data: JSON.stringify(envelope) }));
}
afterEach(() => vi.unstubAllGlobals());

describe("Visible lesson content during voice", () => {
  it("restores a resumed reasoning prompt without exposing worked answers or stale questions", () => {
    const question: Block = { ...example, block_id: "q1", kind: "assessment_question", text: "What fraction is equivalent?", steps: ["Hidden solution"], caption: "Hidden answer" };
    const lesson = { view: { ...initial, tutor_mode: "ASSESSMENT" as const, awaiting: "reasoning" as const, messages: [] }, log: [] };
    const { rerender } = render(<CurrentQuestion lesson={lesson} blocks={{ q1: question }} />);
    expect(screen.getByText("What fraction is equivalent?")).toBeTruthy();
    expect(screen.queryByText(/Hidden/)).toBeNull();
    rerender(<CurrentQuestion lesson={{ ...lesson, view: { ...lesson.view, awaiting: "next" } }} blocks={{ q1: question }} />);
    expect(screen.queryByText("What fraction is equivalent?")).toBeNull();
  });
  it("shows the given fraction beside a teaching question and suppresses the aid in tests", () => {
    const block: Block = { ...example, block_id: "q1", kind: "practice_question", fraction_visual: { fractions: [{ numerator: 1, denominator: 2 }], caption: "One of two equal pieces is shaded." } };
    const lesson = { view: initial, log: [] };
    const { rerender } = render(<CurrentQuestion lesson={lesson} blocks={{ q1: block }} />);
    expect(screen.getByRole("img", { name: "1 of 2 equal pieces shaded" })).toBeTruthy();
    rerender(<CurrentQuestion lesson={{ ...lesson, view: { ...initial, tutor_mode: "ASSESSMENT" } }} blocks={{ q1: block }} />);
    expect(screen.queryByRole("img")).toBeNull();
  });
  it("keeps the question with streaming speech and reasoning, follows illustrations, and recovers missed updates", async () => {
    vi.stubGlobal("EventSource", Events);
    let snapshot = initial;
    mocks.api.mockImplementation(async (url: string) => {
      if (url === "/api/student/me") return { preferred_locale: "en-IN", journey: { skills: [] } };
      if (url.includes("/resumable/")) return { resumable: false };
      if (url === "/api/health") return { voice: { configured: true, reason: null } };
      if (url.endsWith("/material")) return [example];
      if (url === "/api/lessons/session") return snapshot;
      throw new Error(`Unexpected route ${url}`);
    });
    const { container } = render(<Page />);
    const activity = () => within(container.querySelector(".current-activity") as HTMLElement);
    fireEvent.click((await screen.findAllByRole("button", { name: "Start voice lesson" }))[0]);
    await waitFor(() => expect(activity().getByText("Write an equivalent fraction.")).toBeTruthy());
    await waitFor(() => expect(Events.current).toBeTruthy());
    act(() => {
      mocks.provider?.("response.output_item.added", { item: { type: "message" } });
      mocks.provider?.("response.output_audio_transcript.delta", { delta: "Look at the denominator." });
    });
    expect(screen.getByText("Look at the denominator.")).toBeTruthy();
    expect(activity().getByText("Write an equivalent fraction.")).toBeTruthy();
    publish({ ...initial, seq: 2, state_version: 2, awaiting: "reasoning", messages: [] });
    expect(activity().getByText("Write an equivalent fraction.")).toBeTruthy();
    publish({ ...initial, seq: 3, state_version: 3, awaiting: "next", question_id: null, block_id: "example", messages: [] });
    expect(activity().queryByText("Write an equivalent fraction.")).toBeNull();
    expect(screen.getByRole("img", { name: "Two equal shaded bars" })).toBeTruthy();
    expect(screen.getByText("Multiply both parts by three.")).toBeTruthy();
    snapshot = { ...initial, seq: 4, state_version: 4, question_id: "q2", block_id: null, messages: [{ ...initial.messages[0], question_id: "q2", body: { prompt: "Now try another fraction." } }] };
    await act(async () => Events.current.onopen?.());
    expect(await activity().findByText("Now try another fraction.")).toBeTruthy();
    // An older reconnect response must not replace the latest authored screen.
    snapshot = initial;
    await act(async () => Events.current.onopen?.());
    expect(activity().getByText("Now try another fraction.")).toBeTruthy();
  });
});

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MaterialVoiceExplanation } from "@/components/material-voice-explanation";
import type { View } from "@/lib/lesson";

const mocks = vi.hoisted(() => ({ api: vi.fn(), start: vi.fn(), close: vi.fn(), pause: vi.fn(), resume: vi.fn(), provider: null as null | ((type: string, event: Record<string, unknown>) => void) }));
vi.mock("@/lib/api", () => ({ api: mocks.api, errorMessage: String }));
vi.mock("@/lib/voice", async (original) => ({ ...await original<typeof import("@/lib/voice")>(), VoiceCall: class {
  constructor(callback: typeof mocks.provider) { mocks.provider = callback; }
  start = mocks.start; close = mocks.close; pause = mocks.pause; resume = mocks.resume;
} }));
const view = { session_id: "explain", lesson_id: "lesson", mode: "voice", locale: "en-IN", phase: "EXPLAIN", status: "active", block_id: "step1", question_id: null, seq: 1, state_version: 1, awaiting: "next", messages: [] } as unknown as View;
class Events { onmessage = null; onopen = null; close() {} }
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("Voice explanation above lesson material", () => {
  it("starts only by click, explains rather than quizzes, captions speech, and supports controls", async () => {
    vi.stubGlobal("EventSource", Events);
    mocks.start.mockResolvedValue({ voice_session_id: "explain", view });
    mocks.api.mockImplementation(async (path: string, init?: { body: { action: string } }) => path === "/api/health" ? { voice: { configured: true } } : { ...view, block_id: "step2", seq: 2, status: init?.body.action === "stop" ? "ended" : "active" });
    const onView = vi.fn();
    render(<MaterialVoiceExplanation lessonId="lesson" locale="en-IN" onView={onView} />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Explain lesson by voice" }).hasAttribute("disabled")).toBe(false));
    expect(mocks.start).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Explain lesson by voice" }));
    await screen.findByRole("button", { name: "Next part" });
    expect(mocks.start).toHaveBeenCalledWith({ purpose: "student_lesson", lesson_id: "lesson", locale: "en-IN", resume: false, explanation_only: true });
    await waitFor(() => expect(onView).toHaveBeenCalledWith(view));
    act(() => mocks.provider?.("response.output_audio_transcript.delta", { delta: "The shaded parts are equal." }));
    expect(screen.getByText("The shaded parts are equal.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pause explanation" }));
    expect(mocks.pause).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Resume explanation" }));
    await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/api/lessons/explain/control", { method: "POST", body: { action: "repeat" } }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Next part" }).hasAttribute("disabled")).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Next part" }));
    await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/api/lessons/explain/control", { method: "POST", body: { action: "next" } }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Stop" }).hasAttribute("disabled")).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await screen.findByRole("button", { name: "Explain lesson by voice" });
    await waitFor(() => expect(mocks.close).toHaveBeenCalled());
  });
  it("closes a late connection when the student leaves while connecting", async () => {
    vi.stubGlobal("EventSource", Events);
    let finish: (value: unknown) => void = () => {};
    mocks.start.mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
    mocks.api.mockResolvedValue({ voice: { configured: true } });
    const { unmount } = render(<MaterialVoiceExplanation lessonId="lesson" locale="en-IN" onView={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Explain lesson by voice" }).hasAttribute("disabled")).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Explain lesson by voice" }));
    unmount();
    await act(async () => finish({ voice_session_id: "late", view }));
    expect(mocks.api).toHaveBeenCalledWith("/api/lessons/late/control", { method: "POST", body: { action: "stop" } });
  });
});

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LessonVoicePanel } from "@/components/lesson-voice-panel";

function props() {
  return {
    locale: "en-IN", available: true, active: false, busy: false, ended: false,
    offline: false, paused: false, state: "connecting" as const, status: null,
    error: null, hasLesson: false, resumable: false,
    onStart: vi.fn(), onPause: vi.fn(), onType: vi.fn(), onHinglish: vi.fn(),
  };
}

describe("Voice-first lessons", () => {
  it("starts voice only on a student gesture and keeps typing available", () => {
    const callbacks = props();
    render(<LessonVoicePanel {...callbacks} />);
    expect(callbacks.onStart).not.toHaveBeenCalled();
    fireEvent.click(screen.getAllByRole("button", { name: "Start voice lesson" })[0]);
    expect(callbacks.onStart).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Use typing" }));
    expect(callbacks.onType).toHaveBeenCalledOnce();
  });
  it("offers typed fallback when voice is unavailable", () => {
    render(<LessonVoicePanel {...props()} available={false} />);
    expect(screen.getByRole("button", { name: "Start voice lesson" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "Use typing" }).hasAttribute("disabled")).toBe(false);
    expect(screen.getByText("Keep learning by typing")).toBeTruthy();
  });
  it("offers Pause Listening instead of Type an answer during voice sessions", () => {
    const callbacks = props();
    render(<LessonVoicePanel {...callbacks} active hasLesson state="listening" />);
    expect(screen.getByRole("status").textContent).toContain("I'm listening");
    expect(screen.queryByRole("button", { name: "Type an answer" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Pause Listening" }));
    expect(callbacks.onPause).toHaveBeenCalledOnce();
    expect(callbacks.onType).not.toHaveBeenCalled();
  });
  it("offers Resume Listening when the microphone is paused", () => {
    const callbacks = props();
    render(<LessonVoicePanel {...callbacks} active hasLesson paused state="paused" />);
    fireEvent.click(screen.getByRole("button", { name: "Resume Listening" }));
    expect(callbacks.onPause).toHaveBeenCalledOnce();
  });
  it("requests a simple Hinglish explanation beside Pause Listening", () => {
    const callbacks = props();
    render(<LessonVoicePanel {...callbacks} active hasLesson state="listening" />);
    fireEvent.click(screen.getByRole("button", { name: "Explain in Hinglish (English + Hindi)" }));
    expect(callbacks.onHinglish).toHaveBeenCalledOnce();
    expect(callbacks.onPause).not.toHaveBeenCalled();
  });
  it("lets a typed lesson start a Hinglish voice explanation", () => {
    const callbacks = props();
    render(<LessonVoicePanel {...callbacks} hasLesson />);
    const button = screen.getByRole("button", { name: "Explain in Hinglish (English + Hindi)" });
    expect(button.hasAttribute("disabled")).toBe(false);
    fireEvent.click(button);
    expect(callbacks.onHinglish).toHaveBeenCalledOnce();
  });
  it("does not offer a Hinglish call when voice is unavailable", () => {
    render(<LessonVoicePanel {...props()} hasLesson available={false} />);
    expect(screen.getByRole("button", { name: "Explain in Hinglish (English + Hindi)" }).hasAttribute("disabled")).toBe(true);
  });
  it("disables explanation changes during a chapter test", () => {
    render(<LessonVoicePanel {...props()} active hasLesson assessment />);
    expect(screen.getByRole("button", { name: "Explain in Hinglish (English + Hindi)" }).hasAttribute("disabled")).toBe(true);
  });
  it("disables starting a call while offline or connecting", () => {
    render(<LessonVoicePanel {...props()} busy />);
    for (const button of screen.getAllByRole("button")) expect(button.hasAttribute("disabled")).toBe(true);
  });
});

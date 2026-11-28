import { describe, expect, it } from "vitest";
import { nextVoiceState, Timings } from "@/lib/voice";

describe("voice state (UX-04)", () => {
  it("follows provider events", () => {
    let s = nextVoiceState("connecting", "session.created");
    expect(s).toBe("listening");
    s = nextVoiceState(s, "input_audio_buffer.speech_started");
    expect(s).toBe("hearing");
    s = nextVoiceState(s, "input_audio_buffer.speech_stopped");
    expect(s).toBe("thinking");
    s = nextVoiceState(s, "output_audio_buffer.started");
    expect(s).toBe("speaking");
    expect(nextVoiceState(s, "output_audio_buffer.stopped")).toBe("listening");
    expect(nextVoiceState(s, "rate_limits.updated")).toBe("speaking");
  });

  it("stays paused or ended whatever the provider says", () => {
    expect(nextVoiceState("paused", "output_audio_buffer.started")).toBe("paused");
    expect(nextVoiceState("ended", "input_audio_buffer.speech_started")).toBe("ended");
  });
});

describe("timings (OBS-01)", () => {
  it("measures time to first audio and each turn", () => {
    const t = new Timings(1000);
    t.observe("output_audio_buffer.started", 1800);
    t.observe("input_audio_buffer.speech_stopped", 5000);
    t.observe("output_audio_buffer.started", 5650);
    t.observe("output_audio_buffer.started", 9000); // no child turn before it: not a turn latency
    expect(t.ttfaMs).toBe(800);
    expect(t.turnLatencyMs).toEqual([650]);
  });
});

describe("REL-01: no voice without a secure context", () => {
  it("refuses before touching the microphone, with a text-mode message", async () => {
    Object.defineProperty(window, "isSecureContext", { value: false, configurable: true });
    const { VoiceCall, VoiceError } = await import("@/lib/voice");
    const err = await new VoiceCall(() => {}).start({ purpose: "student_lesson", lesson_id: "l", locale: "en-IN", resume: false }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(VoiceError);
    expect((err as InstanceType<typeof VoiceError>).kind).toBe("insecure");
    expect((err as Error).message).toContain("text mode");
  });
});

// Browser side of a voice call, a lesson or the parent assistant (VOICE-01, VOICE-04, REL-01): mic, RTCPeerConnection, the
// "oai-events" data channel, SDP offer -> POST /api/voice/session -> apply the answer.
// Audio flows browser <-> provider directly; tools never run here (VOICE-06). The data channel
// is only read for speaking/listening state and timing, plus cancel/clear on pause.
// Event names: docs/research/openai-realtime.md §C, §D.

import { api } from "@/lib/api";
import type { View } from "@/lib/lesson";

export type VoiceState = "connecting" | "listening" | "hearing" | "thinking" | "speaking" | "paused" | "ended";

// ADR-0009: what the worker tells the browser about the voice link (never the lesson state).
export type VoiceStatus = "reconnecting" | "restored" | "lost" | "busy" | "silence_paused";
export const VOICE_STATUS_TEXT: Record<VoiceStatus, string> = {
  reconnecting: "Reconnecting voice…",
  restored: "Voice reconnected.",
  lost: "Voice connection lost. Your place is saved: resume voice or keep going in text mode.",
  busy: "Voice is busy, trying again…",
  silence_paused: "Paused because it was quiet. Press Resume when you're ready.",
};

export const VOICE_LABEL: Record<VoiceState, string> = {
  connecting: "Connecting…",
  listening: "Your turn: I'm listening",
  hearing: "Listening…",
  thinking: "Thinking…",
  speaking: "Speaking…",
  paused: "Paused",
  ended: "Voice call ended",
};

/** UX-04: the visible state, from provider events on the data channel. */
export function nextVoiceState(prev: VoiceState, eventType: string): VoiceState {
  if (prev === "paused" || prev === "ended") return prev;
  switch (eventType) {
    case "input_audio_buffer.speech_started":
      return "hearing";
    case "input_audio_buffer.speech_stopped":
      return "thinking";
    case "output_audio_buffer.started":
      return "speaking";
    case "output_audio_buffer.stopped":
    case "session.created":
      return "listening";
    default:
      return prev;
  }
}

/** OBS-01 timing: time to first audio, and end of child speech -> first tutor audio. */
export class Timings {
  private startedAt: number;
  private speechStoppedAt: number | null = null;
  ttfaMs: number | null = null;
  turnLatencyMs: number[] = [];

  constructor(now: number) {
    this.startedAt = now;
  }

  observe(eventType: string, now: number): void {
    if (eventType === "input_audio_buffer.speech_stopped") this.speechStoppedAt = now;
    if (eventType === "output_audio_buffer.started") {
      if (this.ttfaMs === null) this.ttfaMs = Math.round(now - this.startedAt);
      if (this.speechStoppedAt !== null) {
        this.turnLatencyMs.push(Math.round(now - this.speechStoppedAt));
        this.speechStoppedAt = null;
      }
    }
  }
}

export type VoiceFailure = "insecure" | "unsupported" | "denied" | "no_device" | "server";

export class VoiceError extends Error {
  constructor(
    public kind: VoiceFailure,
    message: string,
  ) {
    super(message);
  }
}

export const FAILURE_TEXT: Record<Exclude<VoiceFailure, "server">, string> = {
  insecure: "Voice needs a secure (https or localhost) page. You can keep learning in text mode.",
  unsupported: "This browser cannot do voice calls. You can keep learning in text mode.",
  denied: "Microphone permission was denied. You can keep learning in text mode.",
  no_device: "No microphone was found. You can keep learning in text mode.",
};

export type SessionBody =
  | { purpose: "student_lesson"; lesson_id: string; locale: string; resume: boolean; explanation_only?: boolean; explanation_style?: "default" | "hinglish"; kind?: "lesson" | "revision"; return_to?: string | null }
  | { purpose: "parent_assistant"; locale: string };
export type SessionReply = { sdp_answer: string; voice_session_id: string; view: View | null };

export class VoiceCall {
  private pc: RTCPeerConnection | null = null;
  private dc: RTCDataChannel | null = null;
  private stream: MediaStream | null = null;
  private audio: HTMLAudioElement | null = null;
  timings: Timings | null = null;

  speaking = false;

  constructor(
    private onProviderEvent: (type: string, event: Record<string, unknown>) => void,
    private onConnection: (state: RTCPeerConnectionState) => void = () => {},
  ) {}

  async start(body: SessionBody): Promise<SessionReply> {
    if (!window.isSecureContext) throw new VoiceError("insecure", FAILURE_TEXT.insecure);
    if (!navigator.mediaDevices?.getUserMedia || typeof RTCPeerConnection === "undefined")
      throw new VoiceError("unsupported", FAILURE_TEXT.unsupported);
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      if (name === "NotFoundError" || name === "OverconstrainedError") throw new VoiceError("no_device", FAILURE_TEXT.no_device);
      throw new VoiceError("denied", FAILURE_TEXT.denied);
    }
    const pc = new RTCPeerConnection();
    this.pc = pc;
    pc.onconnectionstatechange = () => this.onConnection(pc.connectionState); // REL-07
    this.audio = document.createElement("audio");
    this.audio.autoplay = true;
    pc.ontrack = (e) => {
      if (this.audio) this.audio.srcObject = e.streams[0];
    };
    for (const track of this.stream.getAudioTracks()) pc.addTrack(track, this.stream);
    // Created before the offer so it is part of the SDP (research §D).
    this.dc = pc.createDataChannel("oai-events");
    this.dc.onmessage = (m) => {
      try {
        const event = JSON.parse(String(m.data)) as Record<string, unknown>;
        const type = String(event.type ?? "");
        if (type === "output_audio_buffer.started") this.speaking = true;
        if (type === "output_audio_buffer.stopped" || type === "output_audio_buffer.cleared") this.speaking = false;
        this.timings?.observe(type, performance.now());
        this.onProviderEvent(type, event);
      } catch {
        // ignore non-JSON frames
      }
    };
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    this.timings = new Timings(performance.now());
    const reply = await api<SessionReply>("/api/voice/session", {
      method: "POST",
      body: { sdp: offer.sdp, ...body },
    });
    await pc.setRemoteDescription({ type: "answer", sdp: reply.sdp_answer });
    return reply;
  }

  private send(event: object): void {
    if (this.dc?.readyState === "open") this.dc.send(JSON.stringify(event));
  }

  /** Pause: mute the mic, stop the reply and clear unplayed audio (research §D barge-in). */
  pause(): void {
    for (const t of this.stream?.getAudioTracks() ?? []) t.enabled = false;
    this.send({ type: "response.cancel" });
    this.send({ type: "output_audio_buffer.clear" });
  }

  /** UX-03 push-to-talk (research §D): press clears the buffer and stops the tutor talking. */
  pttPress(): void {
    if (this.speaking) {
      this.send({ type: "response.cancel" });
      this.send({ type: "output_audio_buffer.clear" });
    }
    this.send({ type: "input_audio_buffer.clear" });
    for (const t of this.stream?.getAudioTracks() ?? []) t.enabled = true;
  }

  /** Release commits what was said and asks for a reply. */
  pttRelease(): void {
    this.send({ type: "input_audio_buffer.commit" });
    this.send({ type: "response.create" });
  }

  resume(): void {
    for (const t of this.stream?.getAudioTracks() ?? []) t.enabled = true;
  }

  close(): void {
    for (const t of this.stream?.getTracks() ?? []) t.stop();
    this.dc?.close();
    this.pc?.close();
    if (this.audio) this.audio.srcObject = null;
    this.pc = this.dc = this.stream = this.audio = null;
  }
}

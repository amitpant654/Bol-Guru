"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import type { Envelope, View } from "@/lib/lesson";
import { words } from "@/lib/journey";
import { nextVoiceState, VoiceCall, type VoiceState } from "@/lib/voice";

export function MaterialVoiceExplanation({ lessonId, locale, onView }: {
  lessonId: string; locale: string; onView: (view: View | null) => void;
}) {
  const call = useRef<VoiceCall | null>(null);
  const session = useRef<string | null>(null);
  const alive = useRef(true);
  const [view, setView] = useState<View | null>(null);
  const [state, setState] = useState<VoiceState>("ended");
  const [available, setAvailable] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const t = (en: string, hi: string) => words(locale, en, hi);
  const active = state !== "ended" && view?.status !== "ended";
  const sessionId = view?.session_id;

  useEffect(() => {
    let disposed = false;
    api<{ voice: { configured: boolean; reason: string | null } }>("/api/health").then(
      (health) => { if (!disposed) { setAvailable(health.voice.configured); if (!health.voice.configured) setError(health.voice.reason); } },
      (e) => { if (!disposed) { setAvailable(false); setError(errorMessage(e)); } },
    );
    return () => { disposed = true; };
  }, []);
  useEffect(() => {
    onView(view);
    if (view?.status === "ended") { call.current?.close(); call.current = null; session.current = null; }
  }, [view, onView]);
  useEffect(() => {
    if (!sessionId || view?.status === "ended") return;
    let disposed = false;
    const accept = (next: View) => { if (!disposed) setView((previous) => previous && next.seq < previous.seq ? previous : next); };
    const events = new EventSource(`/api/lessons/${sessionId}/events`);
    events.onopen = () => { api<View>(`/api/lessons/${sessionId}`).then(accept, (e) => { if (!disposed) setError(errorMessage(e)); }); };
    events.onmessage = (event) => {
      const data = JSON.parse(event.data) as Envelope;
      if (data.type === "voice_status" && (data as Envelope & { status?: string }).status === "silence_paused") { call.current?.pause(); setState("paused"); }
      if (data.type === "step" && data.session_id === sessionId) accept(data.payload as View);
    };
    return () => { disposed = true; events.close(); };
  }, [sessionId, view?.status]);
  useEffect(() => { alive.current = true; return () => {
    alive.current = false;
    call.current?.close();
    if (session.current) void api(`/api/lessons/${session.current}/control`, { method: "POST", body: { action: "stop" } }).catch(() => {});
    onView(null);
  }; }, [onView]);

  async function start() {
    if (call.current) return;
    setBusy(true); setError(null); setCaption(""); setView(null); setState("connecting");
    const voice = new VoiceCall((type, event) => {
      setState((previous) => nextVoiceState(previous, type));
      if (type === "response.output_item.added" && (event.item as { type?: string } | undefined)?.type === "message") setCaption("");
      if (type === "response.output_audio_transcript.delta" && typeof event.delta === "string") { const delta = event.delta; setCaption((previous) => previous + delta); }
      if (type === "response.output_audio_transcript.done" && typeof event.transcript === "string") setCaption(event.transcript);
    }, (connection) => {
      if (connection === "failed") { setError(t("Voice connection lost. Stop and start again, or keep reading.", "आवाज़ का संपर्क टूट गया। रोककर फिर शुरू करें या पढ़ना जारी रखें।")); }
    });
    call.current = voice;
    try {
      const reply = await voice.start({ purpose: "student_lesson", lesson_id: lessonId, locale, resume: false, explanation_only: true });
      if (!alive.current) { voice.close(); void api(`/api/lessons/${reply.voice_session_id}/control`, { method: "POST", body: { action: "stop" } }).catch(() => {}); return; }
      session.current = reply.voice_session_id;
      setView(reply.view);
    } catch (e) { voice.close(); call.current = null; setState("ended"); setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function control(action: "next" | "repeat" | "resume" | "stop") {
    if (!session.current) return;
    setBusy(true); setError(null);
    try { setView(await api<View>(`/api/lessons/${session.current}/control`, { method: "POST", body: { action } })); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function togglePause() {
    if (state === "paused") { call.current?.resume(); setState("listening"); await control(view?.status === "paused" ? "resume" : "repeat"); }
    else { call.current?.pause(); setState("paused"); }
  }

  return <section className="card material-voice" aria-label={t("Voice explanation", "बोलकर समझें")}>
    <p className="eyebrow">{t("Listen and understand", "सुनें और समझें")}</p>
    <h2>{t("Let your tutor explain the lesson", "शिक्षक से पाठ समझें")}</h2>
    <p>{t("Listen to the explanations and illustrations above your practice. Say “next” or use Next part when you are ready to move on.", "पहले पाठ और चित्रों को समझें। आगे बढ़ने के लिए “अगला” बोलें या अगला भाग चुनें।")}</p>
    {!active ? <button type="button" disabled={busy || available !== true} onClick={start}>{t("Explain lesson by voice", "पाठ बोलकर समझाएँ")}</button> : <div className="course-actions">
      <p role="status">{state === "connecting" ? t("Connecting…", "जुड़ रहे हैं…") : state === "paused" ? t("Paused", "विराम") : state === "speaking" ? t("Your tutor is explaining…", "शिक्षक समझा रहे हैं…") : t("Ask about this explanation or say next.", "इस भाग के बारे में पूछें या अगला बोलें।")}</p>
      <button className="secondary" disabled={busy} onClick={togglePause}>{state === "paused" ? t("Resume explanation", "फिर से सुनें") : t("Pause explanation", "समझाना रोकें")}</button>
      <button className="secondary" disabled={busy || !view || state === "paused"} onClick={() => control("next")}>{t("Next part", "अगला भाग")}</button>
      <button className="secondary" disabled={busy} onClick={() => { call.current?.close(); call.current = null; setState("ended"); void control("stop"); }}>{t("Stop", "रोकें")}</button>
    </div>}
    {available === null && <p role="status">{t("Checking voice availability…", "आवाज़ की सुविधा जाँच रहे हैं…")}</p>}
    {error && <p role="alert">{error}</p>}
    {caption && <p className="caption">{caption}</p>}
    <p className="note">{t("AI voice. Questions and answer practice are below the lesson.", "AI की आवाज़। सवालों का अभ्यास पाठ के नीचे है।")}</p>
  </section>;
}

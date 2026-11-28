"use client";

// PARENT-01 voice assistant panel and the SPEC §6.2 schedule-change preview card.
// The assistant only proposes changes; this card (or the guardian's own spoken "yes", checked on
// the server) confirms them. Spoken figures that don't match the report are flagged (RPT-03).

import { useEffect, useRef, useState } from "react";
import { api, errorMessage, type Student } from "@/lib/api";
import { remaining, slotText, type Preview } from "@/lib/report";
import { nextVoiceState, VOICE_LABEL, VOICE_STATUS_TEXT, VoiceCall, VoiceError, type VoiceState, type VoiceStatus } from "@/lib/voice";

type Health = { voice: { configured: boolean; reason: string | null } };
type ParentEvent =
  | { type: "preview" | "preview_confirmed"; preview: Preview }
  | { type: "figure_mismatch"; unmatched: string[] }
  | { type: "voice_status"; status: VoiceStatus };

export function PreviewCard({
  preview,
  childName,
  now,
  onConfirmed,
}: {
  preview: Preview;
  childName: string;
  now: number;
  onConfirmed: (p: Preview) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const left = remaining(preview.expires_at, now);
  const confirmed = preview.status === "confirmed";
  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      onConfirmed(await api<Preview>(`/api/schedule-previews/${preview.preview_id}/confirm`, { method: "POST" }));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel preview-card" aria-labelledby="preview-h">
      <h3 id="preview-h">Schedule change for {childName}</h3>
      <p className={confirmed ? "ok-text" : "note"} aria-live="polite">
        {confirmed
          ? "Saved."
          : left
            ? `Not saved yet. Confirm within ${left}, or say "yes".`
            : "This preview expired. Nothing was changed; ask again for a new preview."}
      </p>
      <ul className="diff">
        {preview.removed.map((s) => (
          <li key={`r-${slotText(s)}`}>
            <span className="badge">before</span> <del>{slotText(s)}</del>
          </li>
        ))}
        {preview.added.map((s) => (
          <li key={`a-${slotText(s)}`}>
            <span className="badge">after</span> <ins>{slotText(s)}</ins>
          </li>
        ))}
      </ul>
      {!confirmed && left && (
        <button type="button" className="big" onClick={confirm} disabled={busy}>
          Confirm change
        </button>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </section>
  );
}

export function ParentVoice({
  childId,
  family,
  onScheduleChanged,
}: {
  childId: string;
  family: Student[];
  onScheduleChanged: () => void;
}) {
  const [health, setHealth] = useState<Health | null>(null);
  const [on, setOn] = useState(false);
  const [state, setState] = useState<VoiceState>("connecting");
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mismatches, setMismatches] = useState<string[][]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [locale, setLocale] = useState("en-IN");
  const call = useRef<VoiceCall | null>(null);
  const events = useRef<EventSource | null>(null);
  const session = useRef<string | null>(null);

  useEffect(() => {
    api<Health>("/api/health").then(setHealth).catch(() => setHealth(null));
    api<Preview | undefined>(`/api/students/${childId}/schedule-preview`)
      .then((p) => setPreview(p ?? null))
      .catch(() => undefined);
  }, [childId]);

  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => () => void stop(), []);

  function confirmed(p: Preview) {
    setPreview(p);
    onScheduleChanged();
  }

  async function start() {
    setError(null);
    setState("connecting");
    const c = new VoiceCall(
      (type, event) => {
        setState((s) => nextVoiceState(s, type));
        if (type === "response.output_audio_transcript.done" && typeof event.transcript === "string") setSaid(event.transcript);
      },
      (s) => {
        if (s === "failed") {
          void stop();
          setError("Voice connection failed. Try again.");
        }
      },
    );
    call.current = c;
    try {
      const reply = await c.start({ purpose: "parent_assistant", locale });
      session.current = reply.voice_session_id;
      const es = new EventSource(`/api/parent/voice/${reply.voice_session_id}/events`);
      es.onmessage = (m) => {
        const e = JSON.parse(String(m.data)) as ParentEvent;
        if (e.type === "preview") setPreview(e.preview);
        if (e.type === "preview_confirmed") confirmed(e.preview);
        if (e.type === "figure_mismatch") setMismatches((xs) => [...xs, e.unmatched]);
        if (e.type === "voice_status") setStatus(e.status);
      };
      events.current = es;
      setOn(true);
    } catch (e) {
      c.close();
      call.current = null;
      setError(e instanceof VoiceError ? e.message.replace(" You can keep learning in text mode.", "") : errorMessage(e));
    }
  }

  async function stop() {
    const sid = session.current;
    session.current = null;
    events.current?.close();
    events.current = null;
    const t = call.current?.timings;
    call.current?.close();
    call.current = null;
    setOn(false);
    setState("ended");
    if (!sid) return;
    await api(`/api/voice/parent/${sid}/stop`, { method: "POST" }).catch(() => undefined);
    if (t && (t.ttfaMs !== null || t.turnLatencyMs.length)) // OBS-01
      await api(`/api/voice/parent/${sid}/metrics`, { method: "POST", body: { ttfa_ms: t.ttfaMs, turn_latency_ms: t.turnLatencyMs.slice(-50) } }).catch(() => undefined);
  }

  const configured = health?.voice.configured ?? false;
  const nameOf = (id: string) => family.find((c) => c.id === id)?.display_name ?? "another child";
  return (
    <section aria-labelledby="assistant-h">
      <h2 id="assistant-h">Ask by voice</h2>
      <p className="note">
        Ask about progress (&quot;How did Maths go this month?&quot;) or change the schedule (&quot;Move Wednesday Science to 7
        PM&quot;). Changes are saved only after you confirm.
      </p>
      {health === null ? (
        <p className="note">Checking voice…</p>
      ) : !configured ? (
        <p className="note" role="status">
          Voice unavailable: {health.voice.reason}
        </p>
      ) : on ? (
        <>
          <p className="voice-state" aria-live="polite" data-voice-state={state}>
            {VOICE_LABEL[state]}
            {status ? ` · ${VOICE_STATUS_TEXT[status]}` : ""}
          </p>
          {said && <p className="caption">Assistant: {said}</p>}
          <button type="button" className="secondary" onClick={stop}>
            End voice
          </button>
        </>
      ) : (
        <div className="report-controls">
          <label>
            Language
            <select value={locale} onChange={(e) => setLocale(e.target.value)}>
              <option value="en-IN">English</option>
              <option value="hi-IN">हिन्दी</option>
            </select>
          </label>
          <button type="button" className="big" onClick={start}>
            Start voice assistant
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {mismatches.length > 0 && (
        <p role="alert" className="warn">
          The assistant said a number that is not in the report ({mismatches.flat().join(", ")}). Trust the figures on this
          page; this was logged.
        </p>
      )}
      {preview && <PreviewCard preview={preview} childName={nameOf(preview.child_id)} now={now} onConfirmed={confirmed} />}
    </section>
  );
}

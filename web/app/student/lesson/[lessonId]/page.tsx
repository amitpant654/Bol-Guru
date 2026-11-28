"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { LessonMessage } from "@/components/lesson-message";
import { MaterialViewer } from "@/components/material-viewer";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { acceptView, applyEnvelope, emptyLesson, newAttemptKey, type Block, type Envelope, type LessonState, type View } from "@/lib/lesson";
import { nextVoiceState, VOICE_LABEL, VOICE_STATUS_TEXT, VoiceCall, VoiceError, type VoiceState, type VoiceStatus } from "@/lib/voice";

type Resumable = { resumable: boolean; phase: string | null; tutor_mode: string | null; test_index: number | null };
type VoiceHealth = { configured: boolean; reason: string | null };
type Action = "next" | "pause" | "resume" | "repeat" | "hint" | "stop" | "test";

function statusText(v: View, voice: boolean): string {
  if (v.status === "ended") return "Lesson ended. Your place is saved.";
  if (v.status === "paused") return "Paused";
  if (v.awaiting === "confirmation") return "Your turn: say yes or no";
  if (v.awaiting === "reasoning") return "Your turn: explain how you got it";
  if (v.awaiting === "answer") return voice ? "Your turn: say or type your answer" : "Your turn: type your answer";
  if (v.awaiting === "next") return "Press Continue when you are ready";
  return "";
}

function LessonPage() {
  const me = useMe(["student"]);
  const { lessonId } = useParams<{ lessonId: string }>();
  const params = useSearchParams();
  const wantsTest = params.get("test") === "1";
  const wantsRevision = params.get("revision") === "1";
  const returnTo = params.get("return");
  const [blocks, setBlocks] = useState<Record<string, Block>>({});
  const [tutorSaid, setTutorSaid] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus | null>(null);
  const [ptt, setPtt] = useState(false);
  const recallUsed = useRef(false);
  const [locale, setLocale] = useState<string | null>(null);
  const [resume, setResume] = useState<Resumable | null>(null);
  const [lesson, setLesson] = useState<LessonState>(emptyLesson);
  const [voice, setVoice] = useState<VoiceHealth | null>(null);
  const [answer, setAnswer] = useState("");
  const [doubtText, setDoubtText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const logEnd = useRef<HTMLLIElement>(null);
  const call = useRef<VoiceCall | null>(null);
  const [voiceOn, setVoiceOn] = useState(false);
  const [voiceState, setVoiceState] = useState<VoiceState>("connecting");
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const v = lesson.view;

  // Text mode shows HTTP responses. In voice mode the same transition also arrives over SSE, so
  // views go through the ENG-08 envelope check and are shown once.
  const show = useCallback(
    (view: View) =>
      setLesson((s) =>
        view.mode === "voice" && s.view?.session_id === view.session_id
          ? applyEnvelope(s, { session_id: view.session_id, lesson_id: view.lesson_id, block_id: view.block_id, question_id: view.question_id, seq: view.seq, state_version: view.state_version, type: "step", payload: view })
          : acceptView(s, view),
      ),
    [],
  );
  const sessionId = v?.session_id;

  // UX-01: the authored blocks of this session (refetched when the language changes).
  const sessionLocale = v?.locale;
  useEffect(() => {
    if (!sessionId) return;
    api<Block[]>(`/api/lessons/${sessionId}/material`).then(
      (list) => setBlocks(Object.fromEntries(list.map((b) => [b.block_id, b]))),
      () => setBlocks({}),
    );
  }, [sessionId, sessionLocale]);

  // VOICE-07: UI events from the worker (Redis -> API SSE -> here), ENG-08 envelope.
  useEffect(() => {
    if (!voiceOn || !sessionId) return;
    const known = new Set(Object.keys(blocks));
    const es = new EventSource(`/api/lessons/${sessionId}/events`);
    es.onmessage = (e) => {
      const data = JSON.parse(e.data) as Envelope & { status?: VoiceStatus };
      if (data.type === "voice_status" && data.status) {
        setVoiceStatus(data.status); // ADR-0009: honest link state, never a lesson change
        if (data.status === "silence_paused") {
          call.current?.pause();
          setVoiceState("paused");
        }
        return;
      }
      setLesson((s) => applyEnvelope(s, data, known.size ? known : undefined));
    };
    return () => es.close();
  }, [voiceOn, sessionId, blocks]);

  // UX-04: offline is a visible state too.
  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  useEffect(() => () => call.current?.close(), []);

  useEffect(() => {
    if (!me) return;
    api<{ preferred_locale: string }>("/api/student/me").then((h) => setLocale(h.preferred_locale));
    api<Resumable>(`/api/lessons/resumable/${encodeURIComponent(lessonId)}`).then(setResume, (e) => setError(errorMessage(e)));
    api<{ voice: VoiceHealth }>("/api/health").then((h) => setVoice(h.voice), () => setVoice({ configured: false, reason: "server unreachable" }));
  }, [me, lessonId]);

  useEffect(() => {
    // Block body on purpose: scrollIntoView may return a Promise, which must not become the cleanup.
    void logEnd.current?.scrollIntoView?.({ block: "end" });
  }, [lesson.log.length]);

  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(errorMessage(e));
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function start(fromCheckpoint: boolean) {
    const body = { lesson_id: lessonId, locale, resume: fromCheckpoint, kind: wantsRevision ? "revision" : "lesson", return_to: returnTo };
    const view = await run(() => api<View>("/api/lessons", { method: "POST", body }));
    if (!view) return;
    show(view);
    if (wantsTest && !fromCheckpoint) await control("test", view.session_id);
  }

  async function control(action: Action, id = v?.session_id) {
    if (!id) return;
    if (action === "pause") {
      call.current?.pause();
      if (call.current) setVoiceState("paused");
    }
    if (action === "resume" && call.current) {
      call.current.resume();
      setVoiceState("listening");
    }
    const view = await run(() => api<View>(`/api/lessons/${id}/control`, { method: "POST", body: { action } }));
    if (view) show(view);
  }

  async function startVoice() {
    setVoiceError(null);
    setVoiceState("connecting");
    const c = new VoiceCall(
      (type, event) => {
        setVoiceState((s) => nextVoiceState(s, type));
        // UX-05: the provider's transcript of what the tutor said (research §C), as a caption.
        if (type === "response.output_audio_transcript.done" && typeof event.transcript === "string") setTutorSaid(event.transcript);
      },
      (state) => {
        // REL-07: a failed WebRTC link gets one automatic new call from the checkpoint.
        if (state === "failed") void recoverCall();
      },
    );
    call.current = c;
    setBusy(true);
    try {
      // Switching from text keeps the place: the text session is checkpointed and resumed.
      const reply = await c.start({ purpose: "student_lesson", lesson_id: lessonId, locale: v?.locale ?? locale ?? "en-IN", resume: !!v || !!resume?.resumable });
      const view = reply.view as View; // always present for student_lesson
      setLesson((s) => acceptView(s, view));
      setVoiceOn(true);
      if (wantsTest && !v && !resume?.resumable) await control("test", view.session_id);
    } catch (e) {
      c.close();
      call.current = null;
      setVoiceError(e instanceof VoiceError ? e.message : errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function recoverCall() {
    if (recallUsed.current) {
      await stopVoice();
      setVoiceError("Voice connection failed. Try voice again, or keep going in text mode.");
      return;
    }
    recallUsed.current = true;
    setVoiceStatus("reconnecting");
    await stopVoice();
    await startVoice();
  }

  async function togglePtt(on: boolean) {
    setPtt(on);
    if (v) await api(`/api/lessons/${v.session_id}/control`, { method: "POST", body: { action: on ? "ptt_on" : "ptt_off" } }).catch(() => undefined);
  }

  async function changeLocale(target: string) {
    if (!v) return;
    const r = await run(() => api<{ view: View }>(`/api/lessons/${v.session_id}/locale`, { method: "POST", body: { locale: target } }));
    if (r) show(r.view);
  }

  async function stopVoice() {
    const c = call.current;
    call.current = null;
    setVoiceOn(false);
    setVoiceState("ended");
    if (!c) return;
    c.close();
    const t = c.timings;
    if (t && v && (t.ttfaMs !== null || t.turnLatencyMs.length))
      await api(`/api/lessons/${v.session_id}/metrics`, { method: "POST", body: { ttfa_ms: t.ttfaMs, turn_latency_ms: t.turnLatencyMs.slice(-50) } }).catch(() => undefined);
  }

  async function switchToText() {
    await stopVoice();
    await start(true);
  }

  // When the lesson ends, let the goodbye finish, then hang up (the server already checkpointed).
  const ended = v?.status === "ended";
  useEffect(() => {
    if (!voiceOn || !ended) return;
    const timer = setTimeout(() => void stopVoice(), voiceState === "speaking" ? 10_000 : 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voiceOn, ended, voiceState]);

  async function nextStep() {
    if (!v?.block_id) return;
    const view = await run(() => api<View>(`/api/lessons/${v.session_id}/step`, { method: "POST", body: { block_id: v.block_id, step_index: v.content_step + 1 } }));
    if (view) show(view);
  }

  // SCN-SCI-01: a question about the lesson, answered only from served content (ADR-0008).
  async function askDoubt() {
    if (!v || !doubtText.trim()) return;
    const r = await run(() => api<{ view: View }>(`/api/lessons/${v.session_id}/doubt`, { method: "POST", body: { text: doubtText.trim() } }));
    if (r) {
      show(r.view);
      setDoubtText("");
    }
  }

  async function send(text: string) {
    if (!v || !text.trim()) return;
    const key = newAttemptKey();
    const r = await run(() => api<{ view: View }>(`/api/lessons/${v.session_id}/turn`, { method: "POST", body: { text: text.trim(), attempt_key: key } }));
    if (r) {
      show(r.view);
      setAnswer("");
    }
  }

  if (!me || locale === null || resume === null) return <main aria-busy="true">{error ?? "Loading…"}</main>;

  const paused = v?.status === "paused";
  const canAnswer = !!v && !busy && (v.awaiting === "answer" || v.awaiting === "reasoning" || v.awaiting === "confirmation");

  return (
    <main className="kid lesson" lang={v?.locale ?? locale}>
      {offline && (
        <p className="offline-banner" role="alert">
          You are offline. Your place is saved; the lesson continues when the connection is back.
        </p>
      )}
      <header className="kid-bar">
        <h1>{v?.kind === "revision" ? "Revision" : v?.tutor_mode === "ASSESSMENT" ? "Chapter test" : "Lesson"}</h1>
        <Link className="button secondary" href="/student">
          My lessons
        </Link>
      </header>

      <section className="mode-bar" aria-label="How to learn">
        <span className="badge mode-label">{voiceOn ? "Voice mode: talk with your tutor" : "Text mode: type your answers"}</span>
        {voiceOn ? (
          <button type="button" className="secondary" disabled={busy} onClick={switchToText}>
            Switch to text mode
          </button>
        ) : (
          <button type="button" className="secondary" disabled={!voice?.configured || busy || ended} aria-describedby="voice-status" onClick={startVoice}>
            Talk instead (voice)
          </button>
        )}
        <p id="voice-status" className="note" role="note">
          {voice === null ? "Checking voice…" : voice.configured ? "Voice is available." : `Voice unavailable: ${voice.reason}`}
        </p>
        {voiceError && (
          <p className="error" role="alert">
            {voiceError}
          </p>
        )}
        {voiceOn && (
          <p className="voice-state" aria-live="polite" data-voice-state={voiceState}>
            {VOICE_LABEL[voiceState]}
          </p>
        )}
        {voiceStatus && (
          <p className="voice-status" role="alert" data-voice-status={voiceStatus}>
            {VOICE_STATUS_TEXT[voiceStatus]}
          </p>
        )}
        {voiceOn && (
          <span className="ptt">
            <label>
              <input type="checkbox" checked={ptt} onChange={(e) => void togglePtt(e.target.checked)} /> Push-to-talk
            </label>
            {ptt && (
              <button
                type="button"
                className="big"
                onPointerDown={() => call.current?.pttPress()}
                onPointerUp={() => call.current?.pttRelease()}
                onPointerLeave={(e) => e.buttons && call.current?.pttRelease()}
              >
                Hold to talk
              </button>
            )}
          </span>
        )}
        {v && (
          <span className="row-actions" role="group" aria-label="Lesson language">
            {[
              ["en-IN", "English"],
              ["hi-IN", "हिन्दी"],
            ].map(([code, label]) => (
              <button key={code} type="button" className={v.locale === code ? "" : "secondary"} aria-pressed={v.locale === code} disabled={busy || v.locale === code} onClick={() => void changeLocale(code)}>
                {label}
              </button>
            ))}
          </span>
        )}
      </section>

      {!v && (
        <div className="row-actions">
          {resume.resumable ? (
            <>
              <button type="button" disabled={busy} onClick={() => start(true)}>
                Continue where I stopped{resume.test_index !== null ? ` (test question ${resume.test_index + 1})` : ""}
              </button>
              <button type="button" className="secondary" disabled={busy} onClick={() => start(false)}>
                Start again
              </button>
            </>
          ) : (
            <button type="button" disabled={busy} onClick={() => start(false)}>
              {wantsRevision ? "Start revision" : wantsTest ? "Start the chapter test" : "Start the lesson"}
            </button>
          )}
        </div>
      )}

      {v && (
        <>
          <p className="lesson-status" role="status" aria-live="polite">
            {statusText(v, voiceOn)}
            {v.test && ` · Question ${Math.min(v.test.index + 1, v.test.total)} of ${v.test.total}`}
          </p>
          <MaterialViewer
            block={v.block_id ? blocks[v.block_id] : undefined}
            step={v.content_step}
            draftBadge={v.draft_badge}
            tutorSaid={voiceOn ? tutorSaid : null}
            onNextStep={voiceOn || ended || paused ? undefined : nextStep}
            busy={busy}
          />
          {v.route_lesson && (
            <div className="card route-card" role="region" aria-label="Practise first">
              <p>We will come back to this question after a short practice.</p>
              <Link className="button big" href={`/student/lesson/${encodeURIComponent(v.route_lesson)}?return=${encodeURIComponent(v.lesson_id)}`}>
                Practise the earlier skill first
              </Link>
            </div>
          )}
          {v.return_lesson && (ended || v.phase === "SUMMARY") && (
            <Link className="button big" href={`/student/lesson/${encodeURIComponent(v.return_lesson)}`}>
              Back to the lesson I was doing
            </Link>
          )}
          <ol className="lesson-log" aria-label="Lesson">
            {lesson.log.map((m) => (
              <li key={m.key}>
                <LessonMessage m={m} draftBadge={v.draft_badge} graderAvailable={v.grader_available ?? false} />
              </li>
            ))}
            <li ref={logEnd} aria-hidden="true" />
          </ol>

          {v.awaiting === "next" && !paused && !ended && (
            <button type="button" className="big" disabled={busy} onClick={() => control("next")}>
              Continue
            </button>
          )}
          {v.awaiting === "confirmation" && (
            <div className="row-actions" role="group" aria-label="Confirm your answer">
              <button type="button" className="big" disabled={busy} onClick={() => send("yes")}>
                Yes
              </button>
              <button type="button" className="big secondary" disabled={busy} onClick={() => send("no")}>
                No
              </button>
            </div>
          )}
          {canAnswer && (
            <form
              className="answer-form"
              onSubmit={(e) => {
                e.preventDefault();
                send(answer);
              }}
            >
              <label htmlFor="answer">{v.awaiting === "reasoning" ? "How did you get it?" : "Your answer"}</label>
              <input id="answer" value={answer} maxLength={500} autoComplete="off" onChange={(e) => setAnswer(e.target.value)} />
              <button type="submit" disabled={!answer.trim()}>
                Send
              </button>
            </form>
          )}

          {!ended && !paused && v.tutor_mode !== "ASSESSMENT" && v.awaiting !== "confirmation" && (
            <form
              className="answer-form doubt-form"
              onSubmit={(e) => {
                e.preventDefault();
                askDoubt();
              }}
            >
              <label htmlFor="doubt">Ask a question about this lesson</label>
              <input id="doubt" value={doubtText} maxLength={300} autoComplete="off" onChange={(e) => setDoubtText(e.target.value)} />
              <button type="submit" className="secondary" disabled={busy || !doubtText.trim()}>
                Ask
              </button>
            </form>
          )}

          <nav className="controls" aria-label="Lesson controls">
            {paused ? (
              <button type="button" className="big" disabled={busy} onClick={() => control("resume")}>
                Resume
              </button>
            ) : (
              <button type="button" className="big secondary" disabled={busy || ended} onClick={() => control("pause")}>
                Pause
              </button>
            )}
            <button type="button" className="big secondary" disabled={busy || ended} onClick={() => control("repeat")}>
              Repeat
            </button>
            <button type="button" className="big secondary" disabled={busy || ended || paused || v.awaiting !== "answer" || v.tutor_mode === "ASSESSMENT"} onClick={() => control("hint")}>
              Hint
            </button>
            {v.tutor_mode !== "ASSESSMENT" && (
              <button type="button" className="big secondary" disabled={busy || ended || paused} onClick={() => control("test")}>
                Chapter test
              </button>
            )}
            <button type="button" className="big danger" disabled={busy || ended} onClick={() => control("stop")}>
              Stop (bas karo)
            </button>
          </nav>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </main>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<main aria-busy="true">Loading…</main>}>
      <LessonPage />
    </Suspense>
  );
}

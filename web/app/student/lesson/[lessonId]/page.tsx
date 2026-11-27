"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { LessonMessage } from "@/components/lesson-message";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { acceptView, emptyLesson, newAttemptKey, type LessonState, type View } from "@/lib/lesson";

type Resumable = { resumable: boolean; phase: string | null; tutor_mode: string | null; test_index: number | null };
type VoiceStatus = { configured: boolean; reason: string | null };
type Action = "next" | "pause" | "resume" | "repeat" | "hint" | "stop" | "test";

function statusText(v: View): string {
  if (v.status === "ended") return "Lesson ended. Your place is saved.";
  if (v.status === "paused") return "Paused";
  if (v.awaiting === "confirmation") return "Your turn: say yes or no";
  if (v.awaiting === "reasoning") return "Your turn: explain how you got it";
  if (v.awaiting === "answer") return "Your turn: type your answer";
  if (v.awaiting === "next") return "Press Continue when you are ready";
  return "";
}

function LessonPage() {
  const me = useMe(["student"]);
  const { lessonId } = useParams<{ lessonId: string }>();
  const wantsTest = useSearchParams().get("test") === "1";
  const [locale, setLocale] = useState<string | null>(null);
  const [resume, setResume] = useState<Resumable | null>(null);
  const [lesson, setLesson] = useState<LessonState>(emptyLesson);
  const [voice, setVoice] = useState<VoiceStatus | null>(null);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const logEnd = useRef<HTMLLIElement>(null);
  const v = lesson.view;

  const show = useCallback((view: View) => setLesson((s) => acceptView(s, view)), []);

  useEffect(() => {
    if (!me) return;
    api<{ preferred_locale: string }>("/api/student/me").then((h) => setLocale(h.preferred_locale));
    api<Resumable>(`/api/lessons/resumable/${encodeURIComponent(lessonId)}`).then(setResume, (e) => setError(errorMessage(e)));
    api<{ voice: VoiceStatus }>("/api/health").then((h) => setVoice(h.voice), () => setVoice({ configured: false, reason: "server unreachable" }));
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
    const view = await run(() => api<View>("/api/lessons", { method: "POST", body: { lesson_id: lessonId, locale, resume: fromCheckpoint } }));
    if (!view) return;
    show(view);
    if (wantsTest && !fromCheckpoint) await control("test", view.session_id);
  }

  async function control(action: Action, sessionId = v?.session_id) {
    if (!sessionId) return;
    const view = await run(() => api<View>(`/api/lessons/${sessionId}/control`, { method: "POST", body: { action } }));
    if (view) show(view);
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

  const ended = v?.status === "ended";
  const paused = v?.status === "paused";
  const canAnswer = !!v && !busy && (v.awaiting === "answer" || v.awaiting === "reasoning" || v.awaiting === "confirmation");

  return (
    <main className="kid lesson" lang={v?.locale ?? locale}>
      <header className="kid-bar">
        <h1>{v?.tutor_mode === "ASSESSMENT" ? "Chapter test" : "Lesson"}</h1>
        <Link className="button secondary" href="/student">
          My lessons
        </Link>
      </header>

      <section className="mode-bar" aria-label="How to learn">
        <span className="badge mode-label">Text mode: type your answers</span>
        <button type="button" className="secondary" disabled={!voice?.configured} aria-describedby="voice-status">
          Talk instead (voice)
        </button>
        <p id="voice-status" className="note" role="note">
          {voice === null ? "Checking voice…" : voice.configured ? "Voice is available." : `Voice unavailable: ${voice.reason}`}
        </p>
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
              {wantsTest ? "Start the chapter test" : "Start the lesson"}
            </button>
          )}
        </div>
      )}

      {v && (
        <>
          <p className="lesson-status" role="status" aria-live="polite">
            {statusText(v)}
            {v.test && ` · Question ${Math.min(v.test.index + 1, v.test.total)} of ${v.test.total}`}
          </p>
          <ol className="lesson-log" aria-label="Lesson">
            {lesson.log.map((m) => (
              <li key={m.key}>
                <LessonMessage m={m} draftBadge={v.draft_badge} />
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

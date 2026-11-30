"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { LessonVoicePanel } from "@/components/lesson-voice-panel";
import { LessonMessage } from "@/components/lesson-message";
import { MaterialViewer } from "@/components/material-viewer";
import { CurrentQuestion } from "@/components/current-question";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { acceptView, applyEnvelope, emptyLesson, newAttemptKey, type Block, type Envelope, type LessonState, type View } from "@/lib/lesson";
import { nextVoiceState, VoiceCall, VoiceError, type VoiceState, type VoiceStatus } from "@/lib/voice";
import { words, type Home } from "@/lib/journey";
import { LoadState } from "@/components/load-state";
import { Brandbar } from "@/components/brandbar";

type Resumable = { resumable: boolean; phase: string | null; tutor_mode: string | null; test_index: number | null };
type VoiceHealth = { configured: boolean; reason: string | null };
type Action = "next" | "pause" | "resume" | "hint" | "stop" | "test" | "hinglish";

function statusText(v: View, voice: boolean): string {
  if (v.status === "ended") return "Lesson ended. Your place is saved.";
  if (v.status === "paused") return "Paused";
  if (v.awaiting === "confirmation") return "Your turn: say yes or no";
  if (v.awaiting === "reasoning") return "Your turn: explain how you got it";
  if (v.awaiting === "answer") return voice ? "Your turn: say your answer" : "Your turn: type your answer";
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
  const [title, setTitle] = useState<Record<string, string>>({});
  const [typing, setTyping] = useState(false);
  const [inputMode, setInputMode] = useState<"answer" | "help">("answer");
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
  const call = useRef<VoiceCall | null>(null);
  const [voiceOn, setVoiceOn] = useState(false);
  const [voiceState, setVoiceState] = useState<VoiceState>("connecting");
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const v = lesson.view;
  const t = (en: string, hi: string) => words(v?.locale ?? locale, en, hi);
  const pendingAnswer = useRef<{ text: string; key: string } | null>(null);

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
      (e) => setError(errorMessage(e)),
    );
  }, [sessionId, sessionLocale]);

  // VOICE-07: UI events from the worker (Redis -> API SSE -> here), ENG-08 envelope.
  useEffect(() => {
    if (!voiceOn || !sessionId) return;
    const known = new Set(Object.keys(blocks));
    const es = new EventSource(`/api/lessons/${sessionId}/events`);
    let disposed = false;
    // Pub/sub has no replay. Recover the authored screen after a connection gap.
    es.onopen = () => {
      api<View>(`/api/lessons/${sessionId}`).then((view) => {
        if (!disposed) setLesson((s) => {
          if (s.view && view.seq <= s.view.seq && view.state_version <= s.view.state_version) return s;
          return acceptView(s, view);
        });
      }, (e) => { if (!disposed) setError(errorMessage(e)); });
    };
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
    return () => { disposed = true; es.close(); };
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
    api<Home>("/api/student/me").then((h) => {
      setLocale(h.preferred_locale);
      setTitle(h.journey.skills.find((skill) => skill.lesson_id === lessonId)?.titles ?? {});
    }, (e) => setError(errorMessage(e)));
    api<Resumable>(`/api/lessons/resumable/${encodeURIComponent(lessonId)}`).then(setResume, (e) => setError(errorMessage(e)));
    api<{ voice: VoiceHealth }>("/api/health").then((h) => setVoice(h.voice), () => setVoice({ configured: false, reason: "server unreachable" }));
  }, [me, lessonId]);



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
    setTyping(true);
    const body = { lesson_id: lessonId, locale, resume: fromCheckpoint, kind: wantsRevision ? "revision" : "lesson", return_to: returnTo };
    const view = await run(() => api<View>("/api/lessons", { method: "POST", body }));
    if (!view) return;
    show(view);
    if (wantsTest && (!fromCheckpoint || (!v && !resume?.resumable))) await control("test", view.session_id);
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

  async function startVoice(fromCheckpoint = !!v || !!resume?.resumable, explanationStyle?: "hinglish") {
    if (call.current) return;
    setVoiceStatus(null);
    setTutorSaid(null);
    setVoiceError(null);
    setVoiceState("connecting");
    const c = new VoiceCall(
      (type, event) => {
        setVoiceState((s) => nextVoiceState(s, type));
        // UX-05: the provider's transcript of what the tutor said (research §C), as a caption.
        if (type === "response.output_item.added" && (event.item as { type?: string } | undefined)?.type === "message") setTutorSaid(null);
        if (type === "response.output_audio_transcript.delta" && typeof event.delta === "string") {
          const delta = event.delta;
          setTutorSaid((previous) => (previous ?? "") + delta);
        }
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
      const reply = await c.start({ purpose: "student_lesson", explanation_style: explanationStyle, lesson_id: lessonId, locale: v?.locale ?? locale ?? "en-IN", resume: fromCheckpoint, kind: wantsRevision ? "revision" : "lesson", return_to: returnTo });
      const view = reply.view as View; // always present for student_lesson
      setLesson((s) => acceptView(s, view));
      setVoiceOn(true);
      setTyping(false);
      if (ptt) await api(`/api/lessons/${view.session_id}/control`, { method: "POST", body: { action: "ptt_on" } });
      if (wantsTest && (!fromCheckpoint || (!v && !resume?.resumable))) await control("test", view.session_id);
    } catch (e) {
      c.close();
      call.current = null;
      setVoiceOn(false);
      setTyping(true);
      setVoiceError(e instanceof VoiceError ? e.message : errorMessage(e));
      await start(true);
    } finally {
      setBusy(false);
    }
  }

  async function explainInHinglish() {
    if (busy || offline || ended || v?.tutor_mode === "ASSESSMENT") return;
    if (!call.current || !voiceOn) {
      await startVoice(true, "hinglish");
      return;
    }
    if (v?.status === "paused") await control("resume");
    setTutorSaid(null);
    await control("hinglish");
  }

  async function recoverCall() {
    if (recallUsed.current) {
      await stopVoice();
      setTyping(true);
      setVoiceError("Voice connection failed. Try voice again, or keep going in text mode.");
      return;
    }
    recallUsed.current = true;
    setVoiceStatus("reconnecting");
    await stopVoice();
    await startVoice();
  }

  async function toggleListening() {
    if (!call.current) return;
    if (v?.status === "paused") {
      await control("resume");
      setTyping(false);
    } else if (voiceState === "paused") {
      call.current.resume();
      setVoiceState("listening");
      setTyping(false);
    } else {
      call.current.pause();
      setVoiceState("paused");
      setTyping(true);
      setInputMode("answer");
    }
  }

  async function togglePtt(on: boolean) {
    setPtt(on);
    if (v) await api(`/api/lessons/${v.session_id}/control`, { method: "POST", body: { action: on ? "ptt_on" : "ptt_off" } }).catch(() => undefined);
  }

  async function changeLocale(target: string) {
    if (!v) {
      const result = await run(() => api("/api/student/preferences", { method: "PATCH", body: { preferred_locale: target } }));
      if (result) setLocale(target);
      return;
    }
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
    if (!v || busy || !text.trim()) return;
    if (pendingAnswer.current?.text !== text.trim()) pendingAnswer.current = { text: text.trim(), key: newAttemptKey() };
    const key = pendingAnswer.current.key;
    const r = await run(() => api<{ view: View }>(`/api/lessons/${v.session_id}/turn`, { method: "POST", body: { text: text.trim(), attempt_key: key } }));
    if (r) {
      show(r.view);
      setAnswer("");
      pendingAnswer.current = null;
    }
  }

  if (!me || locale === null || resume === null) return <LoadState error={error} />;

  const paused = v?.status === "paused";
  const showTyping = typing || (!voiceOn && !!v);
  async function useTyping() {
    if (!v) { await start(!!resume?.resumable || !!voiceError); return; }
    if (voiceOn && voiceStatus === "lost") { await switchToText(); return; }
    setTyping((value) => !value);
    setInputMode("answer");
  }
  const completedSummary = lesson.log.findLast((message) => message.kind === "summary");
  const nextLesson = completedSummary?.body?.next_lesson as { lesson_id: string; titles: Record<string, string> } | null | undefined;
  const atSummary = v?.phase === "SUMMARY" || (ended && !!completedSummary);
  const hints = lesson.log.filter((message) => message.kind === "hint" && message.question_id === v?.question_id);
  const canAnswer = !!v && !busy && !paused && !ended && (v.awaiting === "answer" || v.awaiting === "reasoning" || v.awaiting === "confirmation");

  return (
    <div className="learning-app" lang={v?.locale ?? locale}>
      <Brandbar area={t("Learning", "सीखना")}>
        <div className="language-picker" role="group" aria-label={t("Lesson language", "पाठ की भाषा")}>
          {[["en-IN", "English"], ["hi-IN", "हिन्दी"]].map(([code, label]) => <button key={code} type="button" className="secondary" aria-pressed={(v?.locale ?? locale) === code} disabled={busy || ((v?.locale ?? locale) === code && v?.explanation_style !== "hinglish")} onClick={() => changeLocale(code)}>{label}</button>)}
        </div>
      </Brandbar>
    <main className="kid lesson" lang={v?.locale ?? locale}>
      {offline && (
        <p className="offline-banner" role="alert">
          You are offline. Your place is saved; the lesson continues when the connection is back.
        </p>
      )}
      <header className="kid-bar">
        <div><p className="eyebrow">{v?.kind === "revision" ? t("Revision", "दोहराव") : v?.tutor_mode === "ASSESSMENT" ? t("Chapter challenge", "अध्याय की चुनौती") : t("Learning adventure", "सीखने की यात्रा")}</p><h1>{title[v?.locale ?? locale] ?? title["en-IN"] ?? t("Lesson", "पाठ")}</h1></div>
        <Link className="button secondary" href="/student">
          {t("My lessons", "मेरे पाठ")}
        </Link>
        <Link className="button secondary" href={`/student/material/${encodeURIComponent(lessonId.replace(/\.lesson$/, ""))}`}>{t("Teaching material", "पढ़ने की सामग्री")}</Link>
      </header>

      <LessonVoicePanel locale={v?.locale ?? locale} available={voice?.configured ?? null}
        active={voiceOn} busy={busy} ended={!!ended} offline={offline} paused={!!paused || voiceState === "paused"}
        state={voiceState} status={voiceStatus} error={voiceError} hasLesson={!!v} resumable={resume.resumable}
        onStart={() => startVoice()} onPause={toggleListening}
        onType={useTyping} onHinglish={explainInHinglish} hinglish={v?.explanation_style === "hinglish"} assessment={v?.tutor_mode === "ASSESSMENT"} />
      {voiceOn && <details className="lesson-settings"><summary>{t("Microphone settings", "माइक्रोफ़ोन सेटिंग")}</summary>
        {voiceOn && (
          <span className="ptt">
            <label>
              <input type="checkbox" checked={ptt} onChange={(e) => void togglePtt(e.target.checked)} /> {t("Push-to-talk", "दबाकर बोलें")}
            </label>
            {ptt && (
              <button
                type="button"
                className="big"
                onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); call.current?.pttPress(); } }}
                onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); call.current?.pttRelease(); } }}
                onBlur={() => call.current?.pttRelease()}
                onPointerCancel={() => call.current?.pttRelease()}
                onPointerDown={() => call.current?.pttPress()}
                onPointerUp={() => call.current?.pttRelease()}
                onPointerLeave={(e) => e.buttons && call.current?.pttRelease()}
              >
                {t("Hold to talk", "बोलने के लिए दबाएँ")}
              </button>
            )}
          </span>
        )}
      </details>}
      {!v && resume.resumable && <button type="button" className="link" disabled={busy || offline} onClick={() => voice?.configured ? startVoice(false) : start(false)}>{t("Start again", "फिर से शुरू करें")}</button>}
      {v && !voiceOn && voice?.configured && !ended && <p className="note">{t("Typing is available. Choose Continue by voice whenever you're ready to speak.", "लिखकर उत्तर दे सकते हैं। बोलने के लिए तैयार हों तो बोलकर जारी रखें चुनें।")}</p>}

      {v && (
        <>
          <p className="lesson-status" role="status" aria-live="polite">
            {v.locale === "hi-IN" ? (v.status === "ended" ? "पाठ समाप्त। आपकी जगह सुरक्षित है।" : paused ? "विराम" : v.awaiting === "reasoning" ? "बताएँ कि आपने कैसे सोचा" : v.awaiting === "answer" ? "अब आपकी बारी" : v.awaiting === "confirmation" ? "हाँ या नहीं चुनें" : v.awaiting === "next" ? "तैयार होने पर आगे बढ़ें" : "") : statusText(v, voiceOn)}
            {v.test && ` · Question ${Math.min(v.test.index + 1, v.test.total)} of ${v.test.total}`}
          </p>
          <MaterialViewer
            block={v.block_id ? blocks[v.block_id] : undefined}
            step={v.content_step}
            draftBadge={v.draft_badge}
            onNextStep={voiceOn || ended || paused ? undefined : nextStep}
            busy={busy}
            locale={v.locale}
          />
          {v.route_lesson && (
            <div className="card route-card" role="region" aria-label="Practise first">
              <p>We will come back to this question after a short practice.</p>
              <Link className="button big" href={`/student/lesson/${encodeURIComponent(v.route_lesson)}?return=${encodeURIComponent(v.lesson_id)}`}>
                {t("Practise the earlier skill first", "पहले पिछले कौशल का अभ्यास करें")}
              </Link>
            </div>
          )}
          {v.return_lesson && (ended || v.phase === "SUMMARY") && (
            <Link className="button big" href={`/student/lesson/${encodeURIComponent(v.return_lesson)}`}>
              {t("Back to the lesson I was doing", "अपने पाठ पर वापस जाएँ")}
            </Link>
          )}
          <div className="current-activity" aria-live="polite">
            {v.messages.filter((m) => m.kind !== "question" && m.kind !== "hint" && !(m.kind === "block" && m.block_id === v.block_id && blocks[v.block_id ?? ""])).map((m, i) => (
              <LessonMessage key={`${v.state_version}-${i}`} m={m} locale={v.locale} draftBadge={v.draft_badge} graderAvailable={v.grader_available ?? false} />
            ))}
            <CurrentQuestion lesson={lesson} blocks={blocks} />
          </div>
          {voiceOn && tutorSaid && <section className="card tutor-said" aria-label={t("Tutor explanation", "शिक्षक की व्याख्या")}>
            <p className="kind">{t("Tutor explanation", "शिक्षक की व्याख्या")}</p>
            <p>{tutorSaid}</p>
          </section>}
          {v.awaiting === "answer" && hints.length > 0 && <aside className="lesson-hints" aria-label={t("Hints for this question", "इस सवाल के संकेत")} aria-live="polite">
            {hints.map((hint) => <LessonMessage key={hint.key} m={hint} locale={v.locale} draftBadge={v.draft_badge} />)}
          </aside>}
          {showTyping && v.question_id && canAnswer && (inputMode === "answer" || v.tutor_mode === "ASSESSMENT" || v.awaiting === "reasoning") && (() => {
            const question = lesson.log.findLast((m) => m.kind === "question" && m.question_id === v.question_id);
            const options = question?.body?.options;
            return Array.isArray(options) && v.awaiting === "answer" ? <div className="answer-choices" role="group" aria-label={t("Choose an answer", "उत्तर चुनें")}>
              {options.map((option, i) => <button className="secondary" key={i} onClick={() => send(String(option))}>{String(option)}</button>)}
            </div> : null;
          })()}
          {atSummary && <div className="milestone" role="status"><span aria-hidden="true">✦</span> {t("You made time to learn today.", "आज आपने सीखने के लिए समय निकाला।")}
            {nextLesson ? <Link className="button" href={`/student/lesson/${encodeURIComponent(nextLesson.lesson_id)}`}>{t("Next lesson", "अगला पाठ")} →</Link> : <Link className="button" href="/student">{t("Back to Study", "पढ़ाई पर वापस जाएँ")}</Link>}
          </div>}
          {showTyping && !ended && !paused && v.tutor_mode !== "ASSESSMENT" && v.awaiting !== "confirmation" && <div className="segmented" role="group" aria-label={t("Response mode", "जवाब का तरीका")}>
            <button aria-pressed={inputMode === "answer"} onClick={() => setInputMode("answer")}>{t("Answer", "उत्तर")}</button>
            <button aria-pressed={inputMode === "help"} onClick={() => setInputMode("help")}>{t("Ask for help", "मदद पूछें")}</button>
          </div>}


          {v.awaiting === "next" && !paused && !ended && !atSummary && (
            <button type="button" className="big" disabled={busy} onClick={() => control("next")}>
              {t("Continue", "आगे बढ़ें")}
            </button>
          )}
          {v.awaiting === "confirmation" && (
            <div className="row-actions" role="group" aria-label="Confirm your answer">
              <button type="button" className="big" disabled={busy} onClick={() => send("yes")}>
                {t("Yes", "हाँ")}
              </button>
              <button type="button" className="big secondary" disabled={busy} onClick={() => send("no")}>
                {t("No", "नहीं")}
              </button>
            </div>
          )}
          {showTyping && canAnswer && (inputMode === "answer" || v.tutor_mode === "ASSESSMENT" || v.awaiting === "reasoning") && (
            <form
              className="answer-form"
              onSubmit={(e) => {
                e.preventDefault();
                send(answer);
              }}
            >
              <label htmlFor="answer">{v.awaiting === "reasoning" ? t("How did you get it?", "आपने कैसे सोचा?") : t("Your answer", "आपका उत्तर")}</label>
              <input id="answer" value={answer} maxLength={500} autoComplete="off" onChange={(e) => setAnswer(e.target.value)} />
              <button type="submit" disabled={busy || !answer.trim()}>
                {t("Send", "भेजें")}
              </button>
            </form>
          )}

          {showTyping && inputMode === "help" && !ended && !paused && v.tutor_mode !== "ASSESSMENT" && v.awaiting !== "confirmation" && (
            <form
              className="answer-form doubt-form"
              onSubmit={(e) => {
                e.preventDefault();
                askDoubt();
              }}
            >
              <label htmlFor="doubt">{t("Ask a question about this lesson", "इस पाठ के बारे में सवाल पूछें")}</label>
              <input id="doubt" value={doubtText} maxLength={300} autoComplete="off" onChange={(e) => setDoubtText(e.target.value)} />
              <button type="submit" className="secondary" disabled={busy || !doubtText.trim()}>
                {t("Ask", "पूछें")}
              </button>
            </form>
          )}

          <nav className="controls" aria-label="Lesson controls">
            {paused ? (
              <button type="button" className="big" disabled={busy} onClick={() => control("resume")}>
                {t("Resume", "जारी रखें")}
              </button>
            ) : (
              <button type="button" className="big secondary" disabled={busy || ended} onClick={() => control("pause")}>
                {t("Pause", "रुकें")}
              </button>
            )}
            <button type="button" className="big secondary" disabled={busy || ended || paused || v.awaiting !== "answer" || v.tutor_mode === "ASSESSMENT"} onClick={() => control("hint")}>
              {t("Hint", "संकेत")}
            </button>
            <button type="button" className="big danger" disabled={busy || ended} onClick={() => control("stop")}>
              {t("Stop", "रोकें")}
            </button>
          </nav>
          <details className="lesson-history"><summary>{t("What we covered", "अब तक का पाठ")}</summary>
            <ol className="lesson-log">{lesson.log.map((m) => <li key={m.key}><LessonMessage m={m} locale={v.locale} draftBadge={v.draft_badge} graderAvailable={v.grader_available ?? false} /></li>)}</ol>
          </details>
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </main>
    </div>
  );
}

export default function Page() {
  const { lessonId } = useParams<{ lessonId: string }>();
  return (
    <Suspense fallback={<main aria-busy="true">Loading…</main>}>
      <LessonPage key={lessonId} />
    </Suspense>
  );
}

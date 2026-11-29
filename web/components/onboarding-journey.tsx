"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Brandbar } from "@/components/brandbar";
import { LoadState } from "@/components/load-state";
import { OnboardingProgress } from "@/components/onboarding-progress";
import { ScheduleEditor } from "@/components/schedule-editor";
import { api, ApiError, errorMessage, homeFor, SUBJECTS, type Me } from "@/lib/api";
import { EMPTY_CHOICES, ONBOARDING_STEPS, type OnboardingChoices, type OnboardingDraft } from "@/lib/onboarding";
import { subjectName } from "@/lib/report";

type Consent = { version: string; text: string };
const HEADINGS = ["Create your parent account", "What should we call your child?", "Which class is your child in?", "What would your child like to study?", "Choose a primary learning language", "Make time for a little learning", "Create your child’s sign-in"];
const HELP = ["A few simple steps, and your child will be ready to learn.", "Use a made-up name for this test build. You can edit the profile later.", "Our current lessons are ready for Class 6. More classes are coming soon.", "Choose at least one subject. You can also tell us where to begin.", "The tutor will start in this language. Your child can switch languages while learning.", "Start with three 20-minute sessions each week. Keep the suggestion or make it your own.", "Your child will use these credentials to access their own lessons."];

export function OnboardingJourney() {
  const router = useRouter();
  const [loaded, setLoaded] = useState(false);
  const [session, setSession] = useState<Me | null>(null);
  const [consent, setConsent] = useState<Consent | null>(null);
  const [draft, setDraft] = useState<OnboardingDraft | null>(null);
  const [choices, setChoices] = useState<OnboardingChoices>(EMPTY_CHOICES);
  const [step, setStep] = useState(0);
  const [email, setEmail] = useState("");
  const [parentPassword, setParentPassword] = useState("");
  const [childPassword, setChildPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [saveStatus, setSaveStatus] = useState("");
  const draftRef = useRef<OnboardingDraft | null>(null);
  const saved = useRef("");
  const edits = useRef(0);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const heading = useRef<HTMLHeadingElement>(null);
  const focusStep = useRef(false);
  const mounted = useRef(true);

  function restore(next: OnboardingDraft) {
    draftRef.current = next;
    saved.current = JSON.stringify(next.data);
    setDraft(next);
    setChoices(next.data);
  }

  useEffect(() => {
    mounted.current = true;
    let active = true;
    async function load() {
      try {
        const [consentResult, meResult] = await Promise.allSettled([
          api<Consent>("/api/consent/current"), api<Me>("/api/auth/me"),
        ]);
        if (!active) return;
        if (consentResult.status === "rejected") throw consentResult.reason;
        setConsent(consentResult.value);
        if (meResult.status === "fulfilled") {
          const me = meResult.value;
          if (me.role !== "guardian" || !me.onboarding_required) { router.replace(homeFor(me)); return; }
          const next = await api<OnboardingDraft>("/api/onboarding");
          if (!active) return;
          setSession(me);
          restore(next);
          setStep(me.consent_current ? next.step : 0);
          setSaveStatus("Saved to your account");
        } else if (!(meResult.reason instanceof ApiError && meResult.reason.status === 401)) {
          throw meResult.reason;
        }
        setLoaded(true);
      } catch (err) { if (active) { setError(errorMessage(err)); setLoaded(true); } }
    }
    void load();
    return () => { active = false; mounted.current = false; };
  }, [router]);

  const persist = useCallback((snapshot: OnboardingChoices, target: number, confirm = false): Promise<OnboardingDraft> => {
    const generation = edits.current;
    const operation = queue.current.catch(() => undefined).then(async () => {
      const previous = draftRef.current;
      if (!previous) throw new Error("Sign in again to continue setup.");
      if (JSON.stringify(snapshot) === saved.current && target === previous.step && !confirm) return previous;
      if (mounted.current) setSaveStatus("Saving…");
      const next = await api<OnboardingDraft>("/api/onboarding", { method: "PATCH", body: { version: previous.version, step: Math.max(1, target), data: snapshot, confirm_schedule: confirm } });
      draftRef.current = next;
      saved.current = JSON.stringify(next.data);
      if (mounted.current) {
        setDraft(next);
        if (generation === edits.current) setChoices(next.data);
        setSaveStatus("Saved to your account");
      }
      return next;
    });
    queue.current = operation;
    return operation;
  }, []);

  function handleError(err: unknown) {
    setError(errorMessage(err));
    setSaveStatus("Changes not saved");
    if (err instanceof ApiError && err.status === 409 && typeof err.detail === "string" && err.detail.includes("another tab")) setConflict(true);
  }

  useEffect(() => {
    if (!draft || !session?.consent_current || busy || conflict || JSON.stringify(choices) === saved.current) return;
    const timer = setTimeout(() => { void persist(choices, step).catch(handleError); }, 650);
    return () => clearTimeout(timer);
  }, [choices, step, draft, session, busy, conflict, persist]);

  useEffect(() => {
    if (focusStep.current) heading.current?.focus();
    focusStep.current = true;
  }, [step]);

  function change(patch: Partial<OnboardingChoices>) {
    edits.current += 1;
    setChoices((previous) => ({ ...previous, ...patch }));
    setError("");
    setSaveStatus("Unsaved changes");
  }

  async function account(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      let me = session;
      if (!me) {
        try {
          me = await api<Me>("/api/auth/signup", { method: "POST", body: { email, password: parentPassword, onboarding: true } });
        } catch (err) {
          if (!(err instanceof ApiError) || err.status >= 500) {
            const recovered = await api<Me>("/api/auth/me").catch(() => null);
            if (recovered?.role === "guardian" && recovered.onboarding_required) me = recovered;
            else throw err;
          } else throw err;
        }
        setSession(me); setParentPassword("");
      }
      if (!me?.consent_current) {
        await api("/api/consent", { method: "POST", body: { version: consent?.version } });
        me = { ...me!, consent_current: true };
        setSession(me);
      }
      const next = await api<OnboardingDraft>("/api/onboarding");
      restore(next); setStep(next.step); setSaveStatus("Saved to your account");
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && err.status === 409 && typeof err.detail === "object") {
        const latest = await api<Consent>("/api/consent/current").catch(() => null);
        if (latest) setConsent(latest);
        setAgree(false);
      }
    } finally { setBusy(false); }
  }

  async function navigate(target: number, confirm = false) {
    setBusy(true); setError(""); setChildPassword("");
    try {
      const next = await persist(choices, target, confirm);
      setStep(target === 0 ? 0 : next.step);
    } catch (err) { handleError(err); }
    finally { setBusy(false); }
  }

  async function finish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const current = await persist(choices, 6);
      const result = await api<OnboardingDraft>("/api/onboarding/complete", { method: "POST", body: { version: current.version, password: childPassword } });
      setChildPassword("");
      router.replace(`/parent/children/${result.child_id}/ready`);
    } catch (err) { handleError(err); setBusy(false); }
  }

  async function signOut() {
    setBusy(true);
    try {
      if (draftRef.current && session?.consent_current && !conflict) await persist(choices, Math.max(1, step));
      await api("/api/auth/logout", { method: "POST" }); router.replace("/login");
    }
    catch (err) { setError(errorMessage(err)); setBusy(false); }
  }

  if (!loaded || !consent) return <LoadState error={error || null} />;
  return <div className="onboarding-app">
    <Brandbar area="Get started">{session ? <button className="secondary" onClick={signOut} disabled={busy}>Sign out</button> : <Link href="/login">Sign in</Link>}</Brandbar>
    <main className="onboarding-main">
      <OnboardingProgress step={step} />
      <div className="onboarding-card">
        <div className="onboarding-step-meta"><span>Step {step + 1} of 7 · {ONBOARDING_STEPS[step]}</span>{session && <span role="status" aria-live="polite">{saveStatus}</span>}</div>
        <h1 ref={heading} tabIndex={-1}>{HEADINGS[step]}</h1>
        <p className="onboarding-help">{HELP[step]}</p>
        {session && step > 0 && <p className="onboarding-resume-note">Your choices save to your account. You can return and finish later.</p>}
        {step === 0 ? <form className="stack" onSubmit={account}>
          <fieldset disabled={busy} className="onboarding-fields">
            {!session ? <><label htmlFor="parent-email">Parent email<input id="parent-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            <label htmlFor="parent-password">Parent password<small>At least 10 characters</small><input id="parent-password" type="password" autoComplete="new-password" minLength={10} maxLength={200} required value={parentPassword} onChange={(e) => setParentPassword(e.target.value)} /></label></> : <p className="onboarding-account-created">✓ Your parent account is created.</p>}
            {!session?.consent_current && <div className="onboarding-consent"><h2>Before we get started</h2><p>{consent.text}</p><label className="inline"><input type="checkbox" required checked={agree} onChange={(e) => setAgree(e.target.checked)} />I agree to this guardian consent.</label></div>}
            {error && <p role="alert" className="error">{error} {!session && <Link href="/login">Sign in to an existing account</Link>}</p>}
            <button type="submit">{busy ? "Setting up…" : session ? "Continue to child setup" : "Create account and continue"}</button>
          </fieldset>
        </form> : <form className="stack" onSubmit={step === 6 ? finish : (event) => { event.preventDefault(); void navigate(step + 1); }}>
          <fieldset disabled={busy || conflict} className="onboarding-fields">
            {step === 1 && <label htmlFor="child-name">Child name (synthetic)<input id="child-name" required pattern={".*\\S.*"} maxLength={60} autoComplete="off" value={choices.display_name} onChange={(e) => change({ display_name: e.target.value })} /></label>}
            {step === 2 && <fieldset className="onboarding-class-choices"><legend>Choose a class</legend><div className="onboarding-class-grid">{[4, 5, 6, 7, 8, 9, 10].map((grade) => <label className={`onboarding-choice ${grade !== 6 ? "coming-soon" : ""}`} key={grade}><input type="radio" name="class" value={grade} disabled={grade !== 6} checked={choices.grade === grade} onChange={() => change({ grade: 6 })} required={grade === 6} /><strong>Class {grade}</strong><small>{grade === 6 ? "Available now" : "Coming soon"}</small></label>)}</div></fieldset>}
            {step === 3 && <>
              <fieldset className="onboarding-subjects"><legend>Choose subjects</legend><div className="onboarding-subject-grid">{SUBJECTS.map((subject) => <label className="onboarding-choice" key={subject}><input type="checkbox" checked={choices.subjects.includes(subject)} onChange={(e) => { const subjects = e.target.checked ? [...choices.subjects, subject] : choices.subjects.filter((s) => s !== subject); change({ subjects, learning_priority: choices.learning_priority && subjects.includes(choices.learning_priority) ? choices.learning_priority : null }); }} /><strong>{subjectName(subject)}</strong></label>)}</div></fieldset>
              <label htmlFor="starting-subject">Which subject should we start with? <small>Optional</small><select id="starting-subject" value={choices.learning_priority ?? ""} onChange={(e) => change({ learning_priority: (e.target.value || null) as OnboardingChoices["learning_priority"] })}><option value="">Default</option>{choices.subjects.map((subject) => <option key={subject} value={subject}>{subjectName(subject)}</option>)}</select></label>
              <label htmlFor="learning-goals">Learning goals <small>Optional · one per line, up to 5</small><textarea id="learning-goals" rows={3} maxLength={1004} value={choices.goals.join("\n")} onChange={(e) => change({ goals: e.target.value.split("\n") })} /></label>
            </>}
            {step === 4 && <fieldset className="onboarding-languages"><legend>Primary learning language</legend><div className="onboarding-subject-grid">{[["en-IN", "English"], ["hi-IN", "हिन्दी (Hindi)"]].map(([code, label]) => <label key={code} className="onboarding-choice"><input type="radio" name="language" required checked={choices.preferred_locale === code} onChange={() => change({ preferred_locale: code as "en-IN" | "hi-IN" })} /><strong>{label}</strong></label>)}</div></fieldset>}
            {step === 5 && <>
              <ScheduleEditor initial={choices.schedule} value={choices.schedule} subjects={choices.subjects} timezone={draft?.timezone ?? "Asia/Kolkata"} onChange={(schedule) => change({ schedule, schedule_customized: true })} onSave={async () => { await navigate(6, true); }} saveLabel="Confirm schedule and continue" />
              <button className="secondary" type="button" onClick={() => change({ schedule_customized: false })}>Restore suggested schedule</button>
            </>}
            {step === 6 && <><label htmlFor="child-username">Child username<small>3–32 letters, numbers, dots, dashes or underscores. Use a made-up username.</small><input id="child-username" autoComplete="off" autoCapitalize="none" required minLength={3} maxLength={32} pattern="[A-Za-z0-9][A-Za-z0-9._\-]{2,31}" value={choices.username} onChange={(e) => change({ username: e.target.value })} /></label>
              <label htmlFor="child-password">Child password<small>At least 10 characters. Use a different password from your parent account.</small><input id="child-password" type="password" autoComplete="new-password" required minLength={10} maxLength={200} value={childPassword} onChange={(e) => setChildPassword(e.target.value)} /></label>
              <p className="note">Your child signs in separately. You can reset their credentials from their profile later.</p></>}
            {error && <p role="alert" className="error">{error}</p>}
            <div className="onboarding-actions"><button type="button" className="secondary" onClick={() => navigate(step - 1)}>Back</button>{step !== 5 && <button type="submit" disabled={step === 3 && choices.subjects.length === 0}>{busy ? "Saving…" : step === 6 ? "Finish setup" : "Continue"}</button>}</div>
          </fieldset>
          {conflict && <button type="button" onClick={() => window.location.reload()}>Reload saved setup</button>}
        </form>}
      </div>
    </main>
  </div>;
}

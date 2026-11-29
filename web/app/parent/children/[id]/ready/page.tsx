"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Header } from "@/components/header";
import { LoadState } from "@/components/load-state";
import { OnboardingProgress } from "@/components/onboarding-progress";
import { useMe } from "@/components/use-me";
import { api, errorMessage, WEEKDAYS, type Student } from "@/lib/api";
import { subjectName } from "@/lib/report";

export default function ReadyPage() {
  const me = useMe(["guardian"]);
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [child, setChild] = useState<Student | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!me) return;
    let active = true;
    api<Student>(`/api/students/${id}`).then((value) => { if (active) setChild(value); }).catch((err) => { if (active) setError(errorMessage(err)); });
    return () => { active = false; };
  }, [me, id]);
  async function signIn() {
    setBusy(true);
    try { await api("/api/auth/logout", { method: "POST" }); router.push("/login#child"); }
    catch (err) { setError(errorMessage(err)); setBusy(false); }
  }
  if (!child) return <LoadState error={error} />;
  return <><Header title="Parent" links={[{ href: "/parent", label: "Parent dashboard" }]} /><main className="onboarding-main">
    <OnboardingProgress step={7} />
    <div className="ready-card onboarding-ready">
      <span className="ready-check" aria-hidden="true">✓</span>
      <p className="eyebrow">Setup complete</p>
      <h1>{child.display_name} is ready to learn</h1>
      <p>The Study screen will suggest a first activity. Your child can start by talking with the tutor.</p>
      <dl className="onboarding-ready-details">
        <div><dt>Child username</dt><dd><strong>{child.username}</strong></dd></div>
        <div><dt>Class</dt><dd>Class {child.grade}</dd></div>
        <div><dt>Subjects</dt><dd>{child.subjects.map(subjectName).join(", ")}</dd></div>
        <div><dt>Primary language</dt><dd>{child.preferred_locale === "hi-IN" ? "हिन्दी (Hindi)" : "English"}</dd></div>
      </dl>
      <h2>Your weekly study plan</h2>
      {child.schedule.length ? <><p className="note">Times in {child.timezone}. You can edit the schedule from the child’s profile.</p><ul className="onboarding-ready-schedule">{child.schedule.map((slot, index) => <li key={slot.id ?? index}><strong>{WEEKDAYS[slot.weekday]}</strong><span>{slot.start.slice(0, 5)} · {slot.duration_min} minutes</span><span>{subjectName(slot.subject)}</span></li>)}</ul></> : <p>No sessions scheduled. You can add a schedule from the child’s profile.</p>}
      <p className="note">Use the child username and password you created for child sign-in. You can reset them from the child’s profile.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row-actions"><Link className="button" href="/parent">Parent dashboard</Link><button className="secondary" disabled={busy} onClick={signIn}>{busy ? "Opening sign-in…" : "Go to child sign-in"}</button></div>
      <p><Link href={`/parent/children/${id}`}>Edit child profile or schedule</Link></p>
    </div>
  </main></>;
}

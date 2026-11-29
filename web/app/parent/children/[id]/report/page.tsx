"use client";

// RPT-01/02 dashboard: per child, subject and window; the voice assistant beside it uses the
// same report service, so spoken figures and these figures are the same numbers.

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadState } from "@/components/load-state";
import { Header } from "@/components/header";
import { ParentVoice } from "@/components/parent-voice";
import { ReportView } from "@/components/report-view";
import { useMe } from "@/components/use-me";
import { api, errorMessage, type Student } from "@/lib/api";
import { localToday, windowFor, type Report, type WindowChoice } from "@/lib/report";

export default function ReportPage() {
  const me = useMe(["guardian"]);
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [family, setFamily] = useState<Student[] | null>(null);
  const [subject, setSubject] = useState("");
  const [choice, setChoice] = useState<WindowChoice>("last_7");
  const [custom, setCustom] = useState({ start: "", end: "" });
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const child = family?.find((c) => c.id === id) ?? null;

  const loadFamily = useCallback(() => {
    api<Student[]>("/api/students").then(setFamily).catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(() => {
    if (me) loadFamily();
  }, [me, loadFamily]);

  useEffect(() => {
    if (!child) return;
    const today = localToday(child.timezone);
    const w = choice === "custom" ? custom : windowFor(choice, today);
    if (!w.start || !w.end) return;
    const q = new URLSearchParams({ start: w.start, end: w.end, ...(subject ? { subject } : {}) });
    let active = true;
    api<Report>(`/api/students/${child.id}/report?${q}`)
      .then((r) => {
        if (!active) return;
        setError(null);
        setReport(r);
      })
      .catch((e) => {
        if (!active) return;
        setReport(null);
        setError(errorMessage(e));
      });
    return () => { active = false; };
  }, [child, subject, choice, custom]);

  if (!me) return <main aria-busy="true">Loading…</main>;
  if (family && !child)
    return (
      <main>
        <p role="alert" className="error">
          Not found
        </p>
        <Link href="/parent">Back to your children</Link>
      </main>
    );
  if (!child) return <LoadState error={error} />;
  return (
    <>
      <Header title="Parent" links={[{ href: "/parent", label: "Children" }, { href: `/parent/children/${child.id}`, label: "Profile" }]} />
      <main className="wide">
        <h1>Progress: {child.display_name}</h1>
        <ParentVoice childId={child.id} family={family!} onScheduleChanged={loadFamily} />
        <div className="report-controls" role="group" aria-label="Report filters">
          <label>
            Child
            <select value={child.id} onChange={(e) => router.push(`/parent/children/${e.target.value}/report`)}>
              {family!.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.display_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Subject
            <select value={subject} onChange={(e) => setSubject(e.target.value)}>
              <option value="">All of {child.display_name}&apos;s subjects</option>
              {child.subjects.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Date range
            <select value={choice} onChange={(e) => setChoice(e.target.value as WindowChoice)}>
              <option value="last_7">Last 7 days</option>
              <option value="this_month">This month</option>
              <option value="last_30">Last 30 days</option>
              <option value="custom">Custom dates</option>
            </select>
          </label>
          {choice === "custom" && (
            <>
              <label>
                From
                <input type="date" value={custom.start} onChange={(e) => setCustom({ ...custom, start: e.target.value })} />
              </label>
              <label>
                To
                <input type="date" value={custom.end} onChange={(e) => setCustom({ ...custom, end: e.target.value })} />
              </label>
            </>
          )}
        </div>
        {error && (
          <p role="alert" className="error">
            {error} <button onClick={() => window.location.reload()}>Try again</button>
          </p>
        )}
        {report ? <ReportView report={report} /> : !error && <p aria-busy="true">Loading report…</p>}
      </main>
    </>
  );
}

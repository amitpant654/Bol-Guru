"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, errorMessage, type Student } from "@/lib/api";
import { localToday, windowFor, type Report } from "@/lib/report";
import { ReportSummary } from "@/components/report-summary";
export function ParentChildCard({ child }: { child: Student }) {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    const dates = windowFor("last_7", localToday(child.timezone));
    return api<Report>(`/api/students/${child.id}/report?${new URLSearchParams(dates)}`)
      .then((report) => { setReport(report); setError(null); })
      .catch((e) => setError(errorMessage(e)));
  }, [child.id, child.timezone]);
  useEffect(() => { void load(); }, [load]);
  return <article className="parent-child-card"><header><h2>{child.display_name}</h2><span>Class {child.grade}</span></header>
    {report ? <ReportSummary report={report} /> : error ? <div><p role="alert">{error}</p><button className="secondary" onClick={load}>Retry report</button></div> : <p role="status">Loading this week’s learning…</p>}
    <div className="row-actions"><Link className="button" href={`/parent/children/${child.id}/report`}>Progress report</Link><Link className="button secondary" href={`/parent/children/${child.id}`}>Profile and schedule</Link></div>
  </article>;
}

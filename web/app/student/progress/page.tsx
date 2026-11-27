"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { completionText, masteryText, revisionText, type ObjectiveProgress } from "@/lib/progress";

// CUR-05: what was covered and what is verified, side by side, never mixed up.
export default function ProgressPage() {
  const me = useMe(["student"]);
  const [rows, setRows] = useState<ObjectiveProgress[] | null>(null);
  const [locale, setLocale] = useState("en-IN");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!me) return;
    api<{ preferred_locale: string }>("/api/student/me").then((h) => setLocale(h.preferred_locale));
    api<ObjectiveProgress[]>("/api/student/progress").then(setRows, (e) => setError(errorMessage(e)));
  }, [me]);

  if (!rows) return <main aria-busy="true">{error ?? "Loading…"}</main>;
  return (
    <main className="kid">
      <header className="kid-bar">
        <h1>My progress</h1>
        <Link className="button secondary" href="/student">
          My lessons
        </Link>
      </header>
      <p className="note">“Covered” means you saw the lesson. “Mastered” needs checked answers, a checked explanation and a new problem solved without hints.</p>
      <table className="progress-table">
        <thead>
          <tr>
            <th scope="col">Lesson</th>
            <th scope="col">Covered</th>
            <th scope="col">Mastery</th>
            <th scope="col">Revision</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.objective_id}>
              <th scope="row">{r.titles[locale] ?? r.titles["en-IN"]}</th>
              <td>{completionText(r.completion)}</td>
              <td className={r.mastery.mastered ? "mastered" : undefined}>{masteryText(r.mastery)}</td>
              <td>{revisionText(r.revision) ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}

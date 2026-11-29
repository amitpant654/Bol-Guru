"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Brandbar } from "@/components/brandbar";
import { LoadState } from "@/components/load-state";
import { StudentNav } from "@/components/student-nav";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { words, type Home } from "@/lib/journey";
import { completionText, masteryText, type ObjectiveProgress } from "@/lib/progress";

export default function ProgressPage() {
  const me = useMe(["student"]);
  const [rows, setRows] = useState<ObjectiveProgress[] | null>(null);
  const [locale, setLocale] = useState("en-IN");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!me) return;
    Promise.all([api<Home>("/api/student/me"), api<ObjectiveProgress[]>("/api/student/progress")])
      .then(([home, progress]) => { setLocale(home.preferred_locale); setRows(progress); })
      .catch((e) => setError(errorMessage(e)));
  }, [me]);
  if (!rows) return <LoadState error={error} />;
  const t = (en: string, hi: string) => words(locale, en, hi);
  return <div className="learning-app" lang={locale}><Brandbar area={t("Learning", "सीखना")} /><main className="kid wide">
    <h1>{t("Look how far you've come", "देखें, आपने कितना सीखा")}</h1>
    <StudentNav active="progress" locale={locale} />
    {!rows.length && <p>{t("Your learning journey will appear here after lessons become available for your class.", "आपकी कक्षा के पाठ उपलब्ध होने पर आपकी यात्रा यहाँ दिखेगी।")}</p>}
    <div className="progress-grid">{rows.map((r) => <article className="progress-card" key={r.objective_id}>
      <span className="skill-status">{r.mastery.mastered ? t("Mastered", "सीख लिया") : r.completion.done ? t("Practising", "अभ्यास जारी") : t("Getting started", "शुरुआत")}</span>
      <h2>{r.titles[locale] ?? r.titles["en-IN"]}</h2>
      <p>{masteryText(r.mastery, locale)}</p>
      <progress aria-label={t("Activities explored", "देखे गए भाग")} value={r.completion.done} max={Math.max(1, r.completion.total)} />
      <p className="note">{completionText(r.completion, locale)}</p>
      {r.revision?.due_at && <p>{t("Next review", "अगला दोहराव")} · {new Date(r.revision.due_at).toLocaleDateString(locale)}</p>}
      {r.revision?.last_reviewed_at && <p>{t("Last review", "पिछला दोहराव")} · {new Date(r.revision.last_reviewed_at).toLocaleDateString(locale)} · {r.revision.last_correct === null ? t("Results pending", "नतीजे बाकी") : t(`${r.revision.last_correct} of ${r.revision.last_total} correct`, `${r.revision.last_total} में ${r.revision.last_correct} सही`)}</p>}
      <Link className="button secondary" href={`/student/lesson/${encodeURIComponent(r.lesson_id)}${r.revision?.due_at && new Date(r.revision.due_at) <= new Date() ? "?revision=1" : ""}`}>{t("Keep learning", "आगे सीखें")}</Link>
    </article>)}</div>
  </main></div>;
}

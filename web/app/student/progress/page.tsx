"use client";
import { useEffect, useState } from "react";
import { Brandbar } from "@/components/brandbar";
import { LoadState } from "@/components/load-state";
import { StudentNav } from "@/components/student-nav";
import { LearningRewards, ActivityGraph, StudentProgressTable } from "@/components/student-progress-dashboard";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { words, type Home } from "@/lib/journey";
import type { ObjectiveProgress } from "@/lib/progress";
import type { Engagement } from "@/lib/engagement";

export default function ProgressPage() {
  const me = useMe(["student"]);
  const [data, setData] = useState<{ home: Home; rows: ObjectiveProgress[]; activity: Engagement } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!me) return;
    let disposed = false;
    Promise.all([api<Home>("/api/student/me"), api<ObjectiveProgress[]>("/api/student/progress"), api<Engagement>("/api/student/activity")])
      .then(([home, rows, activity]) => { if (!disposed) setData({ home, rows, activity }); })
      .catch((e) => { if (!disposed) setError(errorMessage(e)); });
    return () => { disposed = true; };
  }, [me]);
  if (!data) return <LoadState error={error} />;
  const { home, rows, activity } = data;
  const locale = home.preferred_locale;
  const t = (en: string, hi: string) => words(locale, en, hi);
  return <div className="learning-app" lang={locale}><Brandbar area={t("Learning", "सीखना")} /><main className="kid wide student-dashboard">
    <header><p className="eyebrow">{t("Your learning adventure", "आपकी सीखने की यात्रा")}</p><h1>{t("See your progress. Earn your next milestone.", "अपनी प्रगति देखें। अगला पड़ाव पाएँ।")}</h1><p>{t("Small steps add up. Celebrate your effort, find your next challenge and see the skills you are building.", "छोटे कदम मिलकर बड़ी सीख बनते हैं। अपनी कोशिश देखें, अगली चुनौती चुनें और नए कौशल सीखें।")}</p></header>
    <StudentNav active="progress" locale={locale} />
    <LearningRewards activity={activity} locale={locale} />
    <ActivityGraph activity={activity} locale={locale} />
    {rows.length ? <StudentProgressTable rows={rows} skills={home.journey.skills} locale={locale} /> : <p>{t("Your lessons will appear here when material is available for your class.", "आपकी कक्षा की सामग्री उपलब्ध होने पर पाठ यहाँ दिखेंगे।")}</p>}
  </main></div>;
}

"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LearningArtwork } from "@/components/learning-artwork";
import { CourseCatalog } from "@/components/course-catalog";
import { Brandbar } from "@/components/brandbar";
import { LoadState } from "@/components/load-state";
import { StudentNav } from "@/components/student-nav";
import { StudentRewardBanner } from "@/components/student-reward-banner";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { activityHref, activityReason, words, type Home } from "@/lib/journey";

export function StudentHome() {
  const me = useMe(["student"]);
  const router = useRouter();
  const [home, setHome] = useState<Home | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<Home>("/api/student/me")
    .then((home) => { setHome(home); setError(null); })
    .catch((e) => setError(errorMessage(e))), []);
  useEffect(() => { if (me) void load(); }, [me, load]);
  const locale = home?.preferred_locale ?? "en-IN";
  const t = (en: string, hi: string) => words(locale, en, hi);
  async function language(preferred_locale: string) {
    setBusy(true);
    try {
      await api("/api/student/preferences", { method: "PATCH", body: { preferred_locale } });
      await load();
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function signOut() {
    try { await api("/api/auth/logout", { method: "POST" }); router.replace("/login#child"); }
    catch (e) { setError(errorMessage(e)); }
  }
  if (!home) return <LoadState error={error} retry={load} />;
  const next = home.journey.next_activity;
  const skills = home.journey.skills;
  const mastered = skills.filter((skill) => skill.state === "mastered").length;
  return <div className="learning-app" lang={locale}>
    <Brandbar area={t("Learning", "सीखना")}>
      <div className="language-picker" role="group" aria-label={t("Language", "भाषा")}>
        {home.supported_locales.map((l) => <button key={l} className="secondary" aria-pressed={l === locale} disabled={busy} onClick={() => language(l)}>{l === "hi-IN" ? "हिन्दी" : "English"}</button>)}
      </div>
    </Brandbar>
    <main className="kid wide">
      <header className="kid-bar"><div><p className="eyebrow">{t(`Class ${home.grade} learning journey`, `कक्षा ${home.grade} की सीखने की यात्रा`)}</p><h1>{t(`Hello, ${home.display_name}!`, `नमस्ते, ${home.display_name}!`)}</h1></div><button className="secondary" onClick={signOut}>{t("Sign out", "साइन आउट")}</button></header>
      <StudentNav active="study" locale={locale} />
      <StudentRewardBanner locale={locale} />
      {error && <p className="error" role="alert">{error}</p>}
      <section className="today-card">
        <div className="today-copy"><p className="eyebrow">{t("Your next adventure", "आपका अगला कदम")}</p>
          <h2>{next ? next.titles[locale] ?? next.titles["en-IN"] : t("A little learning, every day", "हर दिन थोड़ा सीखें")}</h2>
          <p>{next ? activityReason(next, locale) : skills.length ? t("You've reached a good stopping point. Explore a subject or return for your next review.", "आज के लिए अच्छा पड़ाव है। कोई विषय चुनें या अगले अभ्यास के लिए लौटें।") : t("Lessons for your class are being prepared. The current pilot covers Class 6.", "आपकी कक्षा के पाठ तैयार हो रहे हैं। अभी कक्षा 6 के पाठ उपलब्ध हैं।")}</p>
          {next && <Link className="button big" href={activityHref(next)}>{next.kind === "resume" ? t("Continue learning", "आगे सीखें") : t("Let's begin", "शुरू करें")} <span aria-hidden="true">→</span></Link>}
        </div><LearningArtwork />
      </section>
      {skills.length > 0 && <p className="achievement-note">{mastered ? t(`${mastered} of ${skills.length} skills mastered. Keep exploring!`, `${skills.length} में से ${mastered} कौशल सीख लिए। आगे बढ़ते रहें!`) : t("Every question is a chance to discover something.", "हर सवाल कुछ नया सीखने का मौका है।")}</p>}
      <CourseCatalog skills={skills} locale={locale} grade={home.grade} />
    </main>
  </div>;
}

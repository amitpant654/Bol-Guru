"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Brandbar } from "@/components/brandbar";
import { LoadState } from "@/components/load-state";
import { MaterialViewer } from "@/components/material-viewer";
import { MaterialVoiceExplanation } from "@/components/material-voice-explanation";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { words, subjectName, type Home } from "@/lib/journey";
import type { Block, View } from "@/lib/lesson";

type Material = { objective_id: string; locale: string; draft_badge: string; blocks: Block[] };

export default function MaterialPage() {
  const me = useMe(["student"]);
  const { objectiveId } = useParams<{ objectiveId: string }>();
  const [home, setHome] = useState<Home | null>(null);
  const [locale, setLocale] = useState<string | null>(null);
  const [material, setMaterial] = useState<Material | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const [explanation, setExplanation] = useState<View | null>(null);
  useEffect(() => {
    if (!me) return;
    let disposed = false;
    api<Home>("/api/student/me").then((data) => { if (!disposed) setHome(data); }, (e) => { if (!disposed) setError(errorMessage(e)); });
    return () => { disposed = true; };
  }, [me, reload]);
  const selectedLocale = locale ?? home?.preferred_locale;
  useEffect(() => {
    if (!me || !selectedLocale) return;
    let disposed = false;
    api<Material>(`/api/student/material/${encodeURIComponent(objectiveId)}?locale=${encodeURIComponent(selectedLocale)}`).then(
      (data) => { if (!disposed) { setMaterial(data); setError(null); } },
      (e) => { if (!disposed) setError(errorMessage(e)); },
    );
    return () => { disposed = true; };
  }, [me, objectiveId, selectedLocale, reload]);
  const retry = () => { setError(null); setReload((value) => value + 1); };
  if (error || !home || !material || material.objective_id !== objectiveId || material.locale !== selectedLocale) return <LoadState error={error} locale={selectedLocale} retry={retry} />;
  const t = (en: string, hi: string) => words(selectedLocale, en, hi);
  const skill = home.journey.skills.find((item) => item.objective_id === objectiveId);
  const siblings = home.journey.skills.filter((item) => item.subject === skill?.subject && item.available);
  return <div className="learning-app" lang={selectedLocale}>
    <Brandbar area={t("Teaching material", "पढ़ने की सामग्री")}><div className="language-picker" role="group" aria-label={t("Material language", "सामग्री की भाषा")}>
      {[["en-IN", "English"], ["hi-IN", "हिन्दी"]].map(([code, label]) => <button className="secondary" type="button" aria-pressed={selectedLocale === code} key={code} onClick={() => setLocale(code)}>{label}</button>)}
    </div></Brandbar>
    <main className="kid wide material-reader">
      <Link href="/student">← {t("My courses", "मेरे पाठ्यक्रम")}</Link>
      <header><p className="eyebrow">{subjectName(skill?.subject ?? "", selectedLocale ?? "en-IN")} · {t(`Class ${home.grade}`, `कक्षा ${home.grade}`)}</p>
        <h1>{skill?.titles[selectedLocale ?? "en-IN"] ?? skill?.titles["en-IN"] ?? t("Teaching material", "पढ़ने की सामग्री")}</h1>
        <p>{t("Learn with pictures, clear explanations and worked examples. Read at your own pace, then practise with your voice tutor.", "चित्रों, आसान समझ और हल किए उदाहरणों से सीखें। आराम से पढ़ें, फिर बोलकर अभ्यास करें।")}</p>
      </header>
      {material.blocks.length > 0 && <MaterialVoiceExplanation key={`${objectiveId}:${selectedLocale}`} lessonId={skill?.lesson_id ?? `${objectiveId}.lesson`} locale={selectedLocale ?? "en-IN"} onView={setExplanation} />}
      <nav className="material-chapters" aria-label={t("Lessons in this course", "इस पाठ्यक्रम के पाठ")}>
        {siblings.map((item) => <Link key={item.objective_id} href={`/student/material/${encodeURIComponent(item.objective_id)}`} aria-current={item.objective_id === objectiveId ? "page" : undefined}>{item.titles[selectedLocale ?? "en-IN"] ?? item.titles["en-IN"]}</Link>)}
      </nav>
      {material.blocks.length ? <>
        <nav className="material-index" aria-label={t("On this page", "इस पृष्ठ पर")}><strong>{t("In this lesson", "इस पाठ में")}</strong><ol>{material.blocks.map((block, index) => <li key={block.block_id}><a href={`#material-${index}`}>{block.title ?? t(`Worked example ${index + 1}`, `हल किया उदाहरण ${index + 1}`)}</a></li>)}</ol></nav>
        {material.blocks.map((block, index) => <article id={`material-${index}`} key={block.block_id} className={explanation?.block_id === block.block_id ? "narrated-block" : undefined}><p className="eyebrow">{block.kind === "worked_example" ? t("Worked example", "हल किया उदाहरण") : t("Understand the idea", "समझें")}</p><MaterialViewer block={block} step={explanation?.block_id === block.block_id ? explanation.content_step : 0} draftBadge={material.draft_badge} locale={selectedLocale} /></article>)}
        <section className="card"><h2>{t("Ready to try it?", "अभ्यास के लिए तैयार हैं?")}</h2><p>{t("Your voice tutor will guide you through questions and explain anything you find difficult.", "बोलकर सवालों का अभ्यास करें और जहाँ मुश्किल हो, शिक्षक से समझें।")}</p><Link className="button" href={`/student/lesson/${encodeURIComponent(skill?.lesson_id ?? `${objectiveId}.lesson`)}`}>{t("Practise by voice", "बोलकर अभ्यास करें")}</Link><p><Link href={`/student/lesson/${encodeURIComponent(skill?.lesson_id ?? `${objectiveId}.lesson`)}?test=1`}>{t("Take the chapter challenge", "अध्याय की चुनौती लें")}</Link></p></section>
      </> : <p role="status">{t("Teaching material is being prepared for this lesson.", "इस पाठ की पढ़ने की सामग्री तैयार हो रही है।")}</p>}
    </main>
  </div>;
}

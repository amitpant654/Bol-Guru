"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DRAFT_BADGE } from "@/components/badges";
import { BodyView } from "@/components/body-view";
import { useMe } from "@/components/use-me";
import { api } from "@/lib/api";

type Home = {
  display_name: string;
  grade: number;
  preferred_locale: string;
  supported_locales: string[];
  chapters: { id: string; textbook_title: string | null; number: number | null; title: string | null; objectives: { id: string; titles: Record<string, string> }[] }[];
  revision_due: { objective_id: string; lesson_id: string; titles: Record<string, string>; due_at: string }[];
};
type Material = { items: { id: string; kind: string; body: Record<string, unknown>; is_draft: boolean }[] };

export default function StudentHome() {
  const me = useMe(["student"]);
  const router = useRouter();
  const [home, setHome] = useState<Home | null>(null);
  const [locale, setLocale] = useState("en-IN");
  const [objective, setObjective] = useState<string | null>(null);
  const [material, setMaterial] = useState<Material | null>(null);

  useEffect(() => {
    if (me)
      api<Home>("/api/student/me").then((h) => {
        setHome(h);
        setLocale(h.preferred_locale);
      });
  }, [me]);

  useEffect(() => {
    if (objective) api<Material>(`/api/student/material/${objective}?locale=${locale}`).then(setMaterial);
  }, [objective, locale]);

  async function exitKidMode() {
    await api("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  if (!home) return <main aria-busy="true">Loading…</main>;
  return (
    <main className="kid">
      <header className="kid-bar">
        <h1>Namaste, {home.display_name}!</h1>
        <button type="button" className="secondary" onClick={exitKidMode}>
          Return to parent
        </button>
      </header>
      <p className="note">Class {home.grade}. Pick a lesson, or take a chapter test. Below each chapter you can also preview the material.</p>
      <p>
        <Link className="button secondary" href="/student/progress">
          My progress
        </Link>
      </p>
      {home.revision_due.length > 0 && (
        <section className="card" aria-label="Revision due">
          <h2>Revision due</h2>
          <ul className="lesson-links">
            {home.revision_due.map((r) => (
              <li key={r.objective_id}>
                <Link className="button big" href={`/student/lesson/${encodeURIComponent(r.lesson_id)}?revision=1`}>
                  Revise: {r.titles[locale] ?? r.titles["en-IN"]}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="row-actions" role="group" aria-label="Language">
        {home.supported_locales.map((l) => (
          <button key={l} type="button" aria-pressed={l === locale} className={l === locale ? "" : "secondary"} onClick={() => setLocale(l)}>
            {l === "hi-IN" ? "हिन्दी" : "English"}
          </button>
        ))}
      </div>
      {home.chapters.length === 0 ? (
        <p>No lessons for your class yet.</p>
      ) : (
        home.chapters.map((ch) => (
          <section key={ch.id}>
            <h2>
              {ch.textbook_title}: Chapter {ch.number}, {ch.title}
            </h2>
            <ul className="lesson-links">
              {ch.objectives.map((o) => (
                <li key={o.id}>
                  <Link className="button big" href={`/student/lesson/${encodeURIComponent(`${o.id}.lesson`)}`}>
                    Learn: {o.titles[locale] ?? o.titles["en-IN"]}
                  </Link>
                </li>
              ))}
              {ch.objectives.length > 0 && (
                <li>
                  <Link className="button big secondary" href={`/student/lesson/${encodeURIComponent(`${ch.objectives[ch.objectives.length - 1].id}.lesson`)}?test=1`}>
                    Chapter test
                  </Link>
                </li>
              )}
            </ul>
            <p className="kind">Preview material</p>
            <div className="row-actions">
              {ch.objectives.map((o) => (
                <button key={o.id} type="button" className={o.id === objective ? "" : "secondary"} onClick={() => setObjective(o.id)}>
                  {o.titles[locale] ?? o.titles["en-IN"]}
                </button>
              ))}
            </div>
          </section>
        ))
      )}
      {material && (
        <ol className="material" lang={locale}>
          {material.items.map((it) => (
            <li key={it.id} className="panel">
              <p className="kind">{it.kind.replaceAll("_", " ")}</p>
              {it.is_draft && <span className="badge status-draft">{DRAFT_BADGE}</span>}
              <BodyView body={it.body} />
            </li>
          ))}
        </ol>
      )}
    </main>
  );
}

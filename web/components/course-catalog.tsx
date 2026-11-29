"use client";
import { useState } from "react";
import { CourseCard } from "@/components/course-card";
import { subjectName, words, type Skill } from "@/lib/journey";

export function CourseCatalog({ skills, locale, grade }: { skills: Skill[]; locale: string; grade: number }) {
  const [filter, setFilter] = useState("");
  const subjects = [...new Set(skills.map((skill) => skill.subject))];
  const t = (en: string, hi: string) => words(locale, en, hi);
  return (
    <section className="course-catalog" aria-labelledby="courses-heading">
      <div className="catalog-heading"><div>
        <h2 id="courses-heading">{t("Your courses", "आपके पाठ्यक्रम")}</h2>
        <p>{t("A new idea starts with a little curiosity. What will you explore today?", "थोड़ी जिज्ञासा से नई सीख शुरू होती है। आज आप क्या सीखेंगे?")}</p>
      </div><span className="catalog-count">{t(`${subjects.length} courses`, `${subjects.length} पाठ्यक्रम`)}</span></div>
      {subjects.length > 1 && <div className="catalog-filters" role="group" aria-label={t("Filter courses by subject", "विषय से पाठ्यक्रम चुनें")}>
        {["", ...subjects].map((subject) => <button type="button" key={subject} aria-pressed={filter === subject} onClick={() => setFilter(subject)}>
          {subject ? subjectName(subject, locale) : t("All subjects", "सभी विषय")}
        </button>)}
      </div>}
      <div className="course-grid">
        {subjects.filter((subject) => !filter || filter === subject).map((subject) => <CourseCard key={subject} subject={subject} skills={skills.filter((skill) => skill.subject === subject)} locale={locale} grade={grade} />)}
      </div>
      {subjects.length === 0 && <p>{t("Courses will appear here when lessons are available for your class.", "आपकी कक्षा के पाठ उपलब्ध होने पर पाठ्यक्रम यहाँ दिखेंगे।")}</p>}
    </section>
  );
}

import Image from "next/image";
import Link from "next/link";
import { LESSON_VISUALS } from "@/lib/lesson-visuals";
import { courseInfo } from "@/lib/courses";
import { subjectName, words, type Skill } from "@/lib/journey";

export function CourseCard({ subject, skills, locale, grade }: {
  subject: string;
  skills: Skill[];
  locale: string;
  grade: number;
}) {
  const course = courseInfo(subject, locale);
  const t = (en: string, hi: string) => words(locale, en, hi);
  const completed = skills.filter((skill) => skill.state === "mastered").length;
  const started = skills.some((skill) => skill.state !== "new");
  const next = skills.find((skill) => skill.available && skill.state !== "mastered")
    ?? skills.find((skill) => skill.available);
  const href = next ? `/student/lesson/${encodeURIComponent(next.lesson_id)}` : null;

  return (
    <article className="course-card" aria-label={subjectName(subject, locale)}>
      <div className={`course-cover course-cover-${subject}`}>
        {course.image && <Image src={course.image} alt="" width={960} height={640} sizes="(max-width: 640px) 100vw, (max-width: 1000px) 50vw, 33vw" />}
        <span className="course-subject">{subjectName(subject, locale)}</span>
      </div>
      <div className="course-body">
        <p className="course-provider"><span aria-hidden="true">b</span> BoloGuru <span className="course-class">{t(`Class ${grade}`, `कक्षा ${grade}`)}</span></p>
        <h3>{course.title}</h3>
        <p className="course-description">{course.description}</p>
        <p className="course-meta">{t(`${skills.length} lessons`, `${skills.length} पाठ`)}<span aria-hidden="true">·</span>{t("Guided practice", "निर्देशित अभ्यास")}</p>
        {started && <div className="course-progress">
          <progress value={completed} max={Math.max(1, skills.length)} aria-label={t("Skills mastered", "सीखे गए कौशल")} />
          <span>{t(`${completed} of ${skills.length} skills mastered`, `${skills.length} में ${completed} कौशल सीखे`)}</span>
        </div>}
        <div className="course-actions">
          {href ? <Link className="button" href={href}>{started ? t("Continue learning", "आगे सीखें") : t("Start learning", "सीखना शुरू करें")}<span aria-hidden="true">↗</span></Link> : <p className="note">{t("Lessons are being prepared", "पाठ तैयार हो रहे हैं")}</p>}
        </div>
        <details className="course-contents">
          <summary>{t("Course contents", "पाठ्यक्रम के पाठ")}</summary>
          <ol>{skills.map((skill) => <li key={skill.objective_id}>
            {LESSON_VISUALS[skill.objective_id] ? (
              // eslint-disable-next-line @next/next/no-img-element -- small static local SVG preview
              <img className="course-lesson-preview" src={LESSON_VISUALS[skill.objective_id].src} alt="" loading="lazy" width={112} height={70} />
            ) : <span className="course-lesson-icon" aria-hidden="true">{skill.state === "mastered" ? "✓" : "▷"}</span>}
            <div>{skill.available ? <Link href={`/student/lesson/${encodeURIComponent(skill.lesson_id)}`}>{skill.titles[locale] ?? skill.titles["en-IN"]}</Link> : <span>{skill.titles[locale] ?? skill.titles["en-IN"]}</span>}
              <small>{!skill.available ? t("Preparing lesson", "पाठ तैयार हो रहा है") : skill.state === "mastered" ? t("Mastered", "सीख लिया") : skill.state === "practising" ? t("In progress", "अभ्यास जारी") : t("Lesson", "पाठ")}</small>
            </div>
          </li>)}</ol>
          {next && <Link className="course-test-link" href={`/student/lesson/${encodeURIComponent(next.lesson_id)}?test=1`}>{t("Take the chapter challenge", "अध्याय की चुनौती लें")} <span aria-hidden="true">→</span></Link>}
        </details>
      </div>
    </article>
  );
}

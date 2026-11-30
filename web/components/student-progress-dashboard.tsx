import Link from "next/link";
import { subjectName, words, type Skill } from "@/lib/journey";
import { masteryText, type ObjectiveProgress } from "@/lib/progress";
import type { Engagement } from "@/lib/engagement";

export function LearningRewards({ activity, locale }: { activity: Engagement; locale: string }) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const badges: Record<string, [string, string, string, string]> = {
    first_answer: ["First step", "पहला कदम", "Try your first question", "पहला सवाल हल करने की कोशिश करें"],
    explorer: ["Curious explorer", "जिज्ञासु विद्यार्थी", "Try 10 different questions", "10 अलग सवालों की कोशिश करें"],
    consistent: ["Steady learner", "नियमित सीख", "Practise on 3 days in a row", "लगातार 3 दिन अभ्यास करें"],
    skill_builder: ["Skill builder", "कौशल निर्माता", "Master your first skill", "पहला कौशल सीखें"],
  };
  return <section className="learning-rewards" aria-label={t("Your learning rewards", "आपकी सीख के पुरस्कार")}>
    <div className="learning-stat-grid">
      <article className="learning-stat"><span>{t("Learning points", "सीख के अंक")}</span><strong>{activity.xp} XP</strong><p>{t(`Level ${activity.level}`, `स्तर ${activity.level}`)}</p><progress value={activity.level_progress} max={activity.level_target} aria-label={t("Progress to next level", "अगले स्तर की ओर")} /><small>{t(`${activity.level_target - activity.level_progress} XP to your next level`, `अगले स्तर के लिए ${activity.level_target - activity.level_progress} XP`)}</small></article>
      <article className="learning-stat"><span>{t("Practice streak", "लगातार अभ्यास")}</span><strong>{activity.streak} {t("days", "दिन")}</strong><p>{activity.streak ? t("A little practice makes a difference.", "थोड़ा अभ्यास भी मदद करता है।") : t("Try a question to start your streak.", "एक सवाल की कोशिश से शुरुआत करें।")}</p></article>
      <article className="learning-stat"><span>{t("Your weekly quest", "इस हफ़्ते का लक्ष्य")}</span><strong>{activity.weekly_days} {t("active days", "अभ्यास के दिन")}</strong><progress value={Math.min(activity.weekly_days, activity.weekly_target)} max={activity.weekly_target} aria-label={t("Weekly practice goal", "हफ़्ते का अभ्यास लक्ष्य")} /><p>{activity.weekly_days >= activity.weekly_target ? t("Quest complete! Great consistency. Take a break when you need one.", "लक्ष्य पूरा! अच्छा नियमित अभ्यास। ज़रूरत हो तो आराम करें।") : t(`Practise on ${activity.weekly_target - activity.weekly_days} more days to finish this week's quest.`, `इस हफ़्ते का लक्ष्य पूरा करने के लिए ${activity.weekly_target - activity.weekly_days} और दिन अभ्यास करें।`)}</p></article>
      <article className="learning-stat"><span>{t("Checked answer accuracy", "जाँचे गए उत्तरों में सही")}</span><strong>{activity.accuracy === null ? "—" : `${activity.accuracy}%`}</strong><p>{activity.checked_answers ? t(`Across ${activity.checked_answers} checked attempts. Keep learning from mistakes.`, `${activity.checked_answers} जाँची गई कोशिशों में। गलतियों से भी सीखें।`) : t("Appears after an answer has been checked.", "उत्तर की जाँच होने के बाद दिखेगा।")}</p></article>
    </div>
    <details className="xp-guide"><summary>{t("How do I earn points?", "अंक कैसे मिलते हैं?")}</summary><p>{t("10 XP for each different question you try, another 10 XP when you first solve it correctly, and 100 XP for each verified mastered skill. Repeating the same question or leaving a page open earns no extra points. Points measure activity; mastery requires checked learning evidence.", "हर अलग सवाल की कोशिश के 10 XP, उसे पहली बार सही हल करने के 10 XP और जाँचे गए हर सीखे कौशल के 100 XP। वही सवाल दोहराने या पृष्ठ खुला छोड़ने से अतिरिक्त अंक नहीं मिलते। अंक अभ्यास दिखाते हैं; कौशल सीखने के लिए जाँचा गया प्रमाण चाहिए।")}</p></details>
    <h2>{t("Badges to collect", "पाने के लिए बैज")}</h2>
    <div className="learning-badges">{activity.badges.map((badge) => { const label = badges[badge.id]; if (!label) return null; return <article key={badge.id} className={badge.earned ? "learning-badge earned" : "learning-badge"}>
      <span aria-hidden="true">{badge.earned ? "★" : "☆"}</span><div><h3>{t(label[0], label[1])}</h3><p>{t(label[2], label[3])}</p><strong>{badge.earned ? t("Earned", "मिल गया") : `${badge.progress} / ${badge.target}`}</strong></div>
    </article>; })}</div>
  </section>;
}

export function ActivityGraph({ activity, locale }: { activity: Engagement; locale: string }) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const max = Math.max(1, ...activity.days.map((day) => day.questions));
  const dayName = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString(locale, { weekday: "short", timeZone: "UTC" });
  return <section className="card learning-chart"><h2>{t("Your week in questions", "इस हफ़्ते के सवाल")}</h2><p>{t("Each bar shows different questions you practised that day. Correct answers are shown alongside; unanswered or unchecked work is never labelled correct.", "हर पट्टी उस दिन अभ्यास किए अलग सवाल दिखाती है। साथ में सही उत्तर हैं; बिना जाँचे उत्तर सही नहीं माने जाते।")}</p>
    <p className="chart-key"><span>● {t("Practised", "अभ्यास किया")}</span><span>● {t("Correct", "सही")}</span></p>
    <svg viewBox="0 0 600 195" role="img" aria-label={t("Questions practised over the last seven days", "पिछले सात दिनों में सवालों का अभ्यास")}>
      <title>{activity.days.map((day) => `${day.date}: ${day.questions} ${t("practised", "कोशिश")}, ${day.correct} ${t("correct", "सही")}`).join("; ")}</title>
      <line x1="20" y1="155" x2="580" y2="155" stroke="#d6d2e6" />
      {activity.days.map((day, index) => { const x = 55 + index * 80; return <g key={day.date}>
        <rect x={x - 20} y={155 - day.questions / max * 120} width="18" height={day.questions / max * 120} rx="3" fill="#6554c0" />
        <rect x={x + 2} y={155 - day.correct / max * 120} width="18" height={day.correct / max * 120} rx="3" fill="#168286" />
        <text x={x} y={143 - day.questions / max * 120} textAnchor="middle" fill="currentColor" fontSize="14">{day.questions}</text>
        <text x={x} y="180" textAnchor="middle" fill="currentColor" fontSize="14">{dayName(day.date)}</text>
      </g>; })}
    </svg>
    {!activity.days.some((day) => day.questions > 0) && <p className="note">{t("Your graph will grow after your first answer. Start with one question today.", "पहली कोशिश के बाद ग्राफ़ बनेगा। आज एक सवाल से शुरू करें।")}</p>}
    <details><summary>{t("View daily numbers", "दिन के आँकड़े देखें")}</summary><table className="report-table"><caption>{t(`Last seven days · ${activity.timezone}`, `पिछले सात दिन · ${activity.timezone}`)}</caption><thead><tr><th>{t("Date", "दिन")}</th><th>{t("Practised", "कोशिश")}</th><th>{t("Correct", "सही")}</th></tr></thead><tbody>{activity.days.map((day) => <tr key={day.date}><th scope="row">{day.date}</th><td>{day.questions}</td><td>{day.correct}</td></tr>)}</tbody></table></details>
  </section>;
}

export function StudentProgressTable({ rows, skills, locale }: { rows: ObjectiveProgress[]; skills: Skill[]; locale: string }) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const subjectOf = (row: ObjectiveProgress) => skills.find((skill) => skill.objective_id === row.objective_id)?.subject ?? "";
  const subjects = [...new Set(rows.map(subjectOf))];
  return <>
    <section className="card"><h2>{t("Your subject journey", "विषयों में आपकी यात्रा")}</h2><p>{t("Exploring material is a first step. Mastered skills mean you also explained your thinking and solved a new problem.", "सामग्री देखना पहला कदम है। कौशल सीखने का मतलब अपनी सोच समझाना और नया सवाल हल करना भी है।")}</p>
      <div className="subject-progress-bars">{subjects.map((subject) => { const group = rows.filter((row) => subjectOf(row) === subject); const mastered = group.filter((row) => row.mastery.mastered).length; const done = group.reduce((sum, row) => sum + row.completion.done, 0); const total = group.reduce((sum, row) => sum + row.completion.total, 0); return <article key={subject}><h3>{subjectName(subject, locale)}</h3><p>{t(`${done} of ${total} activities explored · ${mastered} of ${group.length} skills mastered`, `${total} में ${done} भाग देखे · ${group.length} में ${mastered} कौशल सीखे`)}</p><progress value={mastered} max={Math.max(1, group.length)} aria-label={`${subjectName(subject, locale)} ${t("skills mastered", "सीखे कौशल")}`} /></article>; })}</div>
    </section>
    <section className="card"><h2>{t("Your learning map", "आपकी सीख का नक्शा")}</h2><p>{t("Choose your next step. Points and badges grow as you practise; this table shows the learning behind them.", "अपना अगला कदम चुनें। अभ्यास से अंक और बैज मिलते हैं; यहाँ असली सीख दिखती है।")}</p><div className="student-progress-table"><table className="report-table"><caption>{t("Lesson progress and next steps", "पाठ की प्रगति और अगला कदम")}</caption><thead><tr><th>{t("Lesson", "पाठ")}</th><th>{t("Material explored", "देखे गए भाग")}</th><th>{t("Independent practice", "खुद किया अभ्यास")}</th><th>{t("Learning status", "सीख की स्थिति")}</th><th>{t("Next step", "अगला कदम")}</th></tr></thead><tbody>{rows.map((row) => <tr key={row.objective_id}>
      <th scope="row">{row.titles[locale] ?? row.titles["en-IN"]}<small>{subjectName(subjectOf(row), locale)}</small></th>
      <td>{row.completion.done} / {row.completion.total}</td><td>{row.mastery.practice_correct} / {row.mastery.practice_needed}</td><td><strong>{row.mastery.mastered ? t("Mastered", "सीख लिया") : row.completion.done ? t("In progress", "सीखना जारी") : t("Ready to start", "शुरू करें")}</strong><p>{masteryText(row.mastery, locale)}</p></td>
      <td><Link className="button secondary" href={`/student/material/${encodeURIComponent(row.objective_id)}`}>{t("Learn", "सीखें")}</Link>{row.revision?.due_at && new Date(row.revision.due_at) <= new Date() && <p><Link href={`/student/lesson/${encodeURIComponent(row.lesson_id)}?revision=1`}>{t("Review due", "दोहराव बाकी")}</Link></p>}</td>
    </tr>)}</tbody></table></div></section>
  </>;
}

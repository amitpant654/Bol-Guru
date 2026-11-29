// Parent report (RPT-01/02) and schedule-preview helpers. The numbers come only from
// GET /api/students/{id}/report, the same service the voice assistant uses.

import { WEEKDAYS, type Subject } from "@/lib/api";

export type Window = { start: string; end: string; timezone: string; start_utc?: string; end_utc?: string };
export type Evidence = { type: string; id: string; at: string | null; detail: string };
export type Figure = {
  key: string;
  label: string;
  numerator: number;
  denominator: number;
  value: number | null;
  percent: number | null;
  window: Window;
  evidence: Evidence[];
};
export type Report = { child_id: string; grade: number; subject: Subject | null; window: Window; generated_at: string; figures: Figure[]; highlights?: string[]; suggested_action?: string; subjects?: SubjectProgress[]; tests?: TestScore[] };

export type PreviewSlot = { weekday: number; start: string; duration_min: number; subject: Subject };
export type Preview = {
  preview_id: string;
  child_id: string;
  before: PreviewSlot[];
  after: PreviewSlot[];
  removed: PreviewSlot[];
  added: PreviewSlot[];
  status: string;
  expires_at: string;
};

export const NO_DATA = "No data yet";

/** "2 of 3 (67%)", or "No data yet" when there is nothing to divide by (never 0%). */
export function figureText(f: Pick<Figure, "numerator" | "denominator" | "percent">): string {
  if (f.denominator === 0 || f.percent === null) return NO_DATA;
  return `${f.numerator} of ${f.denominator} (${f.percent}%)`;
}

export function windowText(w: Window): string {
  return w.start === w.end ? `${w.start} (${w.timezone})` : `${w.start} to ${w.end} (${w.timezone})`;
}

export type WindowChoice = "this_month" | "last_30" | "last_7" | "custom";

function iso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Today's date in the child's profile timezone, as YYYY-MM-DD. */
export function localToday(timezone: string, now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

export function windowFor(choice: Exclude<WindowChoice, "custom">, today: string): { start: string; end: string } {
  if (choice === "this_month") return { start: `${today.slice(0, 8)}01`, end: today };
  const [y, m, d] = today.split("-").map(Number);
  return { start: iso(new Date(y, m - 1, d - (choice === "last_7" ? 6 : 29))), end: today };
}

export const SECTIONS: { title: string; match: (k: string) => boolean }[] = [
  { title: "Chapter covered and mastery", match: (k) => k.startsWith("completion") || k.startsWith("mastery") },
  { title: "Scores", match: (k) => k.startsWith("score") || k === "partial" || k === "unchecked" },
  { title: "Misconceptions", match: (k) => k.startsWith("misconception:") },
  { title: "Consistency and revision", match: (k) => k === "consistency" || k === "revision_due" },
];

export function slotText(s: PreviewSlot): string {
  return `${WEEKDAYS[s.weekday]} ${s.start}, ${s.duration_min} min, ${s.subject}`;
}

/** "14:05" left until expiry, or null once expired. */
export function remaining(expiresAt: string, now: number): string | null {
  const ms = Date.parse(expiresAt) - now;
  if (ms <= 0) return null;
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Dates are calendar dates, formatted in UTC so browser timezone cannot shift the day. */
export function reportPeriod(w: Window): string {
  const format = (date: string) => new Intl.DateTimeFormat("en-IN", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  }).format(new Date(`${date}T00:00:00Z`));
  return w.start === w.end ? format(w.start) : `${format(w.start)} – ${format(w.end)}`;
}

export type AnswerCounts = { correct: number; incorrect: number; partial: number; unchecked: number };
export type SubjectProgress = {
  subject: string; sections_covered: number; sections_total: number;
  skills_mastered: number; skills_total: number; answers: AnswerCounts;
  tests_completed: number; summary: string;
};
export type TestScore = {
  id: string; subject: string; title: string; at: string; total: number;
  answered: number; correct: number; unchecked: number; completed: boolean; percent: number | null;
  topics: { objective_id: string; title: string; answers: AnswerCounts }[];
};
export function subjectName(subject: string): string {
  return ({ mathematics: "Maths", english: "English", science: "Science" } as Record<string, string>)[subject] ?? subject;
}
export function checkedCount(answers: AnswerCounts): number {
  return answers.correct + answers.incorrect + answers.partial;
}
export function percentText(n: number, total: number): string {
  return total ? `${Math.round(n / total * 100)}%` : "No data yet";
}
export function reportDate(at: string, timezone: string): string {
  return new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: timezone }).format(new Date(at));
}
/** Describe only observed results; missing or unfinished tests never become zero scores. */
export function testInsights(tests: TestScore[]) {
  const topics = new Map<string, { title: string; subject: string; answers: AnswerCounts }>();
  for (const test of tests.filter((test) => test.completed)) {
    for (const topic of test.topics) {
      const row = topics.get(topic.objective_id) ?? { title: topic.title, subject: test.subject, answers: { correct: 0, incorrect: 0, partial: 0, unchecked: 0 } };
      for (const key of ["correct", "incorrect", "partial", "unchecked"] as const) row.answers[key] += topic.answers[key];
      topics.set(topic.objective_id, row);
    }
  }
  const rows = [...topics.values()];
  const working = rows.filter((row) => row.answers.correct > 0).map((row) => `${subjectName(row.subject)} · ${row.title}: ${row.answers.correct} of ${checkedCount(row.answers)} checked answers correct.`);
  const difficulties = rows.filter((row) => row.answers.incorrect + row.answers.partial > 0).map((row) => `${subjectName(row.subject)} · ${row.title}: ${row.answers.incorrect} incorrect and ${row.answers.partial} partly correct.`);
  const improve = rows.filter((row) => row.answers.incorrect + row.answers.partial > 0).map((row) => `Revisit ${row.title} in ${subjectName(row.subject)}, explain one worked example, then try a new question.`);
  if (tests.some((test) => test.unchecked > 0)) improve.push("Resolve answers awaiting checking before interpreting the final score.");
  if (tests.some((test) => !test.completed)) improve.push("Finish the saved test to get a complete score.");
  return { working, difficulties, improve };
}

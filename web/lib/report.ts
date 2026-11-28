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
export type Report = { child_id: string; grade: number; subject: Subject | null; window: Window; generated_at: string; figures: Figure[] };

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

export type WindowChoice = "this_month" | "last_30" | "custom";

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
  return { start: iso(new Date(y, m - 1, d - 29)), end: today };
}

export const SECTIONS: { title: string; match: (k: string) => boolean }[] = [
  { title: "Material covered and mastery", match: (k) => k.startsWith("completion") || k.startsWith("mastery") },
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

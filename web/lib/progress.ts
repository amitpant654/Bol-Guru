import { words } from "@/lib/journey";
// CUR-05 wording: completion and mastery are separate, and nothing is claimed without evidence.

export type ObjectiveProgress = {
  objective_id: string;
  lesson_id: string;
  titles: Record<string, string>;
  completion: { done: number; total: number };
  mastery: { mastered: boolean; practice_correct: number; practice_needed: number; reasoning: string; transfer: string };
  revision: { step: number; due_at: string | null; last_reviewed_at?: string | null; last_correct?: number | null; last_total?: number | null } | null;
};

export function completionText(c: { done: number; total: number }, locale = "en-IN"): string {
  return words(locale, `Explored ${c.done} of ${c.total} lesson activities`, `पाठ के ${c.total} में से ${c.done} भाग देखे`);
}

export function masteryText(m: ObjectiveProgress["mastery"], locale = "en-IN"): string {
  const t = (en: string, hi: string) => words(locale, en, hi);
  if (m.mastered) return t("Mastered — you explained your thinking and solved a new problem.", "सीख लिया — आपने अपनी सोच समझाई और नई समस्या हल की।");
  if (m.reasoning === "not_checked" && m.practice_correct > 0) return t("Your practice is saved. Your explanation still needs checking.", "आपका अभ्यास सुरक्षित है। आपकी समझ की जाँच अभी बाकी है।");
  if (m.practice_correct >= m.practice_needed) return t("Ready for a challenge. Explain your thinking and try a new problem.", "चुनौती के लिए तैयार। अपनी सोच बताएँ और नई समस्या हल करें।");
  return t(`Keep practising · ${m.practice_correct} of ${m.practice_needed} independent answers correct`, `अभ्यास जारी रखें · ${m.practice_needed} में ${m.practice_correct} उत्तर खुद सही दिए`);
}

export function revisionText(r: ObjectiveProgress["revision"], now = new Date()): string | null {
  if (!r) return null;
  if (r.due_at === null) return "Revision complete";
  const due = new Date(r.due_at);
  return due <= now ? "Revision due now" : `Next revision ${due.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" })}`;
}

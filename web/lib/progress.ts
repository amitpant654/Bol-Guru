// CUR-05 wording: completion and mastery are separate, and nothing is claimed without evidence.

export type ObjectiveProgress = {
  objective_id: string;
  lesson_id: string;
  titles: Record<string, string>;
  completion: { done: number; total: number };
  mastery: { mastered: boolean; practice_correct: number; practice_needed: number; reasoning: string; transfer: string };
  revision: { step: number; due_at: string | null } | null;
};

export function completionText(c: { done: number; total: number }): string {
  return `Covered ${c.done} of ${c.total} lesson blocks`;
}

const REASONING: Record<string, string> = {
  met: "explanation checked ✓",
  not_met: "explanation needs work",
  not_checked: "explanation not checked (no grader)",
  not_required: "explanation not required",
};
const TRANSFER: Record<string, string> = {
  met: "new problem solved without hints ✓",
  not_met: "new problem not solved yet",
  not_required: "new problem not required",
};

export function masteryText(m: ObjectiveProgress["mastery"]): string {
  const practice = `practice ${m.practice_correct}/${m.practice_needed}${m.practice_correct >= m.practice_needed ? " ✓" : ""}`;
  const parts = `${practice}, ${REASONING[m.reasoning] ?? m.reasoning}, ${TRANSFER[m.transfer] ?? m.transfer}`;
  return m.mastered ? `Mastered: ${parts}` : `Not mastered yet: ${parts}`;
}

export function revisionText(r: ObjectiveProgress["revision"], now = new Date()): string | null {
  if (!r) return null;
  if (r.due_at === null) return "Revision complete";
  const due = new Date(r.due_at);
  return due <= now ? "Revision due now" : `Next revision ${due.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" })}`;
}

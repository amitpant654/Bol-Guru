export type Skill = {
  objective_id: string;
  lesson_id: string;
  titles: Record<string, string>;
  subject: string;
  available: boolean;
  state: "new" | "practising" | "mastered";
  followup_due_at: string | null;
};
export type Activity = {
  lesson_id: string;
  titles: Record<string, string>;
  subject: string;
  kind: "resume" | "revision" | "practice" | "learn";
  reason: string;
};
export type Home = {
  display_name: string;
  grade: number;
  preferred_locale: string;
  supported_locales: string[];
  journey: { skills: Skill[]; next_activity: Activity | null };
};
export function words(locale: string | null | undefined, en: string, hi: string): string {
  return locale === "hi-IN" ? hi : en;
}
export function subjectName(subject: string, locale: string): string {
  const names: Record<string, [string, string]> = {
    mathematics: ["Maths", "गणित"], english: ["English", "अंग्रेज़ी"], science: ["Science", "विज्ञान"],
  };
  const pair = names[subject] ?? [subject, subject];
  return words(locale, ...pair);
}
export function activityHref(activity: Activity): string {
  if (activity.kind === "learn") return `/student/material/${encodeURIComponent(activity.lesson_id.replace(/\.lesson$/, ""))}`;
  return `/student/lesson/${encodeURIComponent(activity.lesson_id)}${activity.kind === "revision" ? "?revision=1" : ""}`;
}
export function activityReason(activity: Activity, locale: string): string {
  const reasons: Record<string, [string, string]> = {
    unfinished: ["Pick up where you left off.", "जहाँ रुके थे, वहीं से आगे बढ़ें।"],
    review_due: ["A short review to help this skill stick.", "इस कौशल को याद रखने के लिए छोटा अभ्यास।"],
    practice_due: ["Another try to build your understanding.", "समझ बढ़ाने के लिए एक और कोशिश।"],
    next_skill: ["Your next step on this subject journey.", "इस विषय में आपका अगला कदम।"],
  };
  return words(locale, ...(reasons[activity.reason] ?? reasons.next_skill));
}

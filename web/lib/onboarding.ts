import type { Slot, Subject } from "@/lib/api";

export const ONBOARDING_STEPS = ["Parent account", "Child name", "Class", "Subjects", "Language", "Schedule", "Child sign-in"];
export type OnboardingChoices = {
  display_name: string;
  grade: 6 | null;
  subjects: Subject[];
  preferred_locale: "en-IN" | "hi-IN" | null;
  goals: string[];
  learning_priority: Subject | null;
  schedule: Slot[];
  schedule_customized: boolean;
  username: string;
};
export type OnboardingDraft = {
  step: number;
  version: number;
  data: OnboardingChoices;
  schedule_confirmed: boolean;
  completed: boolean;
  child_id: string | null;
  timezone: string;
};
export const EMPTY_CHOICES: OnboardingChoices = {
  display_name: "", grade: null, subjects: [], preferred_locale: null,
  goals: [], learning_priority: null, schedule: [], schedule_customized: false, username: "",
};

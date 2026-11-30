export type Engagement = {
  timezone: string; xp: number; level: number; level_progress: number; level_target: number;
  streak: number; weekly_days: number; weekly_target: number; questions: number;
  correct_questions: number; mastered: number; checked_answers: number; accuracy: number | null;
  days: { date: string; questions: number; correct: number }[];
  badges: { id: string; progress: number; target: number; earned: boolean }[];
};

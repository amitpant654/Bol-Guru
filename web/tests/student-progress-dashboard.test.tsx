import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ActivityGraph, LearningRewards, StudentProgressTable } from "@/components/student-progress-dashboard";
import type { Engagement } from "@/lib/engagement";
import type { ObjectiveProgress } from "@/lib/progress";

const activity: Engagement = { timezone: "Asia/Kolkata", xp: 20, level: 1, level_progress: 20, level_target: 100, streak: 1, weekly_days: 1, weekly_target: 3, questions: 1, correct_questions: 1, mastered: 0, checked_answers: 1, accuracy: 100, days: [{ date: "2026-11-30", questions: 1, correct: 1 }], badges: [{ id: "first_answer", progress: 1, target: 1, earned: true }, { id: "skill_builder", progress: 0, target: 1, earned: false }] };
const row: ObjectiveProgress = { objective_id: "fractions", lesson_id: "fractions.lesson", titles: { "en-IN": "Equivalent fractions" }, completion: { done: 2, total: 5 }, mastery: { mastered: false, practice_correct: 1, practice_needed: 2, reasoning: "not_checked", transfer: "not_met" }, revision: null };

describe("Student learning rewards and charts", () => {
  it("shows earned badges and real points without treating points as mastery", () => {
    render(<LearningRewards activity={activity} locale="en-IN" />);
    expect(screen.getByText("20 XP")).toBeTruthy();
    expect(screen.getAllByText("Earned")).toHaveLength(1);
    expect(screen.getByText("0 / 1")).toBeTruthy();
    expect(screen.getByText(/leaving a page open earns no extra points/)).toBeTruthy();
  });
  it("provides chart data in a readable table and handles no checked data honestly", () => {
    render(<><ActivityGraph activity={activity} locale="en-IN" /><LearningRewards activity={{ ...activity, checked_answers: 0, accuracy: null }} locale="en-IN" /></>);
    expect(screen.getByRole("img", { name: "Questions practised over the last seven days" }).textContent).toContain("2026-11-30: 1 practised, 1 correct");
    expect(screen.getByText("Appears after an answer has been checked.")).toBeTruthy();
    expect(screen.getByRole("table").textContent).toContain("2026-11-30");
  });
  it("keeps coverage, independent practice and mastery separate in the lesson table", () => {
    render(<StudentProgressTable rows={[row]} skills={[{ objective_id: "fractions", lesson_id: "fractions.lesson", titles: row.titles, subject: "mathematics", available: true, state: "practising", followup_due_at: null }]} locale="en-IN" />);
    const table = screen.getByRole("table", { name: "Lesson progress and next steps" });
    expect(within(table).getByText("2 / 5")).toBeTruthy();
    expect(within(table).getByText("1 / 2")).toBeTruthy();
    expect(within(table).getByText("In progress")).toBeTruthy();
    expect(within(table).getByText(/still needs checking/)).toBeTruthy();
    expect(within(table).getByRole("link", { name: "Learn" }).getAttribute("href")).toBe("/student/material/fractions");
  });
});

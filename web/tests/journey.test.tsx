import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { activityHref, activityReason, type Activity } from "@/lib/journey";
import { LessonMessage } from "@/components/lesson-message";
import type { Message } from "@/lib/lesson";

const activity: Activity = { lesson_id: "fractions.lesson", titles: {}, subject: "mathematics", kind: "revision", reason: "review_due" };
describe("Student journey", () => {
  it("opens revision through the real lesson entry point", () => {
    expect(activityHref(activity)).toBe("/student/lesson/fractions.lesson?revision=1");
    expect(activityHref({ ...activity, kind: "practice" })).toBe("/student/lesson/fractions.lesson");
    expect(activityHref({ ...activity, kind: "learn" })).toBe("/student/material/fractions");
    expect(activityReason(activity, "hi-IN")).toContain("अभ्यास");
  });
  it("shows pending summary evidence without claiming mastery", () => {
    const summary: Message = { kind: "summary", text: null, item_kind: null, block_id: null, question_id: null, is_draft: false, body: { answers_correct: 2, answers_graded: 3, answers_pending: 1 } };
    render(<LessonMessage m={summary} draftBadge="Draft" />);
    expect(screen.getByText("2 of 3 checked answers correct.")).toBeTruthy();
    expect(screen.getByText("1 answers are saved and still need checking.")).toBeTruthy();
    expect(screen.queryByText(/^Mastered/)).toBeNull();
  });
});

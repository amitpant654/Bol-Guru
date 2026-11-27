import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MaterialViewer } from "@/components/material-viewer";
import type { Block } from "@/lib/lesson";
import { completionText, masteryText, revisionText } from "@/lib/progress";

const block: Block = {
  block_id: "o3.example-1",
  kind: "worked_example",
  title: null,
  text: "Add 1/2 + 1/4.",
  steps: ["Use 4.", "1/2 = 2/4.", "2/4 + 1/4 = 3/4.", "= 3/4"],
  caption: null,
  illustration_url: "/api/student/illustrations/two-quarters-plus-one-quarter.svg",
  illustration_alt: "Bars cut into quarters",
  is_draft: true,
};

describe("MaterialViewer (UX-01/05)", () => {
  it("highlights exactly the current step and captions it", () => {
    render(<MaterialViewer block={block} step={1} draftBadge="Draft" />);
    const current = screen.getAllByRole("listitem").filter((li) => li.getAttribute("aria-current") === "step");
    expect(current.map((li) => li.textContent)).toEqual(["1/2 = 2/4."]);
    expect(screen.getByText("Caption:").parentElement?.textContent).toContain("1/2 = 2/4.");
    expect(screen.getByRole("img", { name: "Bars cut into quarters" })).toBeTruthy();
    expect(screen.getByText("Draft")).toBeTruthy();
  });

  it("shows no Next step on the last step, and nothing for questions", () => {
    const { rerender } = render(<MaterialViewer block={block} step={3} draftBadge="Draft" onNextStep={() => {}} />);
    expect(screen.queryByRole("button", { name: "Next step" })).toBeNull();
    rerender(<MaterialViewer block={{ ...block, kind: "practice_question" }} step={0} draftBadge="Draft" />);
    expect(screen.queryByRole("region")).toBeNull();
  });
});

describe("progress wording (CUR-05)", () => {
  it("never calls coverage mastery, and says why mastery is missing", () => {
    expect(completionText({ done: 2, total: 8 })).toBe("Covered 2 of 8 lesson blocks");
    expect(masteryText({ mastered: false, practice_correct: 2, practice_needed: 2, reasoning: "not_checked", transfer: "met" })).toBe(
      "Not mastered yet: practice 2/2 ✓, explanation not checked (no grader), new problem solved without hints ✓",
    );
    expect(masteryText({ mastered: true, practice_correct: 2, practice_needed: 2, reasoning: "met", transfer: "met" })).toMatch(/^Mastered: /);
  });

  it("describes revision state", () => {
    const now = new Date("2026-11-28T06:00:00Z");
    expect(revisionText(null, now)).toBeNull();
    expect(revisionText({ step: 4, due_at: null }, now)).toBe("Revision complete");
    expect(revisionText({ step: 0, due_at: "2026-11-27T06:00:00Z" }, now)).toBe("Revision due now");
  });
});

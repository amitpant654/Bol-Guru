import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SubjectSection, TestSection } from "@/components/report-sections";
import { testInsights, type TestScore, type SubjectProgress } from "@/lib/report";

const test: TestScore = {
  id: "t1", subject: "mathematics", title: "Fractions", at: "2026-11-27T20:00:00Z",
  total: 2, answered: 2, correct: 1, unchecked: 0, completed: true, percent: 50,
  topics: [
    { objective_id: "equivalent", title: "Equivalent fractions", answers: { correct: 1, incorrect: 0, partial: 0, unchecked: 0 } },
    { objective_id: "addition", title: "Adding fractions", answers: { correct: 0, incorrect: 1, partial: 0, unchecked: 0 } },
  ],
};

describe("parent progress dashboard", () => {
  it("plots a genuine zero score but excludes incomplete and unchecked tests", () => {
    const tests = [test, { ...test, id: "t2", percent: 0, correct: 0 }, { ...test, id: "t3", percent: null, completed: false, answered: 1 }, { ...test, id: "t4", percent: null, unchecked: 1 }];
    render(<TestSection tests={tests} timezone="Asia/Kolkata" />);
    const graph = screen.getByRole("img", { name: /Test scores over time/ });
    expect(graph.getAttribute("aria-label")).toContain("1 of 2 correct (50%)");
    expect(graph.getAttribute("aria-label")).toContain("0 of 2 correct (0%)");
    expect(graph.getAttribute("aria-label")).not.toContain("Test 3");
    expect(screen.getByText("Incomplete")).toBeTruthy();
    expect(screen.getByText("Awaiting checking")).toBeTruthy();
    expect(screen.getAllByText("28 Nov 2026").length).toBeGreaterThan(0);
    expect(screen.getByRole("table", { name: /Test history/ })).toBeTruthy();
  });

  it("bases feedback on named topics and does not infer trouble from unchecked answers", () => {
    const result = testInsights([test]);
    expect(result.working).toEqual(["Maths · Equivalent fractions: 1 of 1 checked answers correct."]);
    expect(result.difficulties).toEqual(["Maths · Adding fractions: 1 incorrect and 0 partly correct."]);
    expect(result.improve[0]).toContain("Revisit Adding fractions");
    const unknown = { ...test, percent: null, unchecked: 1, topics: [{ ...test.topics[0], answers: { correct: 0, incorrect: 0, partial: 0, unchecked: 1 } }] };
    expect(testInsights([unknown]).difficulties).toEqual([]);
    expect(testInsights([unknown]).improve[0]).toContain("awaiting checking");
  });

  it("provides a useful empty test section without fabricating a score", () => {
    render(<TestSection tests={[]} timezone="Asia/Kolkata" />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText(/No chapter tests recorded/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "What’s working" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "What’s difficult" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "What to improve next" })).toBeTruthy();
  });

  it("shows subject counts, an accuracy graph and a brief summary", () => {
    const subject: SubjectProgress = { subject: "english", sections_covered: 4, sections_total: 10, skills_mastered: 1, skills_total: 3, answers: { correct: 3, incorrect: 1, partial: 0, unchecked: 0 }, tests_completed: 1, summary: "3 of 4 checked lesson answers were correct." };
    render(<SubjectSection subjects={[subject]} />);
    const summary = screen.getByRole("article", { name: "English summary" });
    expect(within(summary).getByText(subject.summary)).toBeTruthy();
    expect(screen.getByRole("img", { name: /English: 3 of 4 lesson answers correct/ })).toBeTruthy();
    const table = screen.getByRole("table", { name: "Subject progress at a glance" });
    expect(within(table).getByText("3 of 4 correct (75%)")).toBeTruthy();
    expect(within(table).getByText("1 of 3 skills")).toBeTruthy();
  });
});

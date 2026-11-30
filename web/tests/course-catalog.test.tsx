import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CourseCatalog } from "@/components/course-catalog";
import type { Skill } from "@/lib/journey";

const skills: Skill[] = [
  { objective_id: "m1", lesson_id: "m1.lesson", titles: { "en-IN": "Equivalent fractions" }, subject: "mathematics", available: true, state: "mastered", followup_due_at: null },
  { objective_id: "m2", lesson_id: "m2.lesson", titles: { "en-IN": "Adding fractions" }, subject: "mathematics", available: true, state: "new", followup_due_at: null },
  { objective_id: "e1", lesson_id: "e1.lesson", titles: { "en-IN": "Past tense" }, subject: "english", available: false, state: "new", followup_due_at: null },
];

describe("Course catalogue", () => {
  it("loads course artwork directly without the unavailable image optimizer", () => {
    const { container } = render(<CourseCatalog skills={[...skills, { ...skills[2], objective_id: "s1", subject: "science" }]} locale="en-IN" grade={6} />);
    const images = [...container.querySelectorAll<HTMLImageElement>(".course-cover img")];
    expect(images.map((img) => img.getAttribute("src"))).toEqual([
      "/courses/maths-visual.svg", "/courses/english-visual.webp", "/courses/science-visual.webp",
    ]);
    expect(images.every((img) => !img.getAttribute("srcset"))).toBe(true);
  });
  it("offers one Start learning link into the unfinished lesson's teaching material", () => {
    render(<CourseCatalog skills={skills} locale="en-IN" grade={6} />);
    const maths = screen.getByRole("article", { name: "Maths" });
    expect(within(maths).getByRole("link", { name: /Start learning/ }).getAttribute("href")).toBe("/student/material/m2");
    expect(within(maths).getAllByRole("link")).toHaveLength(1);
    expect(within(maths).getByText("1 of 2 skills mastered")).toBeTruthy();
    const contents = maths.querySelector("details")!;
    expect(contents.open).toBe(true);
    fireEvent.click(within(maths).getByText("Course contents"));
    expect(contents.open).toBe(false);
    expect(within(maths).getByText("Adding fractions")).toBeTruthy();
    expect(within(screen.getByRole("article", { name: "English" })).queryByRole("link")).toBeNull();
  });
  it("filters courses by subject and restores all courses", () => {
    render(<CourseCatalog skills={skills} locale="en-IN" grade={6} />);
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.queryByRole("article", { name: "Maths" })).toBeNull();
    expect(screen.getByRole("article", { name: "English" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "All subjects" }));
    expect(screen.getAllByRole("article")).toHaveLength(2);
  });
});

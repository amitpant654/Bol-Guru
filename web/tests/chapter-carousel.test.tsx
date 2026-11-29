import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChapterCarousel } from "@/components/chapter-carousel";

const chapters = [
  { subject: "mathematics", label: "Mathematics · Class 6", title: "Fractions", text: "Adding fractions." },
  { subject: "english", label: "English · Class 6", title: "The Unlikely Best Friends", text: "The simple past." },
  { subject: "science", label: "Science · Class 6", title: "A Journey through States of Water", text: "Evaporation." },
];

describe("Chapter cards", () => {
  it("shows all chapters in the course grid", () => {
    render(<ChapterCarousel chapters={chapters} />);
    for (const chapter of chapters) {
      expect(screen.getByRole("heading", { name: chapter.title })).toBeTruthy();
      expect(screen.getByText(chapter.text)).toBeTruthy();
    }
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.queryByRole("button", { name: "Next slide" })).toBeNull();
  });
});

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FractionDiagram } from "@/components/fraction-diagram";
import { MaterialViewer } from "@/components/material-viewer";
import type { Block } from "@/lib/lesson";

const visual = { fractions: [{ numerator: 1, denominator: 2 }], caption: "Each bar is one whole. One of two equal pieces is shaded." };
describe("Contextual fraction illustrations", () => {
  it("draws the given fraction with a matching accessible caption", () => {
    const { container } = render(<FractionDiagram visual={visual} />);
    expect(screen.getByRole("img", { name: "1 of 2 equal pieces shaded" })).toBeTruthy();
    expect(container.querySelectorAll('rect[fill="#6554c0"]')).toHaveLength(1);
    expect(container.querySelectorAll("rect")).toHaveLength(2);
    expect(screen.getByText(visual.caption)).toBeTruthy();
  });
  it("shows the diagram on worked examples without replacing authored pictures", () => {
    const block: Block = { block_id: "example", kind: "worked_example", title: null, text: "Find 1/2 + 1/4", steps: [], caption: null, illustration_url: null, illustration_alt: null, is_draft: false, fraction_visual: visual };
    const { rerender } = render(<MaterialViewer block={block} step={0} draftBadge="Draft" />);
    expect(screen.getByRole("img")).toBeTruthy();
    rerender(<MaterialViewer block={{ ...block, illustration_url: "/authored.svg", illustration_alt: "Authored diagram" }} step={0} draftBadge="Draft" />);
    expect(screen.getAllByRole("img")).toHaveLength(1);
    expect(screen.getByRole("img", { name: "Authored diagram" })).toBeTruthy();
  });
});

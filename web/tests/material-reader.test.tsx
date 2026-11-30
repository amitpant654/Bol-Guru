import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Page from "@/app/student/material/[objectiveId]/page";
import type { Block } from "@/lib/lesson";

const mocks = vi.hoisted(() => ({ api: vi.fn(), me: { role: "student" } }));
vi.mock("@/components/use-me", () => ({ useMe: () => mocks.me }));
vi.mock("next/navigation", () => ({ useParams: () => ({ objectiveId: "math.c6.fractions.o1-equivalent" }) }));
vi.mock("@/lib/api", () => ({ api: mocks.api, errorMessage: String }));
const objective = "math.c6.fractions.o1-equivalent";
const block: Block = { block_id: "step1", kind: "explanation_step", title: "Same amount", text: "Equal fractions cover the same amount.", steps: [], caption: "These bars have equal shaded areas.", illustration_url: "/api/student/illustrations/half-equals-two-quarters.svg", illustration_alt: "Half and two quarters", is_draft: false };

describe("Illustrated teaching material", () => {
  it("opens explanations and pictures before practice, with language and chapter navigation", async () => {
    mocks.api.mockImplementation(async (url: string) => {
      if (url === "/api/health") return { voice: { configured: true, reason: null } };
      if (url === "/api/student/me") return { grade: 6, preferred_locale: "en-IN", journey: { skills: [
        { objective_id: objective, lesson_id: `${objective}.lesson`, titles: { "en-IN": "Equivalent fractions", "hi-IN": "तुल्य भिन्न" }, subject: "mathematics", available: true },
        { objective_id: "next", lesson_id: "next.lesson", titles: { "en-IN": "Adding fractions" }, subject: "mathematics", available: true },
      ] } };
      return { objective_id: objective, locale: url.endsWith("hi-IN") ? "hi-IN" : "en-IN", draft_badge: "Draft", blocks: [block, { ...block, block_id: "example", kind: "worked_example", title: "Try a worked example", illustration_url: null, text: "Multiply both parts by two." }] };
    });
    render(<Page />);
    expect(await screen.findByRole("heading", { name: "Equivalent fractions" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Half and two quarters" })).toBeTruthy();
    const explanation = screen.getByRole("button", { name: "Explain lesson by voice" });
    const illustration = screen.getByRole("img", { name: "Half and two quarters" });
    const practice = screen.getByRole("link", { name: "Practise by voice" });
    expect(explanation.compareDocumentPosition(illustration) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(illustration.compareDocumentPosition(practice) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("Equal fractions cover the same amount.")).toBeTruthy();
    expect(screen.getByText("Multiply both parts by two.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Adding fractions" }).getAttribute("href")).toBe("/student/material/next");
    expect(screen.getByRole("link", { name: "Practise by voice" }).getAttribute("href")).toBe(`/student/lesson/${objective}.lesson`);
    fireEvent.click(screen.getByRole("button", { name: "हिन्दी" }));
    expect(await screen.findByRole("heading", { name: "तुल्य भिन्न" })).toBeTruthy();
    await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(`/api/student/material/${objective}?locale=hi-IN`));
    expect(mocks.api.mock.calls.every((args) => args.length === 1)).toBe(true);
  });
  it("shows a visible error and retry when content cannot be loaded", async () => {
    mocks.api.mockRejectedValue(new Error("Content unavailable"));
    render(<Page />);
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ContentEditor } from "@/components/content-editor";
import ReviewList from "@/app/review/page";
import { api } from "@/lib/api";

const mocks = vi.hoisted(() => ({ me: { role: "reviewer" } }));
vi.mock("@/lib/api", () => ({ api: vi.fn(), errorMessage: (e: Error) => e.message }));
vi.mock("@/components/use-me", () => ({ useMe: () => mocks.me }));
vi.mock("@/components/header", () => ({ Header: () => null }));
const objectives = [{ id: "lesson-one", titles: { "en-IN": "Past tense" } }];
beforeEach(() => vi.mocked(api).mockReset());

describe("Chapter content authoring", () => {
  it("saves a new explanation as structured content", async () => {
    vi.mocked(api).mockResolvedValue({});
    const saved = vi.fn();
    render(<ContentEditor objectives={objectives} onSaved={saved} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Yesterday" } });
    fireEvent.change(screen.getByLabelText("Text"), { target: { value: "A completed action." } });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api).toHaveBeenCalledWith("/api/review/items", expect.objectContaining({ method: "POST", body: expect.objectContaining({ objective_id: "lesson-one", kind: "explanation_step", variants: { "en-IN": { title: "Yesterday", text: "A completed action." } } }) }));
  });
  it("sends the existing version when modifying content", async () => {
    vi.mocked(api).mockResolvedValue({});
    const saved = vi.fn();
    render(<ContentEditor objectives={objectives} item={{ id: "existing", objective_id: "lesson-one", version: 4, kind: "explanation_step", structure: { order: 1 }, variants: [{ locale: "en-IN", body: { title: "Before", text: "An explanation." }, review_status: "approved" }] }} onSaved={saved} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "After" } });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(saved).toHaveBeenCalledOnce());
    expect(api).toHaveBeenCalledWith("/api/review/items/existing", expect.objectContaining({ method: "PATCH", body: expect.objectContaining({ expected_version: 4, variants: { "en-IN": { title: "After", text: "An explanation." } } }) }));
  });
  it("offers exactly Class, Subject and Status filters and sends them to the API", async () => {
    vi.mocked(api).mockResolvedValue([]);
    render(<ReviewList />);
    expect(screen.getAllByRole("combobox")).toHaveLength(3);
    fireEvent.change(screen.getByLabelText("Class"), { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "english" } });
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "draft" } });
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/review/chapters?grade=6&subject=english&status=draft"));
    expect(await screen.findByText("No chapters match these filters")).toBeTruthy();
  });
});

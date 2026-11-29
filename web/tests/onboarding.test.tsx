import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { OnboardingJourney } from "@/components/onboarding-journey";
import { EMPTY_CHOICES, type OnboardingDraft } from "@/lib/onboarding";
import { homeFor, type Me } from "@/lib/api";

const navigation = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => navigation }));
const parent: Me = { role: "guardian", user_id: "parent", family_id: "family", student_id: null, consent_current: true, student_display_name: null, onboarding_required: true };
const consent = { version: "test-v1", text: "Synthetic test profiles only." };
function draft(step = 1): OnboardingDraft {
  return { step, version: 1, data: { ...EMPTY_CHOICES, subjects: [], goals: [], schedule: [] }, schedule_confirmed: false, completed: false, child_id: null, timezone: "Asia/Kolkata" };
}
function response(data: unknown, status = 200) { return new Response(JSON.stringify(data), { status }); }
function mockSession(initial: OnboardingDraft) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    const path = String(url);
    if (path === "/api/consent/current") return response(consent);
    if (path === "/api/auth/me") return response(parent);
    if (path === "/api/onboarding" && init?.method === "PATCH") {
      const body = JSON.parse(String(init.body));
      return response({ ...initial, version: initial.version + 1, step: body.step, data: body.data });
    }
    if (path === "/api/onboarding/complete") return response({ ...initial, completed: true, child_id: "created-child" });
    return response(initial);
  });
}

afterEach(() => { vi.restoreAllMocks(); vi.clearAllMocks(); });

describe("parent onboarding journey", () => {
  it("collects parent credentials and consent before showing child details", async () => {
    let created = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      if (String(url) === "/api/auth/me") return response({ detail: "Not signed in" }, 401);
      if (String(url) === "/api/consent/current") return response(consent);
      if (String(url) === "/api/auth/signup") { created = true; return response({ ...parent, consent_current: false }); }
      if (String(url) === "/api/consent") { expect(created).toBe(true); return response(consent, 201); }
      return response(draft());
    });
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "Create your parent account" });
    expect(screen.queryByLabelText("Child name (synthetic)")).toBeNull();
    fireEvent.change(screen.getByLabelText("Parent email"), { target: { value: "synthetic@example.test" } });
    fireEvent.change(screen.getByLabelText(/Parent password/), { target: { value: "parent-password-123" } });
    fireEvent.click(screen.getByLabelText("I agree to this guardian consent."));
    fireEvent.click(screen.getByRole("button", { name: "Create account and continue" }));
    await screen.findByRole("heading", { name: "What should we call your child?" });
    expect(screen.getByLabelText("Child name (synthetic)")).toBeTruthy();
  });

  it("restores the class step and marks unsupported classes coming soon", async () => {
    const saved = draft(2);
    saved.data.display_name = "Saved learner (synthetic)";
    mockSession(saved);
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "Which class is your child in?" });
    expect(screen.getByRole("radio", { name: /Class 6/ }).hasAttribute("disabled")).toBe(false);
    expect(screen.getByRole("radio", { name: /Class 4/ }).hasAttribute("disabled")).toBe(true);
    expect(screen.getAllByText("Coming soon")).toHaveLength(6);
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    await screen.findByRole("heading", { name: "What should we call your child?" });
    expect((screen.getByLabelText("Child name (synthetic)") as HTMLInputElement).value).toBe("Saved learner (synthetic)");
  });

  it("includes goals and starting subject within Subjects and saves without passwords", async () => {
    const saved = draft(3);
    saved.data.display_name = "Nila (synthetic)"; saved.data.grade = 6;
    const fetch = mockSession(saved);
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "What would your child like to study?" });
    fireEvent.click(screen.getByRole("checkbox", { name: "Maths" }));
    expect(screen.getByLabelText(/Learning goals/)).toBeTruthy();
    expect(screen.getByLabelText(/Which subject should we start/)).toBeTruthy();
    expect(screen.getByRole("option", { name: "Default" })).toBeTruthy();
    await waitFor(() => expect(fetch.mock.calls.some(([url, init]) => String(url) === "/api/onboarding" && init?.method === "PATCH")).toBe(true));
    const body = fetch.mock.calls.find(([url, init]) => String(url) === "/api/onboarding" && init?.method === "PATCH")![1]!.body;
    expect(String(body)).toContain("mathematics");
    expect(String(body)).not.toContain("password");
  });

  it("requires a fresh child password, completes once, and opens the ready screen", async () => {
    const saved = draft(6);
    saved.data = { ...saved.data, display_name: "Nila (synthetic)", grade: 6, subjects: ["english"], preferred_locale: "en-IN", username: "synthetic-learner" };
    const fetch = mockSession(saved);
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "Create your child’s sign-in" });
    const password = screen.getByLabelText(/Child password/);
    expect((password as HTMLInputElement).value).toBe("");
    fireEvent.change(password, { target: { value: "child-password-123" } });
    fireEvent.click(screen.getByRole("button", { name: "Finish setup" }));
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("/parent/children/created-child/ready"));
    const completion = fetch.mock.calls.filter(([url]) => String(url) === "/api/onboarding/complete");
    expect(completion).toHaveLength(1);
    expect(String(completion[0][1]!.body)).toContain("child-password-123");
    expect((password as HTMLInputElement).value).toBe("");
  });

  it("warns about removed subjects in a saved customized schedule", async () => {
    const saved = draft(5);
    saved.data.subjects = ["science"];
    saved.data.schedule = [{ weekday: 2, start: "18:30:00", duration_min: 25, subject: "english" }];
    saved.data.schedule_customized = true;
    mockSession(saved);
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "Make time for a little learning" });
    expect(screen.getByRole("alert").textContent).toContain("subject you removed");
    expect(screen.getByRole("button", { name: "Confirm schedule and continue" })).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Weekly schedule" })).getByLabelText("Start")).toBeTruthy();
  });

  it("retains a time-input edit when another schedule field changes", async () => {
    const saved = draft(5);
    saved.data = { ...saved.data, display_name: "Nila (synthetic)", grade: 6, subjects: ["science"], preferred_locale: "en-IN", schedule: [{ weekday: 0, start: "17:00:00", duration_min: 20, subject: "science" }] };
    const fetch = mockSession(saved);
    render(<OnboardingJourney />);
    await screen.findByRole("heading", { name: "Make time for a little learning" });
    fireEvent.input(screen.getByLabelText("Start"), { target: { value: "18:30" } });
    fireEvent.change(screen.getByLabelText("Minutes"), { target: { value: "25" } });
    expect((screen.getByLabelText("Start") as HTMLInputElement).value).toBe("18:30");
    fireEvent.click(screen.getByRole("button", { name: "Confirm schedule and continue" }));
    await screen.findByRole("heading", { name: "Create your child’s sign-in" });
    const calls = fetch.mock.calls.filter(([url, init]) => String(url) === "/api/onboarding" && init?.method === "PATCH");
    const payload = JSON.parse(String(calls.at(-1)![1]!.body));
    expect(payload.data.schedule[0]).toMatchObject({ start: "18:30", duration_min: 25 });
    expect(payload.confirm_schedule).toBe(true);
  });

  it("routes unfinished new parents to setup and existing parents to their dashboard", () => {
    expect(homeFor(parent)).toBe("/signup");
    expect(homeFor({ ...parent, onboarding_required: false })).toBe("/parent");
  });
});

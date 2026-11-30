import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthForm } from "@/components/auth-form";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
afterEach(() => vi.restoreAllMocks());

const demo = {
  public_access: true,
  password: "bologuru-demo",
  accounts: [
    { role: "guardian", email: "guardian@demo.bologuru.test" },
    { role: "child", email: "asha-demo" },
    { role: "child", email: "kabir-demo" },
    { role: "reviewer", email: "reviewer@demo.bologuru.test" },
    { role: "admin", email: "admin@demo.bologuru.test" },
  ],
};

describe("public demo sign-ins", () => {
  it("shows all hosted demo roles and explains shared staff restrictions", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(demo)));
    render(<AuthForm mode="login" />);
    await screen.findByRole("button", { name: "Use guardian" });
    expect(screen.getByRole("heading", { name: "Demo accounts" })).toBeTruthy();
    expect(fetch.mock.calls.every(([url]) => String(url) === "/api/auth/demo-accounts")).toBe(true);
    for (const label of ["guardian", "asha-demo", "kabir-demo", "reviewer", "admin"])
      expect(screen.getByRole("button", { name: `Use ${label}` })).toBeTruthy();
    expect(screen.getByText(/Reviewer and admin demos are read-only/)).toBeTruthy();
    expect(screen.queryByText(/refused in production/)).toBeNull();
  });

  it("fills a working child sign-in from the demo table", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(demo)));
    render(<AuthForm mode="login" />);
    fireEvent.click(await screen.findByRole("button", { name: "Use asha-demo" }));
    expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("asha-demo");
    expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("bologuru-demo");
  });

  it("keeps the section visible on failure and lets the visitor retry", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new Error("temporary connection failure"))
      .mockResolvedValueOnce(new Response(JSON.stringify(demo)));
    render(<AuthForm mode="login" />);
    expect(screen.getByRole("status").textContent).toContain("Loading demo credentials");
    await screen.findByRole("alert");
    expect(screen.getByRole("heading", { name: "Demo accounts" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry demo credentials" }));
    await screen.findByRole("button", { name: "Use asha-demo" });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("shows a retry state for invalid metadata instead of crashing the form", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ unexpected: true })));
    render(<AuthForm mode="login" />);
    await screen.findByRole("alert");
    expect(screen.getByRole("button", { name: "Retry demo credentials" })).toBeTruthy();
    expect(screen.getByLabelText("Email")).toBeTruthy();
  });
});

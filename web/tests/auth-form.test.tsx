import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

import { AuthForm } from "@/components/auth-form";

const health = {
  demo: {
    accounts: [
      { role: "guardian", email: "guardian@demo.bologuru.test" },
      { role: "child", email: "asha-demo" },
    ],
    password: "bologuru-demo",
  },
};

describe("sign-in page (ADR-0012)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("children sign in with a username, adults with an email", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(health.demo), { status: 200 }));
    render(<AuthForm mode="login" />);
    expect(screen.getByLabelText("Email")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Child" }));
    expect(screen.queryByLabelText("Email")).toBeNull();
    expect(screen.getByLabelText("Username")).toBeTruthy();
    // A demo child's "Use" button switches to the Child tab and fills the username.
    fireEvent.click(await screen.findByRole("button", { name: "Use asha-demo" }));
    expect((screen.getByLabelText("Username") as HTMLInputElement).value).toBe("asha-demo");
    fireEvent.click(screen.getByRole("button", { name: "Use guardian" }));
    expect((screen.getByLabelText("Email") as HTMLInputElement).value).toBe("guardian@demo.bologuru.test");
    expect(fetch).toHaveBeenCalledWith("/api/auth/demo-accounts", expect.anything());
  });

  it("the signup page has no Child tab (children never sign up)", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 200 }));
    render(<AuthForm mode="signup" />);
    expect(screen.queryByRole("button", { name: "Child" })).toBeNull();
  });
});

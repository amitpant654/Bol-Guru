import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusView } from "@/app/status-view";

describe("Landing page", () => {
  it("offers onboarding as the main call to action", () => {
    render(<StatusView />);
    expect(screen.getByRole("heading", { name: "Small steps. Big discoveries." })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
    const hero = within(screen.getByRole("region", { name: "Small steps. Big discoveries." }));
    expect(hero.getByRole("link", { name: "Get your 1st Personal class for free" }).getAttribute("href")).toBe("/signup");
    expect(hero.queryByRole("link", { name: "Parent sign in" })).toBeNull();
    expect(hero.queryByRole("link", { name: "Child sign in" })).toBeNull();
  });

  it("omits the technical service-status panel", () => {
    render(<StatusView />);
    expect(screen.queryByRole("list", { name: "Service status" })).toBeNull();
    for (const label of ["Technical service status", "Database", "Redis", "Worker", "Configured"])
      expect(screen.queryByText(label)).toBeNull();
  });
});

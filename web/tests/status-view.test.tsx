import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Health } from "@/lib/health";
import { StatusView } from "@/app/status-view";

const healthy: Health = {
  status: "ok",
  phase: 0,
  db: { ok: true, error: null },
  redis: { ok: true, error: null },
  worker: { ok: true, last_heartbeat: "2026-11-27T00:00:00+00:00", error: null },
  voice: { configured: false, reason: "OPENAI_API_KEY is not set on the server" },
};

describe("StatusView", () => {
  it("renders each service and the exact voice-unavailable reason", () => {
    render(<StatusView result={{ kind: "ok", health: healthy }} />);
    expect(screen.getAllByText("OK")).toHaveLength(3);
    expect(
      screen.getByText("Voice unavailable: OPENAI_API_KEY is not set on the server"),
    ).toBeTruthy();
    expect(screen.getByText(/Phase 3/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });

  it("shows component errors instead of OK", () => {
    const degraded: Health = { ...healthy, status: "degraded", db: { ok: false, error: "timeout" } };
    render(<StatusView result={{ kind: "ok", health: degraded }} />);
    expect(screen.getByText("Unavailable (timeout)")).toBeTruthy();
  });

  it("says the API is unreachable rather than showing placeholder status", () => {
    render(<StatusView result={{ kind: "unreachable", error: "TypeError" }} />);
    expect(screen.getByRole("alert").textContent).toContain("API unreachable");
    expect(screen.queryByText("OK")).toBeNull();
  });
});

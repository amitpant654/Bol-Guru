import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PreviewCard } from "@/components/parent-voice";
import { ReportView } from "@/components/report-view";
import { figureText, localToday, remaining, windowFor, type Figure, type Preview, type Report } from "@/lib/report";

const W = { start: "2026-11-01", end: "2026-11-28", timezone: "Asia/Kolkata" };

function fig(key: string, n: number, d: number): Figure {
  return {
    key,
    label: key,
    numerator: n,
    denominator: d,
    value: d ? n / d : null,
    percent: d ? Math.round((100 * n) / d) : null,
    window: W,
    evidence: n ? [{ type: "attempt", id: "a1", at: null, detail: "q1 · practice · correct" }] : [],
  };
}

describe("RPT-01 figures", () => {
  it("says no data yet for a zero denominator, never 0%", () => {
    expect(figureText(fig("score", 0, 0))).toBe("No data yet");
    expect(figureText(fig("score", 0, 4))).toBe("0 of 4 (0%)");
    expect(figureText(fig("score", 2, 3))).toBe("2 of 3 (67%)");
  });

  it("windows are local dates in the profile timezone", () => {
    expect(windowFor("this_month", "2026-11-28")).toEqual({ start: "2026-11-01", end: "2026-11-28" });
    expect(windowFor("last_30", "2026-03-01")).toEqual({ start: "2026-01-31", end: "2026-03-01" });
    // 18:30 UTC on 31 Oct is already 1 Nov in Kolkata.
    expect(localToday("Asia/Kolkata", new Date("2026-10-31T18:30:00Z"))).toBe("2026-11-01");
    expect(localToday("Asia/Kolkata", new Date("2026-10-31T18:29:59Z"))).toBe("2026-10-31");
  });

  it("draws a bar only when there is data, and the table repeats the same numbers", () => {
    const report: Report = {
      child_id: "c",
      grade: 6,
      subject: "mathematics",
      window: W,
      generated_at: "2026-11-28T00:00:00Z",
      figures: [fig("completion", 5, 22), fig("score", 0, 0), fig("consistency", 3, 5)],
    };
    render(<ReportView report={report} />);
    expect(screen.getByRole("img", { name: /completion: 5 of 22 \(23%\)/ })).toBeTruthy();
    expect(screen.queryByRole("img", { name: /^score/ })).toBeNull();
    expect(screen.getAllByText("No data yet").length).toBeGreaterThan(0);
    const row = document.querySelector('tr[data-key="consistency"]')!;
    expect(row.textContent).toContain("35");
    expect(row.textContent).toContain("60%");
    expect(row.textContent).toContain("2026-11-01 to 2026-11-28 (Asia/Kolkata)");
  });
});

describe("schedule preview card", () => {
  afterEach(() => vi.restoreAllMocks());
  const preview: Preview = {
    preview_id: "p1",
    child_id: "c",
    before: [{ weekday: 2, start: "17:00", duration_min: 30, subject: "science" }],
    after: [{ weekday: 2, start: "19:00", duration_min: 30, subject: "science" }],
    removed: [{ weekday: 2, start: "17:00", duration_min: 30, subject: "science" }],
    added: [{ weekday: 2, start: "19:00", duration_min: 30, subject: "science" }],
    status: "pending",
    expires_at: "2026-11-28T10:15:00Z",
  };

  it("counts down and stops offering Confirm once expired", () => {
    expect(remaining(preview.expires_at, Date.parse("2026-11-28T10:00:00Z"))).toBe("15:00");
    expect(remaining(preview.expires_at, Date.parse("2026-11-28T10:15:00Z"))).toBeNull();
    const { rerender } = render(<PreviewCard preview={preview} childName="Asha" now={Date.parse("2026-11-28T10:14:30Z")} onConfirmed={() => {}} />);
    expect(screen.getByText(/Wednesday 17:00/)).toBeTruthy();
    expect(screen.getByText(/Wednesday 19:00/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Confirm change" })).toBeTruthy();
    rerender(<PreviewCard preview={preview} childName="Asha" now={Date.parse("2026-11-28T10:16:00Z")} onConfirmed={() => {}} />);
    expect(screen.queryByRole("button", { name: "Confirm change" })).toBeNull();
    expect(screen.getByText(/expired\. Nothing was changed/)).toBeTruthy();
  });

  it("a tap posts the confirmation; nothing is saved until the server says so", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ...preview, status: "confirmed" }), { status: 200 }));
    const done = vi.fn();
    render(<PreviewCard preview={preview} childName="Asha" now={Date.parse("2026-11-28T10:00:00Z")} onConfirmed={done} />);
    expect(screen.getByText(/Not saved yet/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirm change" }));
    await vi.waitFor(() => expect(done).toHaveBeenCalled());
    expect(fetch.mock.calls[0][0]).toBe("/api/schedule-previews/p1/confirm");
    expect((fetch.mock.calls[0][1] as RequestInit).method).toBe("POST");
  });
});

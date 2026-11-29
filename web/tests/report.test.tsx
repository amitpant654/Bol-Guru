import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PreviewCard } from "@/components/parent-voice";
import { ReportView } from "@/components/report-view";
import { figureText, localToday, remaining, reportPeriod, windowFor, type Figure, type Preview, type Report } from "@/lib/report";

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

  it("shows readable counts, dates once, and no technical table", () => {
    const report: Report = {
      child_id: "c", grade: 6, subject: "mathematics", window: W,
      generated_at: "2026-11-28T00:00:00Z",
      figures: [fig("completion", 5, 22), fig("score", 0, 0), fig("consistency", 3, 5)],
    };
    render(<ReportView report={report} />);
    expect(screen.getByRole("img", { name: "Chapter covered: 5 of 22 (23%)" })).toBeTruthy();
    expect(screen.queryByRole("img", { name: /^Correct answers/ })).toBeNull();
    expect(screen.getByText("No answers have been checked in this period yet.")).toBeTruthy();
    expect(screen.getAllByText("1 Nov 2026 – 28 Nov 2026")).toHaveLength(1);
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByText("Numerator")).toBeNull();
    const attendance = screen.getByRole("article", { name: "Study attendance" });
    expect(within(attendance).getByText("3")).toBeTruthy();
    expect(within(attendance).getByText("of 5")).toBeTruthy();
    expect(within(attendance).getByText("scheduled study days attended")).toBeTruthy();
    fireEvent.click(within(attendance).getByText("What this means"));
    expect(within(attendance).getByText(/Each subject is counted separately/)).toBeTruthy();
  });

  it("distinguishes zero correct answers from no checked answers", () => {
    render(<ReportView report={{ child_id: "c", grade: 6, subject: null, window: W,
      generated_at: "2026-11-28T00:00:00Z", figures: [fig("score", 0, 4)] }} />);
    expect(screen.getByRole("img", { name: "Correct answers: 0 of 4 (0%)" })).toBeTruthy();
    expect(screen.queryByText("No answers have been checked in this period yet.")).toBeNull();
  });

  it("explains empty attendance and support without claiming success", () => {
    render(<ReportView report={{ child_id: "c", grade: 6, subject: null, window: W,
      generated_at: "2026-11-28T00:00:00Z", figures: [fig("score", 0, 0), fig("consistency", 0, 0)] }} />);
    expect(screen.getByText("No scheduled study days in this period.")).toBeTruthy();
    expect(screen.getByText(/As your child answers questions/)).toBeTruthy();
    expect(screen.queryByText(/No specific learning difficulties/)).toBeNull();
    expect(reportPeriod({ ...W, end: W.start })).toBe("1 Nov 2026");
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

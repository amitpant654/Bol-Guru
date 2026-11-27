import { describe, expect, it } from "vitest";
import { acceptView, applyEnvelope, emptyLesson, type Envelope, type View } from "@/lib/lesson";

function view(seq: number, state_version: number, text = `m${seq}`): View {
  return {
    session_id: "s1", lesson_id: "l", mode: "voice", locale: "en-IN", status: "active", phase: "DIAGNOSTIC",
    tutor_mode: "TEACHING", awaiting: "answer", question_id: "q", block_id: "q", content_step: 0, kind: "lesson", route_lesson: null, return_lesson: null, seq, state_version,
    draft_badge: "Draft", test: null,
    messages: [{ kind: "say", text, item_kind: null, block_id: null, question_id: null, body: null, is_draft: false }],
  };
}

function env(v: View, over: Partial<Envelope> = {}): Envelope {
  return { session_id: v.session_id, lesson_id: v.lesson_id, block_id: v.block_id, question_id: v.question_id, seq: v.seq, state_version: v.state_version, type: "step", payload: v, ...over };
}

describe("ENG-08 envelope handling", () => {
  const start = acceptView(emptyLesson, view(1, 1));

  it("applies a newer event", () => {
    const s = applyEnvelope(start, env(view(2, 2)));
    expect(s.view?.seq).toBe(2);
    expect(s.log.map((m) => m.text)).toEqual(["m1", "m2"]);
  });

  it("drops duplicates (seq <= last)", () => {
    const s = applyEnvelope(applyEnvelope(start, env(view(2, 2))), env(view(2, 2)));
    expect(s.log).toHaveLength(2);
  });

  it("drops stale state_version", () => {
    const s = applyEnvelope(applyEnvelope(start, env(view(5, 5))), env(view(6, 4)));
    expect(s.view?.seq).toBe(5);
  });

  it("drops unknown types and other sessions", () => {
    expect(applyEnvelope(start, env(view(2, 2), { type: "mystery" }))).toBe(start);
    expect(applyEnvelope(start, env(view(2, 2), { session_id: "other" }))).toBe(start);
  });

  it("acceptView ignores a stale HTTP view", () => {
    const s = acceptView(acceptView(start, view(3, 3)), view(2, 2));
    expect(s.view?.state_version).toBe(3);
  });
});

describe("ENG-08 ordering with a material manifest (Phase 3)", () => {
  const known = new Set(["q", "b1"]);
  const base = acceptView(emptyLesson, view(1, 1));

  it("drops events for an unknown block", () => {
    const v = { ...view(2, 2), block_id: "not-in-this-lesson" };
    expect(applyEnvelope(base, env(v), known)).toBe(base);
  });

  it("applies known blocks and handles out-of-order delivery", () => {
    const v3 = { ...view(3, 3), block_id: "b1" };
    const v2 = { ...view(2, 2), block_id: "b1" };
    const s = applyEnvelope(applyEnvelope(base, env(v3), known), env(v2), known); // 3 then 2
    expect(s.view?.seq).toBe(3);
    expect(s.log.map((m) => m.text)).toEqual(["m1", "m3"]);
  });

  it("captions follow the current step, not words", async () => {
    const { captionFor } = await import("@/lib/lesson");
    const block = { block_id: "b1", kind: "worked_example", title: null, text: "t", steps: ["s0", "s1"], caption: null, illustration_url: null, illustration_alt: null, is_draft: true };
    expect(captionFor(block, 1)).toBe("s1");
    expect(captionFor(block, 5)).toBe("t");
    expect(captionFor(undefined, 0)).toBeNull();
  });
});

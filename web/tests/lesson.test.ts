import { describe, expect, it } from "vitest";
import { acceptView, applyEnvelope, emptyLesson, type Envelope, type View } from "@/lib/lesson";

function view(seq: number, state_version: number, text = `m${seq}`): View {
  return {
    session_id: "s1", lesson_id: "l", mode: "voice", locale: "en-IN", status: "active", phase: "DIAGNOSTIC",
    tutor_mode: "TEACHING", awaiting: "answer", question_id: "q", block_id: "q", seq, state_version,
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

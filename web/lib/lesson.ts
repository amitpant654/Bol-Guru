// Lesson view types (mirror api/app/tutor/service.py View) and the ENG-08 event reducer.

export type Message = {
  kind: "say" | "block" | "question" | "hint" | "summary" | "route";
  text: string | null;
  item_kind: string | null;
  block_id: string | null;
  question_id: string | null;
  body: Record<string, unknown> | null;
  is_draft: boolean;
  needs_grader?: boolean; // rubric-only question (ADR-0008)
};

export type View = {
  session_id: string;
  lesson_id: string;
  mode: "text" | "voice";
  locale: string;
  status: "active" | "paused" | "ended";
  phase: string;
  tutor_mode: "TEACHING" | "ASSESSMENT";
  awaiting: "answer" | "reasoning" | "confirmation" | "next" | null;
  question_id: string | null;
  block_id: string | null;
  content_step: number;
  kind: "lesson" | "revision";
  route_lesson: string | null;
  return_lesson: string | null;
  seq: number;
  state_version: number;
  draft_badge: string;
  explanation_style?: "default" | "hinglish";
  grader_available?: boolean;
  test: { index: number; total: number } | null;
  messages: Message[];
};

// ENG-08 envelope as published on lesson:{id}:events and relayed over SSE.
export type Envelope = {
  session_id: string;
  lesson_id: string;
  block_id: string | null;
  question_id: string | null;
  seq: number;
  state_version: number;
  type: string;
  payload: unknown;
};

// One authored block for the viewer (mirrors api/app/tutor/service.py Block).
export type Block = {
  block_id: string;
  kind: string;
  title: string | null;
  text: string | null;
  steps: string[];
  caption: string | null;
  illustration_url: string | null;
  illustration_alt: string | null;
  is_draft: boolean;
  fraction_visual?: FractionVisual | null;
};

export type FractionVisual = {
  fractions: { numerator: number; denominator: number }[];
  caption: string;
};

export type LessonState = {
  view: View | null;
  log: (Message & { key: string })[];
};

export const emptyLesson: LessonState = { view: null, log: [] };

const KNOWN_TYPES = new Set(["step"]);

/**
 * Accept a view for display. Text mode feeds HTTP responses here; voice mode feeds only SSE
 * envelopes (through applyEnvelope), so one transition is never shown twice.
 * A stale view (older state_version of the same session) is dropped.
 */
export function acceptView(state: LessonState, v: View): LessonState {
  const cur = state.view;
  if (cur && cur.session_id === v.session_id && v.state_version < cur.state_version) return state;
  const base = state.log.length;
  const added = v.messages.map((m, i) => ({ ...m, key: `${v.session_id}:${v.state_version}:${base + i}` }));
  return { view: v, log: [...state.log, ...added] };
}

/**
 * Apply one SSE envelope (ENG-08). Dropped: unknown type, another session, duplicate
 * (seq <= last), stale (state_version < current), and a block this lesson doesn't have
 * (`knownBlocks`, from the material manifest), so a stray event can never move the viewer.
 */
export function applyEnvelope(state: LessonState, e: Envelope, knownBlocks?: ReadonlySet<string>): LessonState {
  if (!KNOWN_TYPES.has(e.type)) return state;
  const cur = state.view;
  if (!cur || e.session_id !== cur.session_id) return state;
  if (e.seq <= cur.seq) return state;
  if (e.state_version < cur.state_version) return state;
  if (knownBlocks && e.block_id !== null && !knownBlocks.has(e.block_id)) return state;
  return acceptView(state, e.payload as View);
}

/** The text the viewer captions for a block at a step (UX-05: per step, never per word). */
export function captionFor(block: Block | undefined, step: number): string | null {
  if (!block) return null;
  const current = block.steps[step] ?? block.text;
  if (block.illustration_url && block.caption) {
    return [block.caption, block.steps[step]].filter(Boolean).join(" ");
  }
  return block.steps[step] ?? block.caption ?? current;
}

/** A fresh idempotency key per submission (ENG-05). getRandomValues works in insecure contexts too. */
export function newAttemptKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

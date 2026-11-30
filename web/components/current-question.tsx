import { LessonMessage } from "@/components/lesson-message";
import type { Block, LessonState, Message } from "@/lib/lesson";
import type { FractionVisual } from "@/lib/lesson";
import { FractionDiagram } from "@/components/fraction-diagram";

/** Keep the prompt on screen while answering, explaining reasoning, or confirming. */
export function CurrentQuestion({ lesson, blocks }: { lesson: LessonState; blocks: Record<string, Block> }) {
  const v = lesson.view;
  if (!v?.question_id || !["answer", "reasoning", "confirmation"].includes(v.awaiting ?? "")) return null;
  const block = blocks[v.question_id];
  // The manifest is already stripped of answer keys by the server. Only use the prompt.
  const fallback: Message | null = block ? {
    kind: "question", question_id: v.question_id, block_id: null,
    item_kind: block.kind, text: null, body: { prompt: block.text }, is_draft: block.is_draft,
  } : null;
  const question = lesson.log.findLast((m) => m.kind === "question" && m.question_id === v.question_id) ?? fallback;
  return question ? <>
    <LessonMessage m={question} locale={v.locale} draftBadge={v.draft_badge} graderAvailable={v.grader_available ?? false} />
    {v.tutor_mode !== "ASSESSMENT" && <FractionDiagram visual={(question.body?.fraction_visual as FractionVisual | undefined) ?? block?.fraction_visual} locale={v.locale} />}
  </> : null;
}

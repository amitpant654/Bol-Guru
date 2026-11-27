import type { Message } from "@/lib/lesson";
import { completionText, masteryText } from "@/lib/progress";

const LABELS: Record<string, string> = {
  explanation_step: "Explanation",
  worked_example: "Worked example",
  misconception: "Common mistake",
  diagnostic_question: "Question",
  practice_question: "Practice",
  transfer_question: "New problem",
  assessment_question: "Test question",
};

function str(v: unknown): string {
  return v === undefined || v === null ? "" : String(v);
}

function Summary({ body }: { body: Record<string, unknown> }) {
  const test = body.test as { correct: number; answered: number; total: number } | undefined;
  const tags = (body.misconceptions as string[] | undefined) ?? [];
  const completion = body.completion as { done: number; total: number } | null | undefined;
  const mastery = body.mastery as { mastered: boolean; practice: { correct: number; needed: number }; reasoning: string; transfer: string } | undefined;
  const revision = body.revision as { correct: number; total: number } | undefined;
  return (
    <div className="summary">
      <h3>Summary</h3>
      <p>
        Answers checked: {str(body.answers_graded)}, correct: {str(body.answers_correct)}
      </p>
      {test && (
        <p>
          Chapter test: {test.correct} correct out of {test.total} ({test.answered} answered)
        </p>
      )}
      {tags.length > 0 && <p>Mistakes we worked on: {tags.map((t) => t.replaceAll("_", " ")).join(", ")}</p>}
      {completion && <p>{completionText(completion)}</p>}
      {mastery && <p className={mastery.mastered ? "mastered" : undefined}>{masteryText({ mastered: mastery.mastered, practice_correct: mastery.practice.correct, practice_needed: mastery.practice.needed, reasoning: mastery.reasoning, transfer: mastery.transfer })}</p>}
      {revision && (
        <p>
          Revision: {revision.correct} of {revision.total} correct
        </p>
      )}
    </div>
  );
}

// One tutor message: authored text only (UX-01). Drafts carry the CONTENT-03 badge.
export const UNCHECKED_BADGE = "Answer checker unavailable (OPENAI_API_KEY not set): your answer is saved but not checked";

export function LessonMessage({ m, draftBadge, graderAvailable = true }: { m: Message; draftBadge: string; graderAvailable?: boolean }) {
  const b = m.body ?? {};
  const badge = m.is_draft ? <span className="badge status-draft">{draftBadge}</span> : null;
  if (m.kind === "say") return <p className="say">{m.text}</p>;
  if (m.kind === "hint")
    return (
      <p className="hint">
        <strong>Hint:</strong> {m.text} {badge}
      </p>
    );
  if (m.kind === "summary") return <Summary body={b} />;
  if (m.kind === "route")
    return (
      <p className="say">
        Next: {String(b.title ?? "an earlier skill")}
      </p>
    );
  const label = LABELS[m.item_kind ?? ""] ?? "";
  return (
    <section className={m.kind === "question" ? "card question" : "card"} aria-label={label}>
      <p className="kind">
        {label} {badge}
      </p>
      {"title" in b && <h3>{str(b.title)}</h3>}
      {"text" in b && <p>{str(b.text)}</p>}
      {"remediation" in b && <p>{str(b.remediation)}</p>}
      {"problem" in b && <p>{str(b.problem)}</p>}
      {Array.isArray(b.steps) && (
        <ol>
          {(b.steps as unknown[]).map((s, i) => (
            <li key={i}>{str(s)}</li>
          ))}
        </ol>
      )}
      {"answer" in b && m.item_kind === "worked_example" && (
        <p>
          <strong>Answer:</strong> {str(b.answer)}
        </p>
      )}
      {"prompt" in b && <p className="prompt">{str(b.prompt)}</p>}
      {m.needs_grader && !graderAvailable && <p className="badge status-draft unchecked">{UNCHECKED_BADGE}</p>}
      {Array.isArray(b.options) && <p className="options">Options: {(b.options as unknown[]).map(str).join(" / ")}</p>}
    </section>
  );
}

import { words } from "@/lib/journey";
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

function Summary({ body, locale }: { body: Record<string, unknown>; locale: string }) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const test = body.test as { correct: number; answered: number; total: number } | undefined;
  const tags = (body.misconceptions as string[] | undefined) ?? [];
  const completion = body.completion as { done: number; total: number } | null | undefined;
  const mastery = body.mastery as { mastered: boolean; practice: { correct: number; needed: number }; reasoning: string; transfer: string } | undefined;
  const revision = body.revision as { correct: number; total: number } | undefined;
  return (
    <div className="summary">
      <h3>{t("Your learning today", "आज की सीख")}</h3>
      <p>
        {t(`${str(body.answers_correct)} of ${str(body.answers_graded)} checked answers correct.`, `जाँचे गए ${str(body.answers_graded)} उत्तरों में से ${str(body.answers_correct)} सही।`)}
      </p>
      {Number(body.answers_pending) > 0 && <p>{t(`${body.answers_pending} answers are saved and still need checking.`, `${body.answers_pending} उत्तर सुरक्षित हैं और जाँच बाकी है।`)}</p>}
      {test && (
        <p>
          {t(`Chapter challenge: ${test.correct} correct out of ${test.total} (${test.answered} answered)`, `अध्याय की चुनौती: ${test.total} में ${test.correct} सही (${test.answered} उत्तर दिए)`)}
        </p>
      )}
      {tags.length > 0 && <p>{t("Keep practising the ideas we worked through together.", "जिन बातों पर साथ काम किया, उनका अभ्यास जारी रखें।")}</p>}
      {completion && <p>{completionText(completion, locale)}</p>}
      {mastery && <p className={mastery.mastered ? "mastered" : undefined}>{masteryText({ mastered: mastery.mastered, practice_correct: mastery.practice.correct, practice_needed: mastery.practice.needed, reasoning: mastery.reasoning, transfer: mastery.transfer }, locale)}</p>}
      {revision && (
        <p>
          {t(`Revision: ${revision.correct} of ${revision.total} correct`, `दोहराव: ${revision.total} में ${revision.correct} सही`)}
        </p>
      )}
    </div>
  );
}

// One tutor message: authored text only (UX-01). Drafts carry the CONTENT-03 badge.
export const UNCHECKED_BADGE = "Your answer will be saved. Checking is currently unavailable.";

export function LessonMessage({ m, draftBadge, graderAvailable = true, locale = "en-IN" }: { m: Message; draftBadge: string; graderAvailable?: boolean; locale?: string }) {
  const t = (en: string, hi: string) => words(locale, en, hi);
  const b = m.body ?? {};
  const badge = m.is_draft ? <span className="badge status-draft">{draftBadge}</span> : null;
  if (m.kind === "say") return <p className="say">{m.text}</p>;
  if (m.kind === "hint")
    return (
      <p className="hint">
        <strong>{t("Hint", "संकेत")}</strong> {m.text} {badge}
      </p>
    );
  if (m.kind === "summary") return <Summary body={b} locale={locale} />;
  if (m.kind === "route")
    return (
      <p className="say">
        Next: {String(b.title ?? "an earlier skill")}
      </p>
    );
  const hindi: Record<string, string> = { explanation_step: "समझें", worked_example: "हल किया उदाहरण", misconception: "ध्यान दें", diagnostic_question: "सवाल", practice_question: "अभ्यास", transfer_question: "नई चुनौती", assessment_question: "चुनौती का सवाल" };
  const label = (locale === "hi-IN" ? hindi : LABELS)[m.item_kind ?? ""] ?? "";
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
          <strong>{t("Answer", "उत्तर")}</strong> {str(b.answer)}
        </p>
      )}
      {"prompt" in b && <p className="prompt">{str(b.prompt)}</p>}
      {m.needs_grader && !graderAvailable && <p className="badge status-draft unchecked">{t(UNCHECKED_BADGE, "आपका उत्तर सुरक्षित रहेगा। अभी जाँच उपलब्ध नहीं है।")}</p>}
      {Array.isArray(b.options) && <p className="options">{t("Options", "विकल्प")} · {(b.options as unknown[]).map(str).join(" / ")}</p>}
    </section>
  );
}

import { words } from "@/lib/journey";
import { captionFor, type Block } from "@/lib/lesson";
import { FractionDiagram } from "@/components/fraction-diagram";

// UX-01/05: the current authored block with its static illustration and steps. The current
// step is highlighted (per step, never per word). Driven by content-step events in voice mode
// and by "Next step" in text mode, through the same engine event.
export function MaterialViewer({
  block,
  step,
  draftBadge,
  tutorSaid,
  onNextStep,
  busy,
  locale = "en-IN",
}: {
  block: Block | undefined;
  step: number;
  draftBadge: string;
  tutorSaid?: string | null;
  onNextStep?: () => void;
  busy?: boolean;
  locale?: string;
}) {
  if (!block || block.kind.endsWith("_question")) return null;
  const caption = captionFor(block, step);
  const lastStep = Math.max(0, block.steps.length - 1);
  return (
    <section className="viewer" aria-label="Lesson material" data-block={block.block_id}>
      {block.is_draft && <span className="badge status-draft">{draftBadge}</span>}
      {block.title && <h2>{block.title}</h2>}
      {block.text && <p className="viewer-text">{block.text}</p>}
      {!block.illustration_url && <FractionDiagram visual={block.fraction_visual} locale={locale} />}
      {block.illustration_url && (
        <figure className="viewer-visual">
          <div className="viewer-visual-heading">
            <span>{words(locale, "Visual guide", "चित्र से समझें")}</span>
            <a href={block.illustration_url} target="_blank" rel="noopener noreferrer">
              {words(locale, "View larger ↗", "बड़ा चित्र देखें ↗")}
              <span className="sr-only">{words(locale, " (opens in a new tab)", " (नए टैब में खुलेगा)")}</span>
            </a>
          </div>
          {/* eslint-disable-next-line @next/next/no-img-element -- static authored SVG from the API */}
          <img className="viewer-illustration" src={block.illustration_url} alt={block.illustration_alt ?? ""} />
          {(block.caption || block.illustration_alt) && <figcaption>{block.caption ?? block.illustration_alt}</figcaption>}
        </figure>
      )}
      {block.steps.length > 0 && (
        <ol className="viewer-steps" aria-label="Steps">
          {block.steps.map((s, i) => (
            <li key={i} aria-current={i === step ? "step" : undefined} className={i === step ? "current" : undefined}>
              {s}
            </li>
          ))}
        </ol>
      )}
      {caption && (
        <p className="caption" aria-live="polite">
          <span className="caption-label">{words(locale, "Caption", "पाठ")}</span> {caption}
        </p>
      )}
      {tutorSaid && (
        <p className="caption tutor-said">
          <span className="caption-label">{words(locale, "Tutor said", "शिक्षक ने कहा")}</span> {tutorSaid}
        </p>
      )}
      {onNextStep && step < lastStep && (
        <button type="button" className="big secondary" disabled={busy} onClick={onNextStep}>
          {words(locale, "Next step", "अगला कदम")}
        </button>
      )}
    </section>
  );
}

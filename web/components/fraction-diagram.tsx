import { words } from "@/lib/journey";
import type { FractionVisual } from "@/lib/lesson";

/** Original SVGs built from the prompt's given fractions, never from an answer key. */
export function FractionDiagram({ visual, locale = "en-IN" }: { visual?: FractionVisual | null; locale?: string }) {
  if (!visual?.fractions?.length) return null;
  return <figure className="viewer-visual fraction-diagram">
    <div className="viewer-visual-heading">{words(locale, "See the fractions", "भिन्न को चित्र में देखें")}</div>
    {visual.fractions.map(({ numerator, denominator }) => <div className="fraction-diagram-row" key={`${numerator}/${denominator}`}>
      <strong>{numerator}/{denominator}</strong>
      <svg viewBox="0 0 600 76" role="img" aria-label={words(locale, `${numerator} of ${denominator} equal pieces shaded`, `${denominator} बराबर हिस्सों में से ${numerator} रंगे हैं`)}>
        {Array.from({ length: denominator }, (_, i) => <rect key={i} x={4 + i * (592 / denominator)} y="8" width={592 / denominator} height="60" fill={i < numerator ? "#6554c0" : "#f1effb"} stroke="#362b78" strokeWidth="2" />)}
      </svg>
    </div>)}
    <figcaption>{visual.caption}</figcaption>
  </figure>;
}

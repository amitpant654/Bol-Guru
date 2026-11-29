import { SubjectSection, TestSection } from "@/components/report-sections";
import { ReportSummary } from "@/components/report-summary";
import { type Figure, type Report } from "@/lib/report";

type MetricCopy = { title: string; unit: string; description: string; empty: string };
const COPY: Record<string, MetricCopy> = {
  completion: { title: "Chapter covered", unit: "lesson sections explored", description: "All lesson sections shown to your child up to the end of this period. This tracks what they have seen; skills mastered are measured separately.", empty: "No lesson material available for this selection yet." },
  completion_in_window: { title: "New material explored", unit: "lesson sections explored for the first time", description: "Sections first shown during the selected dates, out of all available lesson sections.", empty: "No lesson material available for this selection yet." },
  mastery: { title: "Skills mastered", unit: "skills mastered", description: "Skills verified through correct practice answers, an explanation of the steps, and a new challenge, by the end of this period.", empty: "No skills available for this selection yet." },
  mastery_in_window: { title: "New skills mastered", unit: "remaining skills mastered this period", description: "Skills mastered during the selected dates, out of the skills your child had left to master at the start.", empty: "No remaining skills to measure for this period." },
  score: { title: "Correct answers", unit: "checked answers correct", description: "Correct answers during the selected dates. Includes repeated attempts. Answers awaiting checking are excluded.", empty: "No answers have been checked in this period yet." },
  partial: { title: "Partly correct answers", unit: "checked answers partly correct", description: "Answers that showed some understanding but still needed work during this period.", empty: "No answers have been checked in this period yet." },
  unchecked: { title: "Answers awaiting checking", unit: "saved answers awaiting checking", description: "Answers saved during this period that could not be graded or still need your child to confirm what they said.", empty: "No answers saved in this period yet." },
  consistency: { title: "Study attendance", unit: "scheduled study days attended", description: "Scheduled days with a lesson session during this period. Each subject is counted separately on a day.", empty: "No scheduled study days in this period." },
  revision_due: { title: "Skills ready for revision", unit: "scheduled skills due for revision", description: "Previously mastered skills with a revision date on or before the end of this period.", empty: "No revision scheduled yet." },
};
const PURPOSES: Record<string, string> = {
  diagnostic: "Starting questions", practice: "Practice answers", transfer: "New challenges",
  reasoning: "Explaining the steps", assessment: "Chapter test answers", revision: "Revision answers",
};

function metricCopy(f: Figure): MetricCopy {
  if (COPY[f.key]) return COPY[f.key];
  if (f.key.startsWith("score:")) return {
    title: PURPOSES[f.key.slice(6)] ?? "Other checked answers", unit: "checked answers correct",
    description: "Correct answers for this activity during the selected dates. Repeated attempts are included.",
    empty: "No checked answers for this activity yet.",
  };
  if (f.key.startsWith("misconception:")) return {
    title: f.label.replace(/^Misconception:\s*/i, "").replaceAll("_", " "),
    unit: "checked answers showed this difficulty", description: "A learning difficulty identified in saved answers during this period. Revisiting the related lesson can help.",
    empty: "No checked answers for this topic yet.",
  };
  return { title: f.label, unit: "recorded results", description: "Based on saved learning records for this report.", empty: "No learning records for this measure yet." };
}

function MetricCard({ figure: f }: { figure: Figure }) {
  const copy = metricCopy(f);
  const hasData = f.denominator > 0 && f.percent !== null;
  return <article className="report-metric" aria-label={copy.title}>
    <h3>{copy.title}</h3>
    <p className="report-metric-period">{["completion", "mastery", "revision_due"].includes(f.key) ? "Total by the end of this period" : "During this period"}</p>
    {hasData ? <>
      <p className="report-metric-value"><strong>{f.numerator}</strong><span>of {f.denominator}</span></p>
      <p className="report-metric-unit">{copy.unit}</p>
      <div className="report-metric-progress">
        <svg className="meter" role="img" aria-label={`${copy.title}: ${f.numerator} of ${f.denominator} (${f.percent}%)`} preserveAspectRatio="none">
          <rect className="meter-track" width="100%" height="100%" rx="4" />
          <rect className="meter-fill" width={`${Math.max(0, Math.min(100, (f.percent ?? 0)))}%`} height="100%" rx="4" />
        </svg><span>{f.percent}%</span>
      </div>
    </> : <p className="report-metric-empty">{copy.empty}</p>}
    <details className="report-calculation">
      <summary>What this means</summary>
      <p>{copy.description}</p>
      <p className="note">{f.evidence.length ? `Based on ${f.evidence.length} saved learning ${f.evidence.length === 1 ? "record" : "records"}.` : "No supporting learning records yet."}</p>
    </details>
  </article>;
}

function MetricGroup({ report, keys, title }: { report: Report; keys: string[]; title: string }) {
  const figures = keys.flatMap((key) => report.figures.filter((f) => f.key === key));
  if (!figures.length) return null;
  return <section className={`report-section${title === "Your child’s progress" ? " report-overview" : ""}`} aria-label={title}>
    <h2>{title}</h2><div className="report-metric-grid">{figures.map((figure) => <MetricCard key={figure.key} figure={figure} />)}</div>
  </section>;
}

export function ReportView({ report }: { report: Report }) {
  const difficulties = report.figures.filter((f) => f.key.startsWith("misconception:"));
  return <div className="parent-report">
    <ReportSummary report={report} />
    <p className="report-section-summary">Here is an overview of learning so far and activity during the selected dates. Exploring material shows what your child has seen; mastery records skills they have demonstrated.</p>
    <MetricGroup report={report} title="Your child’s progress" keys={["completion", "mastery", "score", "consistency"]} />
    <SubjectSection subjects={report.subjects ?? []} />
    <TestSection tests={report.tests ?? []} timezone={report.window.timezone} />
    <details className="report-breakdown"><summary>More learning details</summary>
      <p>New material and skills from this period, plus revision and answers still awaiting checking.</p>
      <MetricGroup report={report} title="During this period" keys={["completion_in_window", "mastery_in_window", "revision_due", "unchecked"]} />
    </details>
    <section className="report-section" aria-label="Where your child needs support">
      <h2>Where your child needs support</h2>
      <p className="report-section-summary">These are difficulties identified in lesson and test answers during this period. Revisit the matching lesson and ask your child to explain an example.</p>
      {difficulties.length ? <div className="report-metric-grid">{difficulties.map((figure) => <MetricCard key={figure.key} figure={figure} />)}</div> : <p className="report-support-empty">{report.figures.some((f) => f.key === "score" && f.denominator > 0) ? "No specific learning difficulties were recorded in the checked answers for this period." : "As your child answers questions, this section will show topics they may need help with."}</p>}
    </section>
    <details className="report-breakdown">
      <summary>See results by activity</summary>
      <p>Results from each type of learning activity in the selected period. Repeated attempts are included.</p>
      <div className="report-metric-grid">{report.figures.filter((f) => f.key.startsWith("score:") || f.key === "partial").map((figure) => <MetricCard key={figure.key} figure={figure} />)}</div>
      {!report.figures.some((f) => f.key.startsWith("score:") || (f.key === "partial" && f.denominator > 0)) && <p>Activity results will appear after your child answers questions.</p>}
    </details>
  </div>;
}

import { subjectName, type SubjectProgress, type TestScore, checkedCount, reportDate } from "@/lib/report";

type Bar = { label: string; value: number; detail: string; subject: string };
const SUBJECT_CLASSES: Record<string, string> = { mathematics: "chart-maths", english: "chart-english", science: "chart-science" };

function BarChart({ bars, title, axisLabel }: { bars: Bar[]; title: string; axisLabel: string }) {
  if (!bars.length) return <p className="report-empty">This graph will appear when checked results are available.</p>;
  const width = Math.max(440, bars.length * 105 + 70);
  return <figure className="report-chart">
    <figcaption>{title}</figcaption>
    <p className="note">{axisLabel} · Each bar shows a recorded result. Scroll to see more.</p>
    <div className="report-chart-scroll" tabIndex={0} role="region" aria-label={`${title}, scrollable graph`}>
      <svg viewBox={`0 0 ${width} 270`} width={width} height="270" role="img" aria-label={`${title}. ${bars.map((bar) => `${bar.label}: ${bar.detail}`).join("; ")}`}>
        {[0, 25, 50, 75, 100].map((value) => <g key={value}>
          <line className="chart-gridline" x1="48" x2={width - 15} y1={215 - value * 1.7} y2={215 - value * 1.7} />
          <text className="chart-axis" x="38" y={220 - value * 1.7} textAnchor="end">{value}%</text>
        </g>)}
        {bars.map((bar, index) => {
          const x = 65 + index * ((width - 85) / bars.length);
          return <g key={`${bar.label}-${index}`}>
            <title>{bar.label}: {bar.detail}</title>
            <rect className={SUBJECT_CLASSES[bar.subject] ?? "chart-maths"} x={x} y={215 - bar.value * 1.7} width="48" height={bar.value * 1.7} rx="5" />
            <text className="chart-value" x={x + 24} y={Math.max(25, 205 - bar.value * 1.7)} textAnchor="middle">{bar.value}%</text>
            <text className="chart-axis" x={x + 24} y="240" textAnchor="middle">{bar.label}</text>
          </g>;
        })}
      </svg>
    </div>
    <ul className="chart-legend" aria-label="Subject colours">{[...new Set(bars.map((bar) => bar.subject))].map((subject) => <li key={subject}><span className={SUBJECT_CLASSES[subject] ?? "chart-maths"} aria-hidden="true" />{subjectName(subject)}</li>)}</ul>
  </figure>;
}

export function SubjectChart({ subjects }: { subjects: SubjectProgress[] }) {
  const bars = subjects.filter((s) => checkedCount(s.answers) > 0).map((s) => ({ label: subjectName(s.subject), subject: s.subject, value: Math.round(s.answers.correct / checkedCount(s.answers) * 100), detail: `${s.answers.correct} of ${checkedCount(s.answers)} lesson answers correct` }));
  return <BarChart bars={bars} title="Lesson answer accuracy by subject" axisLabel="Correct answers as a percentage of checked lesson answers" />;
}

export function TestChart({ tests, timezone }: { tests: TestScore[]; timezone: string }) {
  const bars = tests.filter((test) => test.completed && test.percent !== null).map((test, index) => ({ label: `Test ${index + 1}`, value: test.percent!, subject: test.subject, detail: `${subjectName(test.subject)}, ${test.title}, ${reportDate(test.at, timezone)}, ${test.correct} of ${test.total} correct (${test.percent}%)` }));
  return <BarChart bars={bars} title="Test scores over time" axisLabel="Completed, fully checked tests in date order; test numbers match the table below" />;
}

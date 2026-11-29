import { SubjectChart, TestChart } from "@/components/report-charts";
import { checkedCount, percentText, reportDate, subjectName, testInsights, type SubjectProgress, type TestScore } from "@/lib/report";

function TableContainer({ children, label }: { children: React.ReactNode; label: string }) {
  return <div className="report-data-table" role="region" aria-label={label} tabIndex={0}>{children}</div>;
}

export function SubjectSection({ subjects }: { subjects: SubjectProgress[] }) {
  const active = subjects.filter((subject) => checkedCount(subject.answers) > 0);
  return <section className="report-section report-panel" aria-labelledby="subject-progress-title">
    <div className="report-section-heading"><p className="eyebrow">Subject overview</p><h2 id="subject-progress-title">How each subject is going</h2></div>
    <p className="report-section-summary">{active.length ? `${active.length} of ${subjects.length} subjects have checked lesson answers in this period. Compare the results below, then read each subject’s summary for the next step.` : "There are no checked lesson answers in this period yet. Each subject’s learning record will build as your child studies."}</p>
    <SubjectChart subjects={subjects} />
    {subjects.length > 0 && <TableContainer label="Subject progress table"><table>
      <caption>Subject progress at a glance</caption>
      <thead><tr><th scope="col">Subject</th><th scope="col">Material explored¹</th><th scope="col">Skills mastered¹</th><th scope="col">Lesson answers²</th><th scope="col">Tests finished²</th></tr></thead>
      <tbody>{subjects.map((subject) => <tr key={subject.subject}>
        <th scope="row">{subjectName(subject.subject)}</th>
        <td>{subject.sections_total ? `${subject.sections_covered} of ${subject.sections_total} sections` : "No material available"}</td>
        <td>{subject.skills_total ? `${subject.skills_mastered} of ${subject.skills_total} skills` : "No skills available"}</td>
        <td>{checkedCount(subject.answers) ? `${subject.answers.correct} of ${checkedCount(subject.answers)} correct (${percentText(subject.answers.correct, checkedCount(subject.answers))})` : "None checked yet"}</td>
        <td>{subject.tests_completed}</td>
      </tr>)}</tbody>
    </table></TableContainer>}
    <p className="note">¹ Total by the end of the selected period. ² During the selected dates. Lesson answers include starting questions, practice, explanations, and revision; chapter tests are shown separately.</p>
    <div className="subject-summary-grid">{subjects.map((subject) => <article className="subject-summary" key={subject.subject} aria-label={`${subjectName(subject.subject)} summary`}>
      <h3>{subjectName(subject.subject)}</h3><p>{subject.summary}</p>
      <p><strong>Next step: </strong>{subject.skills_total === 0 ? "Lesson content for this subject and grade is not available yet." : subject.answers.incorrect + subject.answers.partial > 0 ? "Review the questions that needed help, work through an example, then practise a fresh question." : subject.answers.unchecked > 0 ? "Some answers still need checking or confirmation. Resolve those before judging progress." : subject.tests_completed > 0 ? "Use the test feedback below to choose the next topic to practise." : checkedCount(subject.answers) > 0 ? "Continue the next lesson and try a chapter test when ready." : "Begin a short lesson to build a clearer picture of understanding."}</p>
    </article>)}</div>
  </section>;
}

function InsightList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return <article className="test-insight"><h3>{title}</h3>{items.length ? <ul>{items.map((text) => <li key={text}>{text}</li>)}</ul> : <p>{empty}</p>}</article>;
}

export function TestSection({ tests, timezone }: { tests: TestScore[]; timezone: string }) {
  const scored = tests.filter((test) => test.completed && test.percent !== null);
  const completed = tests.filter((test) => test.completed);
  const correct = scored.reduce((sum, test) => sum + test.correct, 0);
  const total = scored.reduce((sum, test) => sum + test.total, 0);
  const insights = testInsights(tests);
  const numbers = new Map(scored.map((test, index) => [test.id, index + 1]));
  return <section className="report-section report-panel" aria-labelledby="test-scores-title">
    <div className="report-section-heading"><p className="eyebrow">Check understanding</p><h2 id="test-scores-title">Test scores</h2></div>
    <p className="report-section-summary">{scored.length ? `${scored.length} fully checked ${scored.length === 1 ? "test" : "tests"} in this period: ${correct} of ${total} answers correct (${percentText(correct, total)}). Scores show performance on those questions, while skills mastered also require lesson evidence.` : tests.length ? "Saved test activity is available, but there is no completed, fully checked score to plot yet. Finish any incomplete tests and resolve unchecked answers." : "No chapter tests recorded in this period yet. After a lesson, try a chapter test to see which topics are understood and which need more practice."}</p>
    <TestChart tests={tests} timezone={timezone} />
    {tests.length > 0 && <TableContainer label="Test score history"><table>
      <caption>Test history · dates in {timezone}</caption>
      <thead><tr><th scope="col">Test</th><th scope="col">Date</th><th scope="col">Subject &amp; chapter</th><th scope="col">Result</th><th scope="col">Status</th></tr></thead>
      <tbody>{tests.map((test) => <tr key={test.id}>
        <th scope="row">{numbers.has(test.id) ? `Test ${numbers.get(test.id)}` : "Unscored test"}</th>
        <td>{reportDate(test.at, timezone)}</td>
        <td><strong>{subjectName(test.subject)}</strong><br />{test.title}</td>
        <td>{test.percent !== null ? `${test.correct} of ${test.total} correct (${test.percent}%)` : `${test.answered} of ${test.total} answered${test.unchecked ? ` · ${test.unchecked} awaiting checking` : ""}`}</td>
        <td><span className={`report-test-status ${test.percent !== null ? "scored" : "pending"}`}>{test.percent !== null ? "Scored" : test.completed ? "Awaiting checking" : "Incomplete"}</span></td>
      </tr>)}</tbody>
    </table></TableContainer>}
    <div className="test-insight-grid">
      <InsightList title="What’s working" items={insights.working} empty={completed.some((test) => test.topics.some((topic) => checkedCount(topic.answers) > 0)) ? "No correct checked test answers recorded yet. Start with a guided example before another test." : "Complete a test and check its answers to see what your child understands."} />
      <InsightList title="What’s difficult" items={insights.difficulties} empty={scored.length ? "No incorrect or partly correct answers in the completed, checked tests for this period." : "There is not enough checked test evidence to identify difficulties yet."} />
      <InsightList title="What to improve next" items={insights.improve} empty={scored.length ? "Keep practising with new examples and review these skills again later." : "Try a chapter test after studying a lesson. Its results will guide the next practice."} />
    </div>
    {completed.length > 0 && <div className="report-test-subjects"><h3>Test summary by subject</h3>
      {[...new Set(tests.map((test) => test.subject))].map((subject) => {
        const mine = tests.filter((test) => test.subject === subject);
        const marked = mine.filter((test) => test.percent !== null);
        const n = marked.reduce((sum, test) => sum + test.correct, 0);
        const d = marked.reduce((sum, test) => sum + test.total, 0);
        const feedback = testInsights(mine);
        return <article key={subject}><h3>{subjectName(subject)}</h3><p>{marked.length ? `${marked.length} scored tests · ${n} of ${d} correct (${percentText(n, d)}).` : "No fully checked test score yet."}</p><p><strong>Working: </strong>{feedback.working.join(" ") || "More checked answers are needed."}</p><p><strong>Needs practice: </strong>{feedback.difficulties.join(" ") || "No specific difficulty identified in the checked results yet."}</p><p><strong>Next step: </strong>{feedback.improve[0] ?? "Review the tested skills again later to check that understanding lasts."}</p></article>;
      })}
    </div>}
    <p className="note">Feedback describes saved answers in this date range. A small number of questions gives an early indication, rather than a complete assessment. Incomplete and unchecked tests are excluded from the graph.</p>
  </section>;
}

import { reportPeriod, type Report } from "@/lib/report";
export function ReportSummary({ report }: { report: Report }) {
  return <section className="report-summary" aria-label="Learning summary">
    <h2>Learning at a glance</h2><p className="note">{reportPeriod(report.window)}</p>
    {report.highlights?.length ? <ul>{report.highlights.map((text) => <li key={text}>{text}</li>)}</ul> : <p>No checked learning results in this period yet.</p>}
    <h3>Try next</h3><p>{report.suggested_action?.replace(/\bToday\b/g, "Study") ?? "Open Study for the next learning activity."}</p>
  </section>;
}

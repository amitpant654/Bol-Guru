// RPT-01: every figure as a meter row (name, bar, "n of d (p%)") and the same figures as a
// table with window and evidence. Both read one Report object, so they can't disagree.
// A figure with no denominator draws no bar and says "No data yet".

import { figureText, NO_DATA, SECTIONS, windowText, type Figure, type Report } from "@/lib/report";

function Meter({ f }: { f: Figure }) {
  const text = figureText(f);
  return (
    <li className="meter-row">
      <span className="meter-name">{f.label}</span>
      {f.value === null ? (
        <span className="meter-empty">{NO_DATA}</span>
      ) : (
        <svg
          className="meter"
          role="img"
          aria-label={`${f.label}: ${text}, ${windowText(f.window)}`}
          preserveAspectRatio="none"
        >
          <title>{`${text}, ${windowText(f.window)}`}</title>
          {/* SVG attributes, not an inline style: the CSP keeps style-src strict */}
          <rect className="meter-track" width="100%" height="100%" rx="4" />
          <rect className="meter-fill" width={`${Math.max(0, Math.min(100, f.value * 100))}%`} height="100%" rx="4" />
        </svg>
      )}
      <span className="meter-figure">{f.value === null ? "" : text}</span>
    </li>
  );
}

export function ReportView({ report }: { report: Report }) {
  return (
    <>
      <p className="note">
        Window: {windowText(report.window)}. Every number below comes from saved lesson records; completion (material
        covered) is not mastery.
      </p>
      {SECTIONS.map((s) => {
        const figs = report.figures.filter((f) => s.match(f.key));
        return (
          <section key={s.title} aria-label={s.title}>
            <h3>{s.title}</h3>
            {figs.length === 0 ? (
              <p className="meter-empty">{NO_DATA}</p>
            ) : (
              <ul className="meter-list">
                {figs.map((f) => (
                  <Meter key={f.key} f={f} />
                ))}
              </ul>
            )}
          </section>
        );
      })}
      <details>
        <summary>Table view with evidence</summary>
        <table className="report-table">
          <thead>
            <tr>
              <th scope="col">Figure</th>
              <th scope="col">Numerator</th>
              <th scope="col">Denominator</th>
              <th scope="col">Value</th>
              <th scope="col">Window</th>
              <th scope="col">Evidence</th>
            </tr>
          </thead>
          <tbody>
            {report.figures.map((f) => (
              <tr key={f.key} data-key={f.key}>
                <th scope="row">{f.label}</th>
                <td>{f.numerator}</td>
                <td>{f.denominator}</td>
                <td>{f.percent === null ? NO_DATA : `${f.percent}%`}</td>
                <td>{windowText(f.window)}</td>
                <td>
                  {f.evidence.length === 0 ? (
                    "none"
                  ) : (
                    <details>
                      <summary>{f.evidence.length} record(s)</summary>
                      <ul className="evidence">
                        {f.evidence.map((e, i) => (
                          <li key={`${e.type}-${e.id}-${i}`}>
                            <code>{e.type}</code> {e.at ? new Date(e.at).toLocaleString("en-IN") : ""} {e.detail}{" "}
                            <code>{e.id}</code>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}

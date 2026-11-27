// Renders one locale variant body of any content kind as readable text.
type Body = Record<string, unknown>;

export function BodyView({ body }: { body: Body }) {
  return (
    <dl className="body-view">
      {Object.entries(body).map(([key, value]) => (
        <div key={key}>
          <dt>{key.replaceAll("_", " ")}</dt>
          <dd>
            {Array.isArray(value) ? (
              <ol>
                {value.map((v, i) => (
                  <li key={i}>{String(v)}</li>
                ))}
              </ol>
            ) : typeof value === "object" && value !== null ? (
              <BodyView body={value as Body} />
            ) : (
              String(value)
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

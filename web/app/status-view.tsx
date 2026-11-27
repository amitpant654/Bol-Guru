import type { HealthResult } from "@/lib/health";

function Row({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return (
    <li className={ok ? "row ok" : "row bad"}>
      <span className="label">{label}</span>
      <span className="value">{detail}</span>
    </li>
  );
}

export function StatusView({ result }: { result: HealthResult }) {
  return (
    <main>
      <h1>BoloGuru</h1>
      <p className="phase">Status: Phase 0 (scaffold only). No lessons are available yet.</p>
      {result.kind === "unreachable" ? (
        <p role="alert" className="row bad">
          API unreachable ({result.error}). Service status is unknown.
        </p>
      ) : (
        <ul aria-label="Service status">
          <Row
            label="Database"
            ok={result.health.db.ok}
            detail={result.health.db.ok ? "OK" : `Unavailable (${result.health.db.error})`}
          />
          <Row
            label="Redis"
            ok={result.health.redis.ok}
            detail={result.health.redis.ok ? "OK" : `Unavailable (${result.health.redis.error})`}
          />
          <Row
            label="Worker"
            ok={result.health.worker.ok}
            detail={result.health.worker.ok ? "OK" : `Unavailable (${result.health.worker.error})`}
          />
          <Row
            label="Voice"
            ok={result.health.voice.configured}
            detail={
              result.health.voice.configured
                ? "Configured"
                : `Voice unavailable: ${result.health.voice.reason}`
            }
          />
        </ul>
      )}
    </main>
  );
}

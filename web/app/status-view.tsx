import Link from "next/link";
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
      <p className="phase">
        Status: Phase 7. Maths, English and Science lessons in English or Hindi, with remediation, doubts, progress and revision in text mode; a parent dashboard from saved records; voice tutoring, the parent voice assistant and the answer checker when the server has an OpenAI key.
      </p>
      <nav aria-label="Account" className="row-actions">
        <Link className="button" href="/login">
          Sign in
        </Link>
        <Link className="button secondary" href="/signup">
          Create a guardian account
        </Link>
      </nav>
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

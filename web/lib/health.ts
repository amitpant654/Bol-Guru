// Mirrors the API's Health model (api/app/health.py).
export type ComponentStatus = { ok: boolean; error: string | null };

export type Health = {
  status: "ok" | "degraded";
  phase: number;
  db: ComponentStatus;
  redis: ComponentStatus;
  worker: { ok: boolean; last_heartbeat: string | null; error: string | null };
  voice: { configured: boolean; reason: string | null };
  // Seeded synthetic logins; hosted availability is an explicit public-demo setting.
  demo?: { accounts: { role: "guardian" | "child" | "reviewer" | "admin"; email: string }[]; password: string | null; public_access?: boolean } | null;
};

export type HealthResult =
  | { kind: "ok"; health: Health }
  | { kind: "unreachable"; error: string };

export function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL ?? "http://api:8000";
}

// Server-side only: called from a server component at request time, never cached.
export async function fetchHealth(baseUrl: string = apiBaseUrl()): Promise<HealthResult> {
  try {
    // A 503 still carries a Health body describing what is down, so parse it either way.
    const res = await fetch(`${baseUrl}/api/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    return { kind: "ok", health: (await res.json()) as Health };
  } catch (err) {
    return { kind: "unreachable", error: err instanceof Error ? err.name : "unknown error" };
  }
}

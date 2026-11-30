// Browser-side API client. Same origin (/api is proxied by Next.js), cookies are httpOnly,
// and every mutation echoes the readable bg_csrf cookie in X-CSRF-Token (ADR-0005).

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(typeof detail === "string" ? detail : `Request failed (${status})`);
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)bg_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = init.method ?? "GET";
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    credentials: "same-origin",
    cache: "no-store",
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? data);
  return data as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    const d = err.detail as { message?: string; error?: string } | string | Array<{ msg: string }>;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
    if (d?.message) return d.message;
    if (d?.error) return d.error.replaceAll("_", " ");
    return err.message;
  }
  return "Something went wrong. Please try again.";
}

export type Role = "guardian" | "student" | "reviewer" | "admin";

export type Me = {
  role: Role;
  user_id: string | null;
  family_id: string | null;
  student_id: string | null;
  consent_current: boolean | null;
  student_display_name: string | null;
  onboarding_required?: boolean;
  demo_read_only?: boolean;
};

export const SUBJECTS = ["mathematics", "english", "science"] as const;
export type Subject = (typeof SUBJECTS)[number];
export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export type Slot = { id?: string; weekday: number; start: string; duration_min: number; subject: Subject };

export type Student = {
  id: string;
  display_name: string;
  grade: number;
  subjects: Subject[];
  preferred_locale: string;
  goals: string[];
  learning_priority?: Subject | null;
  timezone: string;
  synthetic: boolean;
  username: string | null; // the child's own sign-in (ADR-0012); never the password
  can_sign_in: boolean;
  schedule: Slot[];
};

export function homeFor(me: Me): string {
  if (me.role === "student") return "/student";
  if (me.role === "reviewer") return "/review";
  if (me.role === "admin") return "/admin";
  if (me.onboarding_required) return "/signup";
  return me.consent_current ? "/parent" : "/consent";
}

"use client";

import { useState } from "react";
import { SUBJECTS, type Student, type Subject } from "@/lib/api";

export type ChildInput = Pick<Student, "display_name" | "grade" | "subjects" | "preferred_locale" | "goals" | "learning_priority"> & {
  username?: string | null;
  password?: string;
};

/** ADR-0012: the child's own sign-in fields (create form and the reset section). */
export function LoginFields({ required, username }: { required: boolean; username?: string | null }) {
  return (
    <>
      <label>
        Child&apos;s username
        <small> (3–32 letters, numbers, dot, dash or underscore; not the child&apos;s real name)</small>
        <input
          name="username"
          required={required}
          minLength={3}
          maxLength={32}
          pattern="[A-Za-z0-9][A-Za-z0-9._\-]{2,31}"
          autoComplete="off"
          defaultValue={username ?? undefined}
        />
      </label>
      <label>
        {required ? "Child's password" : "New password"} <small>(at least 10 characters)</small>
        <input name="password" type="password" required={required} minLength={10} maxLength={200} autoComplete="new-password" />
      </label>
    </>
  );
}

const LOCALES = [
  { code: "en-IN", label: "English (India)" },
  { code: "hi-IN", label: "हिन्दी (Hindi)" },
];

export function ChildForm({
  initial,
  submitLabel,
  onSubmit,
  withLogin = false,
}: {
  initial?: ChildInput;
  submitLabel: string;
  onSubmit: (value: ChildInput) => Promise<void>;
  withLogin?: boolean;
}) {
  const [subjects, setSubjects] = useState<Subject[]>(initial?.subjects ?? [...SUBJECTS]);
  const [busy, setBusy] = useState(false);

  async function submit(form: FormData) {
    setBusy(true);
    const goals = String(form.get("goals") ?? "")
      .split("\n")
      .map((g) => g.trim())
      .filter(Boolean);
    await onSubmit({
      display_name: String(form.get("display_name")),
      grade: Number(form.get("grade")),
      subjects,
      preferred_locale: String(form.get("preferred_locale")),
      goals,
      learning_priority: (String(form.get("learning_priority") ?? "") || null) as Subject | null,
      ...(withLogin ? { username: String(form.get("username")), password: String(form.get("password")) } : {}),
    }).finally(() => setBusy(false));
  }

  return (
    <form action={submit} className="stack">
      <p className="note">
        Synthetic profiles only: use a made-up name. Real child data is blocked in this build (SAFE-01).
      </p>
      <label>
        Display name (synthetic)
        <input name="display_name" required maxLength={60} defaultValue={initial?.display_name} />
      </label>
      <label>
        Class
        <select name="grade" defaultValue={initial?.grade ?? 6}>
          {(initial && initial.grade !== 6 ? [initial.grade, 6] : [6]).map((g) => (
            <option key={g} value={g}>
              Class {g}
            </option>
          ))}
        </select>
      </label>
      <p className="note">Class 6 pilot · Fractions, past tense, and evaporation. Lessons are awaiting teacher review.</p>
      <fieldset>
        <legend>Subjects</legend>
        {SUBJECTS.map((s) => (
          <label key={s} className="inline">
            <input
              type="checkbox"
              checked={subjects.includes(s)}
              onChange={(e) => setSubjects(e.target.checked ? [...subjects, s] : subjects.filter((x) => x !== s))}
            />
            {s[0].toUpperCase() + s.slice(1)}
          </label>
        ))}
      </fieldset>
      <label>
        Preferred language
        <select name="preferred_locale" defaultValue={initial?.preferred_locale ?? "en-IN"}>
          {LOCALES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </select>
      </label>
      <label>Which subject should we start with?
        <select name="learning_priority" defaultValue={initial?.learning_priority ?? ""}>
          <option value="">Default</option>
          {subjects.map((subject) => <option key={subject} value={subject}>{subject === "mathematics" ? "Maths" : subject === "english" ? "English" : "Science"}</option>)}
        </select>
      </label>
      <label>
        Goals (one per line, up to 5)
        <textarea name="goals" rows={3} defaultValue={initial?.goals.join("\n")} />
      </label>
      {withLogin && (
        <fieldset>
          <legend>Your child&apos;s own sign-in</legend>
          <p className="note">Your child signs in with these on the Child tab of the sign-in page. You can reset them any time.</p>
          <LoginFields required />
        </fieldset>
      )}
      <button type="submit" disabled={busy || subjects.length === 0}>
        {submitLabel}
      </button>
    </form>
  );
}

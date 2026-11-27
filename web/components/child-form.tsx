"use client";

import { useState } from "react";
import { SUBJECTS, type Student, type Subject } from "@/lib/api";

export type ChildInput = Pick<Student, "display_name" | "grade" | "subjects" | "preferred_locale" | "goals">;

const LOCALES = [
  { code: "en-IN", label: "English (India)" },
  { code: "hi-IN", label: "हिन्दी (Hindi)" },
];

export function ChildForm({
  initial,
  submitLabel,
  onSubmit,
}: {
  initial?: ChildInput;
  submitLabel: string;
  onSubmit: (value: ChildInput) => Promise<void>;
}) {
  const [subjects, setSubjects] = useState<Subject[]>(initial?.subjects ?? ["mathematics"]);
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
          {[4, 5, 6, 7, 8, 9, 10].map((g) => (
            <option key={g} value={g}>
              Class {g}
            </option>
          ))}
        </select>
      </label>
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
      <p className="note">Marathi and Spanish are planned, not supported yet.</p>
      <label>
        Goals (one per line, up to 5)
        <textarea name="goals" rows={3} defaultValue={initial?.goals.join("\n")} />
      </label>
      <button type="submit" disabled={busy || subjects.length === 0}>
        {submitLabel}
      </button>
    </form>
  );
}

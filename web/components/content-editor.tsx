"use client";

import { useEffect, useRef, useState } from "react";
import { api, errorMessage } from "@/lib/api";

export type EditableItem = { id: string; objective_id: string; version: number; kind: string; structure: Record<string, unknown>; variants: { locale: string; body: Record<string, unknown>; review_status: string }[] };
const templates: Record<string, { body: Record<string, unknown>; structure: Record<string, unknown> }> = {
  explanation_step: { body: { title: "", text: "" }, structure: { order: 1 } },
  worked_example: { body: { problem: "", steps: ["", ""], answer: "" }, structure: { answer: { type: "text", value: "" } } },
  practice_question: { body: { prompt: "", hints: ["", "", ""] }, structure: { answer: { type: "text", value: "" } } },
  diagnostic_question: { body: { prompt: "" }, structure: { answer: { type: "text", value: "" } } },
  transfer_question: { body: { prompt: "" }, structure: { answer: { type: "text", value: "" } } },
  assessment_question: { body: { prompt: "" }, structure: { answer: { type: "text", value: "" } } },
};
const label = (key: string) => key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

function Fields({ value, onChange, prefix = "" }: { value: Record<string, unknown>; onChange: (value: Record<string, unknown>) => void; prefix?: string }) {
  return <>{Object.entries(value).filter(([key]) => key !== "needs_native_review").map(([key, field]) => {
    const name = `${prefix}${label(key)}`;
    const change = (next: unknown) => onChange({ ...value, [key]: next });
    if (Array.isArray(field)) return <fieldset key={key}><legend>{name}</legend>{field.map((entry, index) => <div className="row-actions" key={index}>
      {typeof entry === "object" && entry !== null ? <Fields value={entry} prefix={`${name} ${index + 1}: `} onChange={(next) => change(field.map((v, i) => i === index ? next : v))} /> : <label>{name} {index + 1}<textarea rows={2} value={String(entry)} onChange={(e) => change(field.map((v, i) => i === index ? e.target.value : v))} /></label>}
      <button type="button" className="secondary" aria-label={`Remove ${name} ${index + 1}`} onClick={() => change(field.filter((_, i) => i !== index))}>Remove</button>
    </div>)}<button type="button" className="secondary" onClick={() => change([...field, typeof field[0] === "object" ? structuredClone(field[0]) : ""])}>Add {label(key).replace(/s$/, "")}</button></fieldset>;
    if (typeof field === "object" && field !== null) return <fieldset key={key}><legend>{name}</legend><Fields value={field as Record<string, unknown>} prefix={`${name}: `} onChange={change} /></fieldset>;
    if (typeof field === "boolean") return <label key={key}><input type="checkbox" checked={field} onChange={(e) => change(e.target.checked)} />{name}</label>;
    return <label key={key}>{name}{typeof field === "number" ? <input type="number" value={field} onChange={(e) => change(Number(e.target.value))} /> : <textarea rows={key === "text" || key === "caption" ? 4 : 2} value={String(field ?? "")} onChange={(e) => change(e.target.value)} />}</label>;
  })}</>;
}

export function ContentEditor({ item, objectives, onSaved, onCancel }: { item?: EditableItem; objectives: { id: string; titles: Record<string, string> }[]; onSaved: () => void; onCancel: () => void }) {
  const editor = useRef<HTMLElement>(null);
  useEffect(() => { editor.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }); }, []);
  const [kind, setKind] = useState(item?.kind ?? "explanation_step");
  const [objective, setObjective] = useState(item?.objective_id ?? objectives[0]?.id ?? "");
  const [locale, setLocale] = useState(item?.variants[0]?.locale ?? "en-IN");
  const [variants, setVariants] = useState<Record<string, Record<string, unknown>>>(() => item ? Object.fromEntries(item.variants.map((v) => [v.locale, v.body])) : { "en-IN": structuredClone(templates.explanation_step.body) });
  const [structure, setStructure] = useState(item?.structure ?? structuredClone(templates.explanation_step.structure));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault(); setError(""); setBusy(true);
    try {
      await api(item ? `/api/review/items/${encodeURIComponent(item.id)}` : "/api/review/items", { method: item ? "PATCH" : "POST", body: { objective_id: objective, kind, structure, variants, expected_version: item?.version } });
      onSaved();
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }
  return <section ref={editor} className="panel content-editor" aria-label={item ? "Edit content" : "Add content"}>
    <h2>{item ? "Edit content" : "Add content"}</h2><p className="note">Saved changes are drafts until reviewed. Existing student progress is preserved.</p>
    <form onSubmit={save}>
      {!item && <><label>Lesson<select value={objective} onChange={(e) => setObjective(e.target.value)} required>{objectives.map((o) => <option key={o.id} value={o.id}>{o.titles["en-IN"]}</option>)}</select></label>
        <label>Content type<select value={kind} onChange={(e) => { const next = e.target.value; setKind(next); setStructure(structuredClone(templates[next].structure)); setVariants({ [locale]: structuredClone(templates[next].body) }); }}>{Object.keys(templates).map((k) => <option key={k} value={k}>{label(k)}</option>)}</select></label></>}
      <label>Content language<select value={locale} onChange={(e) => { const next = e.target.value; setLocale(next); if (!variants[next]) setVariants({ ...variants, [next]: structuredClone(templates[kind]?.body ?? variants[locale]) }); }}><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option></select></label>
      <Fields value={variants[locale] ?? {}} onChange={(body) => setVariants({ ...variants, [locale]: body })} />
      <details><summary>Answer key and content settings</summary><p className="note">Keep answer keys consistent with the question and choices.</p><Fields value={structure} onChange={setStructure} /></details>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row-actions"><button disabled={busy || !objective}>{busy ? "Saving…" : "Save draft"}</button><button type="button" className="secondary" disabled={busy} onClick={onCancel}>Cancel</button></div>
    </form>
  </section>;
}

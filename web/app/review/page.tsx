"use client";

import { useCallback, useEffect, useState } from "react";
import { ContentEditor, type EditableItem } from "@/components/content-editor";
import { Header } from "@/components/header";
import { LoadState } from "@/components/load-state";
import { StatusBadge } from "@/components/badges";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
import { subjectName } from "@/lib/journey";

type Chapter = { id: string; title: string; number: number | null; grade: number; subject: string; textbook: string; objectives: { id: string; titles: Record<string, string> }[]; items: { id: string; objective_id: string; kind: string; variants: { locale: string; status: string; title: string }[] }[] };
const statuses = ["draft", "in_review", "approved", "rejected"];
export default function ReviewList() {
  const me = useMe(["reviewer", "admin"]);
  const [chapters, setChapters] = useState<Chapter[] | null>(null);
  const [filters, setFilters] = useState({ grade: "", subject: "", status: "" });
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ chapter: Chapter; item?: EditableItem } | null>(null);
  const [message, setMessage] = useState("");
  const load = useCallback(async () => {
    const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    const data = await api<Chapter[]>(`/api/review/chapters?${q}`);
    setChapters(data); setError(null);
  }, [filters]);
  useEffect(() => { if (!me) return; let current = true; const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)); api<Chapter[]>(`/api/review/chapters?${q}`).then((data) => { if (current) { setChapters(data); setError(null); } }).catch((e) => { if (current) setError(errorMessage(e)); }); return () => { current = false; }; }, [me, filters]);
  async function edit(chapter: Chapter, id: string) { try { setEditing({ chapter, item: await api<EditableItem>(`/api/review/items/${encodeURIComponent(id)}`) }); setMessage(""); } catch (e) { setError(errorMessage(e)); } }
  if (!me) return <main aria-busy="true">Loading…</main>;
  return <><Header title="Content review" links={me.role === "admin" ? [{ href: "/admin", label: "Audit log" }] : []} /><main className="wide">
    <h1>Content review</h1><p className="note">Add and update learning material within each chapter.</p>
    {me.demo_read_only && <p role="status">Shared demo account: you can explore content and filters. Editing requires a private staff account.</p>}
    <div className="filters review-filters">
      <label>Class<select value={filters.grade} onChange={(e) => { setFilters({ ...filters, grade: e.target.value }); setChapters(null); setEditing(null); }}><option value="">All classes</option>{[4,5,6,7,8,9,10].map((g) => <option key={g} value={g}>Class {g}</option>)}</select></label>
      <label>Subject<select value={filters.subject} onChange={(e) => { setFilters({ ...filters, subject: e.target.value }); setChapters(null); setEditing(null); }}><option value="">All subjects</option>{["mathematics", "english", "science"].map((s) => <option key={s} value={s}>{subjectName(s, "en-IN")}</option>)}</select></label>
      <label>Status<select value={filters.status} onChange={(e) => { setFilters({ ...filters, status: e.target.value }); setChapters(null); setEditing(null); }}><option value="">All statuses</option>{statuses.map((s) => <option key={s} value={s}>{s.replaceAll("_", " ")}</option>)}</select></label>
    </div>
    {error && <LoadState error={error} />}{message && <p role="status">{message}</p>}
    {editing && <ContentEditor key={editing.item?.id ?? editing.chapter.id} item={editing.item} objectives={editing.chapter.objectives} onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); setMessage("Content saved as draft."); void load().catch((e) => setError(errorMessage(e))); }} />}
    {!error && chapters === null && <p aria-busy="true">Loading chapters…</p>}
    {chapters?.length === 0 && <section className="panel"><h2>No chapters match these filters</h2><p>Choose another class, subject, or status.</p></section>}
    {chapters?.map((chapter) => <section className="panel review-chapter" key={chapter.id}>
      <div className="review-chapter-heading"><div><p className="kind">Class {chapter.grade} · {subjectName(chapter.subject, "en-IN")} · {chapter.textbook}</p><h2>{chapter.number ? `Chapter ${chapter.number}: ` : ""}{chapter.title}</h2></div><button type="button" disabled={me.demo_read_only} onClick={() => { setEditing({ chapter }); setMessage(""); }}>Add content</button></div>
      <details><summary>{chapter.items.length} content items · View and edit</summary>
        <div className="table-scroll"><table><thead><tr><th>Content</th><th>Lesson</th><th>Language and status</th><th>Actions</th></tr></thead><tbody>{chapter.items.map((item) => <tr key={item.id}>
          <td><strong>{item.variants.find((v) => v.locale === "en-IN")?.title || item.variants[0]?.title || item.kind.replaceAll("_", " ")}</strong><small className="note">{item.kind.replaceAll("_", " ")}</small></td>
          <td>{chapter.objectives.find((o) => o.id === item.objective_id)?.titles["en-IN"]}</td>
          <td>{item.variants.map((v) => <p key={v.locale}>{v.locale === "hi-IN" ? "हिन्दी" : "English"} <StatusBadge status={v.status} /></p>)}</td>
          <td><button type="button" className="secondary" disabled={me.demo_read_only} onClick={() => void edit(chapter, item.id)}>Edit content</button></td>
        </tr>)}</tbody></table></div>
      </details>
    </section>)}
  </main></>;
}

"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { BodyView } from "@/components/body-view";
import { Header } from "@/components/header";
import { LoadState } from "@/components/load-state";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";
type Item = { id: string; kind: string; objective_titles: Record<string, string>; variants: { locale: string; review_status: string; body: Record<string, unknown> }[] };
export default function PreviewLesson() {
  const me = useMe(["reviewer", "admin"]);
  const { id } = useParams<{ id: string }>();
  const [items, setItems] = useState<Item[] | null>(null);
  const [locale, setLocale] = useState("en-IN");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { if (me) api<Item[]>(`/api/review/objectives/${encodeURIComponent(id)}/preview`).then(setItems).catch((e) => setError(errorMessage(e))); }, [me, id]);
  if (!items) return <LoadState error={error} />;
  return <><Header title="Lesson review" links={[{ href: "/review", label: "Review queue" }]} /><main>
    <h1>{items[0]?.objective_titles[locale] ?? "Lesson preview"}</h1>
    <p>Review the complete authored sequence, including questions, explanations, rubrics, and revision settings.</p>
    <label>Language<select value={locale} onChange={(e) => setLocale(e.target.value)}><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option></select></label>
    {!items.length && <p>No content found for this objective.</p>}
    {items.map((item) => { const variant = item.variants.find((v) => v.locale === locale); return <section className="panel" key={item.id} lang={locale}>
      <p className="kind">{item.kind.replaceAll("_", " ")} · {variant?.review_status ?? "Missing translation"}</p>
      {variant && <BodyView body={variant.body} />}<Link href={`/review/${encodeURIComponent(item.id)}`}>Review this item</Link>
    </section>; })}
  </main></>;
}

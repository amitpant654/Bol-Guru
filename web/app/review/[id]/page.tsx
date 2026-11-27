"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { NativeReviewBadge, StatusBadge } from "@/components/badges";
import { BodyView } from "@/components/body-view";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";

type Variant = {
  locale: string;
  body: Record<string, unknown>;
  review_status: string;
  needs_native_review: boolean;
  reviewed_at: string | null;
  review_note: string | null;
};
type Item = {
  id: string;
  objective_id: string;
  objective_titles: Record<string, string>;
  kind: string;
  structure: Record<string, unknown>;
  rights: string;
  provenance: { author: string; created: string; sources_consulted: string[]; notes?: string };
  variants: Variant[];
  history: { at: string; actor_role: string; action: string; details: Record<string, string> }[];
};

export default function ReviewItem() {
  const me = useMe(["reviewer", "admin"]);
  const { id } = useParams<{ id: string }>();
  const itemId = decodeURIComponent(id);
  const [item, setItem] = useState<Item | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => api<Item>(`/api/review/items/${encodeURIComponent(itemId)}`).then(setItem), [itemId]);
  useEffect(() => {
    if (me) load().catch((e) => setError(errorMessage(e)));
  }, [me, load]);

  async function decide(locale: string, decision: "approve" | "reject", note: string) {
    setError("");
    try {
      await api(`/api/review/items/${encodeURIComponent(itemId)}/variants/${locale}/decision`, {
        method: "POST",
        body: { decision, note: note || null },
      });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!me || !item) return <main aria-busy="true">{error || "Loading…"}</main>;
  return (
    <>
      <Header title="Content review" links={[{ href: "/review", label: "All items" }]} />
      <main className="wide">
        <p>
          <Link href="/review">← Back to list</Link>
        </p>
        <h1>{item.kind.replaceAll("_", " ")}</h1>
        <p className="note">
          {item.objective_titles["en-IN"]} · <code>{item.id}</code>
        </p>
        <p className="note">
          Rights: {item.rights} · Author: {item.provenance.author} ({item.provenance.created}) · Sources:{" "}
          {item.provenance.sources_consulted.join("; ")}
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="side-by-side">
          {item.variants.map((v) => (
            <VariantPanel key={v.locale} variant={v} onDecide={(d, note) => decide(v.locale, d, note)} />
          ))}
        </div>
        <details>
          <summary>Locale-independent structure (answer keys, mappings)</summary>
          <pre>{JSON.stringify(item.structure, null, 2)}</pre>
        </details>
        <h2>History</h2>
        {item.history.length === 0 ? (
          <p>No review actions yet.</p>
        ) : (
          <ul>
            {item.history.map((h, i) => (
              <li key={i}>
                {new Date(h.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}: {h.actor_role} {h.action} (
                {h.details.locale}: {h.details.from} → {h.details.to})
              </li>
            ))}
          </ul>
        )}
      </main>
    </>
  );
}

function VariantPanel({ variant, onDecide }: { variant: Variant; onDecide: (d: "approve" | "reject", note: string) => void }) {
  const [note, setNote] = useState("");
  return (
    <section className="panel" aria-label={`${variant.locale} variant`} lang={variant.locale}>
      <h2>{variant.locale}</h2>
      <p>
        <StatusBadge status={variant.review_status} /> {variant.needs_native_review && <NativeReviewBadge />}
      </p>
      <BodyView body={variant.body} />
      {variant.review_note && <p className="note">Last note: {variant.review_note}</p>}
      <label lang="en">
        Note (optional)
        <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <div className="row-actions" lang="en">
        <button type="button" onClick={() => onDecide("approve", note)}>
          Approve {variant.locale}
        </button>
        <button type="button" className="destructive" onClick={() => onDecide("reject", note)}>
          Reject {variant.locale}
        </button>
      </div>
    </section>
  );
}

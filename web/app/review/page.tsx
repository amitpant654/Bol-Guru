"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { NativeReviewBadge, StatusBadge } from "@/components/badges";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api } from "@/lib/api";

type Row = {
  item_id: string;
  objective_id: string;
  kind: string;
  locale: string;
  review_status: string;
  needs_native_review: boolean;
  preview: string;
};

const STATUSES = ["", "draft", "in_review", "approved", "rejected"];
const KINDS = [
  "",
  "explanation_step",
  "worked_example",
  "misconception",
  "diagnostic_question",
  "practice_question",
  "transfer_question",
  "assessment_question",
  "rubric",
];

export default function ReviewList() {
  const me = useMe(["reviewer", "admin"]);
  const [filters, setFilters] = useState({ status: "draft", locale: "", kind: "" });
  const [rows, setRows] = useState<Row[] | null>(null);

  useEffect(() => {
    if (!me) return;
    const q = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    q.set("limit", "500");
    api<Row[]>(`/api/review/items?${q}`).then(setRows);
  }, [me, filters]);

  const select = (name: keyof typeof filters, label: string, options: string[]) => (
    <label>
      {label}
      <select value={filters[name]} onChange={(e) => setFilters({ ...filters, [name]: e.target.value })}>
        {options.map((o) => (
          <option key={o} value={o}>
            {o === "" ? "Any" : o.replaceAll("_", " ")}
          </option>
        ))}
      </select>
    </label>
  );

  if (!me) return <main aria-busy="true">Loading…</main>;
  return (
    <>
      <Header title="Content review" links={me.role === "admin" ? [{ href: "/admin", label: "Audit log" }] : []} />
      <main className="wide">
        <h1>Content review</h1>
        <div className="filters">
          {select("status", "Status", STATUSES)}
          {select("locale", "Locale", ["", "en-IN", "hi-IN"])}
          {select("kind", "Kind", KINDS)}
        </div>
        {rows === null ? (
          <p aria-busy="true">Loading…</p>
        ) : (
          <>
            <p>{rows.length} variant(s)</p>
            <table>
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Locale</th>
                  <th scope="col">Status</th>
                  <th scope="col">Preview</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.item_id + r.locale}>
                    <td>
                      <Link href={`/review/${encodeURIComponent(r.item_id)}`}>{r.item_id.split(".").slice(-2).join(".")}</Link>
                    </td>
                    <td>{r.kind.replaceAll("_", " ")}</td>
                    <td>{r.locale}</td>
                    <td>
                      <StatusBadge status={r.review_status} /> {r.needs_native_review && <NativeReviewBadge />}
                    </td>
                    <td lang={r.locale}>{r.preview}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </main>
    </>
  );
}

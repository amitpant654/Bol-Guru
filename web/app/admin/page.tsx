"use client";

import { useEffect, useState } from "react";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api } from "@/lib/api";

type Row = { id: number; at: string; actor_role: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown> };

export default function AdminPage() {
  const me = useMe(["admin"]);
  const [rows, setRows] = useState<Row[] | null>(null);
  useEffect(() => {
    if (me) api<Row[]>("/api/admin/audit?limit=200").then(setRows);
  }, [me]);

  if (!me || !rows) return <main aria-busy="true">Loading…</main>;
  return (
    <>
      <Header title="Admin" links={[{ href: "/review", label: "Content review" }]} />
      <main className="wide">
        <h1>Audit log</h1>
        <p className="note">Most recent 200 entries. Entries hold ids and statuses only, never names.</p>
        <table>
          <thead>
            <tr>
              <th scope="col">When (IST)</th>
              <th scope="col">Actor</th>
              <th scope="col">Action</th>
              <th scope="col">Entity</th>
              <th scope="col">Details</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}</td>
                <td>{r.actor_role}</td>
                <td>{r.action}</td>
                <td>
                  {r.entity_type} <code>{r.entity_id}</code>
                </td>
                <td>
                  <code>{JSON.stringify(r.details)}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    </>
  );
}

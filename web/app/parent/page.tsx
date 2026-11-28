"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api, type Student } from "@/lib/api";

export default function ParentHome() {
  const me = useMe(["guardian"]);
  const [children, setChildren] = useState<Student[] | null>(null);

  useEffect(() => {
    if (me) api<Student[]>("/api/students").then(setChildren);
  }, [me]);

  if (!me || !children) return <main aria-busy="true">Loading…</main>;
  return (
    <>
      <Header title="Parent" links={[{ href: "/consent", label: "Consent" }]} />
      <main>
        <h1>Your children</h1>
        {!me.consent_current && (
          <p role="alert" className="error">
            Please <Link href="/consent">accept the guardian consent</Link> before adding a child.
          </p>
        )}
        {children.length === 0 ? (
          <p>No child profiles yet.</p>
        ) : (
          <ul className="cards">
            {children.map((c) => (
              <li key={c.id}>
                <Link href={`/parent/children/${c.id}`}>{c.display_name}</Link>
                <span>
                  Class {c.grade} · {c.subjects.join(", ")} · {c.schedule.length} weekly session(s) ·{" "}
                  <Link href={`/parent/children/${c.id}/report`}>Progress report</Link>
                </span>
              </li>
            ))}
          </ul>
        )}
        <Link className="button" href="/parent/children/new">
          Add a child
        </Link>
      </main>
    </>
  );
}

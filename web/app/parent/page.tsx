"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadState } from "@/components/load-state";
import { ParentChildCard } from "@/components/parent-child-card";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api, errorMessage, type Student } from "@/lib/api";

export default function ParentHome() {
  const me = useMe(["guardian"]);
  const [error, setError] = useState<string | null>(null);
  const [children, setChildren] = useState<Student[] | null>(null);

  useEffect(() => {
    if (me) api<Student[]>("/api/students").then(setChildren).catch((e) => setError(errorMessage(e)));
  }, [me]);

  if (!me || !children) return <LoadState error={error} />;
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
          <div className="ready-card"><h2>Start a learning journey</h2><p>Add a synthetic learner profile, choose subjects and a language, then create their sign-in.</p></div>
        ) : (
          <div className="parent-children">{children.map((child) => <ParentChildCard key={child.id} child={child} />)}</div>
        )}
        <Link className="button" href={me.consent_current ? "/parent/children/new" : "/consent"}>
          Add a child
        </Link>
      </main>
    </>
  );
}

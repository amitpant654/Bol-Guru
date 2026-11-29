"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChildForm } from "@/components/child-form";
import Link from "next/link";
import { SetupProgress } from "@/components/setup-progress";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api, errorMessage, type Student } from "@/lib/api";

export default function NewChild() {
  const me = useMe(["guardian"]);
  const router = useRouter();
  const [error, setError] = useState("");

  if (!me) return <main aria-busy="true">Loading…</main>;
  if (!me.consent_current) return <main><h1>Guardian consent</h1><p>Accept the current consent before creating a learner profile.</p><Link className="button" href="/consent">Review consent</Link></main>;
  return (
    <>
      <Header title="Parent" links={[{ href: "/parent", label: "Children" }]} />
      <main>
        <SetupProgress step={2} />
        <h1>Add a child</h1>
        <ChildForm
          withLogin
          submitLabel="Create profile"
          onSubmit={async (value) => {
            try {
              const child = await api<Student>("/api/students", { method: "POST", body: { ...value, synthetic: true } });
              router.push(`/parent/children/${child.id}/ready`);
            } catch (err) {
              setError(errorMessage(err));
            }
          }}
        />
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </main>
    </>
  );
}

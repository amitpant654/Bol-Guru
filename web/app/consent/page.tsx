"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LoadState } from "@/components/load-state";
import { SetupProgress } from "@/components/setup-progress";
import { Header } from "@/components/header";
import { useMe } from "@/components/use-me";
import { api, errorMessage } from "@/lib/api";

type Consent = { version: string; text: string };

export default function ConsentPage() {
  const me = useMe(["guardian"]);
  const router = useRouter();
  const [consent, setConsent] = useState<Consent | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Consent>("/api/consent/current").then(setConsent).catch((e) => setError(errorMessage(e)));
  }, []);

  async function accept() {
    try {
      await api("/api/consent", { method: "POST", body: { version: consent?.version } });
      router.push("/parent/children/new");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!me || !consent) return <LoadState error={error} />;
  return (
    <>
      <Header title="Guardian consent" />
      <main>
        <SetupProgress step={1} />
        <h1>Guardian consent</h1>
        <p className="note">Version {consent.version}</p>
        <blockquote>{consent.text}</blockquote>
        {me.consent_current ? (
          <p>You have already accepted this version. <Link href="/parent/children/new">Continue to learner setup</Link></p>
        ) : (
          <button type="button" onClick={accept}>
            I agree
          </button>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </main>
    </>
  );
}

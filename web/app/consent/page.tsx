"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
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
    api<Consent>("/api/consent/current").then(setConsent);
  }, []);

  async function accept() {
    try {
      await api("/api/consent", { method: "POST", body: { version: consent?.version } });
      router.push("/parent");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!me || !consent) return <main aria-busy="true">Loading…</main>;
  return (
    <>
      <Header title="Guardian consent" />
      <main>
        <h1>Guardian consent</h1>
        <p className="note">Version {consent.version}</p>
        <blockquote>{consent.text}</blockquote>
        {me.consent_current ? (
          <p>You have already accepted this version.</p>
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

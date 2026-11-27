"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage, homeFor, type Me } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(form: FormData) {
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>(`/api/auth/${mode}`, {
        method: "POST",
        body: { email: form.get("email"), password: form.get("password") },
      });
      router.push(homeFor(me));
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  const signup = mode === "signup";
  return (
    <main>
      <h1>{signup ? "Create a guardian account" : "Sign in"}</h1>
      <form action={submit} className="stack">
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Password {signup && <small>(at least 10 characters)</small>}
          <input
            name="password"
            type="password"
            autoComplete={signup ? "new-password" : "current-password"}
            minLength={10}
            required
          />
        </label>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          {signup ? "Create account" : "Sign in"}
        </button>
      </form>
      <p>
        {signup ? (
          <>
            Already have an account? <Link href="/login">Sign in</Link>
          </>
        ) : (
          <>
            New guardian? <Link href="/signup">Create an account</Link>
          </>
        )}
      </p>
    </main>
  );
}

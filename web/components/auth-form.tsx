"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, errorMessage, homeFor, type Me } from "@/lib/api";
import type { Health } from "@/lib/health";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [demo, setDemo] = useState<Health["demo"]>(null);

  useEffect(() => {
    if (mode === "login") api<Health>("/api/health").then((h) => setDemo(h.demo ?? null)).catch(() => undefined);
  }, [mode]);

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
          <input name="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>
          Password {signup && <small>(at least 10 characters)</small>}
          <input
            name="password"
            type="password"
            autoComplete={signup ? "new-password" : "current-password"}
            minLength={10}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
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
      {demo && demo.accounts.length > 0 && (
        <section className="panel" aria-labelledby="demo-h">
          <h2 id="demo-h">Demo accounts</h2>
          <p className="note">
            Synthetic demo data for trying BoloGuru locally. These accounts exist only in development; they are refused
            in production.
          </p>
          <table className="demo-accounts">
            <thead>
              <tr>
                <th scope="col">Role</th>
                <th scope="col">Email</th>
                <th scope="col">Password</th>
                <th scope="col">
                  <span className="visually-hidden">Fill in</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {demo.accounts.map((a) => (
                <tr key={a.email}>
                  <td>{a.role}</td>
                  <td>
                    <code>{a.email}</code>
                  </td>
                  <td>{demo.password ? <code>{demo.password}</code> : "the DEMO_PASSWORD set on the server"}</td>
                  <td>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => {
                        setEmail(a.email);
                        if (demo.password) setPassword(demo.password);
                      }}
                    >
                      Use {a.role}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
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

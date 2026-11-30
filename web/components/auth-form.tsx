"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { SetupProgress } from "@/components/setup-progress";
import { Brandbar } from "@/components/brandbar";
import { api, errorMessage, homeFor, type Me } from "@/lib/api";
import type { Health } from "@/lib/health";

const DEMO_ROLES: Record<string, string> = {
  guardian: "Manage child profiles, study schedules, and progress reports.",
  child: "Learn by voice, practise questions, and track learning progress.",
  reviewer: "Check lesson content and approve or reject each language version.",
  admin: "Review content, view audit logs, and create staff accounts.",
};

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [demo, setDemo] = useState<Health["demo"]>(null);
  const [demoLoading, setDemoLoading] = useState(mode === "login");
  const [demoError, setDemoError] = useState(false);
  const [demoRequest, setDemoRequest] = useState(0);
  // ADR-0012: children sign in with the username their guardian set, not an email.
  const [who, setWho] = useState<"adult" | "child">("adult");

  useEffect(() => {
    if (mode !== "login") return;
    let current = true;
    api<Health["demo"]>("/api/auth/demo-accounts")
      .then((accounts) => {
        if (accounts != null && !Array.isArray(accounts.accounts))
          throw new Error("Invalid demo account response");
        if (current) setDemo(accounts ?? null);
      })
      .catch(() => { if (current) setDemoError(true); })
      .finally(() => { if (current) setDemoLoading(false); });
    return () => { current = false; };
  }, [mode, demoRequest]);

  useEffect(() => {
    // "/login#child" (home page and footer links) opens the Child tab.
    if (mode !== "login" || window.location.hash !== "#child") return;
    const id = requestAnimationFrame(() => setWho("child"));
    return () => cancelAnimationFrame(id);
  }, [mode]);

  async function submit(form: FormData) {
    setBusy(true);
    setError("");
    try {
      const child = mode === "login" && who === "child";
      const me = await api<Me>(child ? "/api/auth/child-login" : `/api/auth/${mode}`, {
        method: "POST",
        body: child
          ? { username: form.get("username"), password: form.get("password") }
          : { email: form.get("email"), password: form.get("password") },
      });
      router.push(homeFor(me));
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  const signup = mode === "signup";
  return (
    <>
    <Brandbar />
    <main className="auth">
      {signup && <SetupProgress step={0} />}
      <p className="eyebrow">{signup ? "For parents and guardians" : "Welcome back"}</p>
      <h1>{signup ? "Create a guardian account" : "Sign in"}</h1>
      {!signup && (
        <div className="segmented" role="group" aria-label="Who is signing in?">
          {(["adult", "child"] as const).map((w) => (
            <button
              key={w}
              type="button"
              className={who === w ? undefined : "secondary"}
              aria-pressed={who === w}
              onClick={() => {
                setWho(w);
                setEmail("");
                setError("");
              }}
            >
              {w === "adult" ? "Parent / staff" : "Child"}
            </button>
          ))}
        </div>
      )}
      <form action={submit} className="stack">
        {who === "child" && !signup ? (
          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
        ) : (
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
        )}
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

      <p>
        {signup ? (
          <>
            Already have an account? <Link href="/login">Sign in</Link>
          </>
        ) : (
          <>
            New guardian? <Link href="/signup">Create an account</Link>. Children get their sign-in from their
            guardian.
          </>
        )}
      </p>
      {(demoLoading || demoError || (demo && demo.accounts.length > 0)) && (
        <section className="panel" aria-labelledby="demo-h">
          <h2 id="demo-h">Demo accounts</h2>
          {demoLoading ? <p role="status">Loading demo credentials…</p> : demoError ? (
            <div>
              <p role="alert">Could not load demo credentials. Please try again.</p>
              <button type="button" className="secondary" onClick={() => {
                setDemoError(false); setDemoLoading(true); setDemoRequest((n) => n + 1);
              }}>Retry demo credentials</button>
            </div>
          ) : demo && <>
          <p className="note">
            Try BoloGuru with shared, fictional profiles. Please use fictional details only.{" "}
            {demo.public_access && <>Reviewer and admin demos are read-only; parent and child demos share the same practice profiles. </>}
            {demo.password ? (
              <>
                Every demo password is <code>{demo.password}</code>.
              </>
            ) : null}
          </p>
          <table className="demo-accounts">
            <thead>
              <tr>
                <th scope="col">Role</th>
                <th scope="col">Email or username</th>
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
                    <p className="demo-role-description">{demo.public_access && (a.role === "admin" || a.role === "reviewer") ? "Explore this role with read-only demo access." : DEMO_ROLES[a.role]}</p>
                  </td>
                  <td>{demo.password ? <code>{demo.password}</code> : "the DEMO_PASSWORD set on the server"}</td>
                  <td>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => {
                        setWho(a.role === "child" ? "child" : "adult");
                        setEmail(a.email);
                        if (demo.password) setPassword(demo.password);
                      }}
                    >
                      Use {a.role === "child" ? a.email : a.role}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </>}
        </section>
      )}
    </main>
    </>
  );
}

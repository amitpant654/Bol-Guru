"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ChildForm, LoginFields } from "@/components/child-form";
import { Header } from "@/components/header";
import { ScheduleEditor } from "@/components/schedule-editor";
import { useMe } from "@/components/use-me";
import { api, errorMessage, type Slot, type Student } from "@/lib/api";

export default function ChildPage() {
  const me = useMe(["guardian"]);
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [child, setChild] = useState<Student | null>(null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (me) api<Student>(`/api/students/${id}`).then(setChild).catch((e) => setError(errorMessage(e)));
  }, [me, id]);

  async function run(action: () => Promise<void>, done: string) {
    setError("");
    setStatus("");
    try {
      await action();
      setStatus(done);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!me) return <main aria-busy="true">Loading…</main>;
  if (!child)
    return (
      <main>
        {error ? (
          <p role="alert" className="error">
            {error}
          </p>
        ) : (
          "Loading…"
        )}
      </main>
    );
  return (
    <>
      <Header title="Parent" links={[{ href: "/parent", label: "Children" }]} />
      <main>
        <h1>{child.display_name}</h1>
        <p>
          <Link href={`/parent/children/${child.id}/report`}>Progress report and voice assistant</Link>
        </p>
        <p aria-live="polite" className="ok-text">
          {status}
        </p>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <section aria-labelledby="login-h">
          <h2 id="login-h">Child sign-in</h2>
          <p className="note">
            {child.can_sign_in ? (
              <>
                {child.display_name} signs in on the Child tab with the username <code>{child.username}</code>. Saving a new
                username or password signs them out everywhere.
              </>
            ) : (
              <>Set a username and password so {child.display_name} can sign in.</>
            )}
          </p>
          <form
            className="stack"
            action={(form) =>
              run(async () => {
                const username = String(form.get("username") ?? "").trim();
                const password = String(form.get("password") ?? "");
                const body = {
                  ...(username && username !== child.username ? { username } : {}),
                  ...(password ? { password } : {}),
                };
                setChild(await api<Student>(`/api/students/${child.id}/login`, { method: "PUT", body }));
              }, "Sign-in saved.")
            }
          >
            <LoginFields required={!child.can_sign_in} username={child.username} />
            <button type="submit">Save sign-in</button>
          </form>
        </section>
        <section aria-labelledby="profile-h">
          <h2 id="profile-h">Profile</h2>
          <ChildForm
            key={child.id + child.grade + child.subjects.join()}
            initial={child}
            submitLabel="Save profile"
            onSubmit={(value) =>
              run(async () => setChild(await api<Student>(`/api/students/${child.id}`, { method: "PATCH", body: value })), "Profile saved.")
            }
          />
        </section>
        <ScheduleEditor
          key={child.schedule.map((s) => s.id).join()}
          initial={child.schedule}
          subjects={child.subjects}
          timezone={child.timezone}
          onSave={(slots: Slot[]) =>
            run(
              async () =>
                setChild(await api<Student>(`/api/students/${child.id}/schedule`, { method: "PUT", body: slots })),
              "Schedule saved.",
            )
          }
        />
        <section aria-labelledby="delete-h" className="danger">
          <h2 id="delete-h">Delete this child&apos;s data</h2>
          <p>Permanently deletes the profile, schedule and all learning records. This cannot be undone.</p>
          <button
            type="button"
            className="destructive"
            onClick={() =>
              window.confirm(`Delete ${child.display_name} and all of their data permanently?`) &&
              run(async () => {
                await api(`/api/students/${child.id}`, { method: "DELETE" });
                router.push("/parent");
              }, "Deleted.")
            }
          >
            Delete permanently
          </button>
        </section>
      </main>
    </>
  );
}

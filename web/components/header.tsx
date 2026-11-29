"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export function Header({ title, links = [] }: { title: string; links?: { href: string; label: string }[] }) {
  const router = useRouter();
  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }
  return (
    <header className="topbar">
      <Link href="/" className="brand" aria-label="BoloGuru home">
        Bolo<span>Guru</span>
      </Link>
      <span className="area">{title}</span>
      <nav aria-label="Main">
        {links.map((l) => (
          <Link key={l.href} href={l.href}>
            {l.label}
          </Link>
        ))}
        <button type="button" className="link" onClick={logout}>
          Sign out
        </button>
      </nav>
    </header>
  );
}

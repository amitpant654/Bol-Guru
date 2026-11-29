import Link from "next/link";
import type { ReactNode } from "react";

/** The site's top bar for pages that carry their own actions (child pages, sign-in). */
export function Brandbar({ area, children }: { area?: string; children?: ReactNode }) {
  return (
    <header className="topbar">
      <Link href="/" className="brand" aria-label="BoloGuru home">
        Bolo<span>Guru</span>
      </Link>
      {area && <span className="area">{area}</span>}
      {children}
    </header>
  );
}

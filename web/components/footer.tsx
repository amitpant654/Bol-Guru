"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";

/** Site footer on every page (layout.tsx). Facts only: nothing here claims more than the app does. */
export function Footer() {
  const pathname = usePathname();
  if (pathname.startsWith("/student")) return null;
  return (
    <footer className="site-footer">
      <div className="cols">
        <div>
          <p className="brand">
            Bolo<span>Guru</span>
          </p>
          <p className="note">
            A Class 6 learning pilot aligned to NCERT topics: Maths, English and Science, in English and Hindi.
          </p>
        </div>
        <nav aria-label="For families">
          <h2>For families</h2>
          <ul>
            <li>
              <Link href="/login">Parent sign in</Link>
            </li>
            <li>
              <Link href="/signup">Create a guardian account</Link>
            </li>
            <li>
              <Link href="/login#child">Child sign in</Link>
            </li>
          </ul>
        </nav>
        <div>
          <h2>How we keep it safe</h2>
          <ul>
            <li>Synthetic child profiles only in this build</li>
            <li>Progress is backed by saved learning evidence</li>
            <li>Parents see only verified progress</li>
          </ul>
        </div>
      </div>
      <p className="legal">
        Test build. Lessons are original material aligned to the NCERT syllabus; no NCERT textbook text or images are
        reproduced. Code under MIT, lesson content under CC BY 4.0.
      </p>
    </footer>
  );
}

import Link from "next/link";
import { words } from "@/lib/journey";

export function StudentNav({ active, locale }: { active: "study" | "progress"; locale: string }) {
  return <nav className="student-nav" aria-label={words(locale, "Learning", "सीखना")}>
    {([
      ["study", "/student", "Study", "पढ़ाई"],
      ["progress", "/student/progress", "My progress", "मेरी प्रगति"],
    ] as const).map(([key, href, en, hi]) => <Link key={key} href={href} aria-current={active === key ? "page" : undefined}>{words(locale, en, hi)}</Link>)}
  </nav>;
}

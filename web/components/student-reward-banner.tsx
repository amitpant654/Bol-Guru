"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { words } from "@/lib/journey";
import type { Engagement } from "@/lib/engagement";

export function StudentRewardBanner({ locale }: { locale: string }) {
  const [activity, setActivity] = useState<Engagement | null>(null);
  useEffect(() => {
    let disposed = false;
    api<Engagement>("/api/student/activity").then((data) => { if (!disposed) setActivity(data); }, () => {});
    return () => { disposed = true; };
  }, []);
  if (!activity) return null;
  const t = (en: string, hi: string) => words(locale, en, hi);
  return <aside className="reward-banner" aria-label={t("Learning milestones", "सीख के पड़ाव")}><div><strong>{t(`Level ${activity.level}`, `स्तर ${activity.level}`)} · {activity.xp} XP</strong><p>{t(`${activity.streak}-day practice streak · ${activity.weekly_days} active days this week`, `लगातार ${activity.streak} दिन अभ्यास · इस हफ़्ते ${activity.weekly_days} दिन अभ्यास`)}</p></div><Link className="button secondary" href="/student/progress">{t("See my rewards", "मेरे पुरस्कार देखें")} →</Link></aside>;
}

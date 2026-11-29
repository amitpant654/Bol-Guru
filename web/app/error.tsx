"use client";
import { LoadState } from "@/components/load-state";
export default function ErrorPage() {
  return <LoadState error="We couldn't load this page. Please try again." />;
}

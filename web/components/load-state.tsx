"use client";
import { words } from "@/lib/journey";
export function LoadState({ error, locale = "en-IN", retry }: { error?: string | null; locale?: string; retry?: () => void }) {
  return <main className="load-state" aria-busy={!error}>
    {error ? <><p className="error" role="alert">{error}</p><button type="button" onClick={retry ?? (() => window.location.reload())}>{words(locale, "Try again", "फिर कोशिश करें")}</button></> : <p role="status">{words(locale, "Getting things ready…", "तैयारी हो रही है…")}</p>}
  </main>;
}

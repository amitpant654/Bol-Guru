"use client";

import { useEffect } from "react";

/** Registers /sw.js (static assets only; never /api or pages, CLAUDE.md §4). */
export function ServiceWorker() {
  useEffect(() => {
    if ("serviceWorker" in navigator && window.isSecureContext) {
      navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    }
  }, []);
  return null;
}

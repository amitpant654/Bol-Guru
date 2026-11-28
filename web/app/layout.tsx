import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import { ServiceWorker } from "@/components/service-worker";
import "./globals.css";

export const metadata: Metadata = {
  title: "BoloGuru",
  description: "Voice-first NCERT-aligned tutor",
};

export const viewport: Viewport = {
  themeColor: "#1f4e79",
  width: "device-width",
  initialScale: 1,
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await connection(); // dynamic rendering: every page gets a fresh CSP nonce (proxy.ts)
  return (
    <html lang="en-IN">
      <body>
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}

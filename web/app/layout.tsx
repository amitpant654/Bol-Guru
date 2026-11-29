import type { Metadata, Viewport } from "next";
import { Fraunces, Inter } from "next/font/google";
import { connection } from "next/server";
import { Footer } from "@/components/footer";
import { ServiceWorker } from "@/components/service-worker";
import "./globals.css";

// Self-hosted at build time by next/font (served from our origin: CSP font-src 'self').
// Inter for text, Fraunces (SIL OFL) as the serif display face (docs/research/security.md §G).
const body = Inter({ subsets: ["latin"], variable: "--font-body", display: "swap" });
const heading = Fraunces({ subsets: ["latin"], weight: ["600"], variable: "--font-heading", display: "swap" });

export const metadata: Metadata = {
  title: "BoloGuru",
  description: "Voice-first NCERT-aligned tutor",
};

export const viewport: Viewport = {
  themeColor: "#5145b5",
  width: "device-width",
  initialScale: 1,
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await connection(); // dynamic rendering: every page gets a fresh CSP nonce (proxy.ts)
  return (
    <html lang="en-IN" className={`${body.variable} ${heading.variable}`}>
      <body>
        {children}
        <Footer />
        <ServiceWorker />
      </body>
    </html>
  );
}

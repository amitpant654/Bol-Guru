import { NextResponse, type NextRequest } from "next/server";

// Security headers and a nonce-based Content-Security-Policy on every page (ADR-0011,
// docs/research/security.md §A, §B). Next.js reads the nonce from the request's CSP header and
// puts it on its own scripts; pages are rendered dynamically (app/layout.tsx) so each response
// gets a fresh nonce. The browser only talks to its own origin over HTTP (/api/* incl. SSE);
// WebRTC media and the data channel are peer-to-peer and not governed by connect-src.
export function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const dev = process.env.NODE_ENV === "development";
  const csp = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'nonce-${nonce}'${dev ? " 'unsafe-inline'" : ""}`,
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self'",
    "media-src 'self' blob:",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", csp);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", csp);
  response.headers.set("X-Content-Type-Options", "nosniff");
  response.headers.set("X-Frame-Options", "DENY");
  response.headers.set("Referrer-Policy", "same-origin");
  response.headers.set("Permissions-Policy", "microphone=(self), camera=(), geolocation=()");
  // Ignored by browsers on plain http (localhost); enforced once served over https.
  response.headers.set("Strict-Transport-Security", "max-age=31536000");
  return response;
}

export const config = {
  // Pages only: /api/* is the API's own response (it sets its own headers), static files are hashed.
  matcher: [{ source: "/((?!api|_next/static|_next/image|icon-|sw\\.js|manifest\\.webmanifest).*)" }],
};

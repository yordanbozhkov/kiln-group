import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { SESSION_COOKIE, SESSION_HEADER, sameSecret } from "./lib/session";

// The web app is a local tool. Refuse any request that was not addressed to this machine's loopback
// name, which blocks DNS-rebinding pages from reading the UI or reaching the API relay.
const PORT = process.env.QUANTA_WEB_PORT ?? "3000";
const ALLOWED_HOSTS = new Set([`127.0.0.1:${PORT}`, `localhost:${PORT}`]);

// ---- the browser session -------------------------------------------------------------------------------------
// The relay at /api/q adds the API token on the server, so whoever can call the relay can use the API. To bind it to
// a browser that has loaded the app, every page load is given an HttpOnly, SameSite=Strict cookie holding a secret
// made when this server started. It lives in memory only: it is never logged, written to disk or shown to scripts.
// Requests to the relay without it are refused here, and the relay checks it again (see app/api/q/[...path]/route.ts).
// Limit, stated plainly: a program on this computer that first loads a page like a browser does is given the cookie
// too. Closing that needs the launcher to hand the browser a one-time address, which is outside the web app.
const slot = globalThis as { __kilnBrowserSecret?: string };
function secret(): string {
  if (!slot.__kilnBrowserSecret) {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    slot.__kilnBrowserSecret = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }
  return slot.__kilnBrowserSecret;
}
// ---- Content-Security-Policy with a per-request nonce (opt-in) ---------------------------------------------------
// With QUANTA_CSP_NONCE=1 at build time and at run time, scripts are allowed by a fresh nonce and 'strict-dynamic'
// instead of 'unsafe-inline'. Next.js can only put a nonce on its own inline scripts when a page is rendered for the
// request, so app/layout.tsx then renders every page on demand. Without the switch, next.config.ts sends the static
// policy. Inline style attributes are used throughout the app, so styles keep 'unsafe-inline' either way.
const NONCE_CSP = process.env.QUANTA_CSP_NONCE === "1";
const DEV = process.env.NODE_ENV !== "production";
function policy(nonce: string): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${DEV ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${DEV ? " ws://127.0.0.1:* ws://localhost:*" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

function refuse(code: string, message: string) {
  return NextResponse.json({ code, message }, { status: 403, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" } });
}

export function proxy(request: NextRequest) {
  const host = (request.headers.get("host") ?? "").toLowerCase();
  if (!ALLOWED_HOSTS.has(host)) {
    return new NextResponse("Kiln only answers on its local address.", { status: 403 });
  }
  const { pathname } = request.nextUrl;
  const key = secret();
  const known = sameSecret(request.cookies.get(SESSION_COOKIE)?.value ?? "", key);
  const site = request.headers.get("sec-fetch-site");
  const headers = new Headers(request.headers);
  headers.delete(SESSION_HEADER);                       // a copy sent by the caller is never trusted

  if (pathname === "/api/q" || pathname.startsWith("/api/q/")) {
    if (!known) return refuse("forbidden.session", "This browser tab is not connected to this run of Kiln. Reload the page, then try again.");
    headers.set(SESSION_HEADER, key);                   // handed to the relay on the server; never sent to the browser
    return NextResponse.next({ request: { headers } });
  }

  const cookie = { name: SESSION_COOKIE, value: key, httpOnly: true, sameSite: "strict" as const, path: "/" };
  if (pathname === "/session") {
    // Renews the cookie for a tab that stayed open across a restart of the web app (lib/api.ts asks once, then retries).
    if (site !== null && site !== "same-origin") return refuse("forbidden.origin", "Cross-site requests are not accepted");
    const renewed = new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } });
    renewed.cookies.set(cookie);
    return renewed;
  }

  let response: NextResponse;
  if (NONCE_CSP) {
    const nonce = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
    const csp = policy(nonce);
    headers.set("x-nonce", nonce);
    headers.set("Content-Security-Policy", csp);        // Next.js reads the nonce for its own scripts from this request header
    response = NextResponse.next({ request: { headers } });
    response.headers.set("Content-Security-Policy", csp);
  } else {
    response = NextResponse.next({ request: { headers } });
  }
  if (!known && (request.method === "GET" || request.method === "HEAD")) response.cookies.set(cookie);
  return response;
}

export const config = { matcher: "/((?!_next/static|_next/image).*)" };

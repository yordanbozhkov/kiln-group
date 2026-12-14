import type { NextRequest } from "next/server";
import { SESSION_COOKIE, SESSION_HEADER, sameSecret } from "@/lib/session";

// Same-origin relay to the local platform API. The per-run bearer token is added here, on the server,
// so it never reaches browser JavaScript. A request is forwarded only when it comes from a page of this app:
// addressed to the loopback host, not cross-site, carrying the app's own header and this run's session cookie.
export const dynamic = "force-dynamic";

// No fallback address: without QUANTA_API_URL the relay refuses, so it can never reach another session's API.
const API = (process.env.QUANTA_API_URL ?? "").replace(/\/+$/, "");
const TOKEN = process.env.QUANTA_TOKEN ?? "";
const PORT = process.env.QUANTA_WEB_PORT ?? "3000";
const HOSTS = new Set([`127.0.0.1:${PORT}`, `localhost:${PORT}`]);
const ORIGINS = new Set([...HOSTS].map((h) => `http://${h}`));
const MAX_BODY = 1024 * 1024;
const SEGMENT = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;
const REQUEST_ID = /^[A-Za-z0-9_-]{8,64}$/;
const UPSTREAM_TIMEOUT_MS = 120_000;
// Writing a game to a folder copies the player and starts it once to check it, which can take a couple of minutes.
const EXPORT_TIMEOUT_MS = 300_000;

function refuse(status: number, code: string, message: string, requestId?: string) {
  const headers: Record<string, string> = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
  if (requestId) headers["X-Request-Id"] = requestId;
  return Response.json({ code, message }, { status, headers });
}

async function relay(request: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const host = (request.headers.get("host") ?? "").toLowerCase();
  if (!HOSTS.has(host)) return refuse(403, "forbidden.host", "Requests must be addressed to the local Kiln app");
  const origin = request.headers.get("origin");
  if (origin !== null && !ORIGINS.has(origin)) return refuse(403, "forbidden.origin", "This origin may not use the Kiln app");
  // Browsers say where a request came from. Anything but a request from this app's own pages is refused, including a
  // relay address typed into the address bar ("none"). Clients that do not send the header are held to the checks below.
  const site = request.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin") return refuse(403, "forbidden.origin", "Cross-site requests are not accepted");
  // The session secret arrives from the proxy on the server (a copy sent by the caller is removed there) and must
  // match the HttpOnly cookie the browser was given when it loaded a page.
  const expected = request.headers.get(SESSION_HEADER) ?? "";
  const presented = request.cookies.get(SESSION_COOKIE)?.value ?? "";
  if (expected.length < 32 || !sameSecret(presented, expected)) {
    return refuse(403, "forbidden.session", "This browser tab is not connected to this run of Kiln. Reload the page, then try again.");
  }
  const { path } = await ctx.params;
  if (path.length === 0 || path.length > 8 || !path.every((s) => SEGMENT.test(s) && !s.includes(".."))) {
    return refuse(400, "request.malformed", "That address is not a valid Kiln request. Go back and open the page again.");
  }
  // A custom header cannot be sent cross-site without a CORS preflight, which this app never grants. It is required on
  // every method. The one exception is a screenshot shown by an <img>, which cannot carry headers: that needs the
  // browser's own statement that the request is same-origin instead.
  const marked = request.headers.get("x-quanta-client") === "web";
  const capture = request.method === "GET" && path.length === 3 && path[0] === "releases" && path[2] === "capture";
  if (!marked && !(capture && site === "same-origin")) {
    return refuse(403, "forbidden.origin", "Requests must come from the Kiln app");
  }
  if (request.method !== "GET" && origin === null) {
    return refuse(403, "forbidden.origin", "State-changing requests must come from the Kiln app");
  }
  if (TOKEN.length < 32 || API === "") {
    return refuse(503, "web.not_configured", "The Kiln web app was started on its own, without the rest of Kiln. Close it, then open Start Kiln.");
  }
  // One id follows the request through the relay and the API, so a report can be matched to the API log.
  const offered = request.headers.get("x-request-id") ?? "";
  const requestId = REQUEST_ID.test(offered) ? offered : crypto.randomUUID().replace(/-/g, "").slice(0, 16);
  let body: ArrayBuffer | undefined;
  if (request.method !== "GET") {
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY) return refuse(413, "request.too_large", "That is too large for Kiln to accept. Make it shorter, then try again.", requestId);
  }
  const headers: Record<string, string> = { Authorization: `Bearer ${TOKEN}`, "X-Request-Id": requestId };
  const idem = request.headers.get("idempotency-key");
  if (idem) headers["Idempotency-Key"] = idem;
  if (body && body.byteLength > 0) headers["Content-Type"] = "application/json";
  // Conditional GETs pass through, so the capability registry can be revalidated instead of downloaded again.
  const ifNoneMatch = request.method === "GET" ? request.headers.get("if-none-match") : null;
  if (ifNoneMatch && ifNoneMatch.length <= 200) headers["If-None-Match"] = ifNoneMatch;
  const exporting = request.method === "POST" && path.length === 3 && path[0] === "releases" && path[2] === "export";
  try {
    const upstream = await fetch(`${API}/${path.join("/")}${request.nextUrl.search}`, {
      method: request.method, headers, body: body && body.byteLength > 0 ? body : undefined,
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(exporting ? EXPORT_TIMEOUT_MS : UPSTREAM_TIMEOUT_MS),
    });
    const echoed = upstream.headers.get("x-request-id") ?? "";
    const out: Record<string, string> = {
      "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Request-Id": REQUEST_ID.test(echoed) ? echoed : requestId,
    };
    const etag = upstream.headers.get("etag");
    if (etag) {
      out["ETag"] = etag;
      out["Cache-Control"] = "private, no-cache";
    }
    if (upstream.status === 304) return new Response(null, { status: 304, headers: out });
    if (capture && upstream.status === 200) {
      // A release never changes and neither does its screenshot, so the browser keeps it instead of fetching about
      // half a megabyte again on every view. The API's own caching header wins when it sends one.
      const cache = upstream.headers.get("cache-control");
      out["Cache-Control"] = cache && /max-age|immutable|no-cache/.test(cache) && !/no-store/.test(cache) ? cache : "private, max-age=31536000, immutable";
    }
    out["Content-Type"] = upstream.headers.get("content-type") ?? "application/json";
    return new Response(upstream.body, { status: upstream.status, headers: out });
  } catch (cause) {
    if (cause instanceof Error && (cause.name === "TimeoutError" || cause.name === "AbortError")) {
      // Slow is not the same as stopped: the service did not answer in time, but it may well still be working.
      return refuse(504, "api.timeout", "Kiln is taking longer than expected. Wait a moment, then try again.", requestId);
    }
    return refuse(502, "api.unreachable",
      "Kiln's local service is not answering. Check that Kiln is still running (open Start Kiln again if it was closed), then try again.", requestId);
  }
}

export { relay as GET, relay as POST, relay as PUT, relay as PATCH, relay as DELETE };

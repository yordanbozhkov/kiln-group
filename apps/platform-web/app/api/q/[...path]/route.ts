import type { NextRequest } from "next/server";

// Same-origin relay to the local platform API. The per-run bearer token is added here, on the server,
// so it never reaches browser JavaScript. Cross-site callers are refused before anything is forwarded.
export const dynamic = "force-dynamic";

const API = process.env.QUANTA_API_URL ?? "http://127.0.0.1:8765";
const TOKEN = process.env.QUANTA_TOKEN ?? "";
const PORT = process.env.QUANTA_WEB_PORT ?? "3000";
const HOSTS = new Set([`127.0.0.1:${PORT}`, `localhost:${PORT}`]);
const ORIGINS = new Set([...HOSTS].map((h) => `http://${h}`));
const MAX_BODY = 1024 * 1024;
const SEGMENT = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;

function refuse(status: number, code: string, message: string) {
  return Response.json({ code, message }, { status, headers: { "Cache-Control": "no-store" } });
}

async function relay(request: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const host = (request.headers.get("host") ?? "").toLowerCase();
  if (!HOSTS.has(host)) return refuse(403, "forbidden.host", "Requests must be addressed to the local Kiln app");
  const origin = request.headers.get("origin");
  if (origin !== null && !ORIGINS.has(origin)) return refuse(403, "forbidden.origin", "This origin may not use the Kiln app");
  const site = request.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin" && site !== "none") {
    return refuse(403, "forbidden.origin", "Cross-site requests are not accepted");
  }
  if (request.method !== "GET") {
    // A custom header cannot be sent cross-site without a CORS preflight, which this app never grants.
    if (request.headers.get("x-quanta-client") !== "web" || origin === null) {
      return refuse(403, "forbidden.origin", "State-changing requests must come from the Kiln app");
    }
  }
  if (TOKEN.length < 32) {
    return refuse(503, "web.not_configured", "The web app was started without a session token. Start Kiln with scripts/dev.ps1.");
  }
  const { path } = await ctx.params;
  if (path.length === 0 || path.length > 8 || !path.every((s) => SEGMENT.test(s) && !s.includes(".."))) {
    return refuse(400, "request.malformed", "Invalid API path");
  }
  let body: ArrayBuffer | undefined;
  if (request.method !== "GET") {
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY) return refuse(413, "request.too_large", "Request body is too large");
  }
  const headers: Record<string, string> = { Authorization: `Bearer ${TOKEN}` };
  const idem = request.headers.get("idempotency-key");
  if (idem) headers["Idempotency-Key"] = idem;
  if (body && body.byteLength > 0) headers["Content-Type"] = "application/json";
  // Conditional GETs pass through, so the capability registry can be revalidated instead of downloaded again.
  const ifNoneMatch = request.method === "GET" ? request.headers.get("if-none-match") : null;
  if (ifNoneMatch && ifNoneMatch.length <= 200) headers["If-None-Match"] = ifNoneMatch;
  try {
    const upstream = await fetch(`${API}/${path.join("/")}${request.nextUrl.search}`, {
      method: request.method, headers, body: body && body.byteLength > 0 ? body : undefined,
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(120_000),
    });
    const out: Record<string, string> = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
    const etag = upstream.headers.get("etag");
    if (etag) {
      out["ETag"] = etag;
      out["Cache-Control"] = "private, no-cache";
    }
    if (upstream.status === 304) return new Response(null, { status: 304, headers: out });
    out["Content-Type"] = upstream.headers.get("content-type") ?? "application/json";
    return new Response(upstream.body, { status: upstream.status, headers: out });
  } catch {
    return refuse(502, "api.unreachable", "The local Kiln API is not running. Start it with scripts/dev.ps1, then retry.");
  }
}

export { relay as GET, relay as POST, relay as PUT, relay as PATCH, relay as DELETE };

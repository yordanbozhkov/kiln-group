// Server-only reads from the local platform API, for server components (a 404 status, a tab title). The per-run
// token is read here on the server and never reaches the browser: only server layouts import this file.
import { cache } from "react";

const SEGMENTS = /^(\/[A-Za-z0-9][A-Za-z0-9._-]{0,127}){1,4}$/;
const TIMEOUT_MS = 5_000;

export type ServerAnswer<T> = { status: number; body: T | null };

/** GET one API path. Null when the API is not configured, not reachable or slow: callers then leave the page to the
 *  browser side, which explains the problem. Answers are shared within one server render (title and layout). */
export const serverGet = cache(async function serverGet<T = unknown>(path: string): Promise<ServerAnswer<T> | null> {
  const api = (process.env.QUANTA_API_URL ?? "").replace(/\/+$/, "");
  const token = process.env.QUANTA_TOKEN ?? "";
  if (api === "" || token.length < 32 || !SEGMENTS.test(path) || path.includes("..")) return null;
  try {
    const response = await fetch(`${api}${path}`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS) });
    const body = response.headers.get("content-type")?.includes("application/json") ? ((await response.json()) as T) : null;
    return { status: response.status, body };
  } catch {
    return null;
  }
}) as <T = unknown>(path: string) => Promise<ServerAnswer<T> | null>;

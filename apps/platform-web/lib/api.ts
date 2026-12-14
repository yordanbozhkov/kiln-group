"use client";

// Browser-side client for the same-origin relay at /api/q. No token is ever handled here.

export class ApiError extends Error {
  status: number;
  code: string;
  path?: string;
  details?: Record<string, unknown>;
  /** The id the relay and the API logged for this request. Shown under "Details", never as the headline. */
  requestId?: string;
  constructor(status: number, code: string, message: string, path?: string, details?: Record<string, unknown>, requestId?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.path = path;
    this.details = details;
    this.requestId = requestId;
  }
}

export function newKey(prefix = "web"): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

interface Options { method?: string; body?: unknown; idempotent?: boolean | string; signal?: AbortSignal; /** Milliseconds; 0 turns the client timeout off. */ timeout?: number }

/** Reads give up after this long so a stalled service is reported as slow, not as stopped. Writes wait for the relay. */
export const READ_TIMEOUT_MS = 20_000;
export const OFFLINE_MESSAGE = "Kiln's local service is not answering. Check that Kiln is still running (open Start Kiln again if it was closed), then try again.";
export const SLOW_MESSAGE = "Kiln is taking longer than expected. Wait a moment, then try again.";

/** What to say when a failure arrives without a sentence of its own. Never a bare status number. */
function plainMessage(status: number): string {
  if (status === 401 || status === 403) return "Kiln refused this request. Reload the page, then try again.";
  if (status === 404) return "That could not be found. It may have been deleted.";
  if (status === 409) return "This changed somewhere else in the meantime. Reload the page, then try again.";
  if (status === 413) return "That is too large for Kiln to accept. Make it shorter, then try again.";
  if (status === 429) return "Kiln is busy with other requests. Wait a moment, then try again.";
  if (status === 502) return OFFLINE_MESSAGE;
  if (status === 503) return "This part of Kiln is not available right now. Try again in a moment. If it keeps happening, restart Kiln.";
  if (status === 504) return SLOW_MESSAGE;
  if (status >= 500) return "Kiln hit a problem on this computer and could not finish. Try again. If it keeps happening, restart Kiln.";
  return "Kiln could not accept that request. Check what you entered, then try again.";
}

// Screens show failures as plain sentences. This remembers which failure a sentence came from, so the shared error
// components can offer its code and request id under "Details" without every caller passing the error object along.
const recent = new Map<string, ApiError>();
function remember(error: ApiError): ApiError {
  recent.delete(error.message);
  recent.set(error.message, error);
  if (recent.size > 24) recent.delete(recent.keys().next().value as string);
  return error;
}
function failureOf(error: unknown): ApiError | null {
  if (error instanceof ApiError) return error;
  return typeof error === "string" ? recent.get(error) ?? null : null;
}

export interface FailureDetails { code: string; status: number; requestId?: string; path?: string }
/**
 * What the "Details" disclosure shows for a failure: its code, HTTP status and request id. Accepts the error itself or
 * the sentence `errorMessage` / `useLoad` made from it. Null when there is nothing to add.
 */
export function failureDetails(error: unknown): FailureDetails | null {
  const failure = failureOf(error);
  return failure ? { code: failure.code, status: failure.status, requestId: failure.requestId, path: failure.path } : null;
}
/** True for failures that trying again cannot fix: the request itself is wrong, or the thing is gone. */
export function isFinal(error: unknown): boolean {
  const status = failureOf(error)?.status;
  return status === 400 || status === 404 || status === 410;
}
export function isNotFound(error: unknown): boolean {
  return failureOf(error)?.status === 404;
}
/** True when the local service could not be reached at all (stopped, or the browser is cut off from it). */
export function isOffline(error: unknown): boolean {
  const code = failureOf(error)?.code;
  return code === "network.offline" || code === "api.unreachable";
}

async function send(path: string, method: string, headers: Record<string, string>, body: string | undefined, options: Options): Promise<{ response: Response; payload: unknown }> {
  const limit = options.timeout ?? (method === "GET" ? READ_TIMEOUT_MS : 0);
  const controller = new AbortController();
  let timedOut = false;
  const onAbort = () => controller.abort();
  if (options.signal?.aborted) controller.abort(); else options.signal?.addEventListener("abort", onAbort, { once: true });
  const timer = limit > 0 ? setTimeout(() => { timedOut = true; controller.abort(); }, limit) : null;
  try {
    const response = await fetch(`/api/q${path}`, { method, headers, body, cache: "no-store", signal: controller.signal });
    let payload: unknown = null;
    try { payload = await response.json(); } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
      payload = null;
    }
    return { response, payload };
  } catch (cause) {
    if (timedOut) throw remember(new ApiError(0, "network.timeout", SLOW_MESSAGE));
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw remember(new ApiError(0, "network.offline", OFFLINE_MESSAGE));
  } finally {
    if (timer !== null) clearTimeout(timer);
    options.signal?.removeEventListener("abort", onAbort);
  }
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const method = options.method ?? (options.body === undefined ? "GET" : "POST");
  // Sent on every request, reads included: the relay refuses anything that does not carry it.
  const headers: Record<string, string> = { "X-Quanta-Client": "web" };
  if (options.idempotent) headers["Idempotency-Key"] = typeof options.idempotent === "string" ? options.idempotent : newKey();
  let body: string | undefined;
  if (method !== "GET") {
    body = JSON.stringify(options.body ?? {});
    headers["Content-Type"] = "application/json";
  }
  let { response, payload } = await send(path, method, headers, body, options);
  if (response.status === 403 && (payload as { code?: string } | null)?.code === "forbidden.session") {
    // The web app was restarted while this tab stayed open, so the tab's session cookie is from the last run.
    // Asking for the session page sets the new one; then the request is sent once more.
    try { await fetch("/session", { cache: "no-store", credentials: "same-origin" }); } catch { /* the retry below reports it */ }
    ({ response, payload } = await send(path, method, headers, body, options));
  }
  if (!response.ok) {
    const err = (payload ?? {}) as { code?: string; message?: string; path?: string; details?: Record<string, unknown> };
    const message = typeof err.message === "string" && err.message.trim() !== "" ? err.message : plainMessage(response.status);
    throw remember(new ApiError(response.status, err.code ?? "http_error", message, err.path, err.details, response.headers.get("x-request-id") ?? undefined));
  }
  return payload as T;
}

/** A failure as a sentence for a person: what happened and what to do. Never a raw status code or a stack message. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return remember(error).message;
  // Anything else is a fault in the page itself; its text is written for developers, so it is not shown.
  return "Something went wrong in this page. Reload it, then try again.";
}

export function captureUrl(releaseId: string): string {
  return `/api/q/releases/${releaseId}/capture`;
}

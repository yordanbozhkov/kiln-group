"use client";

// Browser-side client for the same-origin relay at /api/q. No token is ever handled here.

export class ApiError extends Error {
  status: number;
  code: string;
  path?: string;
  details?: Record<string, unknown>;
  constructor(status: number, code: string, message: string, path?: string, details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.path = path;
    this.details = details;
  }
}

export function newKey(prefix = "web"): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

interface Options { method?: string; body?: unknown; idempotent?: boolean | string; signal?: AbortSignal }

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const method = options.method ?? (options.body === undefined ? "GET" : "POST");
  const headers: Record<string, string> = { "X-Quanta-Client": "web" };
  if (options.idempotent) headers["Idempotency-Key"] = typeof options.idempotent === "string" ? options.idempotent : newKey();
  let body: string | undefined;
  if (method !== "GET") {
    body = JSON.stringify(options.body ?? {});
    headers["Content-Type"] = "application/json";
  }
  let response: Response;
  try {
    response = await fetch(`/api/q${path}`, { method, headers, body, cache: "no-store", signal: options.signal });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, "network.offline", "Quanta is not reachable. Check that scripts/dev.ps1 is still running, then retry.");
  }
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const err = (payload ?? {}) as { code?: string; message?: string; path?: string; details?: Record<string, unknown> };
    throw new ApiError(response.status, err.code ?? "http_error", err.message ?? `Request failed (${response.status})`, err.path, err.details);
  }
  return payload as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong";
}

export function captureUrl(releaseId: string): string {
  return `/api/q/releases/${releaseId}/capture`;
}

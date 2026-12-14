// Names shared by the proxy (which issues and checks the browser session) and the API relay (which checks it again).
// The secret itself is made in proxy.ts when the server starts and is held in memory only.
export const SESSION_COOKIE = "kiln_session";
/** Set by the proxy on requests it forwards to the relay. A copy sent by a caller is removed first. */
export const SESSION_HEADER = "x-kiln-session-secret";

/** Compares two strings without stopping at the first difference. */
export function sameSecret(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

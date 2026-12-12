import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// The web app is a local tool. Refuse any request that was not addressed to this machine's loopback
// name, which blocks DNS-rebinding pages from reading the UI or reaching the API relay.
const PORT = process.env.QUANTA_WEB_PORT ?? "3000";
const ALLOWED_HOSTS = new Set([`127.0.0.1:${PORT}`, `localhost:${PORT}`]);

export function proxy(request: NextRequest) {
  const host = (request.headers.get("host") ?? "").toLowerCase();
  if (!ALLOWED_HOSTS.has(host)) {
    return new NextResponse("Quanta only answers on its local address.", { status: 403 });
  }
  return NextResponse.next();
}

export const config = { matcher: "/((?!_next/static|_next/image|brand/).*)" };

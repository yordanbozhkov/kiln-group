"use client";

// Shown when the root layout itself fails (the header, the providers). It replaces the whole document, so it carries
// its own <html> and plain styles and depends on nothing else in the app (WEB-9).
export default function GlobalError({ retry, reset }: { error: unknown; retry?: () => void; reset?: () => void }) {
  const again = retry ?? reset;
  return (
    <html lang="en">
      <head><title>Something went wrong · Kiln</title></head>
      <body style={{ margin: 0, minHeight: "100vh", display: "grid", placeItems: "center", background: "#0d1b24", color: "#f4f1ea", font: "16px/1.5 system-ui, sans-serif" }}>
        <main style={{ maxWidth: "36rem", padding: 24 }}>
          <h1 style={{ fontSize: 28, margin: "0 0 12px" }}>Kiln hit an unexpected error</h1>
          <p>The page could not be shown. Your saved projects are not affected. Try again; if it keeps happening, restart Kiln with scripts\dev.ps1 and open Diagnostics in Options.</p>
          <p style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            {again ? <button type="button" onClick={() => again()} style={{ font: "inherit", padding: "8px 16px", cursor: "pointer" }}>Try again</button> : null}
            {/* oxlint-disable-next-line nextjs/no-html-link-for-pages -- the app shell failed: a full page load is the reliable way back */}
            <a href="/" style={{ color: "inherit", padding: "8px 0" }}>Go to the home page</a>
          </p>
        </main>
      </body>
    </html>
  );
}

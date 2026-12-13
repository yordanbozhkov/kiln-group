import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { Shell } from "@/components/Shell";

// The site URL only matters for absolute links in metadata (the Open Graph image). The pre-alpha is local.
const SITE = process.env.QUANTA_SITE_URL ?? "http://127.0.0.1:3000";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: "Kiln", template: "%s · Kiln" },
  description: "Build the game you've always wanted to play. Local pre-alpha.",
  applicationName: "Kiln",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [{ url: "/favicon.svg", type: "image/svg+xml" }, { url: "/favicon.ico", sizes: "any" },
           { url: "/icon-192.png", type: "image/png", sizes: "192x192" }, { url: "/icon-512.png", type: "image/png", sizes: "512x512" }],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180" }],
  },
  openGraph: { title: "Kiln", description: "Build the game you've always wanted to play.", siteName: "Kiln", type: "website",
               images: [{ url: "/og-image.png", width: 1200, height: 630, alt: "Kiln. Fire up a world." }] },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#13203A", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preload" href="/fonts/rubik-latin-wght-normal.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <link rel="preload" href="/fonts/unbounded-latin-wght-normal.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}

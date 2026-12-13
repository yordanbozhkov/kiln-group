import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/unbounded";
import "@fontsource-variable/rubik";
import "./globals.css";
import { Shell } from "@/components/Shell";

export const metadata: Metadata = {
  title: { default: "Kiln", template: "%s · Kiln" },
  description: "Build the game you've always wanted to play. Local pre-alpha.",
  icons: { icon: [{ url: "/brand/app-icon.svg", type: "image/svg+xml" }, { url: "/favicon.ico", sizes: "any" }] },
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#13203A", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}

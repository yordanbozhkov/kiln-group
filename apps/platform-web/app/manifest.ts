import type { MetadataRoute } from "next";

/** Web app manifest, served at /manifest.webmanifest. Colours are the Dusk tokens night-sky and deepwater. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Kiln",
    short_name: "Kiln",
    description: "Build the game you've always wanted to play. Local pre-alpha.",
    start_url: "/",
    display: "standalone",
    background_color: "#13203A",
    theme_color: "#13203A",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/favicon.svg", sizes: "any", type: "image/svg+xml" },
    ],
  };
}

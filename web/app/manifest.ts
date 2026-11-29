import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "BoloGuru",
    short_name: "BoloGuru",
    description: "Voice-first NCERT-aligned tutor",
    start_url: "/",
    display: "standalone",
    background_color: "#f7f8fc",
    theme_color: "#5145b5",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
  };
}

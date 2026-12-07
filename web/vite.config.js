import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API_ROUTES = [
  "/health",
  "/enroll",
  "/demo",
  "/scan",
  "/cases",
  "/media",
  "/notice_pdf",
  "/timewarp",
  "/audit",
];

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(
      API_ROUTES.map((route) => [
        route,
        { target: "http://127.0.0.1:8000", changeOrigin: true },
      ]),
    ),
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const SECURITY_HEADERS = {
  "X-Frame-Options": "DENY",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "same-origin",
};

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    headers: SECURITY_HEADERS,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
      "/ws": {
        target: "ws://127.0.0.1:8000",
        ws: true,
        changeOrigin: false,
      },
    },
  },
  preview: {
    headers: SECURITY_HEADERS,
  },
});

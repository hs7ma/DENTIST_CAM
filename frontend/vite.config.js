import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // في وضع التطوير: وجّه طلبات API و WS للـ Backend
      "/api": "http://localhost:8080",
      "/ws": {
        target: "ws://localhost:8080",
        ws: true,
      },
      "/health": "http://localhost:8080",
    },
  },
  build: {
    outDir: "../backend/static",
    emptyOutDir: true,
  },
});

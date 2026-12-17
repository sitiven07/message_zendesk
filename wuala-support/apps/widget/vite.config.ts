import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// 127.0.0.1 y no "localhost": Node >= 17 resuelve localhost a ::1 y uvicorn escucha en IPv4.
const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

// En desarrollo, /api y /ws se envían al backend Django (mismo origen → sin CORS).
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    proxy: {
      "/api": { target: backend, changeOrigin: true },
      "/ws": { target: backend.replace(/^http/, "ws"), ws: true, changeOrigin: true },
      // U2: la página del iframe del widget instalable la genera el backend (frame-ancestors).
      "/embed/frame": { target: backend, changeOrigin: true },
    },
  },
});

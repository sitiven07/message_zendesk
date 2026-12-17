import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Bundle del widget instalable (iframe /embed/frame/<key>/) con nombres ESTABLES: la página
// del iframe la genera el backend y referencia /assets/widget-embed.{js,css}. nginx los sirve
// con no-cache + ETag (revalidación), así un despliegue nuevo se ve sin tocar el snippet.
export default defineConfig({
  plugins: [react()],
  build: {
    emptyOutDir: false,
    cssCodeSplit: false,
    rollupOptions: {
      input: "src/embed-main.tsx",
      output: {
        entryFileNames: "assets/widget-embed.js",
        chunkFileNames: "assets/widget-embed-[name].js",
        assetFileNames: (info) =>
          (info.names?.[0] || info.name || "").endsWith(".css")
            ? "assets/widget-embed.css"
            : "assets/[name]-[hash][extname]",
      },
    },
  },
});

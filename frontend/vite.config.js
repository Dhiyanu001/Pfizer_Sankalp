import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Builds only the claims desk, into ../public/claims/ (claims-desk.js + claims-desk.css), served at /claims/.
// The rest of public/ is this repo's own page and is never emptied or overwritten.
// `npm run dev` proxies /api to uvicorn on :8000.
export default defineConfig({
  plugins: [react()],
  base: "/claims/",
  build: {
    outDir: "../public/claims",
    emptyOutDir: true, // empties public/claims/ only
    rollupOptions: {
      input: "src/claims-entry.jsx",
      output: {
        entryFileNames: "claims-desk.js",
        chunkFileNames: "claims-desk-[name].js",
        assetFileNames: (info) => (info.name && info.name.endsWith(".css") ? "claims-desk.css" : "[name][extname]"),
      },
    },
  },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});

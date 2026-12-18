import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [tanstackRouter({ target: "react", autoCodeSplitting: true }), react(), tailwindcss()],
  resolve: { alias: { "@": `${import.meta.dirname}/src` } },
  // the API runs on :8000; proxying keeps the browser same-origin (no CORS in dev)
  server: { port: 5174, proxy: { "/api": "http://localhost:8000" } },
});

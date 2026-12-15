import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  // Relative paths let the same build run at / and under /clauselight/.
  base: "./",
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8060" } },
});

import path from "path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      input: {
        overview: path.resolve(__dirname, "index.html"),
        evidence: path.resolve(__dirname, "evidence/index.html"),
        benchmarks: path.resolve(__dirname, "benchmarks/index.html"),
        awsEvidence: path.resolve(__dirname, "aws-evidence/index.html"),
      },
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});

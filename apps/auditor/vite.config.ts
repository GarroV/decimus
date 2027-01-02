import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { offlineShell } from "./offlineShell";

// Бандл раздаётся сервером стенда по /app/ (prototypes/auditor-stand/server.py).
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss(), offlineShell()],
  server: {
    // токены forma лежат в src/web/static репозитория, выше корня приложения
    fs: { allow: ["../.."] },
    // npm run dev: API и вход берутся с запущенного локально server.py
    proxy: {
      "/api": "http://127.0.0.1:8278",
      "/unlock": "http://127.0.0.1:8278",
      "/legacy": "http://127.0.0.1:8278",
    },
  },
  build: { outDir: "dist", sourcemap: false },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});

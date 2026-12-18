import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Independent, throwaway build. Never imported by the production app or its router.
export default defineConfig(({mode}) => {
  if (mode !== "review-prototype") throw new Error("Use npm run prototype:build for the isolated prototype");
  return {
    base: "./",
    plugins: [react(), tailwindcss()],
    build: {
      outDir: "dist-prototype",
      rollupOptions: { input: "prototype.html" },
      sourcemap: false,
    },
  };
});

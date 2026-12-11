import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
import { viteSingleFile } from "vite-plugin-singlefile";

// Throwaway branch only. This builds an offline artifact, not the production app.
export default defineConfig({
  base: "./",
  plugins: [tailwindcss(), viteSingleFile()],
  build: { assetsInlineLimit: 1000000, target: "es2022", cssCodeSplit: false },
});

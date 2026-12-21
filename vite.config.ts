import { rolldown } from "rolldown";
import tailwind from "@tailwindcss/vite";
import { readFileSync } from "node:fs";
import { defineConfig } from "vite";

export default defineConfig({
  envDir: false,
  plugins: [
    tailwind(),
    {
      name: "preload-workspace",
      apply: "build",
      // Keep theme selection synchronous before the first paint, but let
      // repeat visits reuse the content-hashed script like other assets.
      async buildStart() {
        const early = await rolldown({ input: "src/early.ts" });
        const { output } = await early.generate({ format: "iife", minify: true });
        await early.close();
        this.emitFile({
          type: "asset",
          name: "theme.js",
          source: readFileSync("public/theme.js", "utf8") + "\n" + output[0].code,
        });
      },
      // Fetch the UI alongside the tiny entry script on a cold visit.
      // The entry can still start API reads before React evaluates.
      transformIndexHtml(html, { bundle }) {
        const files = Object.values(bundle ?? {});
        const theme = files.find(
          (file) => file.type === "asset" && file.names.includes("theme.js"),
        );
        const app = files.find(
          (file) =>
            file.type === "chunk" &&
            file.facadeModuleId?.endsWith("/src/app.tsx"),
        );
        if (!theme || !app) throw Error("Missing Karya startup assets");
        return {
          html: html.replace(
            'src="/theme.js"',
            'src="/' + theme.fileName + '"',
          ),
          tags: [
            {
              tag: "link",
              attrs: {
                rel: "modulepreload",
                crossorigin: true,
                href: "/" + app.fileName,
              },
            },
          ],
        };
      },
    },
  ],
  build: { chunkSizeWarningLimit: 900 },
});

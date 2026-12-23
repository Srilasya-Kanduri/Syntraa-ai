// Builds src/ into dist/ with esbuild (TypeScript + React) and Tailwind CSS v4.
import { context, build } from "esbuild";
import { compile } from "tailwindcss";
import { mkdir, readFile, readdir, writeFile, copyFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));
const src = path.join(root, "src");
const dist = path.join(root, "dist");
const require = createRequire(import.meta.url);
const watch = process.argv.includes("--watch");

async function sourceFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const nested = await Promise.all(entries.map((e) =>
    e.isDirectory() ? sourceFiles(path.join(dir, e.name)) : [path.join(dir, e.name)]));
  return nested.flat().filter((f) => /\.(tsx?|html)$/.test(f));
}

async function buildCss() {
  const compiler = await compile(await readFile(path.join(src, "styles.css"), "utf8"), {
    base: src,
    loadStylesheet: async (id) => {
      const file = require.resolve(id === "tailwindcss" ? "tailwindcss/index.css" : id);
      return { path: file, base: path.dirname(file), content: await readFile(file, "utf8") };
    },
  });
  // Every token that looks like a class name is offered to Tailwind, which ignores unknown ones.
  const candidates = new Set();
  for (const file of await sourceFiles(src)) {
    for (const token of (await readFile(file, "utf8")).split(/[\s"'`{}<>=;,]+/)) candidates.add(token);
  }
  await writeFile(path.join(dist, "app.css"), compiler.build([...candidates]));
}

const assets = {
  name: "assets",
  setup(b) {
    b.onEnd(async (result) => {
      if (result.errors.length) return;
      await buildCss();
      await copyFile(path.join(src, "index.html"), path.join(dist, "index.html"));
      console.log("Built frontend/dist");
    });
  },
};

const options = {
  entryPoints: [path.join(src, "main.tsx")], bundle: true, outfile: path.join(dist, "app.js"),
  jsx: "automatic", minify: !watch, sourcemap: watch, target: "es2022", plugins: [assets],
  define: { "process.env.NODE_ENV": watch ? '"development"' : '"production"' },
};

await mkdir(dist, { recursive: true });
if (watch) await (await context(options)).watch();
else await build(options);

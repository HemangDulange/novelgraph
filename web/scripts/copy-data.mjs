// Copy the pipeline's exported JSON (../data/out) into public/data for the static build.
import { copyFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, "..", "..", "data", "out");
const dst = join(here, "..", "public", "data");

if (!existsSync(src)) {
  console.error(`copy-data: ${src} not found — run \`make pipeline\` first`);
  process.exit(1);
}
mkdirSync(dst, { recursive: true });
const files = readdirSync(src).filter((f) => f.endsWith(".json"));
for (const f of files) copyFileSync(join(src, f), join(dst, f));
console.log(`copy-data: ${files.length} files -> public/data`);

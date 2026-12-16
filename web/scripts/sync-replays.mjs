// Copies precomputed replays from the replay engine's output into public/replays.
// Usage: npm run sync:replays -- <path to a replays folder containing index.json>
import { cpSync, existsSync } from "node:fs";
import { resolve } from "node:path";

const src = resolve(process.argv[2] ?? "../replay/out/replays");
if (!existsSync(resolve(src, "index.json"))) {
  console.error(`No index.json in ${src}. Pass the replay engine's output folder.`);
  process.exit(1);
}
cpSync(src, resolve("public/replays"), { recursive: true });
console.log(`Copied ${src} → public/replays`);

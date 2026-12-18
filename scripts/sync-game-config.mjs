// Keeps this repo's mirror of the game config identical to the game repo.
// The game repository owns src/game/data/config.json (single source of truth);
// the bot only mirrors it for admin balance hints and raid settings.
//
// Usage:
//   node scripts/sync-game-config.mjs [sourcePath] [--check]
// Default source: ../telegram-poop-game/src/game/data/config.json
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const args = process.argv.slice(2);
const check = args.includes("--check");
const sourceArg = args.find((a) => !a.startsWith("--"));
const source = resolve(sourceArg || "../telegram-poop-game/src/game/data/config.json");
const target = resolve("src/game/data/config.json");

const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
let src;
try {
  src = readFileSync(source);
} catch {
  console.error(`cannot read game config at ${source}`);
  process.exit(1);
}
const dst = readFileSync(target);
if (hash(src) === hash(dst)) {
  console.log("game config is in sync");
  process.exit(0);
}
if (check) {
  console.error(`game config is out of sync with ${source}; run npm run config:sync`);
  process.exit(1);
}
writeFileSync(target, src);
console.log(`copied ${source} -> ${target}`);

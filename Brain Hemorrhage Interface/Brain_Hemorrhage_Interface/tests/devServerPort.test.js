import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const viteConfig = readFileSync(
  new URL("../vite.config.js", import.meta.url),
  "utf8",
);
const launcher = readFileSync(
  new URL("../../../start_braining.ps1", import.meta.url),
  "utf8",
);
const frontendRunner = readFileSync(
  new URL("../../../scripts/run-frontend-console.cmd", import.meta.url),
  "utf8",
);

test("the combined launcher and Vite use the available frontend port", () => {
  assert.match(viteConfig, /const DEFAULT_DEV_PORT = 5174;/);
  assert.match(viteConfig, /port:\s*DEFAULT_DEV_PORT/);
  assert.match(viteConfig, /strictPort:\s*true/);
  assert.match(launcher, /\$frontendPort = 5174/);
  assert.match(launcher, /scripts\\run-frontend-console\.cmd/);
  assert.match(frontendRunner, /--port 5174 --strictPort/);
  assert.match(launcher, /http:\/\/127\.0\.0\.1:\$frontendPort/);
  assert.doesNotMatch(launcher, /http:\/\/127\.0\.0\.1:5173/);
});

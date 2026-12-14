import { defineConfig } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { mkdirSync, mkdtempSync } from "node:fs";
import path from "node:path";

// End-to-end tests run against a real stack on dedicated ports with a throwaway data directory:
// the Python API (with the real compiler and Godot runtime) and the production web build.
const repo = path.resolve(__dirname, "../..");
const apiPort = Number(process.env.QUANTA_E2E_API_PORT ?? 8791);
const webPort = Number(process.env.QUANTA_E2E_WEB_PORT ?? 3111);
process.env.QUANTA_E2E_TOKEN ??= randomBytes(32).toString("hex");      // per-run, memory only
if (!process.env.QUANTA_E2E_DATA) {
  mkdirSync(path.join(repo, ".quanta"), { recursive: true });
  process.env.QUANTA_E2E_DATA = mkdtempSync(path.join(repo, ".quanta", "e2e-"));
}
const python = path.join(repo, ".venv", "Scripts", "python.exe");
const seed = process.env.QUANTA_E2E_SEED === "0" ? "" : `"${python}" scripts/seed.py --data-dir "${process.env.QUANTA_E2E_DATA}" && `;
const shared = {
  QUANTA_TOKEN: process.env.QUANTA_E2E_TOKEN, QUANTA_API_PORT: String(apiPort), QUANTA_WEB_PORT: String(webPort),
  QUANTA_API_URL: `http://127.0.0.1:${apiPort}`, QUANTA_DATA_DIR: process.env.QUANTA_E2E_DATA,
  PYTHONPATH: [path.join(repo, "engine"), path.join(repo, "services", "platform-api")].join(path.delimiter),
  NEXT_TELEMETRY_DISABLED: "1",
};
const evidence = path.join(repo, "artifacts", "evidence");
const chrome = { channel: "chrome" as const };

export default defineConfig({
  testDir: "tests/e2e",
  outputDir: path.join(repo, "test-results", "e2e"),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 420_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["json", { outputFile: path.join(evidence, "e2e-results.json") }]],
  use: { baseURL: `http://127.0.0.1:${webPort}`, trace: "retain-on-failure", screenshot: "only-on-failure", ...chrome },
  projects: [
    { name: "journey", testMatch: /journey\.spec\.ts/, use: { viewport: { width: 1280, height: 720 } } },
    { name: "states", testMatch: /states\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1280, height: 720 } } },
    { name: "newgame", testMatch: /newgame\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1280, height: 720 } } },
    { name: "gameui", testMatch: /gameui\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1280, height: 720 } } },
    { name: "screens-1920", testMatch: /screens\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1920, height: 1080 } } },
    { name: "screens-1280", testMatch: /screens\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1280, height: 720 } } },
    { name: "screens-mobile", testMatch: /screens\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
    // The common laptop size, and the narrowest width WCAG reflow asks for (320 CSS px), each with the same checks.
    { name: "screens-1366", testMatch: /screens\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 1366, height: 768 } } },
    { name: "screens-320", testMatch: /screens\.spec\.ts/, dependencies: ["journey"], use: { viewport: { width: 320, height: 640 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [
    {
      command: `${seed}"${python}" -m quanta_api`, cwd: repo, url: `http://127.0.0.1:${apiPort}/health`,
      env: shared as Record<string, string>, timeout: 900_000, reuseExistingServer: false, stdout: "ignore", stderr: "pipe",
    },
    {
      command: `"${process.execPath}" node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port ${webPort}`,
      url: `http://127.0.0.1:${webPort}/`, env: shared as Record<string, string>, timeout: 180_000, reuseExistingServer: false,
      stdout: "ignore", stderr: "pipe",
    },
  ],
  metadata: { apiPort, webPort },
});

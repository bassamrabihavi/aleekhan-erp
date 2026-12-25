// TEST-ONLY: starts and stops the second server of page 45 (phase11_fake_server.py: scripted provider, no connection
// outside, DEC-138 / DEC-140 opened in that process only) and sends the API calls of a browser context to it.
import { spawn, type ChildProcess } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import type { BrowserContext } from "@playwright/test";

const PORT = 8011;
const FAKE_URL = `http://127.0.0.1:${String(PORT)}`;
const script = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "phase11_fake_server.py");

export async function startFakeAssistant(): Promise<ChildProcess> {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  let output = "";
  const server = spawn(python, [script, String(PORT)], { env: process.env, stdio: ["ignore", "ignore", "pipe"] });
  server.stderr.on("data", (d: Buffer) => { output = (output + d.toString()).slice(-2000); });
  for (let i = 0; i < 120; i += 1) {
    if (server.exitCode !== null) throw new Error(`the fake assistant server stopped: ${output}`);
    try {
      if ((await fetch(`${FAKE_URL}/api/v1/health/live`)).ok) return server;
    } catch { /* not yet */ }
    await new Promise((r) => setTimeout(r, 500));
  }
  server.kill();
  throw new Error(`the fake assistant server did not start: ${output}`);
}

/** The browser keeps its own address; only the target of the API calls changes (Host and Origin stay for the CSRF check). */
export async function sendToFakeAssistant(ctx: BrowserContext): Promise<void> {
  await ctx.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const headers = { ...(await route.request().allHeaders()), host: url.host };
    await route.fulfill({ response: await route.fetch({ url: `${FAKE_URL}${url.pathname}${url.search}`, headers }) });
  });
}

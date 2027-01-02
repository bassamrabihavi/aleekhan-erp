// @vitest-environment node
// DEC-138: the pages a note may point to are the same in the menu and in the server's closed list (backend ai/pages.py).
import { readFileSync } from "node:fs";

import { expect, it } from "vitest";

import { NOTE_PAGES } from "./lib/nav";

it("menu and server have the same pages, names and rights", () => {
  const src = readFileSync(new URL("../../backend/platform_core/ai/pages.py", import.meta.url), "utf8");
  const named = new Map([...src.matchAll(/^(_[A-Z]+): Final = \(([^)]*)\)/gm)].map((m) => [m[1] ?? "", m[2] ?? ""] as const));
  const strings = (x: string | undefined) => [...(x ?? "").matchAll(/"([^"]+)"/g)].map((m) => m[1] ?? "");
  const server = [...src.matchAll(/^ {4}(\d+): NotePage\("([^"]+)", "([^"]+)",\s+(?:\(([^)]*)\)|(_[A-Z]+))\)/gm)].map((m) => ({ page: Number(m[1]), path: m[2], label: m[3], anyOf: strings(m[4] ?? named.get(m[5] ?? "")).sort() }));
  const menu = NOTE_PAGES.map((n) => ({ page: n.page, path: n.path, label: n.label, anyOf: [...n.anyOf].sort() })).sort((a, b) => a.page - b.page);
  expect(server.length).toBeGreaterThan(30);
  expect(server).toEqual(menu);
});

// @vitest-environment node
// PHASE_07 / 07.5: every refusal reason of the contract (docs/api/planned/phase-07.yaml, `refusal_reasons`) has its own Persian
// text, so a refusal is never shown as a bare code.
import { readFileSync } from "node:fs";

import { REASON7, reason7 } from "./lib/labels07";

const contract = readFileSync(new URL("../../docs/api/planned/phase-07.yaml", import.meta.url), "utf8");

it("every refusal reason of the contract has its own Persian text", () => {
  const block = /\n( +)refusal_reasons:\n((?:\1 .*\n)+)/.exec(contract)?.[2] ?? "";
  const names = [...block.matchAll(/^ +([A-Z][A-Z0-9_]+):/gm)].map((m) => m[1] ?? "");
  expect(names.length).toBeGreaterThan(80);
  expect(names.filter((n) => !REASON7[n])).toEqual([]);
  expect(new Set(names.map(reason7)).size).toBe(names.length);
  expect(reason7("SYN_UNKNOWN_CODE")).not.toBe("");
});

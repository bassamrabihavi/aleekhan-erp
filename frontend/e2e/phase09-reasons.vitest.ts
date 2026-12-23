// PHASE_09 (09.5 part A): page 27 has a Persian text for every reason, unknown value and unchecked condition that the
// backend declares. Read from the backend source as text, so a new one there fails here until it has a text.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, it } from "vitest";

import { NOT_AVAILABLE, NOT_CHECKED, REASON9, REASON9_HERE, reasonText } from "../src/lib/labels09";

const DISPATCH = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend/platform_core/dispatch");
const source = (f: string): string => readFileSync(path.join(DISPATCH, f), "utf8");
const FIELD_ERRORS_FILE = readFileSync(path.join(DISPATCH, "../../../frontend/src/lib/labels.ts"), "utf8");
const names = (block: string): string[] => {
  const body = new RegExp(`^${block}: Final = \\(([^)]*)\\)`, "m").exec(source("services/reads.py"))?.[1] ?? "";
  return [...body.matchAll(/"(\w+)"/g)].map((m) => m[1] ?? "");
};

it("every refusal reason of the dispatch package has a Persian text", () => {
  const reasons = [...source("refusals.py").matchAll(/^ {4}([A-Z_]+) = "\1"$/gm)].map((m) => m[1] ?? "");
  expect(reasons).toHaveLength(13);
  const own = { ...REASON9, ...REASON9_HERE };
  const shared = ["REQUIRED", "INVALID"]; // field errors of every page: lib/labels.ts
  expect(reasons.filter((r) => !(r in own))).toEqual(shared);
  for (const r of shared) expect(FIELD_ERRORS_FILE).toMatch(new RegExp(`^  ${r}: "[آ-ی]`, "m"));
  for (const r of reasons.filter((x) => !shared.includes(x))) expect(reasonText(r)).toMatch(/[آ-ی]/);
});

it("every value and condition that the API names as unknown has a Persian name", () => {
  const unknown = [...names("SHIPMENT_LINE_NOT_AVAILABLE"), ...names("COMMITMENT_NOT_AVAILABLE")];
  expect(unknown).toHaveLength(10);
  expect(unknown.filter((n) => !(n in NOT_AVAILABLE))).toEqual([]);
  expect(names("ELIGIBILITY_NOT_CHECKED")).toEqual(Object.keys(NOT_CHECKED));
});

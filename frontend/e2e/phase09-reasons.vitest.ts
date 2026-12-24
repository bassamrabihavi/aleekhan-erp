// PHASE_09 (09.5): pages 26 and 27 have a Persian text for every refusal reason, warning and enum value that the backend
// or its contract declares. Read from the backend source as text, so a new one there fails here until it has a text.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, it } from "vitest";

import { CLOSE_CAUSE, CONDITIONS, DISPOSITION, LEDGER_KIND9, REASON9, REASON9_HERE, reasonText, RECEIPT_STATE, RESOLUTION, RETURN_ORIGIN, RETURN_STATE, SHIPMENT_STATE, SHIPMENT_WARNING } from "../src/lib/labels09";

const DISPATCH = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend/platform_core/dispatch");
const source = (f: string): string => readFileSync(path.join(DISPATCH, f), "utf8");
const FIELD_ERRORS_FILE = readFileSync(path.join(DISPATCH, "../../../frontend/src/lib/labels.ts"), "utf8");
it("every refusal reason of the dispatch package has a Persian text", () => {
  const reasons = [...source("refusals.py").matchAll(/^ {4}([A-Z_]+) = "\1"$/gm)].map((m) => m[1] ?? "");
  expect(reasons).toHaveLength(30);
  const own = { ...REASON9, ...REASON9_HERE };
  const shared = ["REQUIRED", "INVALID"]; // field errors of every page: lib/labels.ts
  expect(reasons.filter((r) => !(r in own))).toEqual(shared);
  for (const r of shared) expect(FIELD_ERRORS_FILE).toMatch(new RegExp(`^  ${r}: "[آ-ی]`, "m"));
  for (const r of reasons.filter((x) => !shared.includes(x))) expect(reasonText(r)).toMatch(/[آ-ی]/);
});

it("every value of the enums that these pages show has a Persian name", () => {
  const values = (file: string, cls: string): string[] => {
    const body = new RegExp(`^class ${cls}\\(models\\.TextChoices\\):\\n([\\s\\S]*?)\\n\\n\\n`, "m").exec(source(file))?.[1] ?? "";
    return [...body.matchAll(/^ {4}([A-Z_]+) = "\1"/gm)].map((m) => m[1] ?? "");
  };
  const shown: [string, string, object][] = [
    ["delivery_models.py", "DispatchReturnOrigin", RETURN_ORIGIN],
    ["delivery_models.py", "DispatchReturnState", RETURN_STATE],
    ["delivery_models.py", "DispatchReturnDisposition", DISPOSITION],
    ["delivery_models.py", "CloseoutCause", CLOSE_CAUSE],
    ["stock_models.py", "FgLedgerKind", LEDGER_KIND9],
  ];
  for (const [file, cls, labels] of shown) {
    const found = values(file, cls);
    expect(found.length, cls).toBeGreaterThan(2);
    expect([...found].sort(), cls).toEqual(Object.keys(labels).sort());
  }
  const contract = readFileSync(path.join(DISPATCH, "../../../docs/api/planned/phase-09.yaml"), "utf8");
  for (const v of [...Object.keys(RECEIPT_STATE), ...Object.keys(SHIPMENT_STATE), ...Object.keys(SHIPMENT_WARNING), ...Object.keys(RESOLUTION)]) expect(contract).toMatch(new RegExp(`\\b${v}\\b`));
});

it("every finding of the eligibility check that names a condition of the panel is a known reason", () => {
  for (const c of Object.values(CONDITIONS)) for (const r of c.broken_by) expect(REASON9[r], r).toBeTruthy();
});

// @vitest-environment node
// DEC-152 UAT: pages 30 / 32 showed raw reason codes («FORECAST_LINE_OVERLAP», «TRANSFER_EFFECT_NOT_COMPUTED»).
// Every errors[].code the PHASE_04 / PHASE_05 API can answer has a Persian text: the refusal reasons of the golden
// snapshots (engineering/phase04_refusals.py, planning/refusals.py), the release-check problem codes and the
// literal validation codes of the shared request parsers and the phase04 / phase05 views (read from the source,
// so a new literal code without a label fails here).
import { readdirSync, readFileSync } from "node:fs";

import { fieldErrorLabel } from "./lib/errorLabels";

// read from disk (the vite dev-server fs guard would refuse a ?raw import outside frontend/)
const BACKEND = new URL("../../backend/platform_core/", import.meta.url);
const at = (rel: string) => new URL(rel, BACKEND);

function goldenReasons(file: string): string[] {
  const g = JSON.parse(readFileSync(at(`tests/golden/${file}`), "utf8")) as { refusals: Record<string, unknown> };
  return Object.keys(g.refusals);
}

/** `FieldError(<field>, "CODE")` / `FieldError(field=..., code="CODE")` literals of one python source file. */
function literalCodes(rel: string): string[] {
  const src = readFileSync(at(rel), "utf8");
  const out = new Set<string>();
  for (const m of src.matchAll(/FieldError\(([^()]|\([^()]*\))*?"([A-Z][A-Z0-9_]+)"\s*\)/g)) out.add(m[2] ?? "");
  return [...out];
}

/** `P_X: Final = "CODE"` problem constants of release.py (the N-2 release check). */
function releaseProblems(): string[] {
  const src = readFileSync(at("engineering/release.py"), "utf8");
  return [...src.matchAll(/^[A-Z_]+: Final = "([A-Z][A-Z0-9_]+)"/gm)].map((m) => m[1] ?? "");
}

const viewFiles = (dir: string): string[] => readdirSync(at(`api/${dir}/`)).filter((f) => f.endsWith(".py")).map((f) => `api/${dir}/${f}`);

describe("every error code of the phase04 / phase05 API has a Persian label", () => {
  it("the source scan finds the codes (guards against a silently empty scan)", () => {
    expect(goldenReasons("phase04_refusals.golden.json")).toContain("BOM_TREE_INVALID");
    expect(goldenReasons("phase05_refusals.golden.json")).toEqual(expect.arrayContaining(["FORECAST_LINE_OVERLAP", "TRANSFER_EFFECT_NOT_COMPUTED"]));
    expect(literalCodes("api/phase01/common.py")).toEqual(expect.arrayContaining(["PATTERN_MISMATCH", "OUT_OF_RANGE", "INVALID_TYPE"]));
    expect(releaseProblems()).toContain("NO_APPROVED_BOM");
  });

  it.each([
    ["phase04 refusal reasons", () => goldenReasons("phase04_refusals.golden.json")],
    ["phase05 refusal reasons", () => goldenReasons("phase05_refusals.golden.json")],
    ["release-check problems", releaseProblems],
    [
      "validation codes of the shared parsers and the phase04 / phase05 views",
      () => ["api/phase01/common.py", "api/pagination.py", "api/parsers.py", "api/views.py", "engine/concurrency.py", "engine/idempotency.py", ...viewFiles("phase04"), ...viewFiles("phase05")].flatMap(literalCodes),
    ],
  ])("%s", (_name, codes) => {
    const missing = codes().filter((c) => fieldErrorLabel(c) === null);
    expect(missing).toEqual([]);
  });

  it("the two UAT codes read in Persian", () => {
    expect(fieldErrorLabel("FORECAST_LINE_OVERLAP")).toMatch(/هم‌پوشانی/);
    expect(fieldErrorLabel("TRANSFER_EFFECT_NOT_COMPUTED")).toMatch(/اثر این انتقال/);
    expect(fieldErrorLabel("NOT_A_REAL_CODE")).toBeNull();
  });
});

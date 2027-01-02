// @vitest-environment node
// PHASE_08 / 08.4c: every refusal reason of Quality has a Persian text, and no text of an earlier phase changes.
import { readFileSync } from "node:fs";

import { fieldErrorLabel } from "./lib/errorLabels";
import { FIELD_ERROR_LABELS } from "./lib/labels";
import { REASON_LABELS } from "./lib/labels02";
import { REASON4 } from "./lib/labels04";
import { REASON5 } from "./lib/labels05";
import { REASON6 } from "./lib/labels06";
import { REASON7 } from "./lib/labels07";
import { REASON8, REASON8_AT } from "./lib/labels08";

const golden = JSON.parse(
  readFileSync(new URL("../../backend/platform_core/tests/golden/phase08_refusals.golden.json", import.meta.url), "utf8"),
) as { reasons: Record<string, string> };

describe("the refusal reasons of PHASE_08 read in Persian", () => {
  it("names each reason of the API, and none that does not exist", () => {
    expect(Object.keys(golden.reasons)).toContain("NO_APPROVED_SPEC");
    expect(Object.keys(REASON8).sort()).toEqual([...Object.keys(golden.reasons), "LOT_INSPECTION_REQUIRED"].sort());
    for (const text of Object.values(REASON8)) expect(text).toMatch(/^[^A-Za-z]*[آ-ی][^A-Za-z]*\.$/);
  });

  it("names the refusal of the hold page (page 24)", () => {
    expect(fieldErrorLabel("LOT_INSPECTION_REQUIRED")).toMatch(/بازرسی ثبت‌شده/);
    expect(fieldErrorLabel("LOT_INSPECTION_REQUIRED", "hold")).toBe(REASON8.LOT_INSPECTION_REQUIRED);
  });

  it("explains a count that is refused with the same code", () => {
    expect(fieldErrorLabel("LOT_INSPECTION_REQUIRED", "count")).toMatch(/^شمارش تأیید نشد/);
    for (const text of Object.values(REASON8_AT)) expect(text).toMatch(/^[^A-Za-z]*[آ-ی][^A-Za-z]*\.$/);
  });

  it("changes no text of an earlier phase", () => {
    const earlier: Record<string, string> = { ...REASON7, ...REASON6, ...REASON5, ...REASON4, ...REASON_LABELS, ...FIELD_ERROR_LABELS };
    expect(Object.keys(earlier).filter((code) => code in REASON8)).toContain("STATE_NOT_ALLOWED");
    expect(Object.keys(earlier).filter((code) => fieldErrorLabel(code) !== earlier[code])).toEqual([]);
  });
});

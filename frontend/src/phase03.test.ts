// Unit tests of the PHASE_03 (03.5) helpers and response guards. Values are synthetic.
import { DIE_CODE14, g3 } from "./api/phase03";
import { countText, mmToCm } from "./lib/p3format";

describe("mmToCm (exact decimal shift)", () => {
  it.each([
    ["1234", "123.4"],
    ["5", "0.5"],
    ["10", "1"],
    ["0.5", "0.05"],
    ["120.25", "12.025"],
    ["007", "0.7"],
  ])("%s mm -> %s cm", (mm, cm) => {
    expect(mmToCm(mm)).toBe(cm);
  });
  it("keeps null and non-numeric text unchanged", () => {
    expect(mmToCm(null)).toBeNull();
    expect(mmToCm("abc")).toBe("abc");
  });
});

describe("countText (no made-up numbers)", () => {
  it("shows loading, failure and null honestly", () => {
    expect(countText(undefined)).toBe("…");
    expect(countText(null)).toBe("—");
    expect(countText(5, true)).toBe("—");
  });
  it("renders Persian digits", () => {
    expect(countText(12)).toBe("۱۲");
    expect(countText(0)).toBe("۰");
  });
});

describe("14-digit die code guard", () => {
  const die = { die_id: "d", die_name: "تیغه آزمایشی", material: "STEEL", status: "ACTIVE", code_status: "CONFIRMED", row_version: 1 };
  it("accepts a 14-digit string with leading zeros and null", () => {
    expect(DIE_CODE14.test("00012345678901")).toBe(true);
    expect(g3.die({ ...die, die_code: "00012345678901" })).toBe(true);
    expect(g3.die({ ...die, die_code: null })).toBe(true);
  });
  it("rejects a numeric or wrong-length code", () => {
    expect(g3.die({ ...die, die_code: 12345678901234 })).toBe(false);
    expect(g3.die({ ...die, die_code: "1234567890123" })).toBe(false);
    expect(g3.dieCode({ die_code_id: "c", code: "123456789012345", status: "RESERVED", row_version: 1 })).toBe(false);
  });
  it("die-code issue needs a valid code and a warnings list", () => {
    const code = { die_code_id: "c", code: "00000000000001", status: "RESERVED", row_version: 1 };
    expect(g3.dieCodeIssue({ die_code: code, warnings: [] })).toBe(true);
    expect(g3.dieCodeIssue({ die_code: code })).toBe(false);
  });
});

describe("technical package guard", () => {
  it("requires the release lock (DEC-063)", () => {
    const p = { technical_package_id: "p", package_no: "TP-1", status: "DRAFT", items: [], row_version: 1 };
    expect(g3.pkg({ ...p, release_lock: { locked: true, decision_id: "DEC-063", message_fa: "قفل" } })).toBe(true);
    expect(g3.pkg(p)).toBe(false);
  });
});

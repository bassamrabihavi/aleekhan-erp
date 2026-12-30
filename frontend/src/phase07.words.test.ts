// @vitest-environment node
// Words of the PHASE_07 pages (REV-1965): one word for the supervisor who takes over, and «موقت» only for what the register
// still holds as PROVISIONAL.
import { describe, expect, it } from "vitest";

import { DECISION7, REASON7 } from "./lib/labels07";

const sources = import.meta.glob<string>(["./pages/ShiftSupervisorPage.tsx", "./pages/supervisor*.tsx", "./pages/OperatorTerminalPage.tsx", "./pages/ProductionLinesPage.tsx", "./pages/HallBoardPage.tsx", "./pages/phase07Shared.tsx", "./lib/labels07.ts", "./lib/queries07.ts", "./api/phase07.ts"], { query: "?raw", import: "default", eager: true });

describe("words of the shop floor", () => {
  it("the other supervisor is «جایگزین» everywhere", () => {
    expect(Object.keys(sources)).toHaveLength(11);
    expect(Object.entries(sources).filter(([, s]) => s.includes("جانشین")).map(([f]) => f)).toEqual([]);
    for (const r of ["NO_HANDOVER_WAITS", "SUPERVISOR_IS_MANAGER", "SUPERVISOR_RULE_NOT_APPROVED"]) expect(REASON7[r]).toContain("جایگزین");
  });

  it("no page calls a rule «موقت»; each rule that can be switched off has a topic of its own", () => {
    expect(Object.entries(sources).filter(([, s]) => s.includes("موقت")).map(([f]) => f)).toEqual([]);
    for (const part of ["خط دیگر", "سرپرست غایب", "باطل کردن توقف"]) expect(DECISION7["DEC-068"]).toContain(part);
    expect(DECISION7["DEC-158"]).toContain("برگرداندن شمارش");
    expect(DECISION7["DEC-159"]).toContain("ثبت دیرهنگام");
  });
});

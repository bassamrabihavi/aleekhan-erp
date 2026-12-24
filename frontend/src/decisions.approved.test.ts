// @vitest-environment node
// PHASE_06 / 06.8 rework 1 (REV-1100): the employer approved every PROVISIONAL item on 2026-12-24 08:23 UTC. No UI
// source may still call one of those decisions «موقت» (provisional), and none may call it not approved or closed
// unless the clause names the part that is still open («بخش باز»). The open parts stay visible: the FastTrack limit
// and freeze period of DEC-014 keep the approval closed. Decision states are read (read-only) from the same register
// as the backend contract tests, control/decisions/DECISION_LOG.csv (the last row of a decision wins); the contract
// must carry no `x-aleekhan-provisional-by` marker any more.
import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { CLOSED5 } from "./api/phase05";

/** The items of the employer's final approval (DECISION_LOG.md, 2026-12-24 08:23 UTC). */
const APPROVED_20261224_0823 = [
  "DEC-014", "DEC-034", "DEC-081", "DEC-082", "DEC-087", "DEC-088", "DEC-090",
  "DEC-091", "DEC-092", "DEC-093", "DEC-121", "DEC-123", "DEC-135", "DEC-149",
];

function registerStatus(): Record<string, string> {
  const csv = readFileSync(new URL("../../control/decisions/DECISION_LOG.csv", import.meta.url), "utf8");
  const out: Record<string, string> = {};
  for (const line of csv.split("\n").slice(1)) {
    const m = /^(DEC-[0-9]{3}),([A-Z_]+),/.exec(line);
    if (m?.[1] && m[2]) out[m[1]] = m[2];
  }
  return out;
}

const sources = import.meta.glob<string>(["./pages/*.tsx", "./lib/*.ts", "./api/*.ts", "./components/*.tsx"], { query: "?raw", import: "default", eager: true });

describe("decisions approved on 2026-12-24 08:23 UTC", () => {
  it("are APPROVED in the decision register", () => {
    const status = registerStatus();
    for (const d of APPROVED_20261224_0823) expect(status[d], d).toBe("APPROVED");
  });

  it("are never called provisional, not approved or closed in a UI source (except a named open part)", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(30);
    const bad: string[] = [];
    for (const [file, src] of Object.entries(sources)) {
      for (const d of APPROVED_20261224_0823) {
        for (const m of src.matchAll(new RegExp(`${d}[^.؛\\n"'\`]{0,24}(موقت|تصویب[‌ ]?نشده|بسته است)`, "g"))) {
          const before = src.slice(Math.max(0, m.index - 12), m.index);
          if (m[1] !== "موقت" && before.includes("بخش باز")) continue; // the open part of an approved decision
          bad.push(`${file}: ${m[0]}`);
        }
      }
    }
    expect(bad).toEqual([]);
  });

  it("keep the DEC-014 open part visible: FastTrack approval closed until the limit and freeze period are given", () => {
    expect(CLOSED5.fasttrackApprove.decision).toBe("DEC-014");
    expect(CLOSED5.fasttrackApprove.reason).toContain("سقف");
    expect(CLOSED5.fasttrackApprove.reason).toContain("فریز");
    expect(CLOSED5.fasttrackApprove.reason).toContain("بسته");
  });

  it("the contract names no decision with x-aleekhan-provisional-by", () => {
    const contract = readFileSync(new URL("../../docs/api/openapi-draft.yaml", import.meta.url), "utf8");
    expect(contract).not.toMatch(/^\s+x-aleekhan-provisional-by:/m);
  });
});

// @vitest-environment node
// PHASE_06 / 06.8 UI wiring: the one gating table of the UI (api/phase06 DECISIONS6 / OPERATION_GATES6 / WITHHELD6)
// pinned against the contract docs/api/openapi-draft.yaml (0.22.0-draft): every operation's `x-aleekhan-blocked-by`
// and `x-aleekhan-decided-by` markers and the `implemented_phase06` conventions. A page can therefore not show a
// gate as closed that the backend opened (or the reverse) without this test failing. The page sources are scanned so
// no Persian text calls an APPROVED decision provisional or not approved.
import { readFileSync } from "node:fs";

import { DECIDED6, DECISIONS6, gateOpen, GATED6, OPERATION_GATES6, PERM6, WITHHELD6, withheldReason } from "./api/phase06";

interface Op {
  path: string;
  blocked: string[];
  decided: string[];
  permission: string | null;
}

/** The operations of the contract with their decision markers (a line scan of the YAML: `paths` methods are at four
 * spaces, their keys at six, list items at six with a dash). */
function contractOps(text: string): Record<string, Op> {
  const ops: Record<string, Op> = {};
  let path = "";
  let cur: { id: string | null; blocked: string[]; decided: string[]; permission: string | null } | null = null;
  let list: string[] | null = null;
  const flush = () => {
    if (cur?.id) ops[cur.id] = { path, blocked: cur.blocked, decided: cur.decided, permission: cur.permission };
  };
  for (const line of text.split("\n")) {
    const p = /^ {2}(\/\S*):\s*$/.exec(line);
    if (p) {
      flush();
      cur = null;
      path = p[1] ?? "";
      continue;
    }
    if (/^ {4}(get|post|put|patch|delete):\s*$/.test(line)) {
      flush();
      cur = { id: null, blocked: [], decided: [], permission: null };
      list = null;
      continue;
    }
    if (!cur) continue;
    if (/^\S/.test(line) || /^ {1,3}\S/.test(line)) {
      flush();
      cur = null;
      continue;
    }
    const item = /^ {6}- (DEC-\d{3})\s*$/.exec(line);
    if (item && list) {
      list.push(item[1] ?? "");
      continue;
    }
    list = null;
    const id = /^ {6}operationId: (\S+)\s*$/.exec(line);
    if (id) cur.id = id[1] ?? null;
    const perm = /^ {6}x-aleekhan-permission: (\S+)\s*$/.exec(line);
    if (perm) cur.permission = perm[1] ?? null;
    if (/^ {6}x-aleekhan-blocked-by:\s*$/.test(line)) list = cur.blocked;
    if (/^ {6}x-aleekhan-decided-by:\s*$/.test(line)) list = cur.decided;
  }
  flush();
  return ops;
}

/** One `operation: [DEC-…]` map of the `implemented_phase06` conventions (four-space keys, six-space items). */
function conventionMap(text: string, key: string): Record<string, string[]> {
  const start = text.indexOf("  implemented_phase06:");
  const at = text.indexOf(`\n    ${key}:`, start);
  if (start < 0 || at < 0) throw new Error(`implemented_phase06.${key} not found`);
  const out: Record<string, string[]> = {};
  let op: string | null = null;
  for (const line of text.slice(at + 1).split("\n").slice(1)) {
    const k = /^ {6}(\w+):\s*(\{\})?\s*$/.exec(line);
    const v = /^ {6}- (DEC-\d{3})\s*$/.exec(line);
    if (k) {
      op = k[1] ?? null;
      if (op) out[op] = [];
    } else if (v && op) {
      out[op]?.push(v[1] ?? "");
    } else {
      break;
    }
  }
  return out;
}

// read from disk (the vite dev-server fs guard would refuse a ?raw import outside frontend/)
const contract = readFileSync(new URL("../../docs/api/openapi-draft.yaml", import.meta.url), "utf8");
const ops = contractOps(contract);
const sorted = (xs: readonly string[]) => [...xs].sort();
// 06.8 final wiring: the contract names every gate decision of every operation, the PLANNED startRequirementRun
// included (DEC-015 / DEC-017 / DEC-106 in its x-aleekhan-decided-by), so no backend-only decision is left
const BACKEND_ONLY: Readonly<Record<string, readonly string[]>> = {};
// the PLANNED operation with a rule gate (not routed: the implemented_phase06 conventions do not list it)
const PLANNED_GATED = new Set(["startRequirementRun"]);
// reverseEntry is an engine use case without a route (no contract operation)
const ENGINE_ONLY = new Set(["reverseEntry"]);

describe("PHASE_06 gating table vs contract 0.22.0-draft", () => {
  it("reads the contract version the table was wired to", () => {
    expect(contract).toMatch(/\n {2}version: 0\.22\.0-draft\n/);
    expect(Object.keys(ops).length).toBeGreaterThan(100);
  });

  it("every gated operation exists in the contract (except the engine-only reversal)", () => {
    for (const op of Object.keys(OPERATION_GATES6)) {
      if (ENGINE_ONLY.has(op)) expect(ops[op], op).toBeUndefined();
      else expect(ops[op], op).toBeDefined();
    }
  });

  it("the closed gates equal the contract's x-aleekhan-blocked-by of every operation", () => {
    for (const [op, o] of Object.entries(ops)) {
      if (o.blocked.length === 0) continue;
      expect(OPERATION_GATES6[op], `${op} has blocked-by in the contract but no UI gate`).toBeDefined();
    }
    for (const op of Object.keys(OPERATION_GATES6)) {
      if (ENGINE_ONLY.has(op)) continue;
      const want = sorted([...(ops[op]?.blocked ?? []), ...(BACKEND_ONLY[op] ?? [])]);
      expect(sorted(GATED6[op] ?? []), op).toEqual(want);
      expect(gateOpen(op), op).toBe(want.length === 0);
    }
  });

  it("the open decisions equal the contract's x-aleekhan-decided-by (without the DEC-094 matrix)", () => {
    for (const op of Object.keys(OPERATION_GATES6)) {
      if (ENGINE_ONLY.has(op)) continue;
      const want = sorted((ops[op]?.decided ?? []).filter((d) => d !== "DEC-094"));
      expect(sorted(DECIDED6[op] ?? []), op).toEqual(want);
    }
  });

  it("matches implemented_phase06 blocked_by_decisions / decided_operations / provisional_operations", () => {
    const blocked = conventionMap(contract, "blocked_by_decisions");
    const decided = conventionMap(contract, "decided_operations");
    expect(contract).toMatch(/\n {4}provisional_operations: \{\}\n/);
    // the conventions list routed operations only (startRequirementRun is PLANNED)
    const routedClosed = Object.fromEntries(Object.entries(GATED6).filter(([op]) => !PLANNED_GATED.has(op)).map(([op, ds]) => [op, sorted(ds)]));
    expect(contract).toMatch(/\n {4}blocked_by_decisions: \{\}\n/);
    expect(Object.fromEntries(Object.entries(blocked).map(([op, ds]) => [op, sorted(ds)]))).toEqual(routedClosed);
    const routedOpen = Object.fromEntries(Object.entries(DECIDED6).filter(([op]) => !ENGINE_ONLY.has(op) && !PLANNED_GATED.has(op)).map(([op, ds]) => [op, sorted(ds)]));
    expect(Object.fromEntries(Object.entries(decided).map(([op, ds]) => [op, sorted(ds)]))).toEqual(routedOpen);
  });

  it("an APPROVED decision never closes a gate and an OPEN one never opens it", () => {
    const p6 = Object.entries(ops).filter(([op, o]) => op in OPERATION_GATES6 || /^\/(warehouse|supply|qa)\//.test(o.path) || o.decided.includes("DEC-094"));
    expect(p6.length).toBeGreaterThan(40);
    for (const [op, o] of p6) {
      for (const d of o.blocked) expect(DECISIONS6[d]?.state, `${op}: ${d}`).toBe("OPEN");
      for (const d of o.decided.filter((x) => x !== "DEC-094")) expect(DECISIONS6[d]?.state, `${op}: ${d}`).toBe("APPROVED");
    }
    expect(Object.entries(DECISIONS6).filter(([, v]) => v.state === "APPROVED").map(([d]) => d).sort()).toEqual(["DEC-015", "DEC-016", "DEC-017", "DEC-095", "DEC-096", "DEC-097", "DEC-098", "DEC-101", "DEC-106"]);
    expect(Object.values(DECISIONS6).filter((v) => v.state === "OPEN")).toEqual([]);
  });

  it("opens exactly what the employer approved (06.8 final wiring): every PHASE_06 gate", () => {
    for (const op of Object.keys(OPERATION_GATES6)) expect(gateOpen(op), op).toBe(true);
    expect(GATED6).toEqual({});
    expect(DECIDED6.postMaterialReceipt).toEqual(["DEC-015", "DEC-017"]);
    expect(sorted(DECIDED6.reserveSeparation ?? [])).toEqual(["DEC-015", "DEC-017", "DEC-096", "DEC-097"]);
    expect(DECIDED6.setLotGrade).toEqual(["DEC-096"]);
    expect(DECIDED6.closeGapCase).toEqual(["DEC-098"]);
    expect(DECIDED6.cancelGapCase).toEqual(["DEC-098"]);
    expect(sorted(DECIDED6.allocateGapReceipt ?? [])).toEqual(["DEC-096", "DEC-098"]); // 06.8 GAP allocation
    expect(ops.allocateGapReceipt?.permission).toBe(PERM6.receiptPost);
    expect(ops.listGapReceiptCandidates?.permission).toBe(PERM6.receiptPost);
    expect(DECIDED6.listRawCells).toEqual(["DEC-101"]);
    expect(DECIDED6.startRequirementRun).toEqual(["DEC-015", "DEC-017", "DEC-106"]);
  });

  it("WITHHELD6 = migration 0061 STILL_WITHHELD, less the hold release that matrix v8.0 grants to the quality manager", () => {
    expect(Object.keys(WITHHELD6).sort()).toEqual([PERM6.requirementRun]);
    const perms = /\n {4}permissions: '([\s\S]*?)'\n/.exec(contract.slice(contract.indexOf("  implemented_phase06:")))?.[1]?.replace(/\s+/g, " ") ?? "";
    expect(perms).toContain("Matrix v6.1");
    expect(perms).toContain("warehouse.issue.post (warehouse_officer, warehouse_manager)");
    expect(perms).toContain("warehouse.opening.post (owner_admin, warehouse_manager)");
    expect(perms).toContain("Matrix v6.2");
    expect(perms).toContain("warehouse.receipt.post (warehouse_officer, warehouse_manager)");
    for (const p of Object.keys(WITHHELD6)) expect(perms, p).toContain(p);
    expect(perms).toMatch(/qa\.material_hold\.release \(DEC-143/);
    // the granted ones are not withheld, and their operations name them as their permission
    for (const p of [PERM6.issuePost, PERM6.openingPost, PERM6.receiptPost]) expect(withheldReason(p)).toBeNull();
    expect(ops.postMaterialReceipt?.permission).toBe(PERM6.receiptPost);
    expect(ops.issueSeparation?.permission).toBe(PERM6.issuePost);
    expect(ops.postMaterialReturn?.permission).toBe(PERM6.issuePost);
    expect(ops.postOpeningBalance?.permission).toBe(PERM6.openingPost);
    // granted since matrix v8.0 (0803, DEC-143); the contract text above still says withheld until the integration
    expect(withheldReason(PERM6.holdRelease)).toBeNull();
    expect(withheldReason(PERM6.requirementRun)).toBe("این کار هنوز به هیچ نقشی واگذار نشده است.");
    expect(ops.startRequirementRun?.permission).toBe(PERM6.requirementRun);
  });
});

describe("no page text contradicts the gating table", () => {
  const pages = import.meta.glob<string>(["./pages/*.tsx", "./lib/labels06.ts", "./components/ActionError.tsx"], { query: "?raw", import: "default", eager: true });
  it("an APPROVED decision is never called provisional / not approved / closed in a PHASE_06 page", () => {
    expect(Object.keys(pages).length).toBeGreaterThan(10);
    const approved = Object.entries(DECISIONS6).filter(([, v]) => v.state === "APPROVED").map(([d]) => d);
    const bad: string[] = [];
    for (const [file, src] of Object.entries(pages)) {
      for (const d of approved) {
        // the decision id followed (within one clause) by «موقت», «تصویب‌نشده / تصویب نشده» or «بسته است»
        const re = new RegExp(`${d}[^.؛\\n"'\`]{0,24}(موقت|تصویب[‌ ]?نشده|بسته است)`, "g");
        for (const m of src.matchAll(re)) bad.push(`${file}: ${m[0]}`);
      }
    }
    expect(bad).toEqual([]);
  });
});

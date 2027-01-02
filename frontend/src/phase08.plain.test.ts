// PHASE_08 pages speak plain Persian: no decision number and no permission name in a text that a person of the factory can
// see. Read from the sources, comments left out, because most of these texts only show for some role or refusal.
const pages = import.meta.glob<string>(["./pages/{MaterialQaPage,lotInspection,NonconformityPage,ncrCase,caseForm,permitParts,evidenceUpload}.tsx", "./pages/{ProductQc,qc,quality}*.tsx", "./lib/caseFlow.ts"], { query: "?raw", import: "default", eager: true });
const code = (s: string): string => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|\s)\/\/\s.*$/gm, "");

describe("texts of the PHASE_08 pages", () => {
  it("reads the pages", () => { expect(Object.keys(pages).length).toBeGreaterThanOrEqual(11); });
  it.each(Object.keys(pages))("%s names no decision and no permission", (f) => {
    const s = code(pages[f] ?? "");
    expect(s.match(/(DEC|REV)-\d+/g)).toBeNull();
    // permissions are used through PERM6 / PERM7 / PERM8 only, and never handed to a component that prints them
    expect(s.match(/\b(quality|qa|warehouse|material|maintenance)\.[a-z_]+\.[a-z_]+\b/g)).toBeNull();
    expect(s).not.toMatch(/<(WithheldAction|GateNote)\b/);
    for (const tag of s.match(/<(ActionError|ReasonDialog|SnapshotFreshness)\b(?:=>|[^>])*>/g) ?? []) expect(tag).toMatch(/\bplain\b/);
  });
});

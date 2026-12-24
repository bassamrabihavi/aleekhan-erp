// The one Node API the contract pin test (src/phase06.gating.test.ts, @vitest-environment node) uses. The browser
// program does not load @types/node (tsconfig "types"), so only this signature is declared.
declare module "node:fs" {
  export function readFileSync(path: URL, encoding: "utf8"): string;
}

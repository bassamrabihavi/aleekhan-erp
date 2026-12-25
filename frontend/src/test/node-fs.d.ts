// The Node APIs the source-reading tests (src/phase06.gating.test.ts contract pin, src/errorLabels.phase0405.test.ts
// backend code scan) use. The browser program does not load @types/node (tsconfig "types"), so only these
// signatures are declared.
declare module "node:fs" {
  export function readFileSync(path: URL, encoding: "utf8"): string;
  export function readdirSync(path: URL): string[];
}

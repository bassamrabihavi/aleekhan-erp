// Rial arithmetic for DISPLAY only, on decimal text with BigInt (never a JS float): grouping, the sum of the known
// lines of one cost component and its share per unit. The figures of record are the server's.
import type { CostComponent, Estimate, EstimateLine } from "../api/phase10";
import { COMPONENTS } from "../api/phase10";
import { toFaDigits } from "./format";
import { toLatinDigits } from "./jalali";

const SCALE = 10_000n; // the API has at most 4 decimals
const DECIMAL = /^(-?)(\d+)(?:\.(\d{1,4}))?$/;

/** "12.5" -> 125000n (scaled by 10^4); null when it is not a money text. */
export function scaled(text: string): bigint | null {
  const m = DECIMAL.exec(text);
  if (!m) return null;
  const v = BigInt(m[2] ?? "0") * SCALE + BigInt((m[3] ?? "").padEnd(4, "0") || "0");
  return m[1] ? -v : v;
}

function group(int: string): string {
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, "٬");
}

/** "1163000.5000" -> "۱٬۱۶۳٬۰۰۰٫۵" (all given decimals, trailing zeros dropped); not a number -> the text itself. */
export function faNumber(text: string): string {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text);
  if (!m) return text;
  const frac = (m[3] ?? "").replace(/0+$/, "");
  return toFaDigits(`${m[1] ? "−" : ""}${group(m[2] ?? "0")}${frac ? `٫${frac}` : ""}`);
}

/** Rial -> toman: the decimal point moves one digit to the left. Text only, so nothing is rounded; null = not a number. */
export function tomanOf(rialText: string): string | null {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(rialText);
  if (!m) return null;
  const int = (m[2] ?? "0").padStart(2, "0");
  return `${m[1] ?? ""}${int.slice(0, -1).replace(/^0+(?=\d)/, "")}.${int.slice(-1)}${m[3] ?? ""}`;
}

/** Money with its unit; never without «ریال». */
export function rial(text: string): string {
  return `${faNumber(text)} ریال`;
}

/** value / quantity, rounded half-up to a whole rial; `exact` = nothing was rounded away. */
export function perUnit(total: bigint, quantity: string): { text: string; exact: boolean } | null {
  if (!/^[1-9]\d*$/.test(quantity)) return null;
  const den = BigInt(quantity) * SCALE;
  const neg = total < 0n;
  const abs = neg ? -total : total;
  const q = (abs * 2n + den) / (den * 2n);
  return { text: `${neg && q > 0n ? "-" : ""}${q.toString()}`, exact: q * den === abs };
}

export interface ComponentRow {
  component: CostComponent;
  lines: EstimateLine[];
  /** Per unit, only when EVERY line of the component has an amount; null otherwise. */
  unit: { text: string; exact: boolean } | null;
  /** The named reasons of the lines without an amount, each once. */
  problems: string[];
  missing: number;
}

/** One row per cost component of the contract, in its order. A component with one missing input has NO amount: a
 * partial sum is not shown as the cost of the component. */
export function componentRows(e: Pick<Estimate, "quantity" | "lines">): ComponentRow[] {
  return COMPONENTS.map((component) => {
    const lines = (e.lines ?? []).filter((l) => l.component === component);
    const bad = lines.filter((l) => l.amount_rial === null);
    let sum: bigint | null = 0n;
    for (const l of lines) {
      const v = l.amount_rial === null ? null : scaled(l.amount_rial);
      sum = sum === null || v === null ? null : sum + v;
    }
    return {
      component,
      lines,
      unit: lines.length > 0 && sum !== null ? perUnit(sum, e.quantity) : null,
      problems: [...new Set(bad.map((l) => l.problem ?? "UNKNOWN"))],
      missing: bad.length,
    };
  });
}

/** The distinct problems of an estimate with the number of lines each one stops. */
export function problemCounts(lines: readonly EstimateLine[] | undefined): [string, number][] {
  const m = new Map<string, number>();
  for (const l of lines ?? []) if (l.problem) m.set(l.problem, (m.get(l.problem) ?? 0) + 1);
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
}

/** Typed money / quantity -> the text the API takes: Latin digits, no separators; null when it is not valid. */
export function moneyInput(typed: string): string | null {
  const t = toLatinDigits(typed).replace(/[\s,٬،]/g, "").replace(/٫/g, ".");
  return /^(0|[1-9]\d{0,17})(\.\d{1,4})?$/.test(t) ? t : null;
}
export function quantityInput(typed: string): string | null {
  const t = toLatinDigits(typed).replace(/[\s,٬،]/g, "");
  return /^([1-9]\d{0,6}|10000000)$/.test(t) ? t : null;
}

/** Same technical basis = same style, BOM and OPC revision. */
export const basisKey = (e: Pick<Estimate, "style_revision_id" | "bom_revision_id" | "opc_revision_id">): string => `${e.style_revision_id}|${e.bom_revision_id}|${e.opc_revision_id}`;

/** Newest first: the API gives lists in id order (random), so the page orders them by date, then number. */
export function newestFirst(list: readonly Estimate[]): Estimate[] {
  return [...list].sort((a, b) => b.as_of.localeCompare(a.as_of) || b.estimate_no.localeCompare(a.estimate_no));
}

/** The comparison: for the basis of `selected`, the newest estimate of every quantity somebody asked for, by quantity.
 * Nothing between two quantities is estimated. */
export function comparison(list: readonly Estimate[], selected: Estimate): Estimate[] {
  const by = new Map<string, Estimate>();
  for (const e of newestFirst(list)) {
    if (basisKey(e) === basisKey(selected) && e.status !== "SUPERSEDED" && !by.has(e.quantity)) by.set(e.quantity, e);
  }
  if (basisKey(selected) !== "") by.set(selected.quantity, selected);
  return [...by.values()].sort((a, b) => Number(a.quantity) - Number(b.quantity));
}

/** Bar height in % of the highest known unit cost (display only); null = no figure, no bar. */
export function barShare(value: string | null | undefined, all: readonly (string | null | undefined)[]): number | null {
  const v = value ? scaled(value) : null;
  if (v === null || v < 0n) return null;
  let max = 0n;
  for (const x of all) {
    const s = x ? scaled(x) : null;
    if (s !== null && s > max) max = s;
  }
  return max === 0n ? 0 : Number((v * 1000n) / max) / 10;
}

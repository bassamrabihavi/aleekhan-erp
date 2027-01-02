// The split of a counted quantity (08.5, DEC-150: good, rework, held, scrap) as page 25 types it and as the API takes it. The
// server checks every line again.
import type { DefectCode, DeviationPermit, DispositionKind } from "../api/phase08";
import { toFaDigits } from "./format";
import { whole } from "./labels08qa";

export const pieces = (n: number): string => `${toFaDigits(n)} عدد`;

export interface Part { qty: string; permit: string; defect: string }
export type Split = Readonly<Record<string, Part>>;
export interface SplitLine { kind: DispositionKind; quantity: number; grade_id?: string; deviation_permit_id?: string; defect_id?: string; label: string }
export const NONE: Part = { qty: "", permit: "", defect: "" };
/** Key of the good pieces of a gate in the middle, which gives no grade. */
export const GOOD = "GOOD";
export const WASTE: readonly (readonly [Exclude<DispositionKind, "RELEASED">, string])[] = [["REWORK", "بازکاری"], ["HOLD", "نگه‌داری"], ["SCRAP", "ضایعات"]];

export interface SplitRules {
  /** The grades the standard of the inspection names, the highest first; null: a gate in the middle, no grade. */
  grades: readonly { grade_id: string; code: string }[] | null;
  /** Why nothing may be released now (a critical defect, no standard); null = it may. */
  noGood: string | null;
  hold: boolean;
  isLower: (gradeId: string) => boolean;
  permits: readonly DeviationPermit[];
  defects: readonly DefectCode[];
  /** Lists that did not come: then an empty one says so, not «there is none». */
  unread?: { permits?: boolean; defects?: boolean };
}

/** The rows with a number, as lines of the request; null while one of them cannot be sent. */
export function splitLines(split: Split, r: SplitRules): SplitLine[] | null {
  const out: SplitLine[] = [];
  for (const [key, p] of Object.entries(split)) {
    if (!p.qty.trim()) continue;
    const n = whole(p.qty);
    if (n === null) return null;
    const waste = WASTE.find(([k]) => k === key);
    if (waste) {
      out.push({ kind: waste[0], quantity: n, label: waste[1], ...(p.defect ? { defect_id: p.defect } : {}) });
      continue;
    }
    if (r.noGood !== null) return null;
    if (key === GOOD) {
      out.push({ kind: "RELEASED", quantity: n, label: "سالم" });
      continue;
    }
    if (r.isLower(key) && !p.permit) return null;
    out.push({ kind: "RELEASED", quantity: n, grade_id: key, label: `گرید ${r.grades?.find((g) => g.grade_id === key)?.code ?? ""}`, ...(p.permit ? { deviation_permit_id: p.permit } : {}) });
  }
  return out;
}
export const splitSum = (split: Split): number => Object.values(split).reduce((a, p) => a + (whole(p.qty) ?? 0), 0);

/** A line without its kind and without our name for it: how the API calls the kind depends on the operation. */
export const lineBody = (l: SplitLine): Record<string, unknown> => Object.fromEntries(Object.entries(l).filter(([k]) => k !== "label" && k !== "kind"));

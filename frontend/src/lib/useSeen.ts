import { useState } from "react";

import { toFaDigits } from "./format";

/** The record as the person saw it when the dialog opened (REV-1056). The write carries THAT version. When a newer one
 * arrives, by the usual refresh or after a 412, the dialog shows the difference and asks to look before it goes on. */
export function useSeen<T extends { row_version: number }>(now: T | null | undefined) {
  const [seen, setSeen] = useState<T | null>(now ?? null);
  return { seen, changed: !!now && !!seen && now.row_version !== seen.row_version, look: () => { setSeen(now ?? null); } };
}
export interface Changed {
  /** What is different, or nothing when the server only says «newer». */
  lines: (string | null)[];
  look: () => void;
}
/** «before ← after» of one figure, or null when it is the same. */
export const moved = (label: string, before: string | number | null | undefined, after: string | number | null | undefined): string | null =>
  before === after ? null : `${label}: قبلاً ${toFaDigits(before ?? "—")}، حالا ${toFaDigits(after ?? "—")}`;

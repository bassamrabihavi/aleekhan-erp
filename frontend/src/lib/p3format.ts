// PHASE_03 display helpers (no React): server counts, mm -> cm text, CSV export of on-screen rows.
import { toFaDigits } from "./format";

/** A count from the server, or an honest state while it loads / failed (never a made-up number). */
export function countText(n: number | null | undefined, failed = false): string {
  if (failed) return "—";
  if (n === undefined) return "…";
  if (n === null) return "—";
  return toFaDigits(n);
}

/** mm text -> cm text (exact decimal shift, no float rounding). */
export function mmToCm(mm: string | null): string | null {
  if (mm === null || !/^[0-9]+(\.[0-9]+)?$/.test(mm)) return mm;
  const [i = "0", f = ""] = mm.split(".");
  const digits = (i + f).replace(/^0+(?=\d)/, "");
  const scale = f.length + 1;
  const padded = digits.padStart(scale + 1, "0");
  const whole = padded.slice(0, padded.length - scale).replace(/^0+(?=\d)/, "");
  const frac = padded.slice(padded.length - scale).replace(/0+$/, "");
  return frac ? `${whole}.${frac}` : whole;
}

const cell = (v: string) => (/[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

/** Download the given rows as CSV (codes stay text: a 14-digit code keeps its leading zeros). */
export function downloadCsv(name: string, head: string[], rows: string[][]): void {
  const text = "﻿" + [head, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name.replace(/[\\/:*?"<>|]/g, "_");
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

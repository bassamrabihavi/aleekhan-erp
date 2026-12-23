// The period of a metric query (page 35), in Tehran calendar days.
import { isoToJalali, jalaliMonthLength, toGregorian } from "./jalali";

export type Span = "day" | "week" | "month";
const iso = (d: Date): string => d.toISOString().slice(0, 10);

/** The period of a toggle that contains `day` (Tehran calendar day): the day, the week from Saturday, the Jalali month. */
export function periodOf(span: Span, day: string): { from: string; to: string } {
  const d = new Date(`${day}T00:00:00Z`);
  if (span === "day") return { from: day, to: day };
  if (span === "week") {
    const from = new Date(d.getTime() - ((d.getUTCDay() + 1) % 7) * 86_400_000);
    return { from: iso(from), to: iso(new Date(from.getTime() + 6 * 86_400_000)) };
  }
  const j = isoToJalali(day) ?? [1, 1, 1];
  const at = (n: number): string => {
    const [y, m, dd] = toGregorian(j[0], j[1], n);
    return `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
  };
  return { from: at(1), to: at(jalaliMonthLength(j[0], j[1])) };
}

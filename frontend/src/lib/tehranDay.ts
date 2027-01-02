// A day of the factory as a moment: Asia/Tehran has one offset all year (+03:30, no summer time since 2022).
const at = (iso: string, time: string): string => new Date(`${iso}T${time}+03:30`).toISOString().replace(".000Z", "Z");
export const dayStart = (iso: string): string => at(iso, "00:00:00");
/** The last second of the day: «until» a date means that whole day. */
export const dayEnd = (iso: string): string => at(iso, "23:59:59");
/** The day in Tehran of a stored moment, as an ISO date. */
export function dayOf(moment: string | null | undefined): string | null {
  if (!moment) return null;
  return new Date(Date.parse(moment) + 3.5 * 3_600_000).toISOString().slice(0, 10);
}

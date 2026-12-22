// Shared PHASE_05 queries and plain helpers (kept out of the component files for react-refresh).
import { useQuery } from "@tanstack/react-query";

import { g5, get5, K5, PERM5, type LineInstance } from "../api/phase05";
import { useAuth } from "../auth/context";
import { toFaDigits } from "./format";
import { fetchAllOptions } from "./paging";

/** All production lines the caller may see (line supervisor: its own line only). */
export function useLines(enabled = true) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K5.resources, "lines"],
    enabled: enabled && can(PERM5.lineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/resources/lines", g5.linePage, p, signal)).data, 5),
    staleTime: 60_000,
  });
}

export function lineName(lines: readonly LineInstance[] | undefined, id: string | null | undefined): string {
  if (!id) return "بدون خط";
  const l = lines?.find((x) => x.line_id === id);
  return l ? l.title_fa : `خط ${id.slice(0, 8)}`;
}

/** A count in Persian digits, «—» when unknown. */
export function n(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : toFaDigits(v);
}

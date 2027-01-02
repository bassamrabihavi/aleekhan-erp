// Shared PHASE_06 queries (kept out of the component files for react-refresh): the stale banner (WH-01), the
// warehouse locations and the material names of the caller's permissions.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g4, get4, PERM4, type MaterialItem } from "../api/phase04";
import { g6, get6, K6, PERM6, type WarehouseLocation } from "../api/phase06";
import type { Page } from "../api/phase01";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";

/** The Rahkaran snapshot banner (listSourceSnapshots `banner`): current ACCOUNTED snapshot, freshness, basis, flags. */
export function useSnapshotBanner() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K6.snapshots, "banner"],
    enabled: can(PERM6.snapshotRead),
    queryFn: async ({ signal }) => (await get6("/warehouse/source-snapshots", g6.snapshotPage, { page_size: 20 }, signal)).data,
    staleTime: 30_000,
  });
}

export function useLocations(enabled = true) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K6.ref, "locations"],
    enabled: enabled && can(PERM6.stockRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get6("/warehouse/locations", g6.locationPage, p, signal)).data, 20),
    staleTime: 60_000,
  });
}

export function locationCode(list: readonly WarehouseLocation[] | undefined, id: string | null | undefined): string {
  if (!id) return "—";
  return list?.find((l) => l.warehouse_location_id === id)?.code ?? id.slice(0, 8);
}

/** Material code / name map, only when the caller holds material.master.read (otherwise a short id is shown). */
export function useMaterials() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K6.ref, "materials"],
    enabled: can(PERM4.materialRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get4("/materials/items", g4.materialPage, p, signal)).data, 50),
    staleTime: 120_000,
  });
}

export function materialOf(list: readonly MaterialItem[] | undefined, id: string | null | undefined): MaterialItem | undefined {
  return id ? list?.find((m) => m.material_id === id) : undefined;
}

type Q6 = Record<string, string | number | undefined>;
const anyPage = (v: unknown): v is Page<unknown> => typeof v === "object" && v !== null && Array.isArray((v as { items?: unknown }).items);

/** EVERY page of a list (REV-0651): follows `next_cursor` to the end; a list longer than `maxPages` x 100 rows is
 * refused (TooManyPages -> the query errors), never cut. For figures computed over a whole list (KPIs, sums, alerts)
 * and for pickers. */
export function useAllPages<T>(key: readonly unknown[], path: string, guard: (v: unknown) => v is Page<T>, query: Q6 = {}, enabled = true, maxPages = 50) {
  return useQuery({
    queryKey: [...key, "all", path, query],
    enabled,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get6(path, guard, { ...query, ...p }, signal)).data, maxPages),
  });
}

/** The number of rows of a whole list (every page; refused past `maxPages` x 100 rows: the KPI then shows «—»). */
export function useAllCount(key: readonly unknown[], path: string, query: Q6, enabled = true, maxPages = 20) {
  return useQuery({
    queryKey: [...key, "count", path, query],
    enabled,
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get6(path, anyPage, { ...query, ...p }, signal)).data, maxPages)).items.length,
  });
}

/** Cursor paging of a browsable table (REV-0651): one page at a time with «صفحه قبل / بعد»; the stack of cursors
 * restarts whenever the filters change. Render `<P6Pager>` under the table. */
export interface Paged {
  cursor: string | undefined;
  depth: number;
  next: (c: string | null) => void;
  prev: () => void;
}
export function usePaging(filters: unknown): Paged {
  const fs = JSON.stringify(filters ?? null);
  const [st, setSt] = useState<{ fs: string; stack: string[] }>({ fs, stack: [] });
  const stack = st.fs === fs ? st.stack : [];
  return {
    cursor: stack[stack.length - 1],
    depth: stack.length,
    next: (c) => {
      if (c) setSt({ fs, stack: [...stack, c] });
    },
    prev: () => {
      setSt({ fs, stack: stack.slice(0, -1) });
    },
  };
}

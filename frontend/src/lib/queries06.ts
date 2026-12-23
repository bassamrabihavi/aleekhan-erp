// Shared PHASE_06 queries (kept out of the component files for react-refresh): the stale banner (WH-01), the
// warehouse locations and the material names of the caller's permissions.
import { useQuery } from "@tanstack/react-query";

import { g4, get4, PERM4, type MaterialItem } from "../api/phase04";
import { g6, get6, K6, PERM6, type WarehouseLocation } from "../api/phase06";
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

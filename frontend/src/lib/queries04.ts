// Shared reference queries of the PHASE_04 pages (material roles, material units): small lists, cached 5 minutes.
import { useQuery } from "@tanstack/react-query";

import { g4, get4, K4 } from "../api/phase04";

export function useRoles(enabled = true) {
  return useQuery({
    queryKey: [...K4.reference, "roles"],
    enabled,
    queryFn: async ({ signal }) => (await get4("/engineering/material-roles", g4.roleList, undefined, signal)).data.items,
    staleTime: 300_000,
  });
}

export function useUoms(enabled = true) {
  return useQuery({
    queryKey: [...K4.reference, "uoms"],
    enabled,
    queryFn: async ({ signal }) => (await get4("/materials/uoms", g4.uomList, undefined, signal)).data.items,
    staleTime: 300_000,
  });
}

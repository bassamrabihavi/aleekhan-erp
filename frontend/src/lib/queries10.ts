// Shared PHASE_10 reads: whole lists (every page, refused past the cap, never cut) and the names of other modules'
// records, which are asked for ONLY when the caller holds that module's read permission (no permission is widened).
// People and skill groups: the list of the own module first, else the names-only reads of P10-D14, else nothing.
import { useQuery } from "@tanstack/react-query";

import { g10, get10, K10, PERM10, type Estimate, type Page, type Quote } from "../api/phase10";
import { g as g2, get as get2, PERM } from "../api/phase02";
import { g4, get4, PERM4 } from "../api/phase04";
import { g5, get5, PERM5 } from "../api/phase05";
import type { ApiResponse, Query } from "../api/http";
import { pageOf, shape } from "../api/phase01";
import { useAuth } from "../auth/context";
import { useGuarded } from "./amounts10";
import { fetchAllOptions } from "./paging";

export function useAll10<T>(key: readonly unknown[], path: string, guard: (v: unknown) => v is Page<T>, query: Query = {}, enabled = true, maxPages = 50) {
  return useQuery({
    queryKey: [...key, "all", path, query],
    enabled,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get10(path, guard, { ...query, ...p }, signal)).data, maxPages),
  });
}

/** A whole list whose answers can hold amounts for few eyes (amounts10.ts). */
function useGuardedList<T>(key: readonly unknown[], path: string, guard: (v: unknown) => v is Page<T>, enabled: boolean) {
  const g = useGuarded();
  return useQuery({
    ...g.options,
    queryKey: [...key, "all", path, {}],
    enabled,
    queryFn: ({ signal }) => g.admit(fetchAllOptions(async (p) => (await get10(path, guard, p, signal)).data, 50)),
    select: (v: { items: T[] }) => g.select(v),
  });
}
export const useEstimates = (enabled: boolean) => useGuardedList([...K10.estimates, "list"], "/costing/estimates", g10.estimatePage, enabled);
/** One estimate as it is now, with `outdated_kinds` (a list does not have them). */
export function useEstimate(id: string | null, enabled: boolean) {
  const g = useGuarded();
  return useQuery({
    ...g.options,
    queryKey: [...K10.estimates, "one", id],
    enabled: enabled && !!id,
    queryFn: ({ signal }) => g.admit(get10(`/costing/estimates/${id ?? ""}`, g10.estimate, undefined, signal)),
    select: (v: ApiResponse<Estimate>) => g.select(v),
  });
}
export const useQuotes = (enabled: boolean) => useGuardedList([...K10.quotes, "list"], "/costing/quotes", g10.quotePage, enabled);
export function useQuote(id: string) {
  const g = useGuarded();
  return useQuery({
    ...g.options,
    queryKey: [...K10.quotes, "one", id],
    queryFn: ({ signal }) => g.admit(get10(`/costing/quotes/${id}`, g10.quote, undefined, signal)),
    select: (v: ApiResponse<Quote>) => g.select(v),
  });
}
export const useMetrics = (enabled: boolean) => useAll10([...K10.metrics, "list"], "/analytics/metrics", g10.metricPage, {}, enabled);

/** id -> name maps for display; an unreadable or failed list leaves the short id on the screen. */
export interface NamedMember {
  id: string;
  name: string;
  active: boolean;
  /** Only from `/hr/members`; null = this source does not say. */
  skills: { skill_validity_id: string; resource_class_id: string }[] | null;
}
export function useMemberNames() {
  const { can } = useAuth();
  const source = can(PERM5.workforceRead) ? "workforce" : can(PERM10.skillRead) ? "hr" : null;
  const q = useQuery({
    queryKey: [...K10.ref, "members", source],
    enabled: source !== null,
    staleTime: 60_000,
    queryFn: async ({ signal }): Promise<NamedMember[]> => {
      if (source === "hr") return (await fetchAllOptions(async (p) => (await get10("/hr/members", g10.hrMemberPage, p, signal)).data, 20)).items.map((m) => ({ id: m.id, name: m.member_name, active: m.active, skills: m.skills }));
      return (await fetchAllOptions(async (p) => (await get5("/resources/workforce", g5.memberPage, p, signal)).data, 20)).items.map((m) => ({ id: m.member_id, name: m.display_label, active: m.status === "ACTIVE", skills: null }));
    },
  });
  return { list: q.data ?? [], query: q };
}
export function useCustomerNames() {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K10.ref, "customers"],
    enabled: can(PERM.customerRead),
    staleTime: 60_000,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get2("/identity/customers", g2.customerPage, p, signal)).data, 20),
  });
  return new Map((q.data?.items ?? []).map((c) => [c.customer_id, c.display_name_fa]));
}
export function useMaterialNames() {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K10.ref, "materials"],
    enabled: can(PERM4.materialRead),
    staleTime: 120_000,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get4("/materials/items", g4.materialPage, p, signal)).data, 50),
  });
  return new Map((q.data?.items ?? []).map((m) => [m.material_id, `${m.code} — ${m.canonical_name_fa}`]));
}

/** The fresh copy of a row a dialog was opened on (its row_version after a reload), or the row itself. */
export function liveRow<T extends { id: string }>(list: readonly T[] | null | undefined, row: T): T {
  return list?.find((x) => x.id === row.id) ?? row;
}

export interface MemberSkill {
  skill_validity_id: string;
  member_id: string;
  resource_class_id: string;
  skill_status: string;
  valid_from: string;
  valid_to: string | null;
  status: string;
}
const memberSkillPage = pageOf(shape<MemberSkill>("skill_validity_id", "member_id", "resource_class_id", "status"));

/** The skills of one person in the resource module: they tie a skill level to a skill group (needs its permission). */
export function useMemberSkills(memberId: string | null) {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K10.ref, "member-skills", memberId],
    enabled: can(PERM5.workforceRead) && !!memberId,
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5(`/resources/workforce/${memberId ?? ""}/skills`, memberSkillPage, p, signal)).data, 20),
  });
  return q.data?.items ?? [];
}
/** Names of the skill and machine groups (engineering.opc.read), or of the skill groups alone (P10-D14). */
export function useClassNames() {
  const { can } = useAuth();
  const path = can(PERM4.opcRead) ? "/engineering/resource-classes" : can(PERM10.skillRead) ? "/hr/skill-groups" : can(PERM10.ratePropose) ? "/costing/skill-groups" : null;
  const q = useQuery({
    queryKey: [...K10.ref, "class-names", path],
    enabled: path !== null,
    staleTime: 120_000,
    queryFn: async ({ signal }): Promise<[string, string][]> => {
      if (path === "/hr/skill-groups" || path === "/costing/skill-groups") return (await fetchAllOptions(async (p) => (await get10(path, g10.skillGroupPage, p, signal)).data, 20)).items.map((g) => [g.id, g.name_fa]);
      return (await fetchAllOptions(async (p) => (await get4("/engineering/resource-classes", g4.resourcePage, p, signal)).data, 20)).items.map((r) => [r.resource_class_id, r.label_fa]);
    },
  });
  return new Map(q.data ?? []);
}

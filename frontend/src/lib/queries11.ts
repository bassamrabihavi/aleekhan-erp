// Shared PHASE_11 queries (kept out of the component files for react-refresh).
import { useQueries, useQuery } from "@tanstack/react-query";

import { opsGuards, read } from "../api/phase01";
import { g11, get11, K11, PERM11, type Rule } from "../api/phase11";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";
import { QK } from "./queries";

const REVISION_ROWS = 20;

/** The whole rule catalogue: registry rules and the read-only rules of other modules. */
export function useRules() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.rules, "list"],
    enabled: can(PERM11.ruleRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/admin/rules", g11.rulePage, p, signal)).data, 20),
  });
}

const revisionsQuery = (ruleId: string) => ({
  queryKey: [...K11.rules, "revisions", ruleId],
  queryFn: async ({ signal }: { signal: AbortSignal }) => (await get11(`/admin/rules/${ruleId}/revisions`, g11.revisionPage, { page_size: REVISION_ROWS }, signal)).data,
});

/** Newest revisions of one registry rule. */
export function useRevisions(ruleId: string | null) {
  return useQuery({ ...revisionsQuery(ruleId ?? "none"), enabled: ruleId !== null });
}

/** Newest revisions of every registry rule in `rules` (the visible family), in the same order. */
export function useRevisionsOf(rules: readonly Rule[]) {
  return useQueries({ queries: rules.map((r) => ({ ...revisionsQuery(r.rule_id), enabled: r.origin === "REGISTRY" })) });
}

export function useGoldenCases(ruleId: string, revisionId: string) {
  return useQuery({
    queryKey: [...K11.rules, "cases", ruleId, revisionId],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11(`/admin/rules/${ruleId}/revisions/${revisionId}/golden-cases`, g11.casePage, p, signal)).data, 10),
  });
}

/** State words of every measured part (no percentage exists). */
export function useSubsystems(refetchMs: number | false) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ops, "subsystems"],
    enabled: can(PERM11.healthRead),
    refetchInterval: refetchMs,
    queryFn: async ({ signal }) => (await get11("/admin/health/subsystems", g11.subsystems, undefined, signal)).data,
  });
}

export const OPS_REFRESH_MS = 30_000;

/** GET /admin/health: component status and counters (PHASE_01); shared by the KPI cards, the events and the health panel. */
export function useHealth() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...QK.ops, "health"],
    enabled: can(PERM11.healthRead),
    refetchInterval: OPS_REFRESH_MS,
    queryFn: async ({ signal }) => (await read("/admin/health", opsGuards.health, undefined, signal)).data,
  });
}

/** Names and flags of every job type. */
export function useJobDefinitions() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...QK.ops, "job-definitions"],
    enabled: can(PERM11.jobRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await read("/admin/job-definitions", opsGuards.defPage, p, signal)).data),
  });
}

export function useIntegrity() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...QK.ops, "integrity"],
    enabled: can(PERM11.integrityRead),
    queryFn: async ({ signal }) => (await read("/audits/integrity", opsGuards.integrity, undefined, signal)).data,
  });
}

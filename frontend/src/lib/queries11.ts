// Shared PHASE_11 queries (kept out of the component files for react-refresh).
import { useInfiniteQuery, useQueries, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { opsGuards, read } from "../api/phase01";
import { g11, get11, K11, PERM11, type AiRequest, type FieldChoice, type LayoutRevision, type Page, type Rule, type RuleRevision } from "../api/phase11";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";
import { QK } from "./queries";

const REVISION_ROWS = 20;

export interface Older<T> { rows: readonly T[]; more: boolean; pending: boolean; failed: boolean; load: () => void }

/** The pages after the newest one, read only after a click. `key` belongs to one list; a new newest page starts anew. */
export function useOlder<T>(key: readonly unknown[], path: string, guard: (v: unknown) => v is Page<T>, first: Page<T> | undefined): Older<T> {
  const [asked, setAsked] = useState<string | null>(null); // the list asked for, so another list starts closed
  const start = first?.page.next_cursor ?? null;
  const on = asked === path && start !== null;
  const q = useInfiniteQuery({
    queryKey: [...key, "older", path, start],
    enabled: on,
    initialPageParam: start,
    queryFn: async ({ pageParam, signal }) => (await get11(path, guard, { cursor: pageParam ?? undefined, page_size: REVISION_ROWS }, signal)).data,
    getNextPageParam: (last) => last.page.next_cursor,
  });
  return {
    rows: on ? (q.data?.pages.flatMap((p) => p.items) ?? []) : [],
    more: start !== null && (!on || !q.data || q.hasNextPage),
    pending: on && q.isFetching,
    failed: on && q.isError,
    load: () => { if (!on) setAsked(path); else if (q.data) void q.fetchNextPage(); else void q.refetch(); },
  };
}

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

export function useOlderRevisions(ruleId: string, first: Page<RuleRevision> | undefined) {
  return useOlder(K11.rules, `/admin/rules/${ruleId}/revisions`, g11.revisionPage, first);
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

/** The newest simulation of a revision, so a reload does not lose it (needs platform.rule.simulate). */
export function useLastSimulation(ruleId: string, revisionId: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.rules, "simulations", revisionId],
    enabled: can(PERM11.ruleSimulate),
    queryFn: async ({ signal }) => (await get11(`/admin/rules/${ruleId}/revisions/${revisionId}/simulations`, g11.simulationPage, { page_size: 1 }, signal)).data,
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

// ------------------------------------------------------------------------------------ fields and layouts (42)
/** The layouts that exist: at most one per form (five forms). */
export function useLayouts() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.config, "layouts"],
    enabled: can(PERM11.layoutRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/admin/form-layouts", g11.layoutPage, p, signal)).data, 5),
  });
}

const layoutRevisionsQuery = (layoutId: string) => ({
  queryKey: [...K11.config, "revisions", layoutId],
  queryFn: async ({ signal }: { signal: AbortSignal }) => (await get11(`/admin/form-layouts/${layoutId}/revisions`, g11.layoutRevisionPage, { page_size: REVISION_ROWS }, signal)).data,
});

/** Newest revisions of one layout. */
export function useLayoutRevisions(layoutId: string | null) {
  return useQuery({ ...layoutRevisionsQuery(layoutId ?? "none"), enabled: layoutId !== null });
}

export function useOlderLayoutRevisions(layoutId: string | null, first: Page<LayoutRevision> | undefined) {
  return useOlder(K11.config, `/admin/form-layouts/${layoutId ?? "none"}/revisions`, g11.layoutRevisionPage, first);
}

/** Newest revisions of every layout (KPI cards); null until all are read. */
export function useAllLayoutRevisions(ids: readonly string[]): LayoutRevision[] | null {
  const all = useQueries({ queries: ids.map((id) => layoutRevisionsQuery(id)) });
  return all.every((q) => q.isSuccess) ? all.flatMap((q) => q.data.items) : null;
}

/** Fields the layout of a form may name, by key. */
export function useFieldChoices(layoutId: string | null) {
  return useQuery({
    queryKey: [...K11.config, "choices", layoutId],
    enabled: layoutId !== null,
    queryFn: async ({ signal }): Promise<Map<string, FieldChoice>> => {
      const all = await fetchAllOptions(async (p) => (await get11(`/admin/form-layouts/${layoutId ?? ""}/fields`, g11.choicePage, p, signal)).data, 20);
      return new Map(all.items.map((c) => [c.field_key, c]));
    },
  });
}

export function useDynamicFields() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.config, "fields"],
    enabled: can(PERM11.fieldRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/admin/dynamic-fields", g11.fieldPage, p, signal)).data, 20),
  });
}

// --------------------------------------------------------------------------------------------- assistant (45)
const POLL_ANSWER_MS = 3000;

/** State of the assistant and the tools of this person (needs ai.assistant.use). */
export function useMyTools() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "my-tools"],
    enabled: can(PERM11.aiUse),
    refetchInterval: 60_000,
    queryFn: async ({ signal }) => (await get11("/ai/tools", g11.myTools, undefined, signal)).data,
  });
}

/** The limits that apply to this person, with what he has used (needs ai.assistant.use). */
export function useMyLimits() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "my-limits"],
    enabled: can(PERM11.aiUse),
    refetchInterval: 60_000,
    queryFn: async ({ signal }) => (await get11("/ai/limits", g11.myLimits, undefined, signal)).data,
  });
}

export function useGateway() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "gateway"],
    enabled: can(PERM11.aiGateway),
    refetchInterval: 60_000,
    queryFn: async ({ signal }) => (await get11("/admin/ai/gateway", g11.gateway, undefined, signal)).data,
  });
}

export function useConversations() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "conversations"],
    enabled: can(PERM11.aiUse),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/ai/conversations", g11.conversationPage, p, signal)).data, 10),
  });
}

/** Questions of one conversation, oldest first; read again while one of them waits for its answer. */
export function useQuestions(conversationId: string | null) {
  const { can } = useAuth();
  return useQuery<Page<AiRequest>>({
    queryKey: [...K11.ai, "questions", conversationId],
    enabled: conversationId !== null && can(PERM11.aiUse),
    refetchInterval: (q) => (q.state.data?.items.some((r) => r.state === "QUEUED" || r.state === "RUNNING") ? POLL_ANSWER_MS : false),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11(`/ai/conversations/${conversationId ?? ""}/requests`, g11.questionPage, p, signal)).data, 10),
  });
}

export function useNotes() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "notes"],
    enabled: can(PERM11.aiNote),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/ai/action-proposals", g11.notePage, p, signal)).data, 10),
  });
}

/** Use per day (Tehran), newest first. */
export function useAiUsage(from: string, to: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K11.ai, "usage", from, to],
    enabled: can(PERM11.aiUsage),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/admin/ai/usage", g11.usagePage, { ...p, day_from: from, day_to: to }, signal)).data, 10),
  });
}

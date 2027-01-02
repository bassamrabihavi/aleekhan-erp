// Shared PHASE_08 reads and calls of pages 24, 25 and 50 (kept out of the component files for react-refresh).
import { useQueries, useQuery } from "@tanstack/react-query";

import { g, get, PERM } from "../api/phase02";
import { g6, get6, PERM6, type QualityHold } from "../api/phase06";
import { g7, get7, K7, PERM7 } from "../api/phase07";
import { g8, get8, K8, PERM8, send8, type Grade, type Inspection, type QcSubmission, type RequiredGrade } from "../api/phase08";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";
import { useAllPages } from "./queries06";

/** What an inspection looks at: a material lot (measured) or counted pieces of a product. */
export interface Goods {
  pieces: boolean;
  /** «لات X» / «سریال X»: the name in titles. */
  title: string;
  unit: string;
  /** How much is there to inspect, in words. */
  there: string;
  /** What it means that there is no approved standard. */
  bare: string;
  /** The subject of a case (NCR) of these goods, also the filter that finds them. */
  /** The address of these goods on their page: a case leads back to the decision that waits there. */
  place: string;
  subject: { subject_kind: "MATERIAL_LOT"; material_lot_id: string } | { subject_kind: "SERIAL"; serial_id: string };
}

export function useCases(goods: Goods) {
  const { can } = useAuth();
  const s = goods.subject;
  return useAllPages(K8.ncrs, "/quality/ncrs", g8.ncrPage, s.subject_kind === "SERIAL" ? { serial_id: s.serial_id } : { material_lot_id: s.material_lot_id }, can(PERM8.ncrRead));
}
/** The cases of goods that a decision may name. */
export const openCases = (q: ReturnType<typeof useCases>) => (q.data?.items ?? []).filter((n) => n.state !== "CLOSED");
export function useDefectNames() {
  const { can } = useAuth();
  return useAllPages([...K8.ref, "defects"], "/quality/defects", g8.codePage, {}, can(PERM8.defectRead));
}
export function useFoundDefects(i: Inspection) {
  return useAllPages([...K8.inspections, "defects"], `/quality/inspections/${i.inspection_id}/defects`, g8.defectPage);
}
/** A critical defect since the lot was last released, in any inspection of it, also an entry that was replaced: the server asks
 * for an open case then, not only after a critical defect of this inspection. */
export function useCriticalSeen(lotId: string) {
  const of = useLotInspections(lotId);
  const last = of.items.findIndex((i) => i.incoming_disposition === "RELEASE");
  return useCriticalIn(last < 0 ? of.items : of.items.slice(0, last), of);
}
/** The same for counted pieces: every inspection of the same submission counts (server: phase08_critical_seen). Returned goods have
 * no submission, there it is this inspection. */
export function useCriticalOfSubmission(i: Inspection) {
  const of = useSerialInspections(i.serial_id ?? "", !!i.qc_submission_id);
  const same = (of.data?.items ?? []).filter((o) => o.qc_submission_id === i.qc_submission_id && o.inspection_id !== i.inspection_id);
  return useCriticalIn([i, ...same], i.qc_submission_id ? of : { isSuccess: true, isError: false });
}
/** The inspections of one serial (whole list): short, also where the list of the whole factory is too long to read. */
export function useSerialInspections(serialId: string, enabled = true) {
  return useAllPages([...K8.inspections, "serial"], "/quality/inspections", g8.inspectionPage, { serial_id: serialId || undefined }, enabled);
}
function useCriticalIn(inspections: readonly Inspection[], of: { isSuccess: boolean; isError: boolean }) {
  return useQueries({
    queries: inspections.filter((i) => i.status !== "CANCELLED").map((i) => ({
      queryKey: [...K8.inspections, "critical", i.inspection_id],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchAllOptions(async (p) => (await get8(`/quality/inspections/${i.inspection_id}/defects`, g8.defectPage, p, signal)).data, 20),
    })),
    combine: (all) => ({
      ready: of.isSuccess && all.every((q) => q.isSuccess),
      failed: of.isError || all.some((q) => q.isError),
      critical: all.some((q) => q.data?.items.some((d) => d.severity === "CRITICAL")),
    }),
  });
}
/** The inspections of one lot, newest first (whole list). */
export function useLotInspections(lotId: string) {
  const { can } = useAuth();
  const q = useAllPages([...K8.inspections, "lot"], "/quality/inspections", g8.inspectionPage, { material_lot_id: lotId }, can(PERM8.inspectionRead));
  const items = [...(q.data?.items ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return { ...q, items };
}

/** Starts the inspection of a lot; the answer opens it. */
export function startInspection(lotId: string, key: string) {
  return send8("/quality/incoming-inspections", g8.inspection, { material_lot_id: lotId }, key);
}

/** The end of one hold on the hold page: what no open inspection decides (server: DEC-151). */
export function endHold(h: QualityHold, disposition: "RELEASE" | "REJECT_LOT", note: string, key: string) {
  return send8(`/qa/material-holds/${h.quality_hold_id}/release`, g6.hold, { disposition, note }, key, h.row_version);
}

// ------------------------------------------------------------------------------------------- products (page 25)
export interface Grades {
  of: (id: string | null | undefined) => Grade | undefined;
  code: (id: string | null | undefined) => string;
  /** true: the grade is lower than the one the order asks for; null: nobody can tell. Rank 1 is the highest. */
  lower: (id: string | null | undefined, than: RequiredGrade | null | undefined) => boolean | null;
  /** The approved product grades, the highest first. */
  ranked: Grade[];
  ready: boolean;
  /** The list of grades was asked for and did not come. */
  failed: boolean;
}
export function useGrades(): Grades {
  const { can } = useAuth();
  const q = useAllPages([...K8.ref, "grades"], "/quality/grades", g8.gradePage, {}, can(PERM8.gradeRead));
  const all = q.data?.items ?? [];
  const of = (id: string | null | undefined) => all.find((x) => x.grade_id === id);
  return {
    of,
    code: (id) => of(id)?.code ?? "نامعلوم",
    lower: (id, than) => {
      const [a, b] = [of(id)?.rank, of(than?.grade_id)?.rank];
      return a == null || b == null ? null : a > b;
    },
    ranked: all.filter((x) => x.applies_to === "PRODUCT" && x.status === "APPROVED" && x.rank !== null).sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0)),
    ready: q.isSuccess,
    failed: q.isError,
  };
}

/** Numbers of batches and serials as people know them, null where the server gives none. */
export interface Names {
  batch: (workBatchId: string) => string | null;
  serial: (serialId: string) => string | null;
}
/** From the hand-overs of Production: the server writes the two numbers there for who may see them. */
export function goodsNames(subs: readonly Pick<QcSubmission, "work_batch_id" | "batch_no" | "serial_id" | "serial_number">[]): Names {
  const batches = new Map(subs.map((s) => [s.work_batch_id, s.batch_no]));
  const serials = new Map(subs.map((s) => [s.serial_id, s.serial_number] as const).filter(([, no]) => no));
  return { batch: (id) => batches.get(id) ?? null, serial: (id) => serials.get(id) ?? null };
}

/** When the list of hand-overs cannot be read: the numbers of these batches from Production itself, for who may read batches. */
export function useBatchNames(rows: readonly { work_batch_id: string; serial_id: string }[], enabled: boolean): Names {
  const { can } = useAuth();
  const ids = enabled && can(PERM7.batchRead) ? [...new Set(rows.map((r) => r.work_batch_id))] : [];
  const found = useQueries({
    queries: ids.map((id) => ({
      queryKey: [...K7.all, "batch-name", id],
      staleTime: 300_000,
      queryFn: async ({ signal }: { signal: AbortSignal }) => (await get7(`/production/batches/${id}`, g7.batch, undefined, signal)).data,
    })),
  });
  const byId = new Map(found.flatMap((q) => (q.data ? [[q.data.work_batch_id, q.data] as const] : [])));
  const bySerial = new Map(rows.map((r) => [r.serial_id, byId.get(r.work_batch_id)?.serial_number ?? null]));
  return { batch: (id) => byId.get(id)?.batch_no ?? null, serial: (id) => bySerial.get(id) ?? null };
}

/** The grade that the order of each serial asks for now. */
export function useRequiredGrades(serialIds: readonly string[]): ReadonlyMap<string, RequiredGrade> {
  const { can } = useAuth();
  const ids = can(PERM8.releaseRead) ? [...new Set(serialIds)] : [];
  const found = useQueries({
    queries: ids.map((id) => ({
      queryKey: [...K8.releases, "required", id],
      queryFn: async ({ signal }: { signal: AbortSignal }) => (await get8("/quality/release-status", g8.releaseStatus, { serial_id: id }, signal)).data,
    })),
  });
  return new Map(found.flatMap((q) => (q.data ? [[q.data.serial_id, q.data.required_grade] as const] : [])));
}

/** The same for one serial, where a decision compares with it: the server takes the grade of now, not the one of the inspection
 * (REV-1414). */
export function useRequiredGradeNow(serialId: string | null | undefined) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K8.releases, "required", serialId],
    enabled: !!serialId && can(PERM8.releaseRead),
    queryFn: async ({ signal }) => (await get8("/quality/release-status", g8.releaseStatus, { serial_id: serialId ?? "" }, signal)).data,
  });
}

/** The permits that allow a lower grade for this serial and are approved now. */
export function usePermits(serialId: string) {
  const { can } = useAuth();
  return useAllPages([...K8.permits, "of"], "/quality/deviation-permits", g8.permitPage, { serial_id: serialId, state: "APPROVED" }, can(PERM8.deviationRead));
}

/** The approved standards of products: the inspector names the one of the customer. */
export function useProductStandards() {
  const { can } = useAuth();
  return useAllPages([...K8.ref, "product-specs"], "/quality/specs", g8.specPage, { subject: "PRODUCT" }, can(PERM8.specRead));
}

export function useRevision(id: string | null | undefined) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K8.ref, "revision", id],
    enabled: !!id && can(PERM8.specRead),
    queryFn: async ({ signal }) => (await get8(`/quality/spec-revisions/${id ?? ""}`, g8.revision, undefined, signal)).data,
  });
}

// ------------------------------------------------------------------------------------------- cases and permits (page 50)
/** The numbers of serials as people know them: from the serial itself, or from what Production handed over. null = this role may not see it. */
export function useSerialNames(serialIds: readonly string[]): (id: string) => string | null {
  const { can } = useAuth();
  const ids = [...new Set(serialIds)];
  const direct = can(PERM.serialRead);
  const read = useQueries({
    queries: (direct ? ids : []).map((id) => ({
      queryKey: [...K8.ref, "serial-name", id],
      staleTime: 300_000,
      queryFn: async ({ signal }: { signal: AbortSignal }) => (await get(`/identity/serials/${id}`, g.serial, undefined, signal)).data,
    })),
  });
  const subs = useAllPages([...K8.submissions, "all"], "/quality/qc-submissions", g8.submissionPage, {}, !direct && ids.length > 0 && can(PERM8.inspectionRead));
  const names = goodsNames(subs.data?.items ?? []);
  return (id) => read.find((q) => q.data?.serial_id === id)?.data?.serial_number ?? names.serial(id);
}

/** Lots by id, for who may read the stock. */
export function useLots(enabled = true) {
  const { can } = useAuth();
  return useAllPages([...K8.ref, "lots"], "/warehouse/lots", g6.lotPage, {}, enabled && can(PERM6.stockRead));
}

export function useCaseActions(ncrId: string) {
  const { can } = useAuth();
  const q = useAllPages([...K8.capa, "of"], "/quality/capa-actions", g8.capaPage, { ncr_id: ncrId }, can(PERM8.ncrRead));
  return { ...q, items: [...(q.data?.items ?? [])].sort((a, b) => a.action_no - b.action_no) };
}

/** The active holds of one lot: a containment names one of them. */
export function useLotHolds(lotId: string | null) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K8.ref, "holds", lotId],
    enabled: !!lotId && can(PERM6.holdRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get6("/qa/material-holds", g6.holdPage, { ...p, material_lot_id: lotId ?? "", status: "ACTIVE" }, signal)).data, 20),
  });
}

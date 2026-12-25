// Shared PHASE_07 queries (07.5): live reads of the shop floor and the short reference lists.
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { PERM4 } from "../api/phase04";
import { g5, PERM5 } from "../api/phase05";
import { g7, get7, K7, PERM7, type Activity, type BatchTransfer, type DatedPage, type MaintenanceUnit, type OrderStatus, type ReasonCode, type ReasonKind, type ShiftInstance, type Station } from "../api/phase07";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";

const LIVE = { refetchInterval: 30_000, refetchOnReconnect: true } as const;

export function useTerminalWork() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.terminal, "work"],
    enabled: can(PERM7.activityRead),
    queryFn: async ({ signal }) => (await get7("/production/terminal/my-work", g7.terminal, undefined, signal)).data,
    ...LIVE,
  });
}

/** Open work (running and paused): an operator gets his own, a supervisor that of his line. */
export function useOpenActivities(key: readonly unknown[], query: Record<string, string | undefined> = {}, enabled = true) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...key, "activities", query],
    enabled: enabled && can(PERM7.activityRead),
    queryFn: async ({ signal }): Promise<Activity[]> => {
      const of = (state: string) => fetchAllOptions(async (p) => (await get7("/production/activities", g7.activityPage, { ...query, state, ...p }, signal)).data, 10);
      const [running, paused] = await Promise.all([of("RUNNING"), of("PAUSED")]);
      return [...running.items, ...paused.items];
    },
    ...LIVE,
  });
}

/** Approved reasons of one kind; the factory's list is empty until the employer gives it (DEC-119). */
export function useReasons(kind: ReasonKind) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.ref, "reasons", kind],
    enabled: can(PERM7.reasonRead),
    queryFn: async ({ signal }): Promise<ReasonCode[]> => (await fetchAllOptions(async (p) => (await get7("/production/reason-codes", g7.reasonPage, { kind, ...p }, signal)).data, 10)).items.filter((r) => r.status === "ACTIVE"),
    staleTime: 60_000,
  });
}

export function useStations(lineId?: string | null) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.ref, "stations", lineId ?? ""],
    enabled: can(PERM7.stationRead) && lineId !== null,
    queryFn: async ({ signal }): Promise<Station[]> => (await fetchAllOptions(async (p) => (await get7("/production/stations", g7.stationPage, { line_id: lineId, ...p }, signal)).data, 10)).items,
    staleTime: 60_000,
  });
}

/** What was done on a shift (DEC-120 (c)): an operator gets his own rows; 404 before he took part. */
export function usePerformance(shiftId: string | null | undefined, enabled = true) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "performance", shiftId],
    enabled: enabled && !!shiftId && can(PERM7.performanceRead),
    queryFn: async ({ signal }) => (await get7(`/production/shifts/${shiftId ?? ""}/operator-performance`, g7.performance, undefined, signal)).data,
    ...LIVE,
  });
}

// ------------------------------------------------------------------------------------------- lines and shifts (22, 28)
/** Running operations of the lines the person may see; a line without work has one row. */
export function useLineBoard() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.lines, "board"],
    enabled: can(PERM7.batchRead),
    queryFn: async ({ signal }) => (await get7("/production/line-board", g7.lineBoard, undefined, signal)).data,
    ...LIVE,
  });
}

/** The newest shifts of a line. */
export function useShifts(lineId: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "list", lineId],
    enabled: lineId !== "" && can(PERM7.shiftRead),
    queryFn: async ({ signal }) => (await get7("/production/shifts", g7.shiftPage, { line_id: lineId, page_size: 20 }, signal)).data,
    ...LIVE,
  });
}

/** Every day of a line that still waits, the oldest first: handed over but not decided, or never handed over (REV-1054). */
export function useWaitingShifts(lineId: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "waiting", lineId],
    enabled: lineId !== "" && can(PERM7.shiftRead),
    queryFn: async ({ signal }): Promise<ShiftInstance[]> => {
      const of = (status: string) => fetchAllOptions(async (p) => (await get7("/production/shifts", g7.shiftPage, { line_id: lineId, status, ...p }, signal)).data, 10);
      const [pending, open] = await Promise.all([of("HANDOVER_PENDING"), of("OPEN")]);
      return [...pending.items, ...open.items].sort((x, y) => x.business_date.localeCompare(y.business_date));
    },
    ...LIVE,
  });
}

/** Batches of a line to correct, the newest first, also finished ones (DEC-117 (a)); `serial`: three digits or more. */
export function useLineBatches(lineId: string, serial: string) {
  return useQuery({
    queryKey: [...K7.lines, "batches", lineId, serial],
    enabled: lineId !== "",
    queryFn: async ({ signal }) => (await get7("/production/batches", g7.batchPage, { line_id: lineId, serial_number: serial || undefined, page_size: 50 }, signal)).data,
  });
}

/** Handovers between this line and others: `wait` for a count (or a new count), and what this line accepted, the newest
 * first. `more`: older accepted ones are not in the list. */
export function useTransfers(lineId: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.lines, "transfers", lineId],
    enabled: lineId !== "" && can(PERM7.batchRead) && (can(PERM7.transferPropose) || can(PERM7.transferReceive) || can(PERM7.ledgerReverse)),
    queryFn: async ({ signal }): Promise<{ wait: BatchTransfer[]; accepted: BatchTransfer[]; more: boolean }> => {
      const page = async (status: string, p: object) => (await get7("/production/batch-transfers", g7.transferPage, { line_id: lineId, status, ...p }, signal)).data;
      const [open, back, done] = await Promise.all([
        fetchAllOptions((p) => page("PROPOSED", p), 10),
        fetchAllOptions((p) => page("SENT_BACK", p), 10),
        page("ACCEPTED", { page_size: 50 }),
      ]);
      return { wait: [...open.items, ...back.items.filter((t) => t.recounted_by_transfer_id === null)], accepted: done.items.filter((t) => t.to_line_id === lineId), more: done.page.next_cursor !== null };
    },
    ...LIVE,
  });
}

/** The clock of the server now: its last answer moved on by the monotonic clock of the page. The clock of the device,
 * which may be wrong, takes no part (REV-1053). */
export function useServerClock(asOf: string | undefined): () => number | null {
  const at = useRef<{ server: number; here: number } | null>(null);
  useEffect(() => {
    if (asOf) at.current = { server: Date.parse(asOf), here: performance.now() };
  }, [asOf]);
  return useCallback(() => (at.current ? at.current.server + performance.now() - at.current.here : null), []);
}

/** What the calendar has for today (getShiftPlan): needed to open the shift. */
export function useShiftPlan(lineId: string, enabled: boolean) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "plan", lineId],
    enabled: enabled && lineId !== "" && can(PERM7.shiftManage),
    queryFn: async ({ signal }) => (await get7("/production/shift-plan", g7.shiftPlan, { line_id: lineId }, signal)).data,
    staleTime: 30_000,
  });
}

/** Only who records the presence reads it (DEC-120 (c)). */
export function usePresence(shiftId: string | null | undefined) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "presence", shiftId],
    enabled: !!shiftId && can(PERM7.shiftManage),
    queryFn: async ({ signal }) => (await get7(`/production/shifts/${shiftId ?? ""}/presence`, g7.presence, undefined, signal)).data,
    ...LIVE,
  });
}

export function useHandover(id: string | null | undefined) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.shift, "handover", id],
    enabled: !!id && can(PERM7.shiftRead),
    queryFn: async ({ signal }) => (await get7(`/production/shift-handovers/${id ?? ""}`, g7.handover, undefined, signal)).data,
  });
}

/** The newest stops of a line (or of all lines the person may see). */
export function useStops(lineId?: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.stops, lineId ?? "all"],
    enabled: lineId !== "" && can(PERM7.downtimeRead),
    queryFn: async ({ signal }) => (await get7("/production/downtimes", g7.stopPage, { line_id: lineId, page_size: 100 }, signal)).data,
    ...LIVE,
  });
}

/** Every reason, also a retired one: to name what is already recorded. */
export function useReasonNames() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.ref, "reason-names"],
    enabled: can(PERM7.reasonRead),
    queryFn: async ({ signal }): Promise<ReadonlyMap<string, ReasonCode>> => new Map((await fetchAllOptions(async (p) => (await get7("/production/reason-codes", g7.reasonPage, p, signal)).data, 10)).items.map((r) => [r.reason_code_id, r])),
    staleTime: 60_000,
  });
}

// ------------------------------------------------------------------------------------------- maintenance (51)
export function useMachines7() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.maint, "machines"],
    enabled: can(PERM5.machineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get7("/maintenance/machines", g5.machinePage, p, signal)).data, 10),
    ...LIVE,
  });
}
export function useMachineStops() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.maint, "stops"],
    enabled: can(PERM5.machineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get7("/maintenance/downtimes", g5.downtimePage, { ...p, status: "OPEN" }, signal)).data, 10),
    ...LIVE,
  });
}
/** Every page of a dated list, with the time of the server when it read the last one and the monotonic clock of the page
 * at that moment, so that days are counted by the server (useServerNow). */
export interface Dated<T> {
  items: T[];
  as_of: string;
  here: number;
}
async function readDated<T>(fetchPage: (p: { cursor: string | undefined; page_size: number }) => Promise<DatedPage<T>>): Promise<Dated<T>> {
  let as_of = "";
  const all = await fetchAllOptions(async (p) => {
    const d = await fetchPage(p);
    as_of = d.as_of;
    return d;
  }, 10);
  return { items: all.items, as_of, here: performance.now() };
}
/** The time of the server, moved on by the monotonic clock every minute; the newest of the given lists counts. Null before
 * the first of them has come. The clock of the device takes no part (REV-1053). */
export function useServerNow(...reads: readonly ({ as_of: string; here: number } | undefined)[]): number | null {
  return useServerTick(60_000, reads);
}
/** The same with a tick of its own, where a minute is too coarse. */
export function useServerTick(tickMs: number, reads: readonly ({ as_of: string; here: number } | undefined)[]): number | null {
  const [here, setHere] = useState(() => performance.now());
  useEffect(() => {
    const id = window.setInterval(() => { setHere(performance.now()); }, tickMs);
    return () => { window.clearInterval(id); };
  }, [tickMs]);
  const last = reads.reduce((a, b) => (b && (!a || b.here > a.here) ? b : a), undefined);
  return last ? Date.parse(last.as_of) + Math.max(0, here - last.here) : null;
}
/** Every open order: the figures, the alerts and the next service of a machine need all of them. */
export function useOpenOrders() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.maint, "orders", "OPEN"],
    enabled: can(PERM7.repairRead),
    queryFn: ({ signal }) => readDated(async (p) => (await get7("/maintenance/orders", g7.repairPage, { ...p, status: "OPEN" }, signal)).data),
    ...LIVE,
  });
}
/** Ended orders, the newest first, page by page. */
export function useEndedOrders(status: OrderStatus, machineId: string) {
  const { can } = useAuth();
  return useInfiniteQuery({
    queryKey: [...K7.maint, "orders", status, machineId],
    enabled: status !== "OPEN" && can(PERM7.repairRead),
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam, signal }) => (await get7("/maintenance/orders", g7.repairPage, { status, machine_id: machineId || undefined, cursor: pageParam, page_size: 20 }, signal)).data,
    getNextPageParam: (last) => last.page.next_cursor ?? undefined,
  });
}
export function useInstruments() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.maint, "instruments"],
    enabled: can(PERM7.instrumentRead),
    queryFn: ({ signal }) => readDated(async (p) => (await get7("/maintenance/instruments", g7.instrumentPage, p, signal)).data),
    ...LIVE,
  });
}
/** The whole history of one instrument, the latest first; read again while a certificate waits for the virus scan. */
export function useCalibrations(instrumentId: string) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.maint, "calibrations", instrumentId],
    enabled: can(PERM7.instrumentRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get7(`/maintenance/instruments/${instrumentId}/calibrations`, g7.calibrationPage, p, signal)).data, 10),
    refetchInterval: (q) => (q.state.data?.items.some((c) => c.certificate_state === "CHECKING") ? 10_000 : false),
  });
}
/** The units a part need can be counted in: code and name only, under the right that records the need. The list of
 * materials stays with who may read the material master. */
export function useNeedUnits() {
  const { can } = useAuth();
  const query = useQuery({
    queryKey: [...K7.ref, "units"],
    enabled: can(PERM7.repairManage),
    queryFn: async ({ signal }): Promise<MaintenanceUnit[]> => (await get7("/maintenance/units", g7.units, undefined, signal)).data.items,
    staleTime: 300_000,
  });
  const why = query.isError ? "فهرست واحدها از سرور نرسید؛ قطعه ثبت نمی‌شود."
    : query.data?.length === 0 ? "هنوز هیچ واحدی در سامانه تعریف نشده است؛ قطعه ثبت نمی‌شود." : null;
  return { units: query.data ?? [], why, mayMaterials: can(PERM4.materialRead) };
}

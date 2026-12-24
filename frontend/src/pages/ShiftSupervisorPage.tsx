// Page 28 «داشبورد سرپرست خط و تحویل شیفت» (07.5; PHASE_07_DISCOVERY.md section 10).
//   * one shift a day: opened on its day, handed over by its supervisor (open work and stops are frozen by the server), and
//     accepted or disputed by the supervisor of the NEXT working day (DEC-118 (a)); the same person on both sides is marked;
//   * figures of one person: per operation, never summed, never ranked, no export (DEC-120 (c)); presence is yes / no;
//   * a stop of the line is recorded here with an approved reason (DEC-119 (a)); a wrong entry is reversed here after the
//     operator (DEC-117 (a));
//   * no SWU figure, no percent (DEC-113): «تعیین نشده».
// The rows are in the order of the people's names; there is no sorting by a figure.
import { useQuery } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { get5, g5, PERM5, type Downtime } from "../api/phase05";
import { g7, get7, K7, PERM7, send7, type Activity, type Handover, type LineRow, type Performance, type PerformanceRow, type PresenceBoard, type ProductionStop, type ReasonCode, type ShiftInstance, type ShiftPlan, type Station } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { useOnline } from "../lib/hooks";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel, type ToneLabel } from "../lib/labels";
import { clockFa, ENTRY_KIND, minutesFa, minutesInput, NO_SWU_WHY, pieces, SHIFT_STATUS, stopMinutes } from "../lib/labels07";
import { fetchAllOptions } from "../lib/paging";
import { useHandover, useLineBoard, useOpenActivities, usePerformance, usePresence, useReasonNames, useReasons, useShiftPlan, useShifts, useStations, useStops } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import { useSaver, type Save } from "../lib/useSaver";
import { Denied, InfoButtons, SearchField, StatusFilter } from "./engTemplate";
import { AlertsPanel, Bar7, CyclePanel, DataTime, EventsPanel, FactLines, Kpi7, NoSwu, OfflineStrip, ReasonChoices, RefreshButton, RulesPanel, SavedStrip, SaveState, StepDialog, T7Page, Table7, type Alert7, type CycleStep, type Event7 } from "./phase07Shared";

const TITLE = "داشبورد سرپرست خط و تحویل شیفت";
const OWNER = "مالک: تولید. منبع: شیفت باز خط، حضور ثبت‌شده، دفتر تعداد تولید و توقف‌ها. کارکرد هر نفر را خود او، سرپرست خط، مدیر تولید و مدیریت می‌بینند.";
const RULES = "شیفت در همان روز باز می‌شود. سرپرست، شیفت را با کار باز، توقف‌ها و یادداشت می‌بندد و سرپرست روز کاری بعد آن را می‌پذیرد یا مغایرت شمارش را ثبت می‌کند. تعداد عملیات‌های مختلف با هم جمع و نفرات با هم مقایسه نمی‌شوند. هدف اولیه و هدف اصلاح‌شده هر دو می‌مانند.";
const INV = [K7.shift, K7.stops, K7.lines];
const STATE: Record<string, ToneLabel> = {
  RUNNING: { label: "در حال انجام", tone: "info" },
  PAUSED: { label: "کار متوقف", tone: "warning" },
  DONE: { label: "کار ثبت شده", tone: "success" },
  PRESENT: { label: "حاضر", tone: "success" },
  ABSENT: { label: "غایب", tone: "neutral" },
  UNKNOWN: { label: "حضور ثبت نشده", tone: "neutral" },
};

type Open = "handover" | "receive" | "presence" | "stop" | "fix" | "target" | "open" | "withdraw" | "stops" | null;

export function ShiftSupervisorPage() {
  const { can } = useAuth();
  // management reads the figures without the rights on the shift (DEC-120 (c)); it finds the shift on the line board
  if (!can(PERM7.shiftRead) && !(can(PERM7.performanceRead) && can(PERM7.batchRead))) return <Denied testId="supervisor-page" page="صفحه ۲۸ · تولید" title={TITLE} />;
  return <Supervisor />;
}

function Supervisor() {
  const { me, can } = useAuth();
  const online = useOnline();
  const board = useLineBoard();
  const lines = linesOf(board.data?.items ?? []);
  const [picked, setPicked] = useState("");
  const line = lines.find((l) => l.line_id === picked) ?? lines[0] ?? null;
  const lineId = line?.line_id ?? "";
  const rows = (board.data?.items ?? []).filter((r) => r.line_id === lineId);

  const shifts = useShifts(lineId);
  const today = todayTehranIso(board.data ? new Date(board.data.as_of) : undefined);
  const known = (shifts.data?.items ?? []).filter((s) => s.status !== "WITHDRAWN");
  const shift = known.find((s) => s.business_date === today) ?? null;
  const earlier = known.filter((s) => s.business_date < today);
  // a day that was never handed over is still open: it is closed first
  const forgotten = earlier.find((s) => s.status === "OPEN") ?? null;
  const last = earlier.find((s) => s.handover_id !== null) ?? null;
  const shiftId = shift?.shift_instance_id ?? line?.shift_instance_id ?? null;

  const plan = useShiftPlan(lineId, shifts.isSuccess && shift === null);
  const presence = usePresence(shiftId);
  const perf = usePerformance(shiftId);
  const acts = useOpenActivities(K7.shift, { line_id: lineId }, lineId !== "");
  const stations = useStations(can(PERM7.stationRead) && lineId ? lineId : null);
  const stops = useStops(lineId);
  const reasons = useReasonNames();
  const lastHandover = useHandover(last?.handover_id);
  const ownHandover = useHandover(shift?.handover_id);

  const [open, setOpen] = useState<Open>(null);
  const [person, setPerson] = useState<string | null>(null);
  const [ending, setEnding] = useState<ProductionStop | null>(null);
  const close = useCallback(() => { setOpen(null); setEnding(null); setPerson(null); }, [setOpen, setEnding, setPerson]);
  const { intent, save, saved, setSaved, doing } = useSaver(INV, close);
  const show = (o: Open) => { intent.reset(); setOpen(o); };

  const manage = can(PERM7.shiftManage);
  const busy = intent.pending || intent.unsaved;
  const off = !online ? "ارتباط قطع است؛ چیزی ثبت نمی‌شود." : busy ? "ثبت قبلی هنوز تأیید نشده است." : null;
  const role = "این کار برای نقش شما نیست.";
  const closing = forgotten ?? shift;
  const handoverWhy = !manage ? role : off ?? (closing?.status === "OPEN" ? null : shift ? "شیفت امروز تحویل داده شده است." : "شیفت بازی برای این خط نیست.");
  const recordWhy = !can(PERM7.downtimeRecord) ? role : off ?? (lineId ? null : "خطی نیست.");
  const presentWhy = !manage ? role : off ?? (shift && shift.status !== "CLOSED" ? null : "شیفت بازی برای این خط نیست.");
  const fixWhy = !(can(PERM7.ledgerRead) && can(PERM7.ledgerReverse)) ? role : off ?? (rows.some((r) => r.work_batch_id) ? null : "کاری روی این خط نیست.");

  const people = peopleOf(perf.data, presence.data, acts.data ?? [], rows, stations.data ?? []);
  const here = presence.data?.people.filter((p) => p.present).length;
  const total = presence.data?.people.length;
  const working = new Set((acts.data ?? []).filter((a) => a.state === "RUNNING").flatMap((a) => a.participants.filter((p) => p.to_at === null).map((p) => p.member_id))).size;
  const openStops = (stops.data?.items ?? []).filter((x) => x.status === "OPEN");
  const outside = (stops.data?.items ?? []).filter((x) => x.status !== "CANCELLED" && reasons.data?.get(x.reason_code_id)?.outside_operator_control);
  const stopped = shift && stops.data && reasons.data && board.data ? stopMinutes(outside, shift.planned_start_at, board.data.as_of) : null;
  const elapsed = shift && board.data ? share(Date.parse(board.data.as_of) - Date.parse(shift.planned_start_at), Date.parse(shift.planned_end_at) - Date.parse(shift.planned_start_at)) : null;
  const targets = [...(shift?.targets ?? [])].sort((a, b) => a.revision_no - b.revision_no);
  const first = targets[0];
  const revised = targets.length > 1 ? targets[targets.length - 1] : undefined;
  const minutes = (v: string | undefined) => (v === undefined ? "ثبت نشده" : `${minutesFa(v)} نفر-دقیقه`);
  const inDialog = open !== null || ending !== null;
  const pendingFrom = last?.status === "HANDOVER_PENDING" ? last : null;
  const mayDecide = manage && shift?.supervisor_user_id === me?.user.user_id;

  return (
    <T7Page
      page="28"
      testId="supervisor-page"
      eyebrow="صفحه ۲۸ · ماژول مالک: تولید"
      title={TITLE}
      lead="نفرات، ایستگاه‌ها، توقف‌ها و گزارش تحویل شیفت؛ بدون مقایسه و رتبه‌بندی نفرات."
      actions={
        <>
          <InfoButtons owner={OWNER} rules={RULES} />
          <button type="button" className="btn btn--primary btn--compact" disabled={handoverWhy !== null} title={handoverWhy ?? undefined} onClick={() => { show("handover"); }} data-testid="handover-open">ثبت تحویل شیفت</button>
        </>
      }
      notices={
        <>
          <OfflineStrip />
          {inDialog ? null : <SaveState intent={intent} what={doing} />}
          <SavedStrip text={saved} onClose={() => { setSaved(null); }} />
        </>
      }
      kpiLabel="خلاصه شیفت"
      kpis={
        <>
          <Kpi7 label="نفرات حاضر" value={!manage ? "—" : presence.isLoading ? "…" : here === undefined || !presence.data?.recorded_at ? "—" : toFaDigits(here)} note={!manage ? "فقط سرپرست و مدیر تولید" : !shift ? "شیفت امروز باز نشده" : presence.data?.recorded_at ? `از ${toFaDigits(total ?? 0)} نفر خط` : "حضور هنوز ثبت نشده"} testId="kpi-present" />
          <Kpi7 label="خروجی استاندارد" value={<NoSwu />} note="منتظر عدد SWU" tone="good" testId="kpi-output" />
          <Kpi7 label="تحقق هدف" value={<NoSwu />} note="منتظر عدد SWU" tone="good" testId="kpi-achieved" />
          <Kpi7 label="توقف خارج از کنترل" value={stops.isLoading || reasons.isLoading ? "…" : stopped === null ? "—" : toFaDigits(stopped)} note={can(PERM7.downtimeRead) ? "دقیقه از شروع شیفت" : "برای نقش شما نیست"} tone="warn" testId="kpi-stopped" />
        </>
      }
      side={
        <>
          <section className="panel p3panel" aria-labelledby="oversight-title" data-fid="oversight" data-testid="oversight">
            <div className="p3panel__head"><h2 id="oversight-title">نظارت بر شیفت</h2>{shift ? <StatusChip {...toneLabel(SHIFT_STATUS, shift.status)} /> : null}</div>
            <DataView query={board} loading="در حال دریافت خط‌ها…" errorTitle="خط‌ها دریافت نشد">
              {() => (
                <>
                  <ul className="p7bars">
                    <Bar7 label="حضور" value={here === undefined || !presence.data?.recorded_at ? null : share(here, total ?? 0)} none={manage ? "ثبت نشده" : "—"} />
                    <Bar7 label="نفرات مشغول" value={total ? share(working, total) : null} none="—" tone="info" />
                    <Bar7 label="زمان شیفت" value={elapsed} none="شیفت باز نیست" tone="gold" />
                    <Bar7 label="تحقق هدف" value={null} none="تعیین نشده" />
                  </ul>
                  <FactLines
                    rows={[
                      {
                        label: "خط",
                        value: lines.length > 1 ? (
                          <select className="input p7pick" aria-label="انتخاب خط" value={lineId} disabled={intent.unsaved} onChange={(e) => { setPicked(e.target.value); }} data-testid="line-pick">
                            {lines.map((l) => <option key={l.line_id} value={l.line_id}>{l.line_title_fa}</option>)}
                          </select>
                        ) : line?.line_title_fa ?? "خطی برای شما ثبت نشده",
                        testId: "fact-line",
                      },
                      { label: "هدف اولیه", value: minutes(first?.target_person_min), testId: "target-first" },
                      { label: "هدف اصلاح‌شده", value: revised ? <span title={revised.reason}>{minutes(revised.target_person_min)}</span> : "تغییری ثبت نشده", testId: "target-revised" },
                      { label: "خروجی واقعی", value: <NoSwu /> },
                      { label: "شیفت بعد", value: shift?.status === "HANDOVER_PENDING" ? "منتظر تأیید سرپرست روز بعد" : "روز کاری بعد؛ نیازمند صورت‌جلسه", testId: "fact-next" },
                    ]}
                  />
                  <div className="p7tools">
                    {manage && shifts.isSuccess && !shift && lineId ? <button type="button" className="btn btn--primary btn--compact" disabled={off !== null} title={off ?? undefined} onClick={() => { show("open"); }} data-testid="shift-open">باز کردن شیفت امروز</button> : null}
                    {can(PERM7.targetManage) && shift ? <button type="button" className="btn btn--outline btn--compact" disabled={off !== null || shift.status !== "OPEN"} title={off ?? undefined} onClick={() => { show("target"); }} data-testid="target-open">{first ? "اصلاح هدف" : "ثبت هدف"}</button> : null}
                    {shift?.status === "OPEN" && shift.supervisor_user_id === me?.user.user_id && targets.length === 0 && !presence.data?.recorded_at ? <button type="button" className="btn btn--link btn--small" disabled={off !== null} onClick={() => { show("withdraw"); }} data-testid="withdraw-open">شیفت اشتباه باز شد</button> : null}
                  </div>
                </>
              )}
            </DataView>
          </section>
          <AlertsPanel
            loading={board.isPending}
            items={alertsOf({ shift, forgotten, pendingFrom, mayDecide, lastHandover: lastHandover.data, ownHandover: ownHandover.data, plan: plan.data, openStops, reasons: reasons.data, off, manage, noReasons: reasons.isSuccess && ![...reasons.data.values()].some((r) => r.kind === "LINE_STOP" && r.status === "ACTIVE"), record: recordWhy === null, onReceive: () => { show("receive"); }, onStops: () => { show("stops"); } })}
          />
        </>
      }
      main={
        <>
          <CyclePanel hint="Attendance + OPC + Targets + Downtime" steps={cycle(shift, presence.data, acts.data ?? [], perf.data)} />
          <People
            query={shiftId ? perf : board}
            at={shiftId ? perf.data?.as_of : board.data?.as_of}
            rows={people}
            empty={shiftId ? "برای این شیفت هنوز کاری ثبت نشده است." : "شیفتی برای این خط باز نیست."}
            truncated={perf.data?.truncated ?? false}
            onPerson={setPerson}
            tools={
              <>
                <Tool label="حضور و غیاب" why={presentWhy} onClick={() => { show("presence"); }} testId="presence-open" />
                <Tool label="توقف خط" why={recordWhy} onClick={() => { show("stop"); }} testId="stop-open" />
                <Tool label="اصلاح ثبت" why={fixWhy} onClick={() => { show("fix"); }} testId="fix-open" />
              </>
            }
          />
        </>
      }
      bottom={
        <>
          <EventsPanel loading={shifts.isLoading} empty="رویدادی برای این شیفت نیست." items={eventsOf(targets, stops.data?.items ?? [], shift, ownHandover.data, reasons.data)} />
          <RulesPanel items={["هدف اولیه و اصلاح‌شده و دلیل تغییر هر دو حفظ می‌شوند.", "گزارش سرپرست حقوق کسی را تغییر نمی‌دهد و خروجی فایل ندارد.", "تحویل‌گیرنده، سرپرست روز کاری بعد است."]} />
        </>
      }
    >
      {open === "handover" && closing ? <HandoverDialog shift={closing} rows={closing === shift ? rows : []} acts={closing === shift ? acts.data ?? [] : []} stops={openStops.length} forgotten={closing === forgotten} intent={intent} save={save} onClose={close} /> : null}
      {open === "receive" && lastHandover.data && pendingFrom ? <ReceiveDialog handover={lastHandover.data} from={pendingFrom} giver={lastHandover.data.given_by === me?.user.user_id} intent={intent} save={save} onClose={close} /> : null}
      {open === "presence" && presence.data ? <PresenceDialog board={presence.data} intent={intent} save={save} onClose={close} /> : null}
      {open === "stop" ? <StopDialog lineId={lineId} stations={stations.data ?? []} now={board.data?.as_of} intent={intent} save={save} onClose={close} /> : null}
      {open === "stops" ? <StopsDialog stops={openStops} reasons={reasons.data} onEnd={(x) => { setOpen(null); setEnding(x); }} onClose={close} /> : null}
      {ending ? <EndStopDialog stop={ending} name={reasons.data?.get(ending.reason_code_id)?.title_fa ?? "توقف"} intent={intent} save={save} onClose={close} /> : null}
      {open === "fix" ? <FixDialog rows={rows} intent={intent} save={save} onClose={close} /> : null}
      {open === "target" && shift ? <TargetDialog shift={shift} intent={intent} save={save} onClose={close} /> : null}
      {open === "open" ? <OpenDialog lineId={lineId} plan={plan} intent={intent} save={save} onClose={close} /> : null}
      {open === "withdraw" && shift ? (
        <ReasonDialog title="شیفت اشتباه باز شد" description={<>این شیفت برگردانده می‌شود و سرپرست درست می‌تواند آن را باز کند.{intent.unsaved ? <SaveState intent={intent} /> : null}</>} submitLabel="برگرداندن شیفت" action={intent.unsaved ? { ...intent, error: null } : intent} onClose={close} onSubmit={(reason) => save("برگرداندن شیفت", "شیفت برگردانده شد.", (key) => send7(`/production/shifts/${shift.shift_instance_id}/withdraw`, g7.shift, { reason }, key, shift.row_version))} testId="withdraw-dialog" />
      ) : null}
      {person ? <PersonDialog rows={(perf.data?.rows ?? []).filter((r) => r.member_id === person)} onClose={close} /> : null}
    </T7Page>
  );
}

// ------------------------------------------------------------------------------------------- pure helpers
function linesOf(items: readonly LineRow[]): LineRow[] {
  const seen = new Map<string, LineRow>();
  for (const r of items) if (!seen.has(r.line_id)) seen.set(r.line_id, r);
  return [...seen.values()];
}
const share = (part: number, whole: number): number | null => (whole > 0 ? Math.min(1, Math.max(0, part / whole)) : null);

interface PersonLine {
  key: string;
  member: string;
  name: string;
  operation: string;
  station: string;
  serial: string;
  state: string;
  figures: boolean;
}
/** One line per person and operation, then the people without work. In the order the server gives (by name). */
function peopleOf(perf: Performance | undefined, presence: PresenceBoard | undefined, acts: readonly Activity[], rows: readonly LineRow[], stations: readonly Station[]): PersonLine[] {
  const out: PersonLine[] = [];
  const at = new Map(rows.map((r) => [r.batch_operation_id, r]));
  for (const r of perf?.rows ?? []) {
    const a = acts.find((x) => x.participants.some((p) => p.member_id === r.member_id && p.to_at === null) && at.get(x.batch_operation_id)?.opc_operation_id === r.opc_operation_id);
    out.push({
      key: `${r.member_id}/${r.opc_operation_id}`,
      member: r.member_id,
      name: r.display_label,
      operation: r.operation_title_fa,
      station: stations.find((s) => s.station_id === a?.station_id)?.title_fa ?? "—",
      serial: (a && at.get(a.batch_operation_id)?.serial_number) ?? "—",
      state: a ? a.state : "DONE",
      figures: true,
    });
  }
  for (const p of presence?.people ?? []) {
    if (out.some((x) => x.member === p.member_id)) continue;
    out.push({ key: p.member_id, member: p.member_id, name: p.display_label, operation: "", station: "—", serial: "—", state: p.present === null ? "UNKNOWN" : p.present ? "PRESENT" : "ABSENT", figures: false });
  }
  return out.sort((a, b) => a.name.localeCompare(b.name, "fa")); // by name, never by a figure (DEC-120 (c))
}

function cycle(shift: ShiftInstance | null, presence: PresenceBoard | undefined, acts: readonly Activity[], perf: Performance | undefined): CycleStep[] {
  const began = acts.length > 0 || (perf?.rows.length ?? 0) > 0;
  const over = shift?.status === "HANDOVER_PENDING" || shift?.status === "CLOSED";
  return [
    { label: "حضور و غیاب", icon: "user", state: presence?.recorded_at ? "done" : shift && !over ? "now" : "todo", note: presence?.recorded_at ? "ثبت شده" : "ثبت نشده" },
    { label: "تخصیص اپراتور", icon: "clipboard", state: began ? "done" : "todo", note: began ? "با شروع کار هر نفر" : "منتظر شروع کار" },
    { label: "اجرای عملیات", icon: "bolt", state: over ? "done" : acts.length > 0 ? "now" : "todo", note: acts.length > 0 ? `${toFaDigits(acts.length)} کار باز` : "کار بازی نیست" },
    { label: "کنترل کیفیت", icon: "quality", state: "todo", note: "بخش کیفیت: در دست ساخت" },
    { label: "تحویل شیفت", icon: "arrowLeft", state: shift?.status === "CLOSED" ? "done" : shift?.status === "HANDOVER_PENDING" ? "now" : "todo", note: shift ? toneLabel(SHIFT_STATUS, shift.status).label : "شیفت باز نشده" },
  ];
}

interface AlertIn {
  shift: ShiftInstance | null;
  forgotten: ShiftInstance | null;
  pendingFrom: ShiftInstance | null;
  mayDecide: boolean;
  lastHandover: Handover | undefined;
  ownHandover: Handover | undefined;
  plan: ShiftPlan | undefined;
  openStops: readonly ProductionStop[];
  reasons: ReadonlyMap<string, ReasonCode> | undefined;
  off: string | null;
  manage: boolean;
  noReasons: boolean;
  record: boolean;
  onReceive: () => void;
  onStops: () => void;
}
function alertsOf(x: AlertIn): Alert7[] {
  const out: Alert7[] = [];
  if (x.forgotten) out.push({ key: "forgotten", tone: "danger", text: `شیفت ${formatJalaliDate(x.forgotten.business_date)} هنوز تحویل داده نشده است؛ اول آن را تحویل دهید.` });
  if (x.pendingFrom)
    out.push({
      key: "pending",
      tone: "decision",
      text: x.shift ? `شیفت ${formatJalaliDate(x.pendingFrom.business_date)} منتظر تأیید سرپرست امروز است.` : `شیفت ${formatJalaliDate(x.pendingFrom.business_date)} منتظر تأیید است؛ اول شیفت امروز باز شود.`,
      ...(x.mayDecide ? { action: <button type="button" className="btn btn--outline btn--small" disabled={x.off !== null} onClick={x.onReceive} data-testid="receive-open">بررسی و دریافت</button> } : {}),
    });
  if (x.openStops.length > 0)
    out.push({
      key: "stops",
      tone: "danger",
      text: `${toFaDigits(x.openStops.length)} توقف باز: ${x.openStops.slice(0, 2).map((s) => `${x.reasons?.get(s.reason_code_id)?.title_fa ?? "توقف"} از ${clockFa(s.started_at)}`).join("، ")}`,
      ...(x.record ? { action: <button type="button" className="btn btn--outline btn--small" disabled={x.off !== null} onClick={x.onStops} data-testid="stops-open">پایان توقف</button> } : {}),
    });
  if (!x.shift && x.plan?.calendar_approved === false) out.push({ key: "calendar", tone: "danger", text: "این خط تقویم کاری تأییدشده ندارد؛ شیفت باز نمی‌شود." });
  if (!x.shift && x.plan?.calendar_approved && x.plan.shifts.length === 0) out.push({ key: "dayoff", tone: "info", text: "امروز در تقویم این خط روز کاری نیست." });
  if (x.lastHandover?.status === "DISPUTED") out.push({ key: "disputed", tone: "danger", text: "تحویل شیفت قبل با مغایرت شمارش بسته شد؛ تعداد با «اصلاح ثبت» درست می‌شود." });
  if (x.lastHandover?.same_person) out.push({ key: "same", tone: "decision", text: "تحویل‌دهنده و گیرنده شیفت قبل یک نفر بودند." });
  if (x.ownHandover?.open_activity_ids.length) out.push({ key: "running", tone: "decision", text: `${toFaDigits(x.ownHandover.open_activity_ids.length)} کار هنگام تحویل باز بود.` });
  if (x.manage && x.noReasons) out.push({ key: "reasons", tone: "decision", text: "فهرست علت‌های توقف خط هنوز تأیید نشده است (DEC-119)؛ توقف خط ثبت نمی‌شود." });
  return out;
}

function eventsOf(targets: ShiftInstance["targets"], stops: readonly ProductionStop[], shift: ShiftInstance | null, h: Handover | undefined, reasons: ReadonlyMap<string, ReasonCode> | undefined): Event7[] {
  const from = shift ? Date.parse(shift.planned_start_at) : Number.POSITIVE_INFINITY;
  const items: (Event7 & { t: string })[] = [];
  for (const t of targets) items.push({ key: `t${String(t.revision_no)}`, t: t.created_at, at: clockFa(t.created_at), text: t.revision_no === 1 ? "هدف شیفت ثبت شد" : `هدف اصلاح شد: ${t.reason}`, tone: "ok" });
  for (const s of stops) {
    if (Date.parse(s.started_at) < from || s.status === "CANCELLED") continue;
    const name = reasons?.get(s.reason_code_id)?.title_fa ?? "توقف";
    items.push({ key: `s${s.production_downtime_id}`, t: s.started_at, at: clockFa(s.started_at), text: `توقف خط: ${name}`, tone: "warn" });
    if (s.ended_at) items.push({ key: `e${s.production_downtime_id}`, t: s.ended_at, at: clockFa(s.ended_at), text: `پایان توقف: ${name}`, tone: "ok" });
  }
  if (h) items.push({ key: "h", t: h.submitted_at, at: clockFa(h.submitted_at), text: "شیفت تحویل داده شد", tone: "ok" });
  return items.sort((a, b) => Date.parse(b.t) - Date.parse(a.t));
}

// ------------------------------------------------------------------------------------------- the table
function Tool({ label, why, onClick, testId }: { label: string; why: string | null; onClick: () => void; testId: string }) {
  return <button type="button" className="btn btn--outline btn--compact" disabled={why !== null} title={why ?? undefined} onClick={onClick} data-testid={testId}>{label}</button>;
}

function People({ query, at, rows, empty, truncated, onPerson, tools }: { query: ReturnType<typeof usePerformance> | ReturnType<typeof useLineBoard>; at: string | undefined; rows: PersonLine[]; empty: string; truncated: boolean; onPerson: (id: string) => void; tools: React.ReactNode }) {
  const [term, setTerm] = useState("");
  const [state, setState] = useState("");
  const t = toFaDigits(term.trim());
  const shown = rows.filter((r) => (!t || toFaDigits(`${r.name} ${r.operation} ${r.station} ${r.serial}`).includes(t)) && (!state || r.state === state));
  return (
    <Table7 title="عملکرد و وضعیت اپراتورهای شیفت" titleId="people-title" actions={<>{tools}<RefreshButton query={query} /></>} filters={<><SearchField value={term} onChange={setTerm} placeholder="نام یا ایستگاه" /><StatusFilter value={state} onChange={setState} options={STATE} /></>} note={<DataTime query={query} at={at} />}>
      <DataView<unknown> query={query} loading="در حال دریافت نفرات…" errorTitle="نفرات شیفت دریافت نشد">
        {() => (
          <TableWrap>
            <table className="p3table p7table" data-testid="people-table">
              <thead><tr><th scope="col">اپراتور</th><th scope="col">ایستگاه</th><th scope="col">سریال</th><th scope="col">هدف اولیه</th><th scope="col">هدف اصلاح‌شده</th><th scope="col">SWU واقعی</th><th scope="col">وضعیت</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.key} data-testid="person-row">
                    <td>{r.figures ? <button type="button" className="btn btn--link btn--small" onClick={() => { onPerson(r.member); }} data-testid="person-open">{r.name}</button> : r.name}{r.operation ? <small className="cell-sub">{r.operation}</small> : null}</td>
                    <td>{r.station}</td>
                    <td><bdi dir="ltr">{toFaDigits(r.serial)}</bdi></td>
                    <td><NoSwu /></td>
                    <td><NoSwu /></td>
                    <td><NoSwu /></td>
                    <td><StatusChip {...toneLabel(STATE, r.state)} /></td>
                  </tr>
                ))}
                {shown.length === 0 ? <tr><td colSpan={7} className="table__empty" data-testid="people-empty">{rows.length > 0 ? "نفری با این جستجو نیست." : empty}</td></tr> : null}
              </tbody>
            </table>
            {truncated ? <p className="field__hint">همه ردیف‌ها نشان داده نشده‌اند.</p> : null}
          </TableWrap>
        )}
      </DataView>
    </Table7>
  );
}

function PersonDialog({ rows, onClose }: { rows: PerformanceRow[]; onClose: () => void }) {
  return (
    <Dialog title={`کارکرد ${rows[0]?.display_label ?? ""} در این شیفت`} onClose={onClose} testId="person-dialog">
      <TableWrap>
        <table className="p3table p7table">
          <thead><tr><th scope="col">عملیات</th><th scope="col">سالم</th><th scope="col">ضایعات</th><th scope="col">دوباره‌کاری</th><th scope="col">دقیقه کار</th><th scope="col">توقف خارج از کنترل (دقیقه)</th><th scope="col">SWU</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.opc_operation_id}>
                <td>{r.operation_title_fa}{r.group_work ? <small className="cell-sub">کار گروهی؛ تعداد تقسیم نشده</small> : null}</td>
                <td>{toFaDigits(r.good_qty)}</td>
                <td>{toFaDigits(r.scrap_qty)}</td>
                <td>{toFaDigits(r.rework_qty)}</td>
                <td>{minutesFa(r.worked_person_min)}</td>
                <td>{minutesFa(r.excluded_stop_min)}</td>
                <td><NoSwu /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="field__hint">تعداد عملیات‌های مختلف با هم جمع نمی‌شود و نفرات با هم مقایسه نمی‌شوند. {NO_SWU_WHY}</p>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- actions
interface Act { intent: Intent; save: Save; onClose: () => void }

function OpenDialog({ lineId, plan, intent, save, onClose }: Act & { lineId: string; plan: ReturnType<typeof useShiftPlan> }) {
  const free = plan.data?.shifts.filter((s) => s.shift_instance_id === null) ?? [];
  const [id, setId] = useState("");
  const pick = free.find((s) => s.shift_id === id) ?? (free.length === 1 ? free[0] : undefined);
  return (
    <StepDialog title="باز کردن شیفت امروز" onClose={onClose} intent={intent} testId="shift-open-dialog" submit="باز کردن شیفت" disabled={!pick} onSubmit={() => save("باز کردن شیفت", "شیفت امروز باز شد و سرپرست آن شما هستید.", (key) => send7("/production/shifts", g7.shift, { line_id: lineId, business_date: plan.data?.business_date, shift_id: pick?.shift_id }, key))}>
      <DataView query={plan} loading="در حال دریافت تقویم خط…" errorTitle="تقویم خط دریافت نشد">
        {(p) =>
          !p.calendar_approved ? <p className="p6warn" role="status">این خط تقویم کاری تأییدشده ندارد. مدیر تولید باید تقویم را تأیید کند.</p>
          : free.length === 0 ? <p className="p6warn" role="status">امروز در تقویم این خط شیفتی برای باز کردن نیست.</p>
          : free.length === 1 && pick ? <p className="lead" data-testid="shift-plan">{pick.title_fa}، {formatJalaliDate(p.business_date)}، از {clockFa(pick.planned_start_at)} تا {clockFa(pick.planned_end_at)}. سرپرست این شیفت شما می‌شوید.</p>
          : (
            <Field label="شیفت تقویم">
              {(fid) => <select id={fid} className="input p7select" value={id} onChange={(e) => { setId(e.target.value); }}><option value="">انتخاب کنید</option>{free.map((s) => <option key={s.shift_id} value={s.shift_id}>{s.title_fa}</option>)}</select>}
            </Field>
          )}
      </DataView>
    </StepDialog>
  );
}

function HandoverDialog({ shift, rows, acts, stops, forgotten, intent, save, onClose }: Act & { shift: ShiftInstance; rows: readonly LineRow[]; acts: readonly Activity[]; stops: number; forgotten: boolean }) {
  const [note, setNote] = useState("");
  const work = rows.filter((r) => r.batch_operation_id !== null);
  return (
    <StepDialog title={`تحویل شیفت ${formatJalaliDate(shift.business_date)}`} onClose={onClose} intent={intent} testId="handover-dialog" submit="بستن و تحویل شیفت" onSubmit={() => save("تحویل شیفت", "شیفت تحویل داده شد. سرپرست روز کاری بعد آن را تأیید می‌کند.", (key) => send7(`/production/shifts/${shift.shift_instance_id}/handover`, g7.handover, { note: note.trim() }, key, shift.row_version))}>
      {forgotten ? <p className="p6warn" role="status">این شیفت از روز قبل باز مانده است.</p> : (
        <FactLines
          rows={[
            { label: "عملیات باز روی خط", value: `${toFaDigits(work.length)} عملیات`, testId: "handover-work" },
            { label: "کار در حال انجام یا متوقف", value: `${toFaDigits(acts.length)} کار`, testId: "handover-running" },
            { label: "توقف باز", value: `${toFaDigits(stops)} توقف` },
          ]}
        />
      )}
      <Field label="یادداشت برای سرپرست روز بعد (اختیاری)">
        {(id) => <textarea id={id} className="input" rows={3} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="handover-note" />}
      </Field>
      <p className="field__hint">کار باز، توقف‌ها و تعدادها همان‌طور که هستند ثبت می‌شوند و بعداً عوض نمی‌شوند. پس از تحویل، ثبت اشتباه این شیفت را فقط مدیر تولید اصلاح می‌کند.</p>
    </StepDialog>
  );
}

function ReceiveDialog({ handover, from, giver, intent, save, onClose }: Act & { handover: Handover; from: ShiftInstance; giver: boolean }) {
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const typed = Object.entries(counts).filter(([, v]) => v.trim() !== "");
  const bad = typed.some(([, v]) => pieces(v, 0) === null);
  const list = typed.map(([id, v]) => ({ batch_operation_id: id, counted_qty: pieces(v, 0) }));
  const differs = list.some((c) => handover.wip_lines.find((l) => l.batch_operation_id === c.batch_operation_id)?.ready_qty !== c.counted_qty);
  const decide = (verb: "accept" | "dispute") =>
    save(verb === "accept" ? "پذیرش تحویل" : "ثبت مغایرت", verb === "accept" ? "تحویل شیفت پذیرفته شد." : "مغایرت شمارش ثبت و شیفت بسته شد. تعداد با «اصلاح ثبت» درست می‌شود.", (key) => send7(`/production/shift-handovers/${handover.handover_id}/${verb}`, g7.handover, { counts: list, note: note.trim() }, key, handover.row_version));
  return (
    <Dialog title={`دریافت شیفت ${formatJalaliDate(from.business_date)}`} onClose={onClose} testId="receive-dialog">
      {intent.unsaved ? null : (
        <>
          {giver ? <p className="p6warn" role="status" data-testid="same-person">تحویل‌دهنده هم شما هستید؛ این در سابقه علامت می‌خورد و مدیر تولید آن را می‌بیند.</p> : null}
          <FactLines
            rows={[
              { label: "زمان تحویل", value: formatJalaliDateTime(handover.submitted_at) },
              { label: "کار باز هنگام تحویل", value: `${toFaDigits(handover.open_activity_ids.length)} کار، ${toFaDigits(handover.open_downtime_ids.length)} توقف` },
              { label: "یادداشت", value: handover.note || "ندارد" },
            ]}
          />
          <TableWrap>
            <table className="p3table p7table" data-testid="receive-table">
              <thead><tr><th scope="col">سریال</th><th scope="col">عملیات</th><th scope="col">آماده کار</th><th scope="col">دوباره‌کاری باز</th><th scope="col">نزد کیفیت</th><th scope="col">شمارش شما</th></tr></thead>
              <tbody>
                {handover.wip_lines.map((l) => (
                  <tr key={l.batch_operation_id}>
                    <td><bdi dir="ltr">{toFaDigits(l.serial_number)}</bdi></td>
                    <td>{l.operation_title_fa}</td>
                    <td>{toFaDigits(l.ready_qty)}</td>
                    <td>{toFaDigits(l.rework_open_qty)}</td>
                    <td>{toFaDigits(l.qc_undecided_qty)}</td>
                    <td><input className="input p7count" inputMode="numeric" autoComplete="off" maxLength={8} aria-label={`شمارش ${l.operation_title_fa} سریال ${toFaDigits(l.serial_number)}`} aria-invalid={(counts[l.batch_operation_id] ?? "") !== "" && pieces(counts[l.batch_operation_id] ?? "", 0) === null} value={counts[l.batch_operation_id] ?? ""} onChange={(e) => { setCounts((c) => ({ ...c, [l.batch_operation_id]: toFaDigits(e.target.value) })); }} data-testid="receive-count" /></td>
                  </tr>
                ))}
                {handover.wip_lines.length === 0 ? <tr><td colSpan={6} className="table__empty">کار بازی تحویل داده نشده است.</td></tr> : null}
              </tbody>
            </table>
          </TableWrap>
          <Field label="یادداشت (اختیاری)">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
          <p className="field__hint">شمارش اختیاری است. مغایرت، تعداد را عوض نمی‌کند؛ فقط شمارش شما را ثبت می‌کند.</p>
        </>
      )}
      <SaveState intent={intent} what="دریافت شیفت" />
      <div className="form__actions">
        {intent.unsaved ? null : (
          <>
            <button type="button" className="btn btn--primary p7step__go" disabled={intent.pending || bad || differs} title={differs ? "شمارش شما با تعداد تحویلی یکی نیست." : undefined} onClick={() => void decide("accept")} data-testid="receive-accept">می‌پذیرم</button>
            <button type="button" className="btn btn--outline p7step__go" disabled={intent.pending || bad || !differs} title={differs ? undefined : "اول شمارشی را که فرق دارد بنویسید."} onClick={() => void decide("dispute")} data-testid="receive-dispute">مغایرت دارد</button>
          </>
        )}
        <button type="button" className="btn btn--secondary p7step__go" onClick={onClose} disabled={intent.pending}>بستن</button>
      </div>
    </Dialog>
  );
}

function PresenceDialog({ board, intent, save, onClose }: Act & { board: PresenceBoard }) {
  const [marks, setMarks] = useState<Record<string, boolean>>({});
  const entries = board.people.flatMap((p) => { const v = marks[p.member_id]; return v === undefined || v === p.present ? [] : [{ member_id: p.member_id, present: v }]; });
  return (
    <StepDialog title="حضور و غیاب" onClose={onClose} intent={intent} testId="presence-dialog" submit="ثبت حضور" disabled={entries.length === 0} onSubmit={() => save("حضور و غیاب", "حضور ثبت شد.", (key) => send7(`/production/shifts/${board.shift_instance_id}/presence`, g7.presenceResult, { entries }, key, board.row_version))}>
      {board.people.length === 0 ? <p className="p6warn" role="status">نفری برای این خط ثبت نشده است.</p> : null}
      <ul className="p7presence">
        {board.people.map((p) => {
          const v = marks[p.member_id] ?? p.present;
          return (
            <li key={p.member_id} className="p7presence__row" data-testid="presence-row">
              <span id={`pr-${p.member_id}`}>{p.display_label}</span>
              <span className="p7presence__pick" role="radiogroup" aria-labelledby={`pr-${p.member_id}`}>
                {([[true, "حاضر"], [false, "غایب"]] as const).map(([x, label]) => (
                  <label key={label} className="p7presence__opt"><input type="radio" name={p.member_id} checked={v === x} onChange={() => { setMarks((m) => ({ ...m, [p.member_id]: x })); }} />{label}</label>
                ))}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="field__hint">فقط حاضر یا غایب؛ دلیل غیبت پرسیده و نگه داشته نمی‌شود.</p>
    </StepDialog>
  );
}

function TargetDialog({ shift, intent, save, onClose }: Act & { shift: ShiftInstance }) {
  const [text, setText] = useState("");
  const [why, setWhy] = useState("");
  const value = minutesInput(text);
  return (
    <StepDialog title={shift.targets.length > 0 ? "اصلاح هدف شیفت" : "ثبت هدف شیفت"} onClose={onClose} intent={intent} testId="target-dialog" submit="ثبت هدف" disabled={!value || why.trim().length < 3} onSubmit={() => save("هدف شیفت", "هدف ثبت شد؛ هدف قبلی در سابقه می‌ماند.", (key) => send7(`/production/shifts/${shift.shift_instance_id}/targets`, g7.shift, { target_person_min: value, reason: why.trim() }, key))}>
      <Field label="هدف (نفر-دقیقه، نه SWU)">{(id) => <input id={id} className="input p7select" inputMode="decimal" autoComplete="off" value={text} onChange={(e) => { setText(toFaDigits(e.target.value)); }} data-testid="target-minutes" />}</Field>
      <Field label="دلیل">{(id) => <input id={id} className="input" maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} data-testid="target-reason" />}</Field>
    </StepDialog>
  );
}

function useMachineStops(lineId: string, enabled: boolean) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.stops, "machines", lineId],
    enabled: enabled && can(PERM5.machineRead),
    queryFn: async ({ signal }): Promise<{ stop: Downtime; name: string }[]> => {
      const [stops, machines] = await Promise.all([
        fetchAllOptions(async (p) => (await get5("/maintenance/downtimes", g5.downtimePage, { ...p, status: "OPEN" }, signal)).data, 5),
        fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, p, signal)).data, 5),
      ]);
      return stops.items.flatMap((s) => { const m = machines.items.find((x) => x.machine_id === s.machine_id && x.home_line_id === lineId); return m ? [{ stop: s, name: m.title_fa }] : []; });
    },
  });
}

function StopDialog({ lineId, stations, now, intent, save, onClose }: Act & { lineId: string; stations: readonly Station[]; now: string | undefined }) {
  const [reason, setReason] = useState("");
  const [at, setAt] = useState<"reason" | "when">("reason");
  const [ago, setAgo] = useState("۰");
  const [station, setStation] = useState("");
  const [machine, setMachine] = useState("");
  const [opened] = useState(() => (now ? Math.max(Date.parse(now), Date.now()) : Date.now()));
  const reasons = useReasons("LINE_STOP");
  const picked = reasons.data?.find((r) => r.reason_code_id === reason);
  const machines = useMachineStops(lineId, picked?.needs_machine ?? false);
  const minutes = pieces(ago, 0);
  if (at === "reason") {
    return (
      <StepDialog key="reason" title="توقف خط — علت" onClose={onClose} intent={intent} testId="stop-dialog" submit="بعدی: زمان" disabled={!reason} onSubmit={() => { setAt("when"); return Promise.resolve(true); }}>
        <ReasonChoices kind="LINE_STOP" legend="علت توقف" value={reason} onChange={setReason} empty="فهرست علت‌های توقف خط هنوز از کارخانه گرفته نشده است (DEC-119)؛ توقف بدون علت ثبت نمی‌شود." />
      </StepDialog>
    );
  }
  // the start is fixed when the dialog opens, so a retry sends the same time
  const started = new Date(opened - (minutes ?? 0) * 60_000 - 1000).toISOString();
  return (
    <StepDialog key="when" title="توقف خط — زمان" onClose={onClose} intent={intent} testId="stop-dialog" submit="ثبت توقف خط" disabled={minutes === null || (picked?.needs_machine === true && !machine)} onSubmit={() => save("توقف خط", "توقف خط ثبت شد.", (key) => send7("/production/downtimes", g7.stop, { line_id: lineId, station_id: station || null, activity_id: null, reason_code_id: reason, machine_downtime_id: picked?.needs_machine ? machine : null, started_at: started }, key))}>
      <p className="lead">{picked?.title_fa}</p>
      <Field label="چند دقیقه پیش شروع شد؟">{(id) => <input id={id} className="input p7select" inputMode="numeric" autoComplete="off" maxLength={4} value={ago} onChange={(e) => { setAgo(toFaDigits(e.target.value)); }} data-testid="stop-ago" />}</Field>
      <Field label="ایستگاه (خالی: کل خط)">{(id) => <select id={id} className="input p7select" value={station} onChange={(e) => { setStation(e.target.value); }}><option value="">کل خط</option>{stations.map((s) => <option key={s.station_id} value={s.station_id}>{s.title_fa}</option>)}</select>}</Field>
      {picked?.needs_machine ? (
        <DataView query={machines} loading="در حال دریافت خرابی‌ها…" errorTitle="خرابی ماشین‌ها دریافت نشد">
          {(rows) => rows.length === 0 ? <p className="p6warn" role="status">برای ماشین‌های این خط توقفی در نگهداری ثبت نشده است؛ اول خرابی ماشین ثبت شود.</p> : <Field label="توقف ماشین در نگهداری">{(id) => <select id={id} className="input p7select" value={machine} onChange={(e) => { setMachine(e.target.value); }}><option value="">انتخاب کنید</option>{rows.map((m) => <option key={m.stop.downtime_id} value={m.stop.downtime_id}>{`${m.name} از ${clockFa(m.stop.start_at)}`}</option>)}</select>}</Field>}
        </DataView>
      ) : null}
      <p className="field__hint">کار باز نفرات با این ثبت متوقف نمی‌شود؛ هر اپراتور کار خود را در ترمینال متوقف می‌کند.</p>
    </StepDialog>
  );
}

function StopsDialog({ stops, reasons, onEnd, onClose }: { stops: readonly ProductionStop[]; reasons: ReadonlyMap<string, ReasonCode> | undefined; onEnd: (s: ProductionStop) => void; onClose: () => void }) {
  return (
    <Dialog title="توقف‌های باز" onClose={onClose} testId="stops-dialog">
      <ul className="p7presence">
        {stops.map((s) => (
          <li key={s.production_downtime_id} className="p7presence__row" data-testid="open-stop">
            <span>{reasons?.get(s.reason_code_id)?.title_fa ?? "توقف"} — از {formatJalaliDateTime(s.started_at)}</span>
            <button type="button" className="btn btn--outline" onClick={() => { onEnd(s); }} data-testid="stop-end">پایان یا لغو</button>
          </li>
        ))}
      </ul>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

function EndStopDialog({ stop, name, intent, save, onClose }: Act & { stop: ProductionStop; name: string }) {
  const [wrong, setWrong] = useState(false);
  const [why, setWhy] = useState("");
  const [ended] = useState(() => new Date(Date.now() - 1000).toISOString());
  const path = `/production/downtimes/${stop.production_downtime_id}`;
  if (wrong) {
    return (
      <StepDialog key="wrong" title="لغو توقف اشتباه" onClose={onClose} intent={intent} testId="stop-end-dialog" submit="لغو این توقف" disabled={why.trim().length < 3} onSubmit={() => save("لغو توقف", "توقف اشتباه لغو شد و در سابقه می‌ماند.", (key) => send7(`${path}/cancel`, g7.stop, { reason: why.trim() }, key, stop.row_version))}>
        <Field label="دلیل">{(id) => <input id={id} className="input" maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} />}</Field>
      </StepDialog>
    );
  }
  return (
    <StepDialog key="end" title="پایان توقف" onClose={onClose} intent={intent} testId="stop-end-dialog" submit="توقف تمام شد" onSubmit={() => save("پایان توقف", "پایان توقف ثبت شد.", (key) => send7(`${path}/resolve`, g7.stop, { ended_at: ended }, key, stop.row_version))}>
      <p className="lead">{name}، از {clockFa(stop.started_at)} تا همین حالا.</p>
      <button type="button" className="btn btn--link" onClick={() => { setWrong(true); }}>این توقف اشتباه ثبت شده بود</button>
    </StepDialog>
  );
}

/** DEC-117 (a): the supervisor corrects while the shift is open and after the operator's turn; the server decides whose
 * turn it is and says so. */
function FixDialog({ rows, intent, save, onClose }: Act & { rows: readonly LineRow[] }) {
  const batches = [...new Map(rows.filter((r) => r.work_batch_id).map((r) => [r.work_batch_id ?? "", r])).values()];
  const [batch, setBatch] = useState((rows.find((r) => r.out_qty > 0) ?? batches[0])?.work_batch_id ?? ""); // a batch with something recorded first
  const [entry, setEntry] = useState<string | null>(null);
  const [why, setWhy] = useState("");
  const data = useQuery({
    queryKey: [...K7.lines, "ledger", batch],
    enabled: batch !== "",
    queryFn: async ({ signal }) => {
      const [entries, ops] = await Promise.all([
        fetchAllOptions(async (p) => (await get7(`/production/batches/${batch}/ledger-entries`, g7.entryPage, p, signal)).data, 10),
        get7(`/production/batches/${batch}/operations`, g7.batchOps, undefined, signal).then((r) => r.data),
      ]);
      const gone = new Set(entries.items.map((e) => e.reverses_entry_id));
      const at = new Map(ops.items.map((o) => [o.batch_operation_id, o]));
      return entries.items.filter((e) => e.kind in ENTRY_KIND && e.reverses_entry_id === null && !gone.has(e.entry_id)).sort((a, b) => Date.parse(b.occurred_at) - Date.parse(a.occurred_at)).map((e) => ({ e, op: at.get(e.batch_operation_id) }));
    },
  });
  const pick = data.data?.find((x) => x.e.entry_id === entry);
  return (
    <StepDialog title="اصلاح ثبت اشتباه" onClose={onClose} intent={intent} testId="fix-dialog" submit="برگرداندن این ثبت" disabled={!pick?.op || why.trim().length < 3} onSubmit={() => save("برگرداندن ثبت", "ثبت اشتباه برگشت خورد. تعداد درست باید دوباره ثبت شود.", (key) => send7(`/production/ledger-entries/${entry ?? ""}/reverse`, g7.posting, { reason: why.trim() }, key, pick?.op?.row_version ?? null))}>
      <Field label="دسته">{(id) => <select id={id} className="input p7select" value={batch} onChange={(e) => { setBatch(e.target.value); setEntry(null); }} data-testid="fix-batch">{batches.map((b) => <option key={b.work_batch_id} value={b.work_batch_id ?? ""}>{`سریال ${toFaDigits(b.serial_number ?? "")} · ${toFaDigits(b.batch_no ?? "")}`}</option>)}</select>}</Field>
      <DataView query={data} loading="در حال دریافت ثبت‌ها…" errorTitle="ثبت‌ها دریافت نشد">
        {(list) => list.length === 0 ? <p className="p6warn" role="status">ثبتی برای اصلاح نیست.</p> : (
          <fieldset className="p7choices" data-testid="fix-list">
            <legend className="field__label">کدام ثبت اشتباه است؟</legend>
            {list.slice(0, 50).map(({ e, op }) => (
              <label key={e.entry_id} className="p7choices__item"><input type="radio" name="fix" checked={entry === e.entry_id} onChange={() => { setEntry(e.entry_id); }} aria-label={`${toFaDigits(e.qty)} عدد ${toneLabel(ENTRY_KIND, e.kind).label}، ${op?.title_fa ?? "—"}، ${clockFa(e.occurred_at)}`} data-testid="fix-option" /><span className="p7choices__text"><strong>{toFaDigits(e.qty)} عدد {toneLabel(ENTRY_KIND, e.kind).label}</strong><small>{op?.title_fa ?? "—"} · {formatJalaliDateTime(e.occurred_at)}</small></span></label>
            ))}
          </fieldset>
        )}
      </DataView>
      <Field label="دلیل (در ممیزی ثبت می‌شود)">{(id) => <input id={id} className="input" maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} data-testid="fix-reason" />}</Field>
    </StepDialog>
  );
}

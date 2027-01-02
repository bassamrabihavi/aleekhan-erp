// Page 28 «داشبورد سرپرست خط و تحویل شیفت» (07.5; PHASE_07_DISCOVERY.md section 10).
//   * one shift a day: opened on its day, handed over by its supervisor (open work and stops are frozen by the server), and
//     accepted or disputed by the supervisor of the NEXT working day (DEC-118 (a)); the same person on both sides is marked;
//   * figures of one person: per operation, never summed, never ranked, no export (DEC-120 (c)); presence is yes / no;
//   * a stop of the line is recorded here with an approved reason (DEC-119 (a)); a wrong entry is reversed here after the
//     operator (DEC-117 (a)); a stop of an earlier day that nobody recorded only by the production manager, with a reason and
//     marked as late (DEC-159, provisional);
//   * a count of another line that both sides confirmed and that was wrong is sent back with a reason; the sender counts again
//     and this line counts anew (DEC-158, provisional). Handing over for the first time has no place here;
//   * the production manager names another supervisor when the one a handover waits for is absent (DEC-161):
//     supervisorStandin.tsx;
//   * a finished late stop that was entered wrongly is voided by the production manager and stays in the list (DEC-164):
//     supervisorLate.tsx;
//   * the supervisor starts and resumes work for other people on his line (DEC-160): supervisorStart.tsx;
//   * no SWU figure, no percent (DEC-113): «تعیین نشده».
// The rows are in the order of the people's names; there is no sorting by a figure.
import { useQuery } from "@tanstack/react-query";
import { useCallback, useState, type ReactNode } from "react";

import { get5, g5, PERM5, type Downtime, type WorkforceMember } from "../api/phase05";
import { g7, get7, K7, PERM7, send7, type Activity, type BatchOperation, type BatchTransfer, type Handover, type LedgerEntry, type LineRow, type Performance, type PerformanceRow, type PresenceBoard, type ProductionStop, type ReasonCode, type ShiftInstance, type ShiftPlan, type Station } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { JalaliDateField } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { useOnline } from "../lib/hooks";
import { formatJalaliDate, todayTehranIso, toLatinDigits } from "../lib/jalali";
import { toneLabel, type ToneLabel } from "../lib/labels";
import { clockFa, ENTRY_KIND, hhmm, lateSpan, ltr, markKind, minutesFa, minutesInput, nameText, NO_SWU_WHY, pieces, SHIFT_STATUS, stoodThen, stopCounts, stopMinutes, twinsOf, type MarkKind } from "../lib/labels07";
import { fetchAllOptions } from "../lib/paging";
import { unread, useHandover, useLineBatches, useLineBoard, useMembers, useOpenActivities, usePerformance, usePresence, useReasonNames, useReasons, useServerClock, useShiftPlan, useShifts, useStations, useStops, useTransfers, useWaitingShifts, type Source } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import { useSaver, type Save } from "../lib/useSaver";
import { moved, others, useSeen } from "../lib/useSeen";
import { Denied, InfoButtons, SearchField, StatusFilter } from "./engTemplate";
import { LateEntriesDialog, NoMinutes, VoidDialog } from "./supervisorLate";
import { StandinDialog } from "./supervisorStandin";
import { ResumeForDialog, StartForDialog } from "./supervisorStart";
import { AlertsPanel, Answer, Bar7, BatchNo, cellFor, CyclePanel, cycleUnknown, DataTime, EventsPanel, FactLines, GoneDialog, Kpi7, LookButton, MessageBar, Name, NoSwu, NOT_KNOWN, PiecesField, Read7, ReadNote, ReasonChoices, RefreshButton, RulesPanel, ScrollBox, StepDialog, T7Page, Table7, WhyField, WhyLine, type Alert7, type CycleStep, type Event7 } from "./phase07Shared";

const TITLE = "داشبورد سرپرست خط و تحویل شیفت";
const OWNER = "مالک: تولید. منبع: شیفت باز خط، حضور ثبت‌شده، دفتر تعداد تولید و توقف‌ها. کارکرد هر نفر را خود او، سرپرست خط، مدیر تولید و مدیریت می‌بینند.";
const RULES = "شیفت در همان روز باز می‌شود. سرپرست، شیفت را با کار باز، توقف‌ها و یادداشت می‌بندد و سرپرست روز کاری بعد آن را می‌پذیرد یا مغایرت شمارش را ثبت می‌کند. ثبت اشتباه را تا تحویل شیفت، و حداکثر تا پایان همان روز، خود اپراتور یا سرپرست خط برمی‌گرداند؛ بعد از آن فقط مدیر تولید. تعداد عملیات‌های مختلف با هم جمع و نفرات با هم مقایسه نمی‌شوند. هدف اولیه و هدف اصلاح‌شده هر دو می‌مانند.";
const STATE: Record<string, ToneLabel> = {
  RUNNING: { label: "در حال انجام", tone: "info" },
  PAUSED: { label: "کار متوقف", tone: "warning" },
  DONE: { label: "کار ثبت شده", tone: "success" },
  PRESENT: { label: "حاضر", tone: "success" },
  ABSENT: { label: "غایب", tone: "neutral" },
  UNKNOWN: { label: "حضور ثبت نشده", tone: "neutral" },
  NOT_READ: { label: NOT_KNOWN, tone: "neutral" },
};
/** For a figure whose list failed; a list this role does not ask for stays as `else_` says. */
const gap = (q: Source["q"], else_: string): string => (unread(q) ? "دریافت نشد" : else_);

type Open = "start" | "resume" | "sendback" | "late" | "lates" | "handover" | "presence" | "stop" | "fix" | "target" | "open" | "withdraw" | "stops" | null;

export function ShiftSupervisorPage() {
  const { can } = useAuth();
  // management reads the figures without the rights on the shift (DEC-120 (c)); it finds the shift on the line board
  if (!can(PERM7.shiftRead) && !(can(PERM7.performanceRead) && can(PERM7.batchRead))) return <Denied testId="supervisor-page" page="صفحه ۲۸ · تولید" title={TITLE} />;
  return <Supervisor />;
}

function Supervisor() {
  const { me, can, rolesFor } = useAuth();
  const online = useOnline();
  const board = useLineBoard();
  const lines = linesOf(board.data?.items ?? []);
  const [picked, setPicked] = useState("");
  // first a line whose shift runs now; it stays, also when a shift opens or ends on another line meanwhile
  const first7 = lines.find((l) => l.shift_instance_id !== null) ?? lines[0];
  if (picked === "" && first7) setPicked(first7.line_id);
  const line = lines.find((l) => l.line_id === picked) ?? first7 ?? null;
  const lineId = line?.line_id ?? "";
  const rows = (board.data?.items ?? []).filter((r) => r.line_id === lineId);

  const shifts = useShifts(lineId);
  const today = todayTehranIso(board.data ? new Date(board.data.as_of) : undefined);
  const known = (shifts.data?.items ?? []).filter((s) => s.status !== "WITHDRAWN");
  const shift = known.find((s) => s.business_date === today) ?? null;
  const earlier = known.filter((s) => s.business_date < today);
  const waitingDays = useWaitingShifts(lineId);
  const waiting = (waitingDays.data ?? []).filter((s) => s.business_date < today);
  // a day that was never handed over is still open: it is closed first
  const forgotten = waiting.find((s) => s.status === "OPEN") ?? null;
  const pending = waiting.filter((s) => s.status === "HANDOVER_PENDING");
  const last = earlier.find((s) => s.handover_id !== null) ?? null;
  const shiftId = shift?.shift_instance_id ?? line?.shift_instance_id ?? null;

  const plan = useShiftPlan(lineId, shifts.isSuccess && shift === null);
  const presence = usePresence(shiftId);
  const perf = usePerformance(shiftId);
  const acts = useOpenActivities(K7.shift, { line_id: lineId }, lineId !== "");
  const stations = useStations(can(PERM7.stationRead) && lineId ? lineId : null);
  const stops = useStops(lineId);
  const reasons = useReasonNames();
  const transfers = useTransfers(lineId);
  const lastHandover = useHandover(last?.handover_id);
  const ownHandover = useHandover(shift?.handover_id);

  const members = useMembers();
  const src = {
    board: { name: "خط‌ها", q: board }, shifts: { name: "شیفت‌ها", q: shifts }, waiting: { name: "شیفت‌های تحویل‌نشده", q: waitingDays }, plan: { name: "تقویم امروز", q: plan },
    presence: { name: "حضور", q: presence }, perf: { name: "کارکرد نفرات", q: perf }, acts: { name: "کارهای باز", q: acts }, stations: { name: "ایستگاه‌ها", q: stations },
    stops: { name: "توقف‌ها", q: stops }, reasons: { name: "نام علت‌ها", q: reasons }, transfers: { name: "تحویل‌های خط به خط", q: transfers }, last: { name: "تحویل شیفت قبل", q: lastHandover }, own: { name: "تحویل این شیفت", q: ownHandover },
  } satisfies Record<string, Source>;
  const noLines = unread(board) ? "خط‌ها دریافت نشد؛ «تلاش مجدد» را بزنید." : null;
  const noShifts = noLines ?? (unread(shifts) ? "شیفت‌های این خط دریافت نشد؛ «تلاش مجدد» را بزنید." : null);

  const clock = useServerClock(board.data?.as_of);

  const [open, setOpen] = useState<Open>(null);
  const [receiving, setReceiving] = useState<ShiftInstance | null>(null);
  const [replacing, setReplacing] = useState<string | null>(null);
  const [person, setPerson] = useState<string | null>(null);
  const [ending, setEnding] = useState<ProductionStop | null>(null);
  const [voiding, setVoiding] = useState<ProductionStop | null>(null);
  const [counting, setCounting] = useState<BatchTransfer | null>(null);
  const close = useCallback(() => { setOpen(null); setEnding(null); setPerson(null); setReceiving(null); setReplacing(null); setVoiding(null); setCounting(null); }, [setOpen, setEnding, setPerson, setReceiving, setReplacing, setVoiding, setCounting]);
  const { intent, save, saved, setSaved } = useSaver(close);
  const show = (o: Open) => { intent.reset(); setOpen(o); };

  const manage = can(PERM7.shiftManage);
  const busy = intent.pending || intent.unsaved;
  const off = !online ? "ارتباط قطع است؛ چیزی ثبت نمی‌شود." : intent.settling ? "ثبت شد؛ فهرست‌ها تازه می‌شود." : busy ? "ثبت قبلی هنوز تأیید نشده است." : null;
  const role = "این کار برای نقش شما نیست.";
  const closing = forgotten ?? shift;
  const handoverWhy = !manage ? role : off ?? (closing?.status === "OPEN" ? null : noShifts ? noShifts : shift ? "شیفت امروز تحویل داده شده است." : "شیفت بازی برای این خط نیست.");
  const recordWhy = !can(PERM7.downtimeRecord) ? role : off ?? noLines ?? (lineId ? null : "خطی نیست.");
  const startWhy = !can(PERM7.activityRecord) ? role : off ?? noLines ?? (lineId ? null : "خطی نیست.");
  const presentWhy = !manage ? role : off ?? noShifts ?? (unread(presence) ? "حضور دریافت نشد؛ «تلاش مجدد» را بزنید." : shift && shift.status !== "CLOSED" ? null : "شیفت بازی برای این خط نیست.");
  const fixWhy = !(can(PERM7.ledgerRead) && can(PERM7.ledgerReverse)) ? role : off ?? noLines ?? (lineId ? null : "خطی نیست.");

  const people = peopleOf(perf.data, presence.data, acts.data ?? [], rows, stations.data ?? [], { acts: !unread(acts), stations: !unread(stations), presence: !unread(presence) }, members.data ?? []);
  const here = presence.data?.people.filter((p) => p.present).length;
  const total = presence.data?.people.length;
  const working = new Set((acts.data ?? []).filter((a) => a.state === "RUNNING").flatMap((a) => a.participants.filter((p) => p.to_at === null).map((p) => p.member_id))).size;
  const openStops = (stops.data?.items ?? []).filter((x) => x.status === "OPEN");
  const stopsWhere = (control: boolean | null) => (stops.data?.items ?? []).filter((x) => stopCounts(x) && x.counts_for_people !== false && reasons.data?.get(x.reason_code_id)?.outside_operator_control === control);
  const minutesOf = (control: boolean | null) => (shift && stops.data && reasons.data && board.data ? stopMinutes(stopsWhere(control), shift.planned_start_at, board.data.as_of) : null);
  const stopped = minutesOf(true);
  const undecided = minutesOf(null); // nobody has said yet whether these reasons are outside the control of the operator
  const elapsed = shift && board.data ? share(Date.parse(board.data.as_of) - Date.parse(shift.planned_start_at), Date.parse(shift.planned_end_at) - Date.parse(shift.planned_start_at)) : null;
  const targets = [...(shift?.targets ?? [])].sort((a, b) => a.revision_no - b.revision_no);
  const first = targets[0];
  const revised = targets.length > 1 ? targets[targets.length - 1] : undefined;
  const minutes = (v: string | undefined) => (v === undefined ? "ثبت نشده" : `${minutesFa(v)} نفر-دقیقه`);
  const inDialog = open !== null || ending !== null || receiving !== null || replacing !== null || voiding !== null || counting !== null;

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
      bar={<MessageBar intent={intent} inDialog={inDialog} saved={saved} onClose={() => { setSaved(null); }} />}
      kpiLabel="خلاصه شیفت"
      kpis={
        <>
          <Kpi7 label="نفرات حاضر" value={!manage ? "—" : presence.isLoading ? "…" : here === undefined || !presence.data?.recorded_at ? "—" : toFaDigits(here)} note={!manage ? "فقط سرپرست و مدیر تولید" : noShifts || unread(presence) ? "دریافت نشد" : !shift ? "شیفت امروز باز نشده" : presence.data?.recorded_at ? `از ${toFaDigits(total ?? 0)} نفر خط` : "حضور هنوز ثبت نشده"} testId="kpi-present" />
          <Kpi7 label="خروجی استاندارد" value={<NoSwu />} note="منتظر عدد SWU" tone="good" testId="kpi-output" />
          <Kpi7 label="تحقق هدف" value={<NoSwu />} note="منتظر عدد SWU" tone="good" testId="kpi-achieved" />
          <Kpi7 label="توقف خارج از کنترل" value={stops.isLoading || reasons.isLoading ? "…" : stopped === null ? "—" : toFaDigits(stopped)} note={unread(stops) || unread(reasons) || noShifts ? "دریافت نشد" : undecided ? `دقیقه؛ ${toFaDigits(undecided)} دقیقه دیگر هنوز تعیین نشده` : can(PERM7.downtimeRead) ? "دقیقه از شروع شیفت" : "برای نقش شما نیست"} tone="warn" testId="kpi-stopped" />
        </>
      }
      side={
        <>
          <section className="panel p3panel" aria-labelledby="oversight-title" data-fid="oversight" data-testid="oversight">
            <div className="p3panel__head"><h2 id="oversight-title">نظارت بر شیفت</h2>{shift ? <StatusChip {...toneLabel(SHIFT_STATUS, shift.status)} /> : null}</div>
            <Read7 sources={[src.board, src.shifts, src.presence, src.acts]} loading="در حال دریافت خط‌ها…">
              {(missing) => (
                <>
                  <ScrollBox className="p7side" label="وضع شیفت و هدف" what="مورد" items=".p7unread, .stale, .p7bars__row, .p7facts__row" testId="oversight-facts">
                  {missing}
                  <ul className="p7bars">
                    <Bar7 label="حضور" value={here === undefined || !presence.data?.recorded_at ? null : share(here, total ?? 0)} none={!manage ? "—" : noShifts || unread(presence) ? "دریافت نشد" : "ثبت نشده"} />
                    <Bar7 label="نفرات مشغول" value={total && acts.data ? share(working, total) : null} none={gap(unread(presence) ? presence : acts, "—")} tone="info" />
                    <Bar7 label="زمان شیفت" value={elapsed} none={noShifts ? "دریافت نشد" : "شیفت باز نیست"} tone="gold" />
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
                        ) : line?.line_title_fa ?? (noLines ? NOT_KNOWN : "خطی برای شما ثبت نشده"),
                        testId: "fact-line",
                      },
                      { label: "هدف اولیه", value: noShifts ? NOT_KNOWN : minutes(first?.target_person_min), testId: "target-first" },
                      { label: "هدف اصلاح‌شده", value: revised ? <span title={revised.reason}>{minutes(revised.target_person_min)}</span> : noShifts ? NOT_KNOWN : "تغییری ثبت نشده", testId: "target-revised" },
                      { label: "خروجی واقعی", value: <NoSwu /> },
                      { label: "شیفت بعد", value: noShifts ? NOT_KNOWN : shift?.status === "HANDOVER_PENDING" ? "منتظر تأیید سرپرست روز بعد" : "روز کاری بعد؛ نیازمند صورت‌جلسه", testId: "fact-next" },
                    ]}
                  />
                  </ScrollBox>
                  <div className="p7tools">
                    {manage && shifts.isSuccess && !shift && lineId ? <button type="button" className="btn btn--primary btn--compact" disabled={off !== null} title={off ?? undefined} onClick={() => { show("open"); }} data-testid="shift-open">باز کردن شیفت امروز</button> : null}
                    {can(PERM7.targetManage) && shift ? <button type="button" className="btn btn--outline btn--compact" disabled={off !== null || shift.status !== "OPEN"} title={off ?? undefined} onClick={() => { show("target"); }} data-testid="target-open">{first ? "اصلاح هدف" : "ثبت هدف"}</button> : null}
                    {shift?.status === "OPEN" && shift.supervisor_user_id === me?.user.user_id && targets.length === 0 && !presence.data?.recorded_at ? <button type="button" className="btn btn--link btn--small" disabled={off !== null} onClick={() => { show("withdraw"); }} data-testid="withdraw-open">شیفت اشتباه باز شد</button> : null}
                  </div>
                </>
              )}
            </Read7>
          </section>
          <AlertsPanel
            sources={[src.board, src.shifts, src.waiting, src.stops, src.transfers, src.plan, src.reasons, src.last, src.own]}
            items={[...transferAlerts(transfers.data?.wait ?? [], lineId, { receive: can(PERM7.transferReceive), propose: can(PERM7.transferPropose) }, off, (t) => { intent.reset(); setCounting(t); }), ...alertsOf({ shift, forgotten, pending, me: manage ? me?.user.user_id : undefined, lastHandover: lastHandover.data, ownHandover: ownHandover.data, plan: plan.data, openStops, reasons: reasons.data, off, manage, noReasons: reasons.isSuccess && ![...reasons.data.values()].some((r) => r.kind === "LINE_STOP" && r.status === "ACTIVE"), record: recordWhy === null, onReceive: (s) => { intent.reset(); setReceiving(s); }, onReplace: manage && rolesFor(PERM7.shiftManage).has("production_manager") ? (id) => { intent.reset(); setReplacing(id); } : null, onStops: () => { show("stops"); } })]}
          />
        </>
      }
      main={
        <>
          <CyclePanel hint="حضور، دستور کار، هدف، توقف" sources={[src.board, src.shifts, src.presence, src.acts, src.perf]} steps={cycleUnknown(cycle(shift, presence.data, acts.data ?? [], perf.data), [!noShifts && !unread(presence), !unread(acts) && !unread(perf) && !noLines, !unread(acts) && !noLines, true, !noShifts])} />
          <People
            query={shiftId ? perf : board}
            sources={[shiftId ? src.perf : src.board, src.shifts, src.presence, src.acts, src.stations]}
            at={shiftId ? perf.data?.as_of : board.data?.as_of}
            rows={people}
            empty={noShifts || unread(perf) || unread(presence) ? NOT_KNOWN : shiftId ? "برای این شیفت هنوز کاری ثبت نشده است." : "شیفتی برای این خط باز نیست."}
            truncated={perf.data?.truncated ?? false}
            onPerson={setPerson}
            why={[handoverWhy, presentWhy, recordWhy, fixWhy, startWhy]}
            tools={
              <>
                <Tool label="حضور و غیاب" why={presentWhy} onClick={() => { show("presence"); }} testId="presence-open" />
                <Tool label="توقف خط" why={recordWhy} onClick={() => { show("stop"); }} testId="stop-open" />
                <Tool label="اصلاح ثبت" why={fixWhy} onClick={() => { show("fix"); }} testId="fix-open" />
                <Tool label="شروع یا ادامه کار" why={startWhy} onClick={() => { show("start"); }} testId="start-for-open" />
              </>
            }
          />
        </>
      }
      bottom={
        <>
          <EventsPanel sources={[src.board, src.shifts, src.stops, src.own, src.reasons]} empty="رویدادی برای این شیفت نیست." items={eventsOf(targets, stops.data?.items ?? [], shift, ownHandover.data, reasons.data)} />
          <RulesPanel items={["هدف اولیه و اصلاح‌شده و دلیل تغییر هر دو حفظ می‌شوند.", "گزارش سرپرست حقوق کسی را تغییر نمی‌دهد و خروجی فایل ندارد.", "تحویل‌گیرنده، سرپرست روز کاری بعد است."]} />
        </>
      }
    >
      {open === "handover" && closing?.status === "OPEN" ? <HandoverDialog shift={closing} rows={closing === shift ? rows : []} acts={closing === shift ? acts.data ?? null : []} stops={stops.data ? openStops.length : null} forgotten={closing === forgotten} intent={intent} save={save} onClose={close} /> : null}
      {(open === "handover" && closing?.status !== "OPEN") || (open === "withdraw" && !shift) ? <GoneDialog title="این شیفت دیگر باز نیست" intent={intent} onClose={close}>وضعیت شیفت در این فاصله عوض شده است. صفحه تازه شد.</GoneDialog> : null}
      {receiving ? <ReceiveDialog from={receiving} me={me?.user.user_id} intent={intent} save={save} onClose={close} /> : null}
      {replacing ? <StandinDialog shiftId={replacing} lineTitle={line?.line_title_fa ?? "این خط"} intent={intent} save={save} onClose={close} /> : null}
      {open === "presence" && presence.data ? <PresenceDialog board={presence.data} members={members.data ?? []} intent={intent} save={save} onClose={close} /> : null}
      {open === "late" ? <LateStopDialog lineId={lineId} sources={[src.stations, src.stops]} stations={stations.data ?? []} today={today} stops={(stops.data?.items ?? []).filter((x) => x.recorded_late && stopCounts(x))} names={reasons.data} intent={intent} save={save} onClose={close} /> : null}
      {open === "stop" ? <StopDialog lineId={lineId} sources={[src.stations]} onLate={() => { show("late"); }} onEntries={() => { show("lates"); }} stations={stations.data ?? []} clock={clock} intent={intent} save={save} onClose={close} /> : null}
      {open === "lates" ? <LateEntriesDialog lineId={lineId} reasons={reasons.data} onVoid={(x) => { setOpen(null); intent.reset(); setVoiding(x); }} onClose={close} /> : null}
      {voiding ? <VoidDialog opened={voiding} lineId={lineId} name={reasons.data?.get(voiding.reason_code_id)?.title_fa ?? "توقف"} intent={intent} save={save} onClose={close} /> : null}
      {open === "stops" ? <StopsDialog stops={openStops} reasons={reasons.data} onEnd={(x) => { setOpen(null); setEnding(x); }} onClose={close} /> : null}
      {ending ? <EndStopDialog opened={ending} now={stops.data?.items.find((x) => x.production_downtime_id === ending.production_downtime_id)} name={reasons.data?.get(ending.reason_code_id)?.title_fa ?? "توقف"} intent={intent} save={save} onClose={close} /> : null}
      {open === "fix" ? <FixDialog lineId={lineId} rows={rows} onSendBack={transfers.data?.accepted.length ? () => { show("sendback"); } : null} intent={intent} save={save} onClose={close} /> : null}
      {open === "sendback" && transfers.data ? <SendBackDialog rows={transfers.data.accepted} more={transfers.data.more} me={me?.user.user_id} intent={intent} save={save} onClose={close} /> : null}
      {counting ? <CountDialog key={counting.batch_transfer_id} opened={counting} now={transfers.data?.wait.find((t) => t.batch_transfer_id === counting.batch_transfer_id && t.status === counting.status)} incoming={counting.status === "PROPOSED"} me={me?.user.user_id} intent={intent} save={save} onClose={close} /> : null}
      {open === "start" && line ? <StartForDialog line={line} rows={rows} stations={stations.data ?? []} presence={presence.data} worked={perf.data?.rows ?? []} sources={[src.stations, src.presence]} lines={lines} paused={(acts.data ?? []).filter((a) => a.state === "PAUSED").length} onResume={() => { show("resume"); }} intent={intent} save={save} onClose={close} /> : null}
      {open === "resume" ? <ResumeForDialog rows={rows} acts={acts} presence={presence.data} worked={perf.data?.rows ?? []} intent={intent} save={save} onClose={close} /> : null}
      {open === "target" && shift ? <TargetDialog shift={shift} intent={intent} save={save} onClose={close} /> : null}
      {open === "open" ? <OpenDialog lineId={lineId} plan={plan} intent={intent} save={save} onClose={close} /> : null}
      {open === "withdraw" && shift ? <WithdrawDialog shift={shift} intent={intent} save={save} onClose={close} /> : null}
      {person ? <PersonDialog rows={(perf.data?.rows ?? []).filter((r) => r.member_id === person)} who={people.find((p) => p.member === person)} onClose={close} /> : null}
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
  /** his username, when the server says that somebody else has the same name (REV-1964) */
  mark: string | null | undefined;
  kind: MarkKind;
  twin: boolean;
  operation: string;
  station: string;
  serial: string;
  state: string;
  figures: boolean;
}
/** One line per person and operation, then the people without work. In the order the server gives (by name). */
function peopleOf(perf: Performance | undefined, presence: PresenceBoard | undefined, acts: readonly Activity[], rows: readonly LineRow[], stations: readonly Station[], known: { acts: boolean; stations: boolean; presence: boolean }, members: readonly WorkforceMember[]): PersonLine[] {
  const kindOf = (id: string, mark: string | null | undefined) => markKind(members.find((m) => m.member_id === id), mark);
  const out: PersonLine[] = [];
  const at = new Map(rows.map((r) => [r.batch_operation_id, r]));
  const marks = new Map((presence?.people ?? []).map((p) => [p.member_id, p.name_mark]));
  for (const r of perf?.rows ?? []) {
    const a = acts.find((x) => x.participants.some((p) => p.member_id === r.member_id && p.to_at === null) && at.get(x.batch_operation_id)?.opc_operation_id === r.opc_operation_id);
    out.push({
      key: `${r.member_id}/${r.opc_operation_id}`,
      member: r.member_id,
      name: r.display_label,
      mark: marks.get(r.member_id),
      kind: kindOf(r.member_id, marks.get(r.member_id)),
      twin: false,
      operation: r.operation_title_fa,
      station: !known.acts || (a?.station_id && !known.stations) ? NOT_KNOWN : stations.find((s) => s.station_id === a?.station_id)?.title_fa ?? "—",
      serial: !known.acts ? NOT_KNOWN : (a && at.get(a.batch_operation_id)?.serial_number) ?? "—",
      state: a ? a.state : known.acts ? "DONE" : "NOT_READ",
      figures: true,
    });
  }
  for (const p of presence?.people ?? []) {
    if (out.some((x) => x.member === p.member_id)) continue;
    out.push({ key: p.member_id, member: p.member_id, name: p.display_label, mark: p.name_mark, kind: kindOf(p.member_id, p.name_mark), twin: false, operation: "", station: "—", serial: "—", state: p.present === null ? "UNKNOWN" : p.present ? "PRESENT" : "ABSENT", figures: false });
  }
  const twins = known.presence && presence ? twinsOf(out.map((x) => ({ id: x.member, name: x.name, mark: x.mark }))) : new Set<string>();
  for (const x of out) x.twin = twins.has(x.member);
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

const NO_REASONS = "فهرست علت‌های توقف خط هنوز از کارخانه گرفته نشده است؛ توقف بدون علت ثبت نمی‌شود.";
const goodsOf = (t: BatchTransfer) => <>سریال <bdi dir="ltr">{toFaDigits(t.serial_number)}</bdi> · دسته <BatchNo no={t.batch_no} /></>;
const goodsText = (t: BatchTransfer) => `سریال ${toFaDigits(t.serial_number)} · دسته ${ltr(t.batch_no)}`;
/** The server books a new count for the count that came back first (between the same lines, one batch); only that one can be
 * counted now, the others follow (REV-1225). */
const cameBackFirst = (t: BatchTransfer, wait: readonly BatchTransfer[]) =>
  !wait.some((x) => x !== t && x.status === "SENT_BACK" && x.work_batch_id === t.work_batch_id && x.from_line_id === t.from_line_id && x.to_line_id === t.to_line_id
    && ((x.sent_back_at ?? "") < (t.sent_back_at ?? "") || (x.sent_back_at === t.sent_back_at && x.batch_transfer_id < t.batch_transfer_id)));
/** What waits for a count of this line: a handover of another line, or an own one that came back. */
function transferAlerts(wait: readonly BatchTransfer[], lineId: string, may: { receive: boolean; propose: boolean }, off: string | null, onCount: (t: BatchTransfer) => void): Alert7[] {
  return wait.flatMap((t): Alert7[] => {
    const go = (label: string, testId: string) => <button type="button" className="btn btn--outline btn--small" disabled={off !== null} onClick={() => { onCount(t); }} data-testid={testId}>{label}</button>;
    if (t.status === "PROPOSED" && t.to_line_id === lineId && may.receive)
      return [{ key: `in-${t.batch_transfer_id}`, tone: "decision", text: <>{t.from_line_title_fa} {toFaDigits(t.proposed_qty)} دست کامل {t.recount_of ? "پس از شمارش دوباره " : ""}تحویل داده است؛ {goodsOf(t)}.</>, action: go("شمارش و دریافت", "transfer-receive-open") }];
    if (t.status === "SENT_BACK" && t.from_line_id === lineId && may.propose)
      return [{ key: `back-${t.batch_transfer_id}`, tone: "danger", text: <>{t.to_line_title_fa} شمارش تحویل را برگردانده است؛ {goodsOf(t)}. دلیل: {t.send_back_reason ?? "—"}{cameBackFirst(t, wait) ? null : <span data-testid="transfer-recount-later"> — اول شمارش برگشتی قبلی همین دسته را دوباره بشمارید.</span>}</>, ...(cameBackFirst(t, wait) ? { action: go("شمارش دوباره", "transfer-recount-open") } : {}) }];
    return [];
  });
}

interface AlertIn {
  shift: ShiftInstance | null;
  forgotten: ShiftInstance | null;
  /** every day that waits for its decision, the oldest first */
  pending: readonly ShiftInstance[];
  me: string | undefined;
  lastHandover: Handover | undefined;
  ownHandover: Handover | undefined;
  plan: ShiftPlan | undefined;
  openStops: readonly ProductionStop[];
  reasons: ReadonlyMap<string, ReasonCode> | undefined;
  off: string | null;
  manage: boolean;
  noReasons: boolean;
  record: boolean;
  onReceive: (s: ShiftInstance) => void;
  /** Only for the production manager: another supervisor for the shift that has to receive. */
  onReplace: ((receivingShiftId: string) => void) | null;
  onStops: () => void;
}
function alertsOf(x: AlertIn): Alert7[] {
  const out: Alert7[] = [];
  if (x.forgotten) out.push({ key: "forgotten", tone: "danger", text: `شیفت ${formatJalaliDate(x.forgotten.business_date)} هنوز تحویل داده نشده است؛ اول آن را تحویل دهید.${x.forgotten.corrected_by === "PRODUCTION_MANAGER" ? " ثبت‌های آن روز را فقط مدیر تولید اصلاح می‌کند." : ""}` });
  const offered = new Set<string>(); // one absent supervisor may keep several days waiting: he is replaced once
  for (const p of x.pending) {
    const mine = !!x.me && p.receiver_user_id === x.me;
    const by = p.receiver_shift_instance_id;
    const replace = !mine && x.onReplace && by && !offered.has(by) ? x.onReplace : null;
    if (replace && by) offered.add(by);
    out.push({
      key: `pending-${p.shift_instance_id}`,
      tone: "decision",
      text: `شیفت ${formatJalaliDate(p.business_date)} منتظر تأیید است؛ ${mine ? "با شماست." : p.receiver_user_id ? "با سرپرست روز کاری بعد آن است." : "اول شیفت امروز باز شود."}`,
      ...(mine ? { action: <button type="button" className="btn btn--outline btn--small" disabled={x.off !== null} onClick={() => { x.onReceive(p); }} data-testid="receive-open">بررسی و دریافت</button> }
        : replace && by ? { action: <button type="button" className="btn btn--outline btn--small" disabled={x.off !== null} onClick={() => { replace(by); }} data-testid="standin-open">تعیین سرپرست جایگزین</button> } : {}),
    });
  }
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
  if (x.manage && x.noReasons) out.push({ key: "reasons", tone: "decision", text: "فهرست علت‌های توقف خط هنوز تأیید نشده است؛ توقف خط ثبت نمی‌شود." });
  return out;
}

function eventsOf(targets: ShiftInstance["targets"], stops: readonly ProductionStop[], shift: ShiftInstance | null, h: Handover | undefined, reasons: ReadonlyMap<string, ReasonCode> | undefined): Event7[] {
  const from = shift ? Date.parse(shift.planned_start_at) : Number.POSITIVE_INFINITY;
  const items: (Event7 & { t: string })[] = [];
  for (const t of targets) items.push({ key: `t${String(t.revision_no)}`, t: t.created_at, at: clockFa(t.created_at), text: t.revision_no === 1 ? "هدف شیفت ثبت شد" : `هدف اصلاح شد: ${t.reason}`, tone: "ok" });
  for (const s of stops) {
    if (s.status === "CANCELLED") continue;
    const name = reasons?.get(s.reason_code_id)?.title_fa ?? "توقف";
    if (s.recorded_late && Date.parse(s.recorded_at) >= from) items.push({ key: `l${s.production_downtime_id}`, t: s.recorded_at, at: clockFa(s.recorded_at), text: `توقف خط در ${formatJalaliDateTime(s.started_at)} دیرهنگام ثبت شد: ${name}. دلیل: ${s.late_reason ?? "—"}`, tone: "warn" });
    if (s.voided_at && Date.parse(s.voided_at) >= from) items.push({ key: `v${s.production_downtime_id}`, t: s.voided_at, at: clockFa(s.voided_at), text: `توقف دیرهنگام ${formatJalaliDateTime(s.started_at)} باطل شد: ${name}. ${s.voided_by?.display_name ?? "—"}، دلیل: ${s.void_reason ?? "—"}`, tone: "warn" });
    if (Date.parse(s.started_at) < from || s.status === "VOIDED") continue;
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

function People({ query, sources, at, rows, empty, truncated, onPerson, tools, why }: { query: ReturnType<typeof usePerformance> | ReturnType<typeof useLineBoard>; sources: readonly [Source, ...Source[]]; at: string | undefined; rows: PersonLine[]; empty: string; truncated: boolean; onPerson: (id: string) => void; tools: ReactNode; why: (string | null)[] }) {
  const [term, setTerm] = useState("");
  const [state, setState] = useState("");
  const t = toFaDigits(term.trim());
  const shown = rows.filter((r) => (!t || toFaDigits(`${r.name} ${r.mark ?? ""} ${r.operation} ${r.station} ${r.serial}`).includes(t)) && (!state || r.state === state));
  return (
    <Table7 title="عملکرد و وضعیت اپراتورهای شیفت" titleId="people-title" actions={<>{tools}<RefreshButton query={query} /></>} filters={<><SearchField value={term} onChange={setTerm} placeholder="نام یا ایستگاه" /><StatusFilter value={state} onChange={setState} options={STATE} /></>} note={<DataTime query={query} at={at} />}>
      <WhyLine why={why} testId="tools-why" />
      <Read7 sources={sources} loading="در حال دریافت نفرات…">
        {(missing) => (
          <>
          {truncated ? <p className="field__hint p7cut" data-testid="people-cut">همه ردیف‌ها نشان داده نشده‌اند.</p> : null}
          <ScrollBox className="p3tablewrap" label="جدول اپراتورهای شیفت" what="ردیف" items="tbody tr" table>
            {missing}
            <table className="p3table p7table" data-testid="people-table">
              <thead><tr><th scope="col">اپراتور</th><th scope="col">ایستگاه</th><th scope="col">سریال</th><th scope="col">هدف اولیه</th><th scope="col">هدف اصلاح‌شده</th><th scope="col">SWU واقعی</th><th scope="col">وضعیت</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.key} data-testid="person-row">
                    <td className={cellFor(r.name, r.operation)}>{r.figures ? <button type="button" className="btn btn--link btn--small" onClick={() => { onPerson(r.member); }} data-testid="person-open"><Name name={r.name} mark={r.mark} kind={r.kind} twin={r.twin} brief /></button> : <Name name={r.name} mark={r.mark} kind={r.kind} twin={r.twin} brief />}{r.operation ? <small className="cell-sub">{r.operation}</small> : null}</td>
                    <td className={cellFor(r.station)}>{r.station}</td>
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
          </ScrollBox>
          </>
        )}
      </Read7>
    </Table7>
  );
}

function PersonDialog({ rows, who, onClose }: { rows: PerformanceRow[]; who: PersonLine | undefined; onClose: () => void }) {
  return (
    <Dialog title={`کارکرد ${nameText(rows[0]?.display_label ?? "", who?.mark, who?.kind)} در این شیفت`} onClose={onClose} testId="person-dialog">
      <TableWrap>
        <table className="p3table p7table">
          <thead><tr><th scope="col">عملیات</th><th scope="col">سالم</th><th scope="col">ضایعات</th><th scope="col">دوباره‌کاری (عدد)</th><th scope="col">دقیقه کار</th><th scope="col">از آن، دوباره‌کاری</th><th scope="col">توقف خارج از کنترل (دقیقه)</th><th scope="col">SWU</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.opc_operation_id}>
                <td className={cellFor(r.operation_title_fa)}>{r.operation_title_fa}{r.group_work ? <small className="cell-sub">کار گروهی؛ تعداد تقسیم نشده</small> : null}</td>
                <td>{toFaDigits(r.good_qty)}</td>
                <td>{toFaDigits(r.scrap_qty)}</td>
                <td>{toFaDigits(r.rework_qty)}</td>
                <td>{minutesFa(r.worked_person_min)}</td>
                <td data-testid="person-rework">{minutesFa(r.rework_person_min)}</td>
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

/** The shift as it was when the dialog opened, and what is different since. */
function useSeenShift(shift: ShiftInstance) {
  const { seen, changed, look } = useSeen(shift);
  const target = (s: ShiftInstance | null) => [...(s?.targets ?? [])].sort((a, b) => b.revision_no - a.revision_no)[0]?.target_person_min;
  const word = (s: ShiftInstance | null) => (s ? toneLabel(SHIFT_STATUS, s.status).label : null);
  return { version: (seen ?? shift).row_version, changed: changed ? { lines: [moved("وضعیت شیفت", word(seen), word(shift)), moved("هدف (نفر-دقیقه)", minutesFa(target(seen) ?? null), minutesFa(target(shift) ?? null))], look } : null };
}

function WithdrawDialog({ shift, intent, save, onClose }: Act & { shift: ShiftInstance }) {
  const [why, setWhy] = useState("");
  const { version, changed } = useSeenShift(shift);
  return (
    <StepDialog title="شیفت اشتباه باز شد" onClose={onClose} intent={intent} changed={changed} testId="withdraw-dialog" submit="برگرداندن شیفت" disabled={why.trim().length < 3} onSubmit={() => save("برگرداندن شیفت", "شیفت برگردانده شد.", (key) => send7(`/production/shifts/${shift.shift_instance_id}/withdraw`, g7.shift, { reason: why.trim() }, key, version))}>
      <p className="lead">این شیفت برگردانده می‌شود و سرپرست درست می‌تواند آن را باز کند.</p>
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

function HandoverDialog({ shift, rows, acts, stops, forgotten, intent, save, onClose }: Act & { shift: ShiftInstance; rows: readonly LineRow[]; acts: readonly Activity[] | null; stops: number | null; forgotten: boolean }) {
  const [note, setNote] = useState("");
  const { version, changed } = useSeenShift(shift);
  const work = rows.filter((r) => r.batch_operation_id !== null);
  return (
    <StepDialog title={`تحویل شیفت ${formatJalaliDate(shift.business_date)}`} onClose={onClose} intent={intent} changed={changed} testId="handover-dialog" submit="بستن و تحویل شیفت" onSubmit={() => save("تحویل شیفت", "شیفت تحویل داده شد. سرپرست روز کاری بعد آن را تأیید می‌کند.", (key) => send7(`/production/shifts/${shift.shift_instance_id}/handover`, g7.handover, { note: note.trim() }, key, version))}>
      {forgotten ? <p className="p6warn" role="status">این شیفت از روز قبل باز مانده است؛ هنوز می‌شود آن را تحویل داد.</p> : (
        <FactLines
          rows={[
            { label: "عملیات باز روی خط", value: `${toFaDigits(work.length)} عملیات`, testId: "handover-work" },
            { label: "کار در حال انجام یا متوقف", value: acts ? `${toFaDigits(acts.length)} کار` : NOT_KNOWN, testId: "handover-running" },
            { label: "توقف باز", value: stops === null ? NOT_KNOWN : `${toFaDigits(stops)} توقف` },
          ]}
        />
      )}
      <Field label="یادداشت برای سرپرست روز بعد (اختیاری)">
        {(id) => <textarea id={id} className="input" rows={3} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="handover-note" />}
      </Field>
      <p className="field__hint">کار باز، توقف‌ها و تعدادها همان‌طور که هستند ثبت می‌شوند و بعداً عوض نمی‌شوند. {shift.corrected_by === "LINE" ? "پس از تحویل، ثبت اشتباه این شیفت را فقط مدیر تولید اصلاح می‌کند؛ بدون تحویل هم از پایان همین روز." : "ثبت‌های این شیفت را فقط مدیر تولید اصلاح می‌کند."}</p>
    </StepDialog>
  );
}

/** Its frame: the handover is read when the day is chosen, and again after every answer. */
function ReceiveDialog({ from, me, intent, save, onClose }: Act & { from: ShiftInstance; me: string | undefined }) {
  const q = useHandover(from.handover_id);
  const title = `دریافت شیفت ${formatJalaliDate(from.business_date)}`;
  if (!q.data) {
    return (
      <Dialog title={title} onClose={onClose} testId="receive-dialog">
        <DataView query={q} loading="در حال دریافت تحویل…" errorTitle="تحویل شیفت دریافت نشد">{() => null}</DataView>
        <div className="form__actions"><button type="button" className="btn btn--secondary p7step__go" onClick={onClose}>بستن</button></div>
      </Dialog>
    );
  }
  if (q.data.status !== "SUBMITTED") return <GoneDialog title={title} intent={intent} onClose={onClose}>درباره این تحویل قبلاً تصمیم گرفته شده است.</GoneDialog>;
  return <Receive title={title} handover={q.data} giver={q.data.given_by === me} intent={intent} save={save} onClose={onClose} />;
}

function Receive({ title, handover, giver, intent, save, onClose }: Act & { title: string; handover: Handover; giver: boolean }) {
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const { seen, changed, look } = useSeen(handover);
  const news = others(intent, changed ? { lines: [], look } : null);
  const typed = Object.entries(counts).filter(([, v]) => v.trim() !== "");
  const bad = typed.some(([, v]) => pieces(v, 0) === null);
  const list = typed.map(([id, v]) => ({ batch_operation_id: id, counted_qty: pieces(v, 0) }));
  const differs = list.some((c) => handover.wip_lines.find((l) => l.batch_operation_id === c.batch_operation_id)?.ready_qty !== c.counted_qty);
  const decide = (verb: "accept" | "dispute") =>
    save(verb === "accept" ? "پذیرش تحویل" : "ثبت مغایرت", verb === "accept" ? "تحویل شیفت پذیرفته شد." : "مغایرت شمارش ثبت و شیفت بسته شد. تعداد با «اصلاح ثبت» درست می‌شود.", (key) => send7(`/production/shift-handovers/${handover.handover_id}/${verb}`, g7.handover, { counts: list, note: note.trim() }, key, (seen ?? handover).row_version));
  return (
    <Dialog title={title} onClose={onClose} testId="receive-dialog">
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
                    <td className={cellFor(l.operation_title_fa)}>{l.operation_title_fa}</td>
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
          <p className="field__hint">شمارش اختیاری است. مغایرت، تعداد را عوض نمی‌کند؛ فقط شمارش شما را ثبت می‌کند. {differs ? "شمارش شما با تعداد تحویلی یکی نیست؛ «مغایرت دارد» را بزنید." : "برای ثبت مغایرت، اول شمارشی را که فرق دارد بنویسید."}</p>
        </>
      )}
      <Answer intent={intent} changed={news} />
      <div className="form__actions">
        {intent.unsaved ? null : news ? <LookButton changed={news} intent={intent} /> : (
          <>
            <button type="button" className="btn btn--primary p7step__go" disabled={intent.pending || bad || differs} onClick={() => void decide("accept")} data-testid="receive-accept">می‌پذیرم</button>
            <button type="button" className="btn btn--outline p7step__go" disabled={intent.pending || bad || !differs} onClick={() => void decide("dispute")} data-testid="receive-dispute">مغایرت دارد</button>
          </>
        )}
        <button type="button" className="btn btn--secondary p7step__go" onClick={onClose} disabled={intent.pending}>بستن</button>
      </div>
    </Dialog>
  );
}

function PresenceDialog({ board, members, intent, save, onClose }: Act & { board: PresenceBoard; members: readonly WorkforceMember[] }) {
  const kind = (p: PresenceBoard["people"][number]) => markKind(members.find((m) => m.member_id === p.member_id), p.name_mark);
  const twins = twinsOf(board.people.map((p) => ({ id: p.member_id, name: p.display_label, mark: p.name_mark })));
  const [marks, setMarks] = useState<Record<string, boolean>>({});
  const { seen, changed, look } = useSeen(board);
  const word = (v: boolean | null | undefined) => (v === undefined ? null : v === null ? "ثبت نشده" : v ? "حاضر" : "غایب");
  const news = changed ? { lines: board.people.map((p) => moved(nameText(p.display_label, p.name_mark, kind(p)), word(seen?.people.find((x) => x.member_id === p.member_id)?.present), word(p.present))), look } : null;
  const entries = board.people.flatMap((p) => { const v = marks[p.member_id]; return v === undefined || v === p.present ? [] : [{ member_id: p.member_id, present: v }]; });
  return (
    <StepDialog title="حضور و غیاب" onClose={onClose} intent={intent} changed={news} testId="presence-dialog" submit="ثبت حضور" disabled={entries.length === 0} onSubmit={() => save("حضور و غیاب", "حضور ثبت شد.", (key) => send7(`/production/shifts/${board.shift_instance_id}/presence`, g7.presenceResult, { entries }, key, (seen ?? board).row_version))}>
      {board.people.length === 0 ? <p className="p6warn" role="status">نفری برای این خط ثبت نشده است.</p> : null}
      <ul className="p7presence">
        {board.people.map((p) => {
          const v = marks[p.member_id] ?? p.present;
          return (
            <li key={p.member_id} className="p7presence__row" data-testid="presence-row">
              <span id={`pr-${p.member_id}`}><Name name={p.display_label} mark={p.name_mark} kind={kind(p)} twin={twins.has(p.member_id)} /></span>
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

/** `past`: also those that are over, for a stop of an earlier day; these are read machine by machine, because the whole list
 * of the factory grows for ever. */
function useMachineStops(lineId: string, enabled: boolean, past = false) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K7.stops, "machines", lineId, past],
    enabled: enabled && can(PERM5.machineRead),
    queryFn: async ({ signal }): Promise<{ stop: Downtime; name: string }[]> => {
      const read = (q: object) => fetchAllOptions(async (p) => (await get5("/maintenance/downtimes", g5.downtimePage, { ...p, ...q }, signal)).data, 10).then((r) => r.items);
      const machines = fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, p, signal)).data, 5).then((r) => r.items.filter((m) => m.home_line_id === lineId));
      const stops = past ? machines.then((all) => Promise.all(all.map((m) => read({ machine_id: m.machine_id })))).then((x) => x.flat()) : read({ status: "OPEN" });
      const [all, mine] = await Promise.all([stops, machines]);
      return all.filter((s) => s.status !== "CANCELLED").flatMap((s) => { const m = mine.find((x) => x.machine_id === s.machine_id); return m ? [{ stop: s, name: m.title_fa }] : []; });
    },
  });
}

/** The reason that names the machine names its record in Maintenance (P07-INV-12). `during`: only stops of that time, for a
 * stop of an earlier day; the server refuses every other one (REV-1217). Null: the time is not complete yet. */
function MachinePick({ query, value, onChange, during }: { query: ReturnType<typeof useMachineStops>; value: string; onChange: (id: string) => void; during?: { started_at: string; ended_at?: string } | null }) {
  const past = during !== undefined;
  const at = (iso: string) => (past ? formatJalaliDateTime(iso) : clockFa(iso));
  if (during === null) return <p className="field__hint" data-testid="late-machine-later">اول روز و ساعت توقف را بنویسید؛ سپس توقف‌های ماشین در همان زمان نشان داده می‌شود.</p>;
  const then = (rows: { stop: Downtime; name: string }[]) => (during ? rows.filter((m) => stoodThen(m.stop, during)) : rows);
  return (
    <DataView query={query} loading="در حال دریافت خرابی‌ها…" errorTitle="خرابی ماشین‌ها دریافت نشد">
      {(rows) => then(rows).length === 0 ? <p className="p6warn" role="status" data-testid="machine-none">{past ? "در این زمان توقفی برای ماشین‌های این خط در نگهداری ثبت نشده است؛ روز و ساعت را درست کنید یا اول توقف ماشین ثبت شود." : "برای ماشین‌های این خط توقفی در نگهداری ثبت نشده است؛ اول خرابی ماشین ثبت شود."}</p> : <Field label="توقف ماشین در نگهداری">{(id) => <select id={id} className="input p7select" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="machine-stop"><option value="">انتخاب کنید</option>{then(rows).map((m) => <option key={m.stop.downtime_id} value={m.stop.downtime_id}>{`${m.name} از ${at(m.stop.start_at)}${past ? ` تا ${m.stop.actual_recovery_at ? at(m.stop.actual_recovery_at) : "اکنون"}` : ""}`}</option>)}</select>}</Field>}
    </DataView>
  );
}
function StationPick({ stations, value, onChange }: { stations: readonly Station[]; value: string; onChange: (id: string) => void }) {
  return <Field label="ایستگاه (خالی: کل خط)">{(id) => <select id={id} className="input p7select" value={value} onChange={(e) => { onChange(e.target.value); }}><option value="">کل خط</option>{stations.map((s) => <option key={s.station_id} value={s.station_id}>{s.title_fa}</option>)}</select>}</Field>;
}

const FIELD_STOP: Readonly<Record<string, string>> = { line_id: "خط", station_id: "ایستگاه", reason_code_id: "علت توقف", machine_downtime_id: "توقف ماشین", started_at: "شروع توقف", ended_at: "پایان توقف", late_reason: "دلیل ثبت دیرهنگام", note: "یادداشت" };
const DAY_OVER = "شروع این توقف در روزی است که تمام شده است؛";
/** What to do after a refusal, where the general text does not say it (REV-1223). */
const SAYS_STOP: Readonly<Record<string, string>> = {
  "started_at:INVALID": "شروع این توقف پیش از آخرین شیفت این خط است؛ تعداد دقیقه را درست کنید.",
  "late_reason:REQUIRED": `${DAY_OVER} آن را با «توقف روزهای قبل که ثبت نشده است» ثبت کنید.`,
  REVERSAL_WINDOW_CLOSED: `${DAY_OVER} آن را فقط مدیر تولید ثبت می‌کند.`,
};
const SAYS_LATE: Readonly<Record<string, string>> = {
  "started_at:INVALID": "شروع این توقف پیش از اولین شیفت ثبت‌شده این خط است؛ روز و ساعت را درست کنید.",
  "ended_at:INVALID": "پایان این توقف هنوز نرسیده است؛ ساعت پایان را درست کنید یا «هنوز تمام نشده است» را بزنید.",
  "machine_downtime_id:INVALID": "این ماشین در این زمان متوقف نبود؛ توقف دیگری انتخاب کنید یا ساعت را درست کنید.",
  "late_reason:INVALID": "روز این توقف هنوز تمام نشده است؛ آن را با «توقف خط» ثبت کنید.",
};

function StopDialog({ lineId, sources, stations, clock, intent, save, onClose, onLate, onEntries }: Act & { lineId: string; sources: readonly Source[]; stations: readonly Station[]; clock: () => number | null; onLate: () => void; onEntries: () => void }) {
  const manager = useAuth().rolesFor(PERM7.downtimeRecord).has("production_manager");
  const [reason, setReason] = useState("");
  const [at, setAt] = useState<"reason" | "when">("reason");
  const [ago, setAgo] = useState("۰");
  const [station, setStation] = useState("");
  const [machine, setMachine] = useState("");
  const reasons = useReasons("LINE_STOP");
  const picked = reasons.data?.find((r) => r.reason_code_id === reason);
  const machines = useMachineStops(lineId, picked?.needs_machine ?? false);
  const minutes = pieces(ago, 0);
  if (at === "reason") {
    return (
      <StepDialog key="reason" title="توقف خط — علت" onClose={onClose} intent={intent} testId="stop-dialog" submit="بعدی: زمان" disabled={!reason} onSubmit={() => { setAt("when"); return Promise.resolve(true); }}>
        {manager ? <button type="button" className="btn btn--link" onClick={onLate} data-testid="late-open">توقف روزهای قبل که ثبت نشده است</button> : null}
        <button type="button" className="btn btn--link" onClick={onEntries} data-testid="late-entries-open">ثبت‌های دیرهنگام این خط</button>
        <ReasonChoices kind="LINE_STOP" legend="علت توقف" value={reason} onChange={setReason} empty={NO_REASONS} />
      </StepDialog>
    );
  }
  // «now» is the clock of the server when the request arrives; an earlier start is counted back from the clock of the
  // server too. It is fixed when the button is pressed, so a retry sends the same time.
  const send = () => {
    const now = clock();
    const when = minutes === 0 ? {} : now === null ? null : { started_at: new Date(now - (minutes ?? 0) * 60_000).toISOString() };
    if (when === null) return Promise.resolve(false);
    return save("توقف خط", (out) => `توقف خط از ساعت ${clockFa((out as { data: ProductionStop }).data.started_at)} ثبت شد.`, (key) => send7("/production/downtimes", g7.stop, { line_id: lineId, station_id: station || null, activity_id: null, reason_code_id: reason, machine_downtime_id: picked?.needs_machine ? machine : null, ...when }, key));
  };
  return (
    <StepDialog key="when" title="توقف خط — زمان" onClose={onClose} intent={intent} testId="stop-dialog" fields={FIELD_STOP} says={SAYS_STOP} submit="ثبت توقف خط" disabled={minutes === null || (picked?.needs_machine === true && !machine)} onSubmit={send}>
      <p className="lead">{picked?.title_fa}</p>
      <Field label="چند دقیقه پیش شروع شد؟ (۰: همین حالا)">{(id) => <input id={id} className="input p7select" inputMode="numeric" autoComplete="off" maxLength={4} value={ago} onChange={(e) => { setAgo(toFaDigits(e.target.value)); }} data-testid="stop-ago" />}</Field>
      <ReadNote sources={sources} />
      <StationPick stations={stations} value={station} onChange={setStation} />
      {picked?.needs_machine ? <MachinePick query={machines} value={machine} onChange={setMachine} /> : null}
      <p className="field__hint">کار باز نفرات با این ثبت متوقف نمی‌شود؛ هر اپراتور کار خود را در ترمینال متوقف می‌کند.</p>
    </StepDialog>
  );
}

/** A stop of an earlier day that nobody recorded (packet part 4, question 10): the production manager, with a reason. It
 * stays marked as recorded late. */
function LateStopDialog({ lineId, sources, stations, today, stops, names, intent, save, onClose }: Act & { lineId: string; sources: readonly Source[]; stations: readonly Station[]; today: string; stops: readonly ProductionStop[]; names: ReadonlyMap<string, ReasonCode> | undefined }) {
  const [reason, setReason] = useState("");
  const [at, setAt] = useState<"reason" | "when">("reason");
  const [day, setDay] = useState<string | null>(null);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [runs, setRuns] = useState(false);
  const [station, setStation] = useState("");
  const [chosen, setChosen] = useState("");
  const [why, setWhy] = useState("");
  const picked = useReasons("LINE_STOP").data?.find((r) => r.reason_code_id === reason);
  const machines = useMachineStops(lineId, picked?.needs_machine ?? false, true);
  const span = lateSpan(day, toLatinDigits(start), runs ? null : toLatinDigits(end));
  const machine = span && machines.data?.some((m) => m.stop.downtime_id === chosen && stoodThen(m.stop, span)) ? chosen : ""; // another time: chosen anew
  const early = day === null || day < today;
  const wrongTime = (v: string) => v.trim() !== "" && hhmm(v) === null;
  if (at === "reason") {
    return (
      <StepDialog key="reason" title="توقف روزهای قبل — علت" onClose={onClose} intent={intent} testId="late-dialog" submit="بعدی: زمان" disabled={!reason} onSubmit={() => { setAt("when"); return Promise.resolve(true); }}>
        <p className="lead">فقط مدیر تولید توقف روزی را که تمام شده است ثبت می‌کند. این ثبت با نشان «دیرهنگام» و دلیل آن می‌ماند.</p>
        <ReasonChoices kind="LINE_STOP" legend="علت توقف" value={reason} onChange={setReason} empty={NO_REASONS} />
        {stops.length > 0 ? (
          <>
            <h3 className="field__label">ثبت‌های دیرهنگام تازه‌تر این خط</h3>
            <ul className="p7presence" data-testid="late-list">
              {stops.slice(0, 5).map((s) => <li key={s.production_downtime_id} className="p7presence__row"><span>{names?.get(s.reason_code_id)?.title_fa ?? "توقف"} — {formatJalaliDateTime(s.started_at)} تا {s.ended_at ? formatJalaliDateTime(s.ended_at) : "اکنون"}. دلیل: {s.late_reason}<NoMinutes stop={s} /></span></li>)}
            </ul>
          </>
        ) : null}
      </StepDialog>
    );
  }
  const send = () => {
    if (!span) return Promise.resolve(false);
    const times = { started_at: span.started_at, ...(span.ended_at ? { ended_at: span.ended_at } : {}) };
    return save("توقف روز قبل", (out) => `توقف ${formatJalaliDateTime((out as { data: ProductionStop }).data.started_at)} با نشان «دیرهنگام» ثبت شد.`, (key) => send7("/production/downtimes", g7.stop, { line_id: lineId, station_id: station || null, activity_id: null, reason_code_id: reason, machine_downtime_id: picked?.needs_machine ? machine : null, ...times, late_reason: why.trim() }, key));
  };
  const time = (label: string, value: string, set: (v: string) => void, testId: string) => <Field label={label}>{(id) => <input id={id} className="input p7select" dir="ltr" inputMode="numeric" autoComplete="off" maxLength={5} placeholder="۰۸:۳۰" value={value} aria-invalid={wrongTime(value)} onChange={(e) => { set(toFaDigits(e.target.value)); }} data-testid={testId} />}</Field>;
  return (
    <StepDialog key="when" title="توقف روزهای قبل — زمان" onClose={onClose} intent={intent} testId="late-dialog" fields={FIELD_STOP} says={SAYS_LATE} submit="ثبت توقف دیرهنگام" disabled={!span || !early || why.trim().length < 3 || (picked?.needs_machine === true && !machine)} onSubmit={send}>
      <p className="lead">{picked?.title_fa}</p>
      <JalaliDateField label="روز توقف" value={day} onChange={setDay} required testId="late-day" />
      {early ? null : <p className="p6warn" role="status">توقف امروز با «توقف خط» ثبت می‌شود.</p>}
      {time("ساعت شروع", start, setStart, "late-start")}
      {runs ? null : time("ساعت پایان", end, setEnd, "late-end")}
      {wrongTime(start) || (!runs && wrongTime(end)) ? <p className="field__hint p7bad" role="alert" data-testid="late-bad-time">ساعت را با دونقطه بنویسید، مثل ۸:۳۰ یا ۱۴:۰۵.</p> : null}
      {!runs && hhmm(start) !== null && hhmm(start) === hhmm(end) ? <p className="field__hint p7bad" role="alert">شروع و پایان توقف یک ساعت است.</p> : null}
      {span?.nextDay ? <p className="field__hint" data-testid="late-next-day">پایان این توقف در روز بعد است.</p> : null}
      <label className="p7presence__opt"><input type="checkbox" checked={runs} onChange={(e) => { setRuns(e.target.checked); }} data-testid="late-runs" />هنوز تمام نشده است</label>
      <ReadNote sources={sources} />
      <StationPick stations={stations} value={station} onChange={setStation} />
      {picked?.needs_machine ? <MachinePick query={machines} value={machine} onChange={setChosen} during={span} /> : null}
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

function StopsDialog({ stops, reasons, onEnd, onClose }: { stops: readonly ProductionStop[]; reasons: ReadonlyMap<string, ReasonCode> | undefined; onEnd: (s: ProductionStop) => void; onClose: () => void }) {
  return (
    <Dialog title="توقف‌های باز" onClose={onClose} testId="stops-dialog">
      <ul className="p7presence">
        {stops.map((s) => (
          <li key={s.production_downtime_id} className="p7presence__row" data-testid="open-stop">
            <span>{reasons?.get(s.reason_code_id)?.title_fa ?? "توقف"} — از {formatJalaliDateTime(s.started_at)}{s.recorded_late ? " · ثبت دیرهنگام" : ""}<NoMinutes stop={s} /></span>
            <button type="button" className="btn btn--outline" onClick={() => { onEnd(s); }} data-testid="stop-end">پایان یا لغو</button>
          </li>
        ))}
      </ul>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** `opened`: the stop as chosen; `now`: the same one in the fresh list. */
function EndStopDialog({ opened, now, name, intent, save, onClose }: Act & { opened: ProductionStop; now: ProductionStop | undefined; name: string }) {
  const [wrong, setWrong] = useState(false);
  const [why, setWhy] = useState("");
  const { seen, changed, look } = useSeen(now ?? opened);
  const stop = seen ?? opened;
  const news = changed ? { lines: [], look } : null;
  if (now && now.status !== "OPEN") return <GoneDialog title="پایان توقف" intent={intent} onClose={onClose}>این توقف {now.status === "RESOLVED" ? "قبلاً تمام" : "قبلاً لغو"} شده است.</GoneDialog>;
  const path = `/production/downtimes/${stop.production_downtime_id}`;
  if (wrong) {
    return (
      <StepDialog key="wrong" title="لغو توقف اشتباه" onClose={onClose} intent={intent} changed={news} testId="stop-end-dialog" submit="لغو این توقف" disabled={why.trim().length < 3} onSubmit={() => save("لغو توقف", "توقف اشتباه لغو شد و در سابقه می‌ماند.", (key) => send7(`${path}/cancel`, g7.stop, { reason: why.trim() }, key, stop.row_version))}>
        <Field label="دلیل">{(id) => <input id={id} className="input" maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} />}</Field>
      </StepDialog>
    );
  }
  return (
    <StepDialog key="end" title="پایان توقف" onClose={onClose} intent={intent} changed={news} testId="stop-end-dialog" submit="توقف تمام شد" onSubmit={() => save("پایان توقف", (out) => `پایان توقف ساعت ${clockFa((out as { data: ProductionStop }).data.ended_at)} ثبت شد.`, (key) => send7(`${path}/resolve`, g7.stop, {}, key, stop.row_version))}>
      <p className="lead">{name}، از {clockFa(stop.started_at)} تا همین حالا، با ساعت سرور.</p>
      <button type="button" className="btn btn--link" onClick={() => { setWrong(true); }}>این توقف اشتباه ثبت شده بود</button>
    </StepDialog>
  );
}

/** DEC-117 (a): the supervisor corrects while the shift is open and after the operator's turn; the server decides whose
 * turn it is and says so. */
function FixDialog({ lineId, rows, onSendBack, intent, save, onClose }: Act & { lineId: string; rows: readonly LineRow[]; onSendBack: (() => void) | null }) {
  const [term, setTerm] = useState("");
  const digits = toLatinDigits(term).replace(/\D/g, "").slice(0, 14);
  const list = useLineBatches(lineId, digits.length >= 3 ? digits : "");
  const onLine = new Set(rows.map((r) => r.work_batch_id));
  const batches = [...(list.data?.items ?? [])].sort((a, b) => Number(onLine.has(b.work_batch_id)) - Number(onLine.has(a.work_batch_id)));
  const [chosen, setChosen] = useState("");
  const used = rows.find((r) => r.out_qty > 0)?.work_batch_id; // a batch with something recorded first
  const batch = (batches.find((b) => b.work_batch_id === chosen) ?? batches.find((b) => b.work_batch_id === used) ?? batches[0])?.work_batch_id ?? "";
  const [picked, setPicked] = useState<{ id: string; op: BatchOperation | undefined } | null>(null);
  const entry = picked?.id ?? null;
  const [why, setWhy] = useState("");
  // the turn of each entry comes from the server; the roles are those of the reversal (DEC-117 (a))
  const mine = useAuth().rolesFor(PERM7.ledgerReverse);
  const myTurn = (e: LedgerEntry) => (e.corrected_by === "PRODUCTION_MANAGER" ? mine.has("production_manager") : mine.has("line_supervisor") || mine.has("operator_terminal"));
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
  const gone = picked !== null && data.isSuccess && !pick;
  const changed = gone || (!!pick?.op && pick.op.row_version !== picked?.op?.row_version);
  const news = changed ? { lines: gone ? ["این ثبت را کس دیگری برگردانده است."] : [moved("سالم این عملیات", picked?.op?.out_qty, pick?.op?.out_qty)], look: () => { setPicked(pick ? { id: pick.e.entry_id, op: pick.op } : null); } } : null;
  return (
    <StepDialog title="اصلاح ثبت اشتباه" onClose={onClose} intent={intent} changed={news} testId="fix-dialog" submit="برگرداندن این ثبت" disabled={!pick?.op || !myTurn(pick.e) || why.trim().length < 3} onSubmit={() => save("برگرداندن ثبت", "ثبت اشتباه برگشت خورد. تعداد درست باید دوباره ثبت شود.", (key) => send7(`/production/ledger-entries/${entry ?? ""}/reverse`, g7.posting, { reason: why.trim() }, key, picked?.op?.row_version ?? null))}>
      {onSendBack ? <button type="button" className="btn btn--link" disabled={intent.pending} onClick={onSendBack} data-testid="sendback-open">شمارش تحویل از خط دیگر اشتباه بود</button> : null}
      <Field label="جستجوی سریال (سه رقم یا بیشتر)">{(id) => <input id={id} className="input p7select" inputMode="numeric" autoComplete="off" maxLength={14} value={term} onChange={(e) => { setTerm(toFaDigits(e.target.value)); setPicked(null); }} data-testid="fix-serial" />}</Field>
      <DataView query={list} loading="در حال دریافت دسته‌ها…" errorTitle="دسته‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: digits.length >= 3 ? "دسته‌ای با این سریال روی این خط نیست." : "هنوز کاری به این خط نیامده است." }}>
        {(d) => (
          <>
            <Field label="دسته">{(id) => <select id={id} className="input p7select" value={batch} onChange={(e) => { setChosen(e.target.value); setPicked(null); }} data-testid="fix-batch">{batches.map((b) => <option key={b.work_batch_id} value={b.work_batch_id}>{`سریال ${toFaDigits(b.serial_number)} · ${ltr(b.batch_no)}${onLine.has(b.work_batch_id) ? "" : " · کار باز ندارد"}`}</option>)}</select>}</Field>
            {d.page.next_cursor ? <p className="field__hint" data-testid="fix-more">فقط ۵۰ دسته تازه‌تر آمده است؛ بقیه را با سریال پیدا کنید.</p> : null}
          </>
        )}
      </DataView>
      <DataView query={data} loading="در حال دریافت ثبت‌ها…" errorTitle="ثبت‌ها دریافت نشد">
        {(list) => list.length === 0 ? <p className="p6warn" role="status">ثبتی برای اصلاح نیست.</p> : (
          <fieldset className="p7choices" data-testid="fix-list">
            <legend className="field__label">کدام ثبت اشتباه است؟</legend>
            {list.slice(0, 50).map(({ e, op }) => (
              <label key={e.entry_id} className="p7choices__item"><input type="radio" name="fix" checked={entry === e.entry_id} disabled={!myTurn(e)} onChange={() => { setPicked({ id: e.entry_id, op }); }} aria-label={`${toFaDigits(e.qty)} عدد ${toneLabel(ENTRY_KIND, e.kind).label}، ${op?.title_fa ?? "—"}، ${clockFa(e.occurred_at)}`} data-testid="fix-option" /><span className="p7choices__text"><strong>{toFaDigits(e.qty)} عدد {toneLabel(ENTRY_KIND, e.kind).label}</strong><small>{op?.title_fa ?? "—"} · {formatJalaliDateTime(e.occurred_at)}</small><small data-testid="fix-who">{e.corrected_by === "PRODUCTION_MANAGER" ? "اصلاح: فقط مدیر تولید" : "اصلاح: اپراتور یا سرپرست خط"}</small></span></label>
            ))}
          </fieldset>
        )}
      </DataView>
      <Field label="دلیل (در ممیزی ثبت می‌شود)">{(id) => <input id={id} className="input" maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} data-testid="fix-reason" />}</Field>
    </StepDialog>
  );
}

/** A count this line and the sending line confirmed, and that was wrong (packet part 4, question 9). How much goes back is
 * computed by the server: what this line has not used. */
function SendBackDialog({ rows, more, me, intent, save, onClose }: Act & { rows: readonly BatchTransfer[]; more: boolean; me: string | undefined }) {
  const [picked, setPicked] = useState<BatchTransfer | null>(null);
  const [why, setWhy] = useState("");
  const mine = useAuth().rolesFor(PERM7.ledgerReverse);
  const not = (t: BatchTransfer): string | null =>
    t.proposed_by === me ? "تحویل‌دهنده خود شما هستید؛ کس دیگری برمی‌گرداند."
    : t.corrected_by === "PRODUCTION_MANAGER" ? (mine.has("production_manager") ? null : "برگرداندن: فقط مدیر تولید")
    : mine.has("line_supervisor") ? null : "برگرداندن: سرپرست خط گیرنده";
  const now = rows.find((t) => t.batch_transfer_id === picked?.batch_transfer_id);
  const gone = picked !== null && !now;
  const news = gone || (now && picked && now.row_version !== picked.row_version) ? { lines: gone ? ["این شمارش در این فاصله برگردانده شده است."] : [], look: () => { setPicked(now ?? null); } } : null;
  const done = (out: unknown) => { const t = (out as { data: BatchTransfer }).data; return `${toFaDigits(t.sent_back_qty ?? 0)} دست از ${toFaDigits(t.received_qty ?? 0)} دست برگشت. ${t.from_line_title_fa} دوباره می‌شمارد و تحویل می‌دهد.`; };
  return (
    <StepDialog title="برگرداندن شمارش اشتباه تحویل" onClose={onClose} intent={intent} changed={news} testId="sendback-dialog" submit="برگرداندن به خط تحویل‌دهنده" disabled={!now || not(now) !== null || why.trim().length < 3} onSubmit={() => save("برگرداندن شمارش تحویل", done, (key) => send7(`/production/batch-transfers/${picked?.batch_transfer_id ?? ""}/send-back`, g7.transfer, { reason: why.trim() }, key, picked?.row_version ?? null))}>
      <p className="lead">فقط دست‌هایی برمی‌گردد که این خط هنوز مصرف نکرده است؛ تعداد را سرور حساب می‌کند. عددهای بار اول در سابقه می‌ماند.</p>
      {rows.length === 0 ? <p className="p6warn" role="status">شمارش پذیرفته‌شده‌ای برای برگرداندن نیست.</p> : (
        <fieldset className="p7choices" data-testid="sendback-list">
          <legend className="field__label">کدام شمارش اشتباه است؟</legend>
          {rows.map((t) => (
            <label key={t.batch_transfer_id} className="p7choices__item"><input type="radio" name="sendback" checked={picked?.batch_transfer_id === t.batch_transfer_id} disabled={not(t) !== null} onChange={() => { setPicked(t); }} aria-label={`${toFaDigits(t.received_qty ?? 0)} دست از ${t.from_line_title_fa}، ${goodsText(t)}`} data-testid="sendback-option" /><span className="p7choices__text"><strong>{toFaDigits(t.received_qty ?? 0)} دست از {t.from_line_title_fa}</strong><small>{goodsOf(t)} · {formatJalaliDateTime(t.received_at ?? t.proposed_at)}</small>{not(t) ? <small data-testid="sendback-who">{not(t)}</small> : null}</span></label>
          ))}
        </fieldset>
      )}
      {more ? <p className="field__hint">فقط شمارش‌های تازه‌تر آمده است.</p> : null}
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

/** One count, of either side: `incoming` this line counts what another one handed over; otherwise it counts its own goods
 * again and hands them over anew. */
function CountDialog({ opened, now, incoming, me, intent, save, onClose }: Act & { opened: BatchTransfer; now: BatchTransfer | undefined; incoming: boolean; me: string | undefined }) {
  const [text, setText] = useState("");
  const { seen, changed, look } = useSeen(now ?? opened);
  const t = seen ?? opened;
  const n = pieces(text, incoming ? 0 : 1);
  const title = incoming ? "شمارش و دریافت از خط دیگر" : "شمارش دوباره و تحویل";
  if (!now) return <GoneDialog title={title} intent={intent} onClose={onClose}>وضعیت این تحویل در این فاصله عوض شده است. صفحه تازه شد.</GoneDialog>;
  const own = incoming && t.proposed_by === me;
  const differs = incoming && n !== null && n !== t.proposed_qty;
  const receive = () => save("شمارش تحویل", differs ? "اختلاف شمارش ثبت شد؛ چیزی تحویل گرفته نشد. خط تحویل‌دهنده دوباره می‌شمارد." : `${toFaDigits(n ?? 0)} دست تحویل گرفته شد.`, (key) => send7(`/production/batch-transfers/${t.batch_transfer_id}/receive`, g7.transfer, { received_qty: n }, key, t.row_version));
  const again = () => save("شمارش دوباره", `شمارش تازه تحویل داده شد. ${t.to_line_title_fa} آن را می‌شمارد.`, (key) => send7(`/production/batches/${t.work_batch_id}/transfers`, g7.transfer, { to_line_id: t.to_line_id, qty: n }, key));
  return (
    <StepDialog title={title} onClose={onClose} intent={intent} changed={changed ? { lines: [], look } : null} testId="count-dialog" submit={!incoming ? "تأیید شمارش و تحویل" : differs ? "ثبت اختلاف شمارش" : "پذیرش تحویل"} disabled={n === null || own} onSubmit={incoming ? receive : again}>
      <FactLines
        rows={[
          { label: "کالا", value: goodsOf(t) },
          ...(incoming
            ? [{ label: "شمارش تحویل‌دهنده", value: `${toFaDigits(t.proposed_qty)} دست`, testId: "count-first" }]
            : [
                { label: "شمارش بار اول", value: `${toFaDigits(t.proposed_qty)} دست تحویل، ${toFaDigits(t.received_qty ?? 0)} دست پذیرفته`, testId: "count-first" },
                { label: "برگشته", value: `${toFaDigits(t.sent_back_qty ?? 0)} دست`, testId: "count-back" },
                { label: "دلیل برگشت", value: t.send_back_reason ?? "—" },
              ]),
        ]}
      />
      {own ? <p className="p6warn" role="status">تحویل‌دهنده خود شما هستید؛ کس دیگری باید بشمارد.</p> : null}
      <PiecesField label={incoming ? "تعداد دست کامل که شمردید" : "تعداد درست دست کامل"} value={text} onChange={setText} min={incoming ? 0 : 1} testId="count-qty" />
      <p className="field__hint">{incoming ? "اگر عدد شما با عدد تحویل‌دهنده فرق کند، چیزی تحویل گرفته نمی‌شود." : "فقط همان دست‌هایی را بشمارید که برگشته است. اگر تعداد ساخته‌شده هم اشتباه ثبت شده، اول آن را با «اصلاح ثبت» درست کنید."}</p>
    </StepDialog>
  );
}

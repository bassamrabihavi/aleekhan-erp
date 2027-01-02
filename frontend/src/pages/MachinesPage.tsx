// Page 51 «نگهداری ماشین‌ها و کالیبراسیون». PHASE_05: the machine register, its stops (record / release / cancel) and their effect
// on capacity (the machine calendar of the APPROVED line calendar minus stops; days without an approved revision are
// stated, never guessed). PHASE_07 (07.5): repair and service orders with their part needs (maintenanceOrders) and the
// measuring instruments with their calibration (maintenanceInstruments). The maintenance officer writes orders and
// instruments; Quality only reads instruments. Every write is one intent with one key (lib/useIntent).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useId, useMemo, useState } from "react";

import { g5, get5, K5, PERM5, type Downtime, type DowntimeKind, type Machine } from "../api/phase05";
import { PERM7, send7, type CalibrationRecord, type MaintenanceOrder, type MeasuringInstrument } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView, ForbiddenState } from "../components/DataView";
import { EmptyState } from "../components/States";
import { Field, ShortId } from "../components/Form";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { useNow, useOnline } from "../lib/hooks";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { DOWNTIME_KIND, DOWNTIME_STATUS, faDay, faTime, localInputToUtc, MACHINE_STATUS, minutesText, tehranIsoDate, tehranMidnight } from "../lib/labels05";
import { byUrgency, FIELD51, machineCode, nextServiceOf, ORDER_KIND, servicesAhead } from "../lib/labels07";
import { lineName, useLines } from "../lib/queries05";
import { readingNow, unread, useInstruments, useMachines7, useMachineStops, useOpenOrders, useServerTick, useServerNow, type Source } from "../lib/queries07";
import { useSaver } from "../lib/useSaver";
import { moved, useSeen } from "../lib/useSeen";
import { CalibrationChip, CalibrationDialog, CertificateDialog, HistoryDialog, InstrumentsSection, NewInstrumentDialog } from "./maintenanceInstruments";
import { CancelOrderDialog, DoneDialog, DueText, MachineRef, NewOrderDialog, OrderDialog, OrdersSection, PartDialog, type Writer } from "./maintenanceOrders";
import { P5Tabs, Section } from "./phase05Shared";
import { GoneDialog, MessageBar, NOT_KNOWN, Read7, ReadNote, StepDialog, WhyField, WhyLine } from "./phase07Shared";

const WEEK_MS = 7 * 86_400_000;
const PAGE = "نگهداری و تعمیرات · صفحه ۵۱";
const TITLE = "نگهداری ماشین‌ها و کالیبراسیون";
const OFFICER = "مسئول نگهداری";

export function MachinesPage() {
  const { can } = useAuth();
  if (![PERM5.machineRead, PERM7.repairRead, PERM7.instrumentRead].some(can)) {
    return (
      <div className="page" data-testid="page-machines">
        <PageHead page={PAGE} title={TITLE} />
        <ForbiddenState />
      </div>
    );
  }
  return <MachinesWorkspace />;
}

/** The OPEN stop that holds the machine now (started, not yet released). */
function activeDown(list: readonly Downtime[], machineId: string, now: number): Downtime | undefined {
  return list.find((d) => d.machine_id === machineId && Date.parse(d.start_at) <= now && (d.estimated_recovery_at === null || Date.parse(d.estimated_recovery_at) > now));
}

type Dlg =
  | { k: "order-new" | "instrument-new" | "stop-new" }
  | { k: "order" | "part" | "done" | "cancel"; order: MaintenanceOrder }
  | { k: "history" | "calibrate"; instrument: MeasuringInstrument }
  | { k: "certificate"; instrument: MeasuringInstrument; record: CalibrationRecord; just: boolean }
  | { k: "release" | "stop-cancel"; stop: Downtime };

function MachinesWorkspace() {
  const { can } = useAuth();
  const online = useOnline();
  const machines = useMachines7();
  const stops = useMachineStops();
  const orders = useOpenOrders();
  const tools = useInstruments();
  const lines = useLines();
  // «late» and «days left» follow the server. Who may read neither orders nor instruments sees only stops, whose list
  // carries no time of the server; only there the device clock says whether a stop has begun.
  const device = useNow(60_000);
  const now = useServerNow(orders.data, tools.data) ?? device;
  const today = tehranIsoDate(now);
  const [picked, setPicked] = useState<string | null>(null);
  const [dlg, setDlg] = useState<Dlg | null>(null);
  const close = useCallback(() => { setDlg(null); }, []);
  const follow = useMemo(() => ({ page: "51", open: (step: unknown) => { setDlg(step as Dlg); } }), []);
  const { intent, save, saved, setSaved } = useSaver(close, follow);
  const open = (d: Dlg) => { intent.reset(); setDlg(d); };

  const all = machines.data?.items ?? [];
  const down = stops.data?.items ?? [];
  const jobs = orders.data?.items ?? [];
  const instruments = (tools.data?.items ?? []).filter((i) => i.status === "ACTIVE");
  const chosen = picked ?? all[0]?.machine_id ?? null;
  const sees = { machines: can(PERM5.machineRead), orders: can(PERM7.repairRead), instruments: can(PERM7.instrumentRead) };

  const busy = !online ? "ارتباط قطع است؛ چیزی ثبت نمی‌شود." : intent.settling ? "ثبت شد؛ فهرست‌ها تازه می‌شود." : intent.pending || intent.unsaved ? "ثبت قبلی هنوز تأیید نشده است." : null;
  const whyOrder = can(PERM7.repairManage) ? busy : `باز کردن، پایان و لغو دستور تعمیر با ${OFFICER} است؛ نقش شما فقط می‌بیند.`;
  const whyTool = can(PERM7.instrumentManage) ? busy : `ثبت ابزار و کالیبراسیون با ${OFFICER} است؛ نقش شما فقط می‌بیند.`;
  const whyStop = can(PERM5.downtimeRecord) ? busy : `ثبت توقف ماشین با ${OFFICER}، مدیر تولید یا سرپرست خط است.`;

  const src = { machines: { name: "ماشین‌ها", q: machines }, stops: { name: "توقف‌ها", q: stops }, orders: { name: "دستورهای تعمیر", q: orders }, tools: { name: "ابزارها", q: tools }, lines: { name: "خط‌ها", q: lines } } satisfies Record<string, Source>;
  const noMachines = unread(machines) ? "فهرست ماشین‌ها دریافت نشد؛ «تلاش مجدد» را بزنید." : null;

  const count = (ready: boolean, n: number) => (ready ? toFaDigits(n) : "—");
  const noNote = (may: boolean, failed: boolean) => (!may ? "برای نقش شما باز نیست" : failed ? "از سرور نرسید" : "در حال دریافت…");
  const broken = down.filter((d) => d.kind === "BREAKDOWN" && Date.parse(d.start_at) <= now).length;
  const service = servicesAhead(jobs, down, today, now);
  const serviceKnown = (sees.orders || sees.machines) && (!sees.orders || orders.data !== undefined) && (!sees.machines || stops.data !== undefined);
  const inState = (s: string) => instruments.filter((i) => i.calibration_state === s).length;
  const rest = [[inState("FAILED"), "مردود"], [inState("NEVER_CALIBRATED"), "کالیبره نشده"]].flatMap(([n, t]) => (n ? [`${toFaDigits(n)} ${String(t)}`] : []));
  const w: Writer = { intent, save, onClose: close };
  return (
    <>
      <div className="page p5page p5fit p5fit--p51 p51" data-testid="page-machines">
        <PageHead
          page={PAGE}
          title={TITLE}
          lead="ماشین‌ها، دستور تعمیر و سرویس، قطعه‌های لازم و اعتبار ابزارها."
          actions={
            <>
              <PageInfoButtons
                help={<p>توقف باز، ساعت کاری ماشین را از تقویم تأییدشده خط کم می‌کند؛ اثر آن در صفحه ۳۱ با «ترمیم برنامه» بررسی می‌شود. دستور تعمیر، کار روی ماشین است و آن را نه متوقف می‌کند و نه آزاد. روزی که تقویم تأییدشده ندارد ظرفیتش نامشخص است، نه صفر. ابزار منقضی، مردود یا کالیبره‌نشده برای اندازه‌گیری مجاز نیست.</p>}
                owner="نگهداری و تعمیرات · داده ظرفیت با برنامه‌ریزی"
                sources={[
                  { label: "ماشین و توقف", detail: "ثبت، آزادسازی و لغو توقف، با ممیزی" },
                  { label: "تقویم ماشین", detail: "تقویم تأییدشده خط منهای توقف‌ها" },
                  { label: "دستور و قطعه", detail: "دستور تعمیر و سرویس و نیاز به قطعه؛ به خرید و انبار وصل نیست" },
                  { label: "ابزار", detail: "ابزارهای اندازه‌گیری و سابقه کالیبراسیون آن‌ها" },
                  { label: "آموزش", detail: "هنوز داده‌ای در سامانه ندارد" },
                ]}
              />
              <MaybeButton className="btn btn--primary btn--compact" label="درخواست تعمیر" why={whyOrder ?? noMachines} onClick={() => { open({ k: "order-new" }); }} testId="order-new" />
            </>
          }
        />
        <P5Tabs current="machines" />
        <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های ماشین‌ها">
          <Kpi label="ماشین فعال" value={count(!!machines.data, all.filter((m) => m.status === "IN_SERVICE").length)} note={machines.data ? `در خدمت از ${toFaDigits(all.length)} ماشین ثبت‌شده` : noNote(sees.machines, machines.isError)} testId="kpi-active" />
          <Kpi label="خرابی در جریان" value={count(!!stops.data, broken)} note={stops.data ? "توقف خرابی باز؛ اثر برنامه‌ریزی" : noNote(sees.machines, stops.isError)} tone={broken > 0 ? "critical" : undefined} testId="kpi-breakdowns" />
          <Kpi label="سرویس دوره‌ای پیش رو" value={count(serviceKnown, service.soon)} note={serviceKnown ? ["در هفت روز", ...(service.late ? [`${toFaDigits(service.late)} گذشته`] : []), ...(service.undated ? [`${toFaDigits(service.undated)} بی‌تاریخ`] : [])].join(" · ") : noNote(sees.orders || sees.machines, orders.isError || stops.isError)} testId="kpi-services" />
          <Kpi label="ابزار با کالیبراسیون منقضی" value={count(!!tools.data, inState("EXPIRED"))} note={tools.data ? (rest.length > 0 ? rest.join(" · ") : "غیرمجاز برای اندازه‌گیری") : noNote(sees.instruments, tools.isError)} tone={inState("EXPIRED") > 0 ? "critical" : undefined} testId="kpi-calibration" />
        </ul>
        {can(PERM7.repairManage) ? null : <WhyLine why={[whyOrder]} testId="order-why" />}
        <div className="grid-main grid-main--p51">
          <Section
            fid="machines" title="ماشین‌آلات و وضعیت عملیات" titleId="p51-machines" testId="machines-panel"
            extra={<MaybeButton className="btn btn--outline btn--compact" label="ثبت توقف ماشین" why={whyStop ?? noMachines} onClick={() => { open({ k: "stop-new" }); }} testId={(whyStop ?? noMachines) === null ? "downtime-new" : "downtime-new-disabled"} />}
          >
            <WhyLine why={[whyStop]} testId="stops-why" />
            {!sees.machines ? <ForbiddenState /> : (
              <Read7 sources={[src.machines, src.stops, ...(sees.orders ? [src.orders] : []), src.lines]} loading="در حال دریافت ماشین‌ها…">
                {(missing) => machines.data?.items.length === 0 ? <EmptyState title="ماشینی در محدوده شما ثبت نشده است." /> : (
                  <TableWrap>
                    {missing}
                    <table className="table table--plain p51table" data-testid="machines-table">
                      <thead><tr><th scope="col">ماشین</th><th scope="col">موقعیت</th><th scope="col">وضعیت</th><th scope="col">سرویس بعدی</th><th scope="col">اثر ظرفیت</th></tr></thead>
                      <tbody>
                        {!machines.data ? <tr><td colSpan={5} className="table__empty">{NOT_KNOWN}</td></tr> : null}
                        {all.map((m) => (
                          <MachineRow key={m.machine_id} m={m} lines={lines.data?.items} down={activeDown(down, m.machine_id, now)} stopsKnown={stops.data !== undefined} serviceGap={unread(stops) || unread(orders)} service={stops.data && (!sees.orders || orders.data) ? nextServiceOf(m.machine_id, jobs, down, today, now) : undefined} picked={m.machine_id === chosen} onPick={() => { setPicked(m.machine_id); }} />
                        ))}
                      </tbody>
                    </table>
                  </TableWrap>
                )}
              </Read7>
            )}
            <p className="ruleline ruleline--tight">توقف‌ها ظرفیت تقویم ماشین را کم می‌کنند؛ زمان‌بند روی بازه توقف عملیاتی نمی‌گذارد.</p>
          </Section>
          <AttentionPanel sources={[...(sees.orders ? [src.orders] : []), ...(sees.instruments ? [src.tools] : [])]} orders={orders} tools={tools} sees={sees} machines={all} today={today} onOrder={(order) => { open({ k: "order", order }); }} onInstrument={(instrument) => { open({ k: "history", instrument }); }} />
        </div>
        <Section fid="service-flow" title="گردش سرویس" titleId="p51-flow" testId="service-flow">
          <ol className="steps5 steps5--flow" aria-label="گردش سرویس">
            {FLOW.map(([label, where]) => (
              <li key={label} className={where ? "step5 step5--on" : "step5"} data-fid-item title={where ?? NOT_KEPT}>
                {label}
                <span className="sr-only"> — {where ?? NOT_KEPT}</span>
              </li>
            ))}
          </ol>
          <p className="field__hint">گام‌های کم‌رنگ هنوز در سامانه جای ثبت ندارند.</p>
        </Section>
        {sees.orders ? <OrdersSection machines={all} today={today} why={whyOrder ?? noMachines} onNew={() => { open({ k: "order-new" }); }} onOpen={(order) => { open({ k: "order", order }); }} /> : null}
        {sees.instruments ? <InstrumentsSection today={today} why={whyTool} mayWrite={can(PERM7.instrumentManage)} onNew={() => { open({ k: "instrument-new" }); }} onHistory={(instrument) => { open({ k: "history", instrument }); }} onCalibrate={(instrument) => { open({ k: "calibrate", instrument }); }} /> : null}
        {sees.machines ? <StopsSection stops={stops} machines={all} now={now} busy={busy} onRelease={(stop) => { open({ k: "release", stop }); }} onCancel={(stop) => { open({ k: "stop-cancel", stop }); }} /> : null}
        {chosen !== null ? <MachineCapacity machine={all.find((m) => m.machine_id === chosen) ?? null} lines={lines.data?.items} now={now} /> : null}
        <MessageBar intent={intent} inDialog={dlg !== null} saved={saved} onClose={() => { setSaved(null); }} fields={FIELD51} />
      </div>
      {dlg ? <Dialogs d={dlg} w={w} machines={all} stops={down} orders={jobs} tools={tools.data?.items ?? []} today={today} chosen={chosen ?? ""} whyOrder={whyOrder} whyTool={whyTool} mayTool={can(PERM7.instrumentManage)} open={open} /> : null}
    </>
  );
}

/** One and the same button, on or off, so the focus returns to it after a write; off with its reason. */
function MaybeButton({ className, label, why, onClick, testId }: { className: string; label: string; why: string | null; onClick: () => void; testId: string }) {
  const id = useId();
  return (
    <>
      <button type="button" className={className} disabled={why !== null} title={why ?? undefined} aria-describedby={why ? id : undefined} onClick={onClick} data-testid={testId}>{label}</button>
      {why ? <span id={id} className="sr-only">{why}</span> : null}
    </>
  );
}

const NOT_KEPT = "در سامانه ثبت نمی‌شود";
/** The steps of the approved picture; the second text: where the system records it. */
const FLOW: readonly (readonly [string, string | null])[] = [
  ["درخواست", "باز کردن دستور"],
  ["تشخیص", null],
  ["تخصیص منابع", null],
  ["تعمیر/سرویس", "پایان کار در دستور"],
  ["تست بازگشت", null],
  ["آماده ظرفیت", "آزادسازی توقف ماشین"],
];

function MachineRow({ m, lines, down, stopsKnown, service, serviceGap, picked, onPick }: { m: Machine; lines: Parameters<typeof lineName>[0]; down: Downtime | undefined; stopsKnown: boolean; serviceGap: boolean; service: ReturnType<typeof nextServiceOf> | undefined; picked: boolean; onPick: () => void }) {
  const effect = down
    ? down.estimated_recovery_at
      ? `توقف عملیات تا ${formatJalaliDateTime(down.estimated_recovery_at)} (برآورد)`
      : "توقف عملیات — بدون برآورد بازگشت"
    : m.status === "RETIRED"
      ? "بدون ظرفیت"
      : !stopsKnown
        ? "نامشخص — توقف‌ها دریافت نشده"
        : m.slots_approved === null
          ? "ظرفیت هم‌زمان تأیید نشده"
          : `فعال · ${toFaDigits(m.slots_approved)} کار هم‌زمان`;
  return (
    <tr data-testid="machine-row" aria-selected={picked}>
      <td>
        <button type="button" className="linkbtn p51tap" onClick={onPick} aria-pressed={picked} data-testid="machine-pick">
          <bdi dir="ltr">{m.code}</bdi>
        </button>
        <small className="cell-sub p51name">{m.title_fa}</small>
      </td>
      <td className="p51long">{m.shared ? "مشترک بین خطوط" : lineName(lines, m.home_line_id)}</td>
      <td><StatusChip {...toneLabel(MACHINE_STATUS, m.status)} /></td>
      <td data-testid="machine-service">{service === undefined ? (serviceGap ? NOT_KNOWN : "—") : service === null ? "ثبت نشده" : service === "UNDATED" ? "روز تعیین نشده" : "at" in service ? formatJalaliDateTime(service.at) : <span className={service.late ? "p51late" : undefined}>{formatJalaliDate(service.day)}{service.late ? " — گذشته" : ""}</span>}</td>
      <td className="p51long" data-testid="machine-effect">{effect}</td>
    </tr>
  );
}

/** What waits for somebody: open orders, the day that is over first, and instruments that must not be used. */
function AttentionPanel({ sources, orders, tools, sees, machines, today, onOrder, onInstrument }: { sources: readonly Source[]; orders: ReturnType<typeof useOpenOrders>; tools: ReturnType<typeof useInstruments>; sees: { orders: boolean; instruments: boolean }; machines: readonly Machine[]; today: string; onOrder: (o: MaintenanceOrder) => void; onInstrument: (i: MeasuringInstrument) => void }) {
  const jobs = [...(orders.data?.items ?? [])].sort((a, b) => (a.due_on ?? "9").localeCompare(b.due_on ?? "9"));
  const bad = (tools.data?.items ?? []).filter((i) => i.status === "ACTIVE" && i.calibration_state !== "VALID").sort(byUrgency);
  const parts = jobs.reduce((n, o) => n + o.spare_parts.length, 0);
  const waits = sources.some((x) => readingNow(x.q));
  const failed = sources.some((x) => unread(x.q) || x.q.isError);
  const none = !sees.orders && !sees.instruments ? "دیدن دستورهای تعمیر و ابزارها برای نقش شما باز نیست." : waits ? "در حال دریافت…" : failed ? NOT_KNOWN : "دستور باز یا ابزار نامعتبری نیست.";
  return (
    <Section fid="maintenance" title="تعمیرات، قطعات و آموزش" titleId="p51-maint" testId="attention-panel">
      <TableWrap>
        {failed ? <div data-testid="attention-failed"><ReadNote sources={sources} /></div> : null}
        <table className="table table--plain p51table p51table--side" data-testid="attention-table">
          <thead><tr><th scope="col">درخواست</th><th scope="col">نوع</th><th scope="col">وضعیت</th><th scope="col">مالک</th></tr></thead>
          <tbody>
            {jobs.length + bad.length === 0 && none ? <tr><td colSpan={4} className={waits ? "table__empty state--loading" : "table__empty"}>{none}</td></tr> : null}
            {jobs.map((o) => (
              <tr key={o.maintenance_order_id} data-testid="attention-order">
                <td><button type="button" className="linkbtn p51tap" onClick={() => { onOrder(o); }}><bdi dir="ltr">{o.order_no}</bdi></button></td>
                <td className="p51long">{ORDER_KIND[o.kind] ?? o.kind} <MachineRef machines={machines} id={o.machine_id} /></td>
                <td><StatusChip tone={o.due_on !== null && o.due_on < today ? "danger" : "warning"} label="باز" /><small className="cell-sub"><DueText order={o} today={today} /></small></td>
                <td><ShortId id={o.opened_by} /></td>
              </tr>
            ))}
            {bad.map((i) => (
              <tr key={i.instrument_id} data-testid="attention-instrument">
                <td><button type="button" className="linkbtn p51tap" onClick={() => { onInstrument(i); }}><bdi dir="ltr">{i.instrument_no}</bdi></button></td>
                <td className="p51long">کالیبراسیون {i.title_fa}</td>
                <td><CalibrationChip instrument={i} />{i.calibration_valid_until ? <small className="cell-sub">تا {formatJalaliDate(i.calibration_valid_until)}</small> : null}</td>
                <td>نگهداری</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <ul className="bullets bullets--tight">
        <li className="bullet"><strong>اثر خرابی</strong><p>توقف باز پنجره کاری ماشین را می‌بندد؛ ترمیم برنامه در صفحه ۳۱.</p></li>
        <li className="bullet"><strong>قطعات یدکی</strong><p data-testid="parts-count">{!sees.orders ? "برای نقش شما باز نیست." : orders.data ? `${toFaDigits(parts)} قلم برای دستورهای باز؛ به خرید و انبار وصل نیست.` : unread(orders) ? "دریافت نشد" : "—"}</p></li>
        <li className="bullet"><strong>کالیبراسیون</strong><p>ابزار منقضی، مردود یا کالیبره‌نشده برای اندازه‌گیری مجاز نیست.</p></li>
      </ul>
    </Section>
  );
}

function StopsSection({ stops, machines, now, busy, onRelease, onCancel }: { stops: ReturnType<typeof useMachineStops>; machines: readonly Machine[]; now: number; busy: string | null; onRelease: (d: Downtime) => void; onCancel: (d: Downtime) => void }) {
  const { can } = useAuth();
  const mayRelease = can(PERM5.downtimeRelease);
  const mayCancel = can(PERM5.downtimeRecord);
  return (
    <Section title="توقف‌های باز ماشین‌ها" titleId="p51-stops" testId="downtime-panel">
      {mayRelease || mayCancel ? <WhyLine why={[busy]} /> : null}
      <DataView query={stops} loading="در حال دریافت توقف‌ها…" errorTitle="توقف‌ها دریافت نشد">
        {(d) => (
          <TableWrap>
            <table className="table table--plain p51table" data-testid="downtime-table">
              <thead><tr><th scope="col">ماشین</th><th scope="col">نوع</th><th scope="col">شروع</th><th scope="col">علت</th><th scope="col">وضعیت و اقدام</th><th scope="col">ثبت‌کننده</th></tr></thead>
              <tbody>
                {d.items.length === 0 ? <tr><td colSpan={6} className="table__empty">توقف بازی ثبت نشده است.</td></tr> : null}
                {d.items.map((x) => (
                  <tr key={x.downtime_id} data-testid="downtime-row">
                    <td><MachineRef machines={machines} id={x.machine_id} /></td>
                    <td>{DOWNTIME_KIND[x.kind] ?? x.kind}</td>
                    <td>{formatJalaliDateTime(x.start_at)}{Date.parse(x.start_at) > now ? " (آینده)" : ""}</td>
                    <td className="p51long">{x.reason_text}</td>
                    <td>
                      <span className="p51chips p51chips--row">
                        <StatusChip {...toneLabel(DOWNTIME_STATUS, x.status)} />
                        {mayRelease ? <button type="button" className="btn btn--outline p51tap" disabled={busy !== null} onClick={() => { onRelease(x); }} data-testid="downtime-release">آزادسازی</button> : null}
                        {mayCancel ? <button type="button" className="btn btn--outline p51tap" disabled={busy !== null} onClick={() => { onCancel(x); }} data-testid="downtime-cancel">لغو</button> : null}
                      </span>
                    </td>
                    <td><ShortId id={x.recorded_by} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
    </Section>
  );
}

// ------------------------------------------------------------------------------------------- dialogs
function Dialogs({ d, w, machines, stops, orders, tools, today, chosen, whyOrder, whyTool, mayTool, open }: { d: Dlg; w: Writer; machines: readonly Machine[]; stops: readonly Downtime[]; orders: readonly MaintenanceOrder[]; tools: readonly MeasuringInstrument[]; today: string; chosen: string; whyOrder: string | null; whyTool: string | null; mayTool: boolean; open: (d: Dlg) => void }) {
  if ("order" in d) {
    // an ended order is shown as it was read; an open one always as it is now
    const now = d.order.status === "OPEN" ? orders.find((o) => o.maintenance_order_id === d.order.maintenance_order_id) : d.order;
    if (!now) return <GoneDialog title={`دستور ${d.order.order_no}`} intent={w.intent} onClose={w.onClose}>این دستور در این فاصله پایان یافته یا لغو شده است؛ چیزی ثبت نمی‌شود.</GoneDialog>;
    if (d.k === "part") return <PartDialog w={w} order={now} />;
    if (d.k === "done") return <DoneDialog w={w} order={now} machines={machines} stops={stops} />;
    if (d.k === "cancel") return <CancelOrderDialog w={w} order={now} />;
    return <OrderDialog order={now} machines={machines} stops={stops} today={today} why={whyOrder} onStep={(k) => { open({ k, order: now }); }} onClose={w.onClose} />;
  }
  if ("instrument" in d) {
    const now = tools.find((i) => i.instrument_id === d.instrument.instrument_id) ?? d.instrument;
    if (d.k === "certificate") return <CertificateDialog key={d.record.calibration_record_id} w={w} instrument={now} record={d.record} just={d.just} />;
    if (d.k === "calibrate") return <CalibrationDialog w={w} instrument={now} today={today} next={(record): Dlg => ({ k: "certificate", instrument: now, record, just: true })} />;
    return <HistoryDialog instrument={now} mayWrite={mayTool} why={whyTool} onCertificate={(record) => { open({ k: "certificate", instrument: now, record, just: false }); }} onClose={w.onClose} />;
  }
  if ("stop" in d) {
    const now = stops.find((s) => s.downtime_id === d.stop.downtime_id);
    const code = machineCode(machines, d.stop.machine_id);
    if (!now) return <GoneDialog title={`توقف ماشین ${code}`} intent={w.intent} onClose={w.onClose}>این توقف در این فاصله آزاد یا لغو شده است؛ چیزی ثبت نمی‌شود.</GoneDialog>;
    return d.k === "release" ? <ReleaseDialog w={w} d={now} code={code} /> : <CancelStopDialog w={w} d={now} code={code} />;
  }
  if (d.k === "order-new") return <NewOrderDialog w={w} machines={machines} stops={stops} initial={chosen} today={today} />;
  if (d.k === "instrument-new") return <NewInstrumentDialog w={w} />;
  return <StopDialog w={w} machines={machines} initial={chosen} />;
}

/** A write on the stops of PHASE_05. The planning pages show them too, so their lists are read again as well. */
function useStopWrite() {
  const qc = useQueryClient();
  return (path: string, body: unknown, key: string, version?: number) =>
    send7(`/maintenance/downtimes${path}`, g5.downtime, body, key, version).then((r) => { void qc.invalidateQueries({ queryKey: K5.all }); return r; });
}
const time = (v: string | null): string => (v === null ? "—" : formatJalaliDateTime(v));
const changedStop = (seen: Downtime | null, now: Downtime): (string | null)[] => (seen ? [moved("شروع", time(seen.start_at), time(now.start_at)), moved("برآورد بازگشت", time(seen.estimated_recovery_at), time(now.estimated_recovery_at))] : []);

function ReleaseDialog({ w, d, code }: { w: Writer; d: Downtime; code: string }) {
  const write = useStopWrite();
  const { seen, changed, look } = useSeen(d);
  const [at, setAt] = useState("");
  const [note, setNote] = useState("");
  const utc = localInputToUtc(at);
  const early = utc !== null && Date.parse(utc) <= Date.parse(d.start_at);
  // by the clock of the server, not of the device; whoever may release reads orders and instruments, which carry it. While
  // neither has come the server alone decides.
  const now = useServerTick(1000, [useOpenOrders().data, useInstruments().data]);
  const future = utc !== null && now !== null && Date.parse(utc) > now;
  return (
    <StepDialog
      title="آزادسازی توقف (آماده ظرفیت)" intent={w.intent} onClose={w.onClose} testId="downtime-release-dialog" submit="آزادسازی" goTestId="release-submit" fields={FIELD51}
      changed={changed ? { lines: changedStop(seen, d), look } : null} disabled={utc === null || early || future}
      onSubmit={() => w.save(`آزادسازی ماشین ${code}`, `ماشین ${code} آزاد شد.`, (key) => write(`/${d.downtime_id}/release`, { actual_recovery_at: utc, note }, key, seen?.row_version))}
    >
      <p className="field__hint">ماشین {code} · شروع توقف: {formatJalaliDateTime(d.start_at)} · {DOWNTIME_KIND[d.kind] ?? d.kind}</p>
      <Field label="زمان واقعی بازگشت (به وقت تهران)">
        {(id) => <input id={id} type="datetime-local" className="input p7select" value={at} onChange={(e) => { setAt(e.target.value); }} data-testid="release-at" />}
      </Field>
      {early ? <p className="p7bad" role="alert">زمان بازگشت باید بعد از شروع توقف باشد.</p> : null}
      {future ? <p className="p7bad" role="alert" data-testid="release-future">این زمان هنوز نرسیده است؛ زمانی را بنویسید که ماشین واقعاً برگشته است.</p> : null}
      <Field label="یادداشت (اختیاری)">
        {(id) => <input id={id} className="input p7select" value={note} maxLength={500} onChange={(e) => { setNote(e.target.value); }} data-testid="release-note" />}
      </Field>
    </StepDialog>
  );
}

function CancelStopDialog({ w, d, code }: { w: Writer; d: Downtime; code: string }) {
  const write = useStopWrite();
  const { seen, changed, look } = useSeen(d);
  const [why, setWhy] = useState("");
  return (
    <StepDialog
      title={`لغو توقف ماشین ${code}`} intent={w.intent} onClose={w.onClose} testId="downtime-cancel-dialog" submit="لغو توقف" goTestId="reason-submit" fields={FIELD51}
      changed={changed ? { lines: changedStop(seen, d), look } : null} disabled={why.trim().length < 3}
      onSubmit={() => w.save(`لغو توقف ماشین ${code}`, `توقف ماشین ${code} لغو شد.`, (key) => write(`/${d.downtime_id}/cancel`, { reason: why.trim() }, key, seen?.row_version))}
    >
      <p className="lead">توقف لغوشده از تقویم ماشین حذف می‌شود؛ برای توقفی که رخ داده است «آزادسازی» را بزنید.</p>
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

function StopDialog({ w, machines, initial }: { w: Writer; machines: readonly Machine[]; initial: string }) {
  const write = useStopWrite();
  const usable = machines.filter((m) => m.status !== "RETIRED");
  const [machineId, setMachineId] = useState(usable.some((m) => m.machine_id === initial) ? initial : "");
  const [kind, setKind] = useState<DowntimeKind>("BREAKDOWN");
  const [reason, setReason] = useState("");
  const [start, setStart] = useState("");
  const [est, setEst] = useState("");
  const s = localInputToUtc(start);
  const e = est === "" ? null : localInputToUtc(est);
  const badEnd = est !== "" && s !== null && (e === null || Date.parse(e) <= Date.parse(s));
  const ok = machineId !== "" && reason.trim().length >= 3 && s !== null && !badEnd;
  const code = machineCode(machines, machineId);
  const body = { machine_id: machineId, kind, reason_text: reason.trim(), start_at: s, estimated_recovery_at: e };
  return (
    <StepDialog
      title="ثبت توقف ماشین" intent={w.intent} onClose={w.onClose} testId="downtime-dialog" submit="ثبت توقف" goTestId="dt-submit" fields={FIELD51} disabled={!ok}
      onSubmit={() => w.save(`توقف ماشین ${code}`, `توقف ماشین ${code} ثبت شد.`, (key) => write("", body, key))}
    >
      <Field label="ماشین">
        {(id) => (
          <select id={id} className="input p7select" value={machineId} onChange={(x) => { setMachineId(x.target.value); }} data-testid="dt-machine">
            <option value="">انتخاب کنید</option>
            {usable.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.code} · {m.title_fa}</option>)}
          </select>
        )}
      </Field>
      <Field label="نوع توقف">
        {(id) => (
          <select id={id} className="input p7select" value={kind} onChange={(x) => { setKind(x.target.value as DowntimeKind); }} data-testid="dt-kind">
            {(["BREAKDOWN", "PLANNED_SERVICE", "CLEANING", "RESERVED"] as const).map((k) => <option key={k} value={k}>{DOWNTIME_KIND[k]}</option>)}
          </select>
        )}
      </Field>
      <Field label="شرح (دست‌کم سه حرف؛ در ممیزی ثبت می‌شود)">
        {(id) => <input id={id} className="input p7select" value={reason} maxLength={500} onChange={(x) => { setReason(x.target.value); }} data-testid="dt-reason" />}
      </Field>
      <div className="formgrid formgrid--two">
        <Field label="شروع توقف (به وقت تهران)">
          {(id) => <input id={id} type="datetime-local" className="input p7select" value={start} onChange={(x) => { setStart(x.target.value); }} data-testid="dt-start" />}
        </Field>
        <Field label="برآورد بازگشت (اختیاری)" hint="بدون برآورد، ماشین تا آزادسازی ظرفیت ندارد.">
          {(id, hint) => <input id={id} type="datetime-local" className="input p7select" value={est} aria-describedby={hint} onChange={(x) => { setEst(x.target.value); }} data-testid="dt-est" />}
        </Field>
      </div>
      {badEnd ? <p className="p7bad" role="alert">برآورد بازگشت باید بعد از شروع توقف باشد.</p> : null}
    </StepDialog>
  );
}

/** Capacity effect of the selected machine over the next 7 local days: available windows from the machine calendar
 * and the per-day machine minutes of the capacity read model (null = no approved calendar, stated as unknown). */
function MachineCapacity({ machine, lines, now }: { machine: Machine | null; lines: Parameters<typeof lineName>[0]; now: number }) {
  const { can } = useAuth();
  const from = tehranMidnight(now);
  const to = from + WEEK_MS;
  const fromIso = new Date(from).toISOString().replace(/\.\d{3}Z$/, "Z");
  const toIso = new Date(to).toISOString().replace(/\.\d{3}Z$/, "Z");
  const id = machine?.machine_id ?? "";
  const cal = useQuery({
    queryKey: [...K5.machines, "calendar", id, fromIso],
    enabled: machine !== null,
    queryFn: async ({ signal }) => (await get5(`/maintenance/machines/${id}/calendar`, g5.machineCalendar, { from: fromIso, to: toIso }, signal)).data,
  });
  const cap = useQuery({
    queryKey: [...K5.machines, "capacity", fromIso],
    enabled: machine !== null && can(PERM5.capacityRead),
    queryFn: async ({ signal }) => (await get5("/planning/capacity/available", g5.capacity, { first_day: tehranIsoDate(from), last_day: tehranIsoDate(to - 1) }, signal)).data,
  });
  if (!machine) return null;
  const row = cap.data?.machines.find((x) => x.machine_id === machine.machine_id);
  return (
    <Section fid="machine-capacity" title={`اثر ظرفیت ماشین ${machine.code}`} titleId="p51-cap" testId="machine-capacity" extra={<a href="#/planning/schedule" className="btn btn--outline btn--small">ترمیم برنامه (صفحه ۳۱)</a>}>
      <p className="field__hint">{machine.title_fa} · {machine.shared ? "مشترک بین خطوط" : lineName(lines, machine.home_line_id)} · هفت روز از امروز (وقت تهران)</p>
      <DataView query={cal} loading="در حال دریافت تقویم ماشین…" errorTitle="تقویم ماشین دریافت نشد">
        {(c) => (
          <>
            {c.status === "NO_APPROVED_CALENDAR" ? (
              <p className="notice notice--blocked" data-testid="machine-no-calendar">برای همه یا بخشی از این بازه تقویم تأییدشده‌ای وجود ندارد؛ ظرفیت این روزها نامشخص است (صفر فرض نمی‌شود).</p>
            ) : null}
            <div className="grid-half">
              <div>
                <h3 className="parttitle">پنجره‌های کاری قابل‌استفاده</h3>
                {c.available_windows.length === 0 ? (
                  <p className="field__hint" data-testid="machine-no-window">در این بازه پنجره کاری قابل‌استفاده‌ای نیست.</p>
                ) : (
                  <ul className="ftlist" data-testid="machine-windows">
                    {c.available_windows.slice(0, 14).map((w) => (
                      <li key={w.start_at}>{faDay(Date.parse(w.start_at))} · {faTime(w.start_at)} تا {faTime(w.end_at)}</li>
                    ))}
                  </ul>
                )}
                <p className="field__hint">توقف‌های مؤثر در این بازه: {toFaDigits(c.downtime_ids.length)}</p>
              </div>
              <div>
                <h3 className="parttitle">ماشین-دقیقه در دسترس هر روز</h3>
                {!can(PERM5.capacityRead) ? (
                  <p className="field__hint">دیدن ظرفیت روزانه مجوز «خواندن ظرفیت» می‌خواهد.</p>
                ) : cap.isPending ? (
                  <p className="field__hint">در حال دریافت…</p>
                ) : cap.isError ? (
                  <ReadNote sources={[{ name: "ظرفیت روزانه", q: cap }]} />
                ) : !row ? (
                  <p className="field__hint">این ماشین در مدل ظرفیت نیست.</p>
                ) : (
                  <ul className="ftlist" data-testid="machine-days">
                    {row.days.map((day) => (
                      <li key={day.date}>{faDay(Date.parse(`${day.date}T12:00:00+03:30`))}: <span className={day.minutes === null ? "min min--unknown" : "min"}>{minutesText(day.minutes, "machine")}</span></li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}
      </DataView>
    </Section>
  );
}

// Page 22 «مدیریت اجرای خطوط تولید» (07.5; PHASE_07_DISCOVERY.md section 10).
//   * lines, running operations, stations and stops: getLineBoard + open activities + stops; the server sends only the
//     lines the person may see;
//   * output in SWU, target and plan achieved wait for the SWU number (DEC-113): «تعیین نشده», no percent;
//   * a load in percent of time does not exist anywhere yet: the bars show how many stations of a line are at work now;
//     the available time of today comes from the approved calendars (PHASE_05 getAvailableCapacity);
//   * moving people / machines is a scenario of PHASE_05 (page 32): the button opens it, nothing is moved here.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g5, get5, PERM5, type AvailableCapacity, type Downtime, type Machine } from "../api/phase05";
import { K7, PERM7, type Activity, type LineRow, type ProductionStop, type ReasonCode, type Station } from "../api/phase07";
import { useAuth } from "../auth/context";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel, type ToneLabel } from "../lib/labels";
import { clockFa, minutesFa, stopCounts } from "../lib/labels07";
import { fetchAllOptions } from "../lib/paging";
import { unread, useLineBoard, useOpenActivities, useReasonNames, useStations, useStops, type Source } from "../lib/queries07";
import { Denied, InfoButtons, SearchField, StatusFilter } from "./engTemplate";
import { AlertsPanel, Bar7, cellFor, CyclePanel, cycleUnknown, DataTime, EventsPanel, FactLines, Kpi7, MessageBar, NoSwu, NOT_KNOWN, Read7, RefreshButton, RulesPanel, ScrollBox, T7Page, Table7, type Alert7, type CycleStep, type Event7 } from "./phase07Shared";

const TITLE = "مدیریت اجرای خطوط تولید";
const OWNER = "مالک: تولید. منبع: دسته‌های آزادشده، کارهای باز، ایستگاه‌ها و توقف‌های خط؛ ماشین‌ها و ظرفیت روز از برنامه‌ریزی و نگهداری. هر کس فقط خط‌های حوزه خودش را می‌بیند.";
const RULES = "خروجی معادل، هدف و تحقق برنامه تا رسیدن عدد SWU حساب نمی‌شود. نوارها نشان می‌دهند اکنون چند ایستگاه خط مشغول کار است؛ درصد بار زمانی نیستند. جابه‌جایی نفر و ماشین فقط در سناریوی ظرفیت (صفحه ۳۲) پیشنهاد و تأیید می‌شود.";
const STATE: Record<string, ToneLabel> = {
  RUNNING: { label: "در حال انجام", tone: "info" },
  PAUSED: { label: "کار متوقف", tone: "warning" },
  STOPPED: { label: "خط متوقف", tone: "danger" },
  READY: { label: "آماده کار", tone: "success" },
  WAITING: { label: "در انتظار", tone: "neutral" },
  NO_WORK: { label: "بدون کار", tone: "neutral" },
  UNKNOWN: { label: NOT_KNOWN, tone: "neutral" },
};
const ORDER = ["STOPPED", "RUNNING", "PAUSED", "READY", "WAITING", "UNKNOWN", "NO_WORK"];
/** For a figure whose list failed; a list this role does not ask for stays «—». */
const gap = (q: Source["q"]): string => (unread(q) ? "دریافت نشد" : "—");
const TONES = ["good", "info", "good"] as const;

export function ProductionLinesPage() {
  const { can } = useAuth();
  if (!can(PERM7.batchRead)) return <Denied testId="lines-page" page="صفحه ۲۲ · تولید" title={TITLE} />;
  return <Lines />;
}

/** Machines, their open downtimes and the minutes of today; every part only for who may read it. */
function useResources(today: string | null) {
  const { can } = useAuth();
  const machines = useQuery({
    queryKey: [...K7.lines, "machines"],
    enabled: can(PERM5.machineRead),
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, p, signal)).data, 5)).items,
    staleTime: 60_000,
  });
  const down = useQuery({
    queryKey: [...K7.lines, "machine-downtimes"],
    enabled: can(PERM5.machineRead),
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get5("/maintenance/downtimes", g5.downtimePage, { ...p, status: "OPEN" }, signal)).data, 5)).items,
    refetchInterval: 30_000,
  });
  const capacity = useQuery({
    queryKey: [...K7.lines, "capacity", today],
    enabled: today !== null && can(PERM5.capacityRead),
    queryFn: async ({ signal }) => (await get5("/planning/capacity/available", g5.capacity, { first_day: today ?? "", last_day: today ?? "" }, signal)).data,
    staleTime: 60_000,
  });
  return { machines, down, capacity };
}

function Lines() {
  const { can } = useAuth();
  const board = useLineBoard();
  const rows = board.data?.items ?? [];
  const lines = linesOf(rows);
  const acts = useOpenActivities(K7.lines);
  const stations = useStations();
  const stops = useStops();
  const reasons = useReasonNames();
  const today = board.data ? todayTehranIso(new Date(board.data.as_of)) : null;
  const { machines, down, capacity } = useResources(today);

  const src = { board: { name: "خط‌ها", q: board }, acts: { name: "کارهای باز", q: acts }, stations: { name: "ایستگاه‌ها", q: stations }, stops: { name: "توقف‌های خط", q: stops }, reasons: { name: "نام علت‌ها", q: reasons }, machines: { name: "ماشین‌ها", q: machines }, down: { name: "خرابی ماشین‌ها", q: down }, capacity: { name: "ظرفیت نفرات", q: capacity } } satisfies Record<string, Source>;

  const active = lines.filter((l) => l.shift);
  const operations = rows.filter((r) => r.batch_operation_id !== null);
  const openStops = (stops.data?.items ?? []).filter((s) => s.status === "OPEN");
  const stopped = new Set(openStops.flatMap((s) => (s.station_id ? [s.station_id] : [])));
  const whole = openStops.filter((s) => !s.station_id).length;
  const move = can(PERM5.scenarioManage) ? null : can(PERM5.scenarioRead) ? "پیشنهاد جابه‌جایی با مسئول برنامه‌ریزی است." : "این کار برای نقش شما نیست.";
  const table = tableOf(rows, acts.data ?? [], stations.data ?? [], machines.data ?? [], openStops, acts.data !== undefined, !unread(stops));

  return (
    <T7Page
      page="22"
      testId="lines-page"
      eyebrow="صفحه ۲۲ · ماژول مالک: تولید"
      title={TITLE}
      lead="نمای زنده کار، ایستگاه‌ها و منابع مشترک هر خط."
      actions={
        <>
          <InfoButtons owner={OWNER} rules={RULES} />
          {move === null ? <a className="btn btn--primary btn--compact" href="#/planning/scenarios" data-testid="move-open">درخواست جابه‌جایی منبع</a> : <button type="button" className="btn btn--primary btn--compact" disabled title={move} data-testid="move-open">درخواست جابه‌جایی منبع</button>}
        </>
      }
      bar={<MessageBar />}
      kpiLabel="خلاصه خطوط"
      kpis={
        <>
          <Kpi7 label="خطوط فعال" value={board.isPending ? "…" : board.data ? toFaDigits(active.length) : "—"} note={board.data ? `از ${toFaDigits(lines.length)} خط؛ شیفت باز` : gap(board)} testId="kpi-lines" />
          <Kpi7 label="خروجی معادل امروز" value={<NoSwu />} note="منتظر عدد SWU" tone="good" testId="kpi-output" />
          <Kpi7 label="ایستگاه‌های متوقف" value={!can(PERM7.downtimeRead) ? "—" : stops.isLoading ? "…" : stops.data ? toFaDigits(stopped.size) : "—"} note={!can(PERM7.downtimeRead) ? "برای نقش شما نیست" : unread(stops) ? "دریافت نشد" : whole > 0 ? `و ${toFaDigits(whole)} توقف کل خط` : "توقف باز اکنون"} tone="bad" testId="kpi-stopped" />
          <Kpi7 label="تحقق برنامه" value={<NoSwu />} note="منتظر عدد SWU" tone="warn" testId="kpi-achieved" />
        </>
      }
      side={
        <>
          <section className="panel p3panel" aria-labelledby="resources-title" data-fid="resources" data-testid="resources">
            <div className="p3panel__head"><div><h2 id="resources-title">بار منابع مشترک</h2><p className="p7sub" data-testid="resources-sub">{lines.length > 3 ? `ایستگاه‌های مشغول؛ ۳ خط از ${toFaDigits(lines.length)} خط، بقیه در جدول` : "ایستگاه‌های مشغول هر خط در این لحظه"}</p></div></div>
            <Read7 sources={[src.board, src.stations, src.acts, src.machines, src.capacity]} loading="در حال دریافت خط‌ها…">
              {(missing) => (
                <ScrollBox className="p7side" label="مشغولی خط‌ها و وضع ماشین‌ها" what="مورد" items=".p7bars__row, .p7facts__row" testId="resource-facts">
                  {missing}
                  <ul className="p7bars" aria-label="ایستگاه‌های مشغول هر خط و ماشین‌های آماده">
                    {[...lines].sort((a, b) => Number(b.shift) - Number(a.shift)).slice(0, 3).map((l, i) => {
                      const mine = (stations.data ?? []).filter((s) => s.line_id === l.id && s.status === "ACTIVE");
                      const busy = new Set((acts.data ?? []).filter((a) => a.state === "RUNNING").map((a) => a.station_id));
                      return <Bar7 key={l.id} label={l.title} value={stations.data && acts.data && mine.length > 0 ? mine.filter((s) => busy.has(s.station_id)).length / mine.length : null} none={stations.data && acts.data ? "بی‌ایستگاه" : unread(stations) ? gap(stations) : gap(acts)} tone={TONES[i] ?? "good"} />;
                    })}
                    <Bar7 label="ماشین آماده" value={machines.data && machines.data.length > 0 ? machines.data.filter((m) => m.status === "IN_SERVICE").length / machines.data.length : null} none={machines.data ? "ثبت نشده" : gap(machines)} tone="gold" />
                    {/* a hall with fewer lines: the free places of the four bars say more about the same lines */}
                    {lines.length < 3 ? <Bar7 label="شیفت باز" value={lines.length > 0 ? active.length / lines.length : null} none={board.data ? "بی‌خط" : gap(board)} tone="info" /> : null}
                    {lines.length < 2 ? <Bar7 label="عملیات در کار" value={operations.length > 0 && acts.data ? operations.filter((r) => acts.data.some((a) => a.batch_operation_id === r.batch_operation_id && a.state === "RUNNING")).length / operations.length : null} none={acts.data && board.data ? "بدون عملیات" : board.data ? gap(acts) : gap(board)} /> : null}
                    {lines.length < 1 ? <Bar7 label="ایستگاه مشغول" value={null} none={board.data ? "بی‌خط" : gap(board)} /> : null}
                  </ul>
                  <FactLines
                    rows={[
                      { label: "ماشین متوقف", value: machines.data ? downNames(machines.data) : gap(machines), testId: "fact-down" },
                      { label: "ماشین مشترک", value: machines.data ? `${toFaDigits(machines.data.filter((m) => m.shared).length)} ماشین میان خط‌ها` : gap(machines) },
                      { label: "ظرفیت امروز نفرات", value: capacity.data ? peopleMinutes(capacity.data) : gap(capacity), testId: "fact-capacity" },
                      { label: "درصد بار زمانی", value: <NoSwu testId="fact-load" /> },
                    ]}
                  />
                </ScrollBox>
              )}
            </Read7>
          </section>
          <AlertsPanel sources={[src.board, src.stops, src.machines, src.down, src.reasons]} items={alertsOf(lines, openStops, reasons.data, machines.data ?? [], down.data ?? [], board.data?.truncated ?? false)} />
        </>
      }
      main={
        <>
          <CyclePanel hint="دستور کار، برنامه، تخصیص، اجرای واقعی" sources={[src.board, src.acts]} steps={cycleUnknown(cycle(active.length, acts.data, rows), [!unread(board), !unread(acts), !unread(acts), !unread(board)])} />
          <LinesTable board={board} sources={[src.board, src.acts, src.stations, src.stops]} rows={table} calendars={can(PERM5.calendarRead)} />
        </>
      }
      bottom={
        <>
          <EventsPanel sources={[src.stops, src.down, src.machines, src.reasons, src.board]} empty={can(PERM7.downtimeRead) ? "امروز توقفی ثبت نشده است." : "رویدادها برای نقش شما نیست."} items={eventsOf(lines, stops.data?.items ?? [], reasons.data, down.data ?? [], machines.data ?? [], today)} />
          <RulesPanel items={["ساختن خط جدید، ظرفیت نفر یا ماشین تولید نمی‌کند.", "هر نفر و ماشین در یک بازه زمانی دو بار تخصیص داده نمی‌شود.", "سناریوی جابه‌جایی، افت ظرفیت خط‌دهنده را هم نشان می‌دهد."]} />
        </>
      }
    />
  );
}

// ------------------------------------------------------------------------------------------- pure helpers
interface Line { id: string; title: string; shift: boolean }
function linesOf(rows: readonly LineRow[]): Line[] {
  return [...new Map(rows.map((r) => [r.line_id, { id: r.line_id, title: r.line_title_fa, shift: r.shift_instance_id !== null }])).values()];
}

interface Row { key: string; line: string; serial: string; operation: string; figures: string; station: string; resource: string; state: string }
function tableOf(rows: readonly LineRow[], acts: readonly Activity[], stations: readonly Station[], machines: readonly Machine[], openStops: readonly ProductionStop[], known: boolean, stopsKnown: boolean): Row[] {
  const station = new Map(stations.map((s) => [s.station_id, s.title_fa]));
  const machine = new Map(machines.map((m) => [m.machine_id, m.title_fa]));
  const lineStopped = new Set(openStops.filter((s) => !s.station_id && !s.activity_id).map((s) => s.line_id));
  const out = rows.map((r) => {
    const mine = acts.filter((a) => a.batch_operation_id === r.batch_operation_id);
    const people = new Set(mine.flatMap((a) => a.participants.filter((p) => p.to_at === null).map((p) => p.member_id))).size;
    const names = (ids: (string | null)[], of: ReadonlyMap<string, string>) => {
      const all = [...new Set(ids.flatMap((id) => (id ? [of.get(id) ?? "—"] : [])))];
      return all.length > 1 ? `${all[0] ?? ""} و ${toFaDigits(all.length - 1)} دیگر` : all[0] ?? "";
    };
    const tools = names(mine.map((a) => a.machine_id), machine);
    return {
      key: r.batch_operation_id ?? r.line_id,
      line: r.line_title_fa,
      serial: r.serial_number ?? "—",
      operation: r.operation_title_fa ?? "",
      figures: r.batch_operation_id ? `آماده ${toFaDigits(r.wip_ready_qty)} · خروجی ${toFaDigits(r.out_qty)}` : "",
      station: !known && r.batch_operation_id ? NOT_KNOWN : names(mine.map((a) => a.station_id), station) || "—",
      resource: !r.batch_operation_id ? "—" : !known ? NOT_KNOWN : people === 0 ? "تخصیص نشده" : `${toFaDigits(people)} نفر${tools ? ` / ${tools}` : ""}`,
      state: lineStopped.has(r.line_id) ? "STOPPED" : !r.batch_operation_id ? (stopsKnown ? "NO_WORK" : "UNKNOWN") : !known ? "UNKNOWN" : mine.some((a) => a.state === "RUNNING") ? "RUNNING" : mine.length > 0 ? "PAUSED" : !stopsKnown ? "UNKNOWN" : r.wip_ready_qty > 0 ? "READY" : "WAITING",
    };
  });
  // what needs eyes comes first; a line without work closes the list
  return out.sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) || a.line.localeCompare(b.line, "fa"));
}

/** One machine by its name; of several only how many: each has its own line in the alerts. */
function downNames(machines: readonly Machine[]): string {
  const d = machines.filter((m) => m.status === "DOWN");
  return d.length === 0 ? "ندارد" : d.length === 1 ? d[0]?.title_fa ?? "" : `${toFaDigits(d.length)} ماشین؛ نام‌ها در هشدارها`;
}

/** An unknown day (no approved calendar) is not zero: then there is no figure. */
function peopleMinutes(c: AvailableCapacity): string {
  const all = c.persons.flatMap((p) => p.days.map((d) => d.minutes));
  if (all.length === 0) return "نفری ثبت نشده";
  if (all.some((m) => m === null)) return "بدون تقویم تأییدشده";
  return `${minutesFa(String(all.reduce((s, m) => s + Number(m), 0)))} نفر-دقیقه`;
}

function alertsOf(lines: readonly Line[], stops: readonly ProductionStop[], reasons: ReadonlyMap<string, ReasonCode> | undefined, machines: readonly Machine[], down: readonly Downtime[], truncated: boolean): Alert7[] {
  const out: Alert7[] = stops.map((s) => ({ key: s.production_downtime_id, tone: "danger", text: `${lines.find((l) => l.id === s.line_id)?.title ?? "خط"}: ${reasons?.get(s.reason_code_id)?.title_fa ?? "توقف"} از ساعت ${clockFa(s.started_at)}.` }));
  for (const m of machines.filter((x) => x.status === "DOWN")) out.push({ key: m.machine_id, tone: "danger", text: `${m.title_fa} متوقف است${down.some((d) => d.machine_id === m.machine_id && d.estimated_recovery_at === null) ? "؛ زمان بازگشت معلوم نیست" : ""}.` });
  const idle = lines.filter((l) => !l.shift);
  if (idle.length > 0) out.push({ key: "idle", tone: "decision", text: `${idle.length === 1 ? idle[0]?.title ?? "" : `${toFaDigits(idle.length)} خط`}: شیفت امروز باز نشده است.` });
  if (truncated) out.push({ key: "cut", tone: "decision", text: "همه عملیات‌ها در این فهرست جا نشده‌اند." });
  return out;
}

function eventsOf(lines: readonly Line[], stops: readonly ProductionStop[], reasons: ReadonlyMap<string, ReasonCode> | undefined, down: readonly Downtime[], machines: readonly Machine[], today: string | null): Event7[] {
  const out: (Event7 & { t: string })[] = [];
  const add = (key: string, t: string, text: string, tone: "ok" | "warn") => { if (todayTehranIso(new Date(t)) === today) out.push({ key, t, text, tone, at: clockFa(t) }); };
  for (const d of down) add(d.downtime_id, d.start_at, `شروع توقف ${machines.find((m) => m.machine_id === d.machine_id)?.title_fa ?? "ماشین"}`, "warn");
  for (const s of stops) {
    if (!stopCounts(s)) continue;
    const what = `${lines.find((l) => l.id === s.line_id)?.title ?? "خط"}: ${reasons?.get(s.reason_code_id)?.title_fa ?? "توقف"}`;
    add(`s${s.production_downtime_id}`, s.started_at, `شروع توقف ${what}`, "warn");
    if (s.ended_at) add(`e${s.production_downtime_id}`, s.ended_at, `پایان توقف ${what}`, "ok");
  }
  return out.sort((a, b) => Date.parse(b.t) - Date.parse(a.t));
}

function cycle(active: number, acts: readonly Activity[] | undefined, rows: readonly LineRow[]): CycleStep[] {
  const open = acts?.length ?? 0;
  const out = rows.some((r) => r.out_qty > 0);
  return [
    { label: "برنامه شیفت", icon: "calendar", state: active > 0 ? "done" : "todo", note: active > 0 ? `${toFaDigits(active)} شیفت باز` : "شیفتی باز نیست" },
    { label: "تخصیص منابع", icon: "user", state: open > 0 ? "done" : "todo", note: open > 0 ? "با شروع هر کار" : acts ? "تخصیص نشده" : "—" },
    { label: "اجرای عملیات", icon: "bolt", state: open > 0 ? "now" : "todo", note: acts ? (open > 0 ? `${toFaDigits(open)} کار باز` : "کار بازی نیست") : "—" },
    { label: "کنترل خروجی", icon: "clipboard", state: out ? "now" : "todo", note: out ? "خروجی ثبت شده" : "خروجی ثبت نشده" },
    { label: "تحویل به QC", icon: "quality", state: "todo", note: "در دست ساخت" },
  ];
}

// ------------------------------------------------------------------------------------------- the table
function LinesTable({ board, sources, rows, calendars }: { board: ReturnType<typeof useLineBoard>; sources: readonly [Source, ...Source[]]; rows: readonly Row[]; calendars: boolean }) {
  const [term, setTerm] = useState("");
  const [state, setState] = useState("");
  const t = toFaDigits(term.trim());
  const shown = rows.filter((r) => (!t || toFaDigits(`${r.line} ${r.serial} ${r.operation} ${r.station}`).includes(t)) && (!state || r.state === state));
  return (
    <Table7
      title="خط‌ها و عملیات جاری"
      titleId="lines-title"
      actions={<>{calendars ? <a className="btn btn--outline btn--compact" href="#/resources/calendars">تقویم خط‌ها</a> : null}<RefreshButton query={board} /></>}
      filters={<><SearchField value={term} onChange={setTerm} placeholder="خط یا سریال" /><StatusFilter value={state} onChange={setState} options={STATE} /></>}
      note={<DataTime query={board} at={board.data?.as_of} />}
    >
      <Read7 sources={sources} loading="در حال دریافت خط‌ها…">
        {(missing: ReactNode) => (
          <ScrollBox className="p3tablewrap" label="جدول خط‌ها و عملیات جاری" what="ردیف" items="tbody tr" table>
            {missing}
            <table className="p3table p7table" data-testid="lines-table" aria-label={board.data ? `خط‌ها در ${formatJalaliDate(todayTehranIso(new Date(board.data.as_of)))}` : "خط‌ها"}>
              <thead><tr><th scope="col">خط</th><th scope="col">سریال</th><th scope="col">ایستگاه فعال</th><th scope="col">منبع اصلی</th><th scope="col">هدف SWU</th><th scope="col">واقعی SWU</th><th scope="col">وضعیت</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.key} data-testid="line-row">
                    <td className={cellFor(r.line)}>{r.line}</td>
                    <td><bdi dir="ltr">{toFaDigits(r.serial)}</bdi></td>
                    <td className={cellFor(r.station, r.operation)}>{r.station}{r.operation ? <small className="cell-sub">{r.operation}</small> : null}</td>
                    <td className={cellFor(r.resource)}>{r.resource}{r.figures ? <small className="cell-sub">{r.figures}</small> : null}</td>
                    <td><NoSwu /></td>
                    <td><NoSwu /></td>
                    <td><StatusChip {...toneLabel(STATE, r.state)} /></td>
                  </tr>
                ))}
                {shown.length === 0 ? <tr><td colSpan={7} className="table__empty" data-testid="lines-empty">{!board.data ? NOT_KNOWN : rows.length > 0 ? "ردیفی با این جستجو نیست." : "خط فعالی در حوزه شما ثبت نشده است."}</td></tr> : null}
              </tbody>
            </table>
          </ScrollBox>
        )}
      </Read7>
    </Table7>
  );
}

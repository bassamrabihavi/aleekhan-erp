// Page 23 «ترمینال اپراتور — ثبت سریع عملیات» (07.5; PHASE_07_DISCOVERY.md section 10). For the touch screen of a line: four
// large buttons, one action per step, Persian and Latin digits. The page shows the own work only (DEC-120 (c)).
//   * every action is one intent with one Idempotency-Key (lib/useIntent): a double tap or a retry never counts twice;
//   * nothing is recorded without the network (DEC-018 (a)): a lost connection says «ذخیره نشد»;
//   * a wrong entry is reversed by the operator himself until the handover, at the latest until the end of the day of the
//     shift; after that only by the production manager (DEC-117 (a); employer, 2026-12-24 14:07:36 UTC). The server says whose turn it is;
//   * the target of a person needs the SWU number and stays «تعیین نشده» (DEC-113).
// A stop of the whole line is recorded by the supervisor (DEC-119, page 28); here the operator only pauses his own work.
import { useCallback, useState } from "react";

import { ApiError } from "../api/client";
import { g7, K7, PERM7, send7, type Activity, type TerminalEntry, type TerminalWork, type WorkItem } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { useOnline } from "../lib/hooks";
import { toneLabel } from "../lib/labels";
import { clockFa, ENTRY_KIND, ENTRY_STATUS, LINE_BLOCKERS, minutesFa, NO_SWU_WHY, pieces, reason7, SHIFT_STATUS } from "../lib/labels07";
import { unread, useOpenActivities, usePerformance, useStations, useTerminalWork, type Source } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import { useSaver, type Save } from "../lib/useSaver";
import { moved, useSeen } from "../lib/useSeen";
import { Denied, InfoButtons, SearchField, StatusFilter } from "./engTemplate";
import { AlertsPanel, BatchNo, cellFor, Choices, CyclePanel, cycleUnknown, DataTime, EventsPanel, FactLines, GoneDialog, Kpi7, MessageBar, NoSwu, NOT_KNOWN, PiecesField, Read7, ReadNote, ReasonChoices, RefreshButton, RulesPanel, ScrollBox, StepDialog, T7Page, Table7, WhyField, WhyLine, type Alert7, type CycleStep } from "./phase07Shared";

const TITLE = "ترمینال اپراتور — ثبت سریع عملیات";
const OWNER = "مالک: تولید. منبع: کارهای خط شما، دفتر تعداد تولید و شیفت باز خط. فقط کار خودتان نشان داده می‌شود.";
const RULES = "شروع کار فقط روی خط خودتان و وقتی ممکن است که مواد، ابزار، ماشین و کیفیت مانعی نداشته باشند. خروجی از تعداد رسیده بیشتر نمی‌شود. ثبت اشتباه را تا تحویل شیفت، و حداکثر تا پایان همان روز، خودتان یا سرپرست خط برمی‌گردانید؛ بعد از آن فقط مدیر تولید. توقف خط را سرپرست ثبت می‌کند.";

export function OperatorTerminalPage() {
  const { can } = useAuth();
  if (!can(PERM7.activityRead)) return <Denied testId="terminal-page" page="صفحه ۲۳ · تولید" title={TITLE} />;
  return <Terminal />;
}

/** Why the person himself does not resume this work once it is paused: it stands on another line. */
const notMine = (item: WorkItem | null): string | null => {
  const code = item?.start_blockers.find((x) => LINE_BLOCKERS.includes(x));
  return code ? reason7(code) : null;
};

type Step = "start" | "output" | "pause" | "scrap" | "close" | "mine";

function Terminal() {
  const { me, can } = useAuth();
  const online = useOnline();
  const work = useTerminalWork();
  const acts = useOpenActivities(K7.terminal);
  const [picked, setPicked] = useState<string | null>(null);
  const [step, setStep] = useState<Step | null>(null);
  const [wrong, setWrong] = useState<TerminalEntry | null>(null);
  const close = useCallback(() => { setStep(null); setWrong(null); }, []);
  const { intent, save, saved, setSaved } = useSaver(close);
  const stations = useStations(work.data?.line?.line_id ?? null);

  const src = { work: { name: "کار شما", q: work }, acts: { name: "وضع کار باز", q: acts }, stations: { name: "ایستگاه‌ها", q: stations } } satisfies Record<string, Source>;

  const d = work.data;
  const mine = (d?.items ?? []).filter((x) => x.running_activity_id !== null);
  const current = mine.find((x) => x.batch_operation_id === picked) ?? mine[0] ?? null;
  const act = acts.data?.find((a) => a.activity_id === current?.running_activity_id) ?? null;
  const ready = (d?.items ?? []).filter((x) => x.running_activity_id === null);
  const canRecord = can(PERM7.activityRecord);
  const shiftNow = d?.shift ?? null;

  const open = (s: Step) => { intent.reset(); setStep(s); };

  const lineless = !!d && d.line === null;
  const busy = intent.pending || intent.unsaved;
  const why = !canRecord ? "ثبت کار برای نقش شما نیست." : !online ? "ارتباط قطع است؛ چیزی ثبت نمی‌شود." : intent.settling ? "ثبت شد؛ فهرست‌ها تازه می‌شود." : busy ? "ثبت قبلی هنوز تأیید نشده است." : unread(work) ? "کار شما دریافت نشد؛ «تلاش مجدد» را بزنید." : unread(acts) ? "وضع کار باز شما دریافت نشد؛ «تلاش مجدد» را بزنید." : null;
  const needsRunning = why ?? (act?.state === "RUNNING" ? null : act ? (notMine(current) ?? "کار متوقف است؛ اول آن را ادامه دهید.") : "اول کاری را شروع کنید.");
  const startWhy = why ?? (act?.state === "RUNNING" || ready.length > 0 ? null : act?.state === "PAUSED" ? notMine(current) : lineless ? reason7("PERSON_HAS_NO_LINE") : "کاری برای شروع نیست.");
  const fig = (n: number | undefined): string => (work.isPending ? "…" : n === undefined ? "—" : toFaDigits(n));

  const inDialog = step !== null || wrong !== null;
  return (
    <T7Page
      page="23"
      testId="terminal-page"
      eyebrow="صفحه ۲۳ · ماژول مالک: تولید"
      title={TITLE}
      lead="رابط ساده برای ثبت شروع، خروجی، توقف، ضایعات و پایان کار؛ مناسب صفحه لمسی."
      actions={
        <>
          <InfoButtons owner={OWNER} rules={RULES} />
          <button type="button" className="btn btn--primary btn--compact" disabled={needsRunning !== null} title={needsRunning ?? undefined} onClick={() => { open("output"); }} data-testid="head-output">ثبت خروجی</button>
        </>
      }
      bar={<MessageBar intent={intent} inDialog={inDialog} saved={saved} onClose={() => { setSaved(null); }} />}
      kpiLabel="خلاصه کار فعلی"
      kpis={
        <>
          <Kpi7 label="سریال جاری" value={work.isPending ? "…" : current ? <bdi dir="ltr">{toFaDigits(current.serial_number)}</bdi> : "—"} note={current ? current.operation_title_fa : d ? "کاری شروع نشده" : unread(work) ? "دریافت نشد" : "—"} testId="kpi-serial" />
          <Kpi7 label="هدف این شیفت" value={<NoSwu testId="kpi-target-value" />} note="منتظر عدد SWU" testId="kpi-target" />
          <Kpi7 label="خروجی پذیرفته‌شده" value={fig(current?.done_qty)} note="عدد سالم در این عملیات" tone="good" testId="kpi-done" />
          <Kpi7 label="مانده عملیات" value={fig(current?.remaining_qty)} note="عدد" tone="warn" testId="kpi-left" />
        </>
      }
      side={
        <>
          <section className="panel p3panel p7work" aria-labelledby="work-title" data-fid="work" data-testid="work-panel">
            <div className="p3panel__head"><div><h2 id="work-title">کار فعلی اپراتور</h2><p className="p7sub">فقط کار خودتان</p></div></div>
            <Read7 sources={[src.work, src.acts, src.stations]} loading="در حال دریافت کار شما…">
              {(missing) => (
                <>
                  <ul className="p7tiles" aria-label="تعداد این عملیات">
                    <li className="p7tiles__tile"><strong data-testid="tile-done">{fig(current?.done_qty)}</strong><span>انجام‌شده</span></li>
                    <li className="p7tiles__tile"><strong data-testid="tile-left">{fig(current?.remaining_qty)}</strong><span>مانده</span></li>
                  </ul>
                  <div className="p7pad" role="group" aria-label="ثبت کار">
                    <Big tone="start" label={act?.state === "PAUSED" ? "ادامه" : "شروع"} why={startWhy} onClick={() => { open("start"); }} testId="do-start" />
                    <Big tone="output" label="ثبت خروجی" why={needsRunning} onClick={() => { open("output"); }} testId="do-output" />
                    <Big tone="pause" label="توقف" why={needsRunning} onClick={() => { open("pause"); }} testId="do-pause" />
                    <Big tone="scrap" label="ضایعات" why={needsRunning} onClick={() => { open("scrap"); }} testId="do-scrap" />
                  </div>
                  <ScrollBox className="p7side" label="مشخصات کار فعلی" what="مورد" items=".p7unread, .stale, .p7why, .p7facts__row" testId="work-facts">
                  {missing}
                  <WhyLine why={[startWhy, needsRunning]} testId="pad-why" />
                  <FactLines
                    rows={[
                      ...(mine.length > 1 ? [{
                        label: "کارهای باز من",
                        value: (
                          <select className="input p7pick p7pick--wide" aria-label="کارهای باز من" value={current?.batch_operation_id ?? ""} onChange={(e) => { setPicked(e.target.value); }} data-testid="my-open-work">
                            {mine.map((x) => <option key={x.batch_operation_id} value={x.batch_operation_id}>{`${toFaDigits(x.serial_number)} · ${x.operation_title_fa}`}</option>)}
                          </select>
                        ),
                      }] : []),
                      { label: "اپراتور", value: me?.user.display_name ?? "—", testId: "fact-me" },
                      { label: "خط / ایستگاه", value: d?.line ? `${d.line.title_fa} / ${stations.data?.find((s) => s.station_id === act?.station_id)?.title_fa ?? (unread(acts) || (act?.station_id && unread(stations)) ? "ایستگاه معلوم نیست" : "بدون ایستگاه")}` : d ? "خطی برای شما ثبت نشده" : NOT_KNOWN, testId: "fact-line" },
                      { label: "OPC معتبر", value: current ? `${current.operation_title_fa} (نسخه آزادشده)` : "—", testId: "fact-opc" },
                      { label: "ابزار لازم", value: !current ? "—" : current.start_blockers.includes("TOOL_NOT_READY") ? "آماده نیست" : "مانعی ثبت نشده", testId: "fact-tool" },
                      { label: "وضعیت اتصال", value: online && !work.isError ? "وصل" : "قطع — چیزی ثبت نمی‌شود", testId: "fact-net" },
                    ]}
                  />
                  </ScrollBox>
                  {act ? <button type="button" className="btn btn--outline p7end" disabled={why !== null} title={why ?? undefined} onClick={() => { open("close"); }} data-testid="do-close">پایان این کار</button> : null}
                </>
              )}
            </Read7>
          </section>
          <AlertsPanel items={alertsOf(d, current, act, lineless)} sources={[src.work, src.acts]} />
        </>
      }
      main={
        <>
          <CyclePanel
            hint="سریال، دستور کار، شیفت"
            sources={[src.work, src.acts]}
            steps={cycleUnknown(cycle(d, current, act), [true, d !== undefined, !unread(work) && !unread(acts), !unread(work) && !unread(acts)])}
            strip={
              <p className="p6trace p7strip" data-testid="current-strip">
                {current ? <><span className="p3pill">سریال <bdi dir="ltr">{toFaDigits(current.serial_number)}</bdi></span> روی این دستور کار فعال هستید؛ خروجی فقط تا تعداد رسیده پذیرفته می‌شود.</> : <><span className="p3pill">بدون کار باز</span> با «شروع» یکی از کارهای آماده خط را بردارید.</>}
              </p>
            }
          />
          <Recent work={work} source={src.work} mayFix={shiftNow?.corrected_by === "LINE"} blocked={why} onWrong={(e) => { intent.reset(); setWrong(e); }} onMine={() => { setStep("mine"); }} canMine={!!shiftNow && can(PERM7.performanceRead)} />
        </>
      }
      bottom={
        <>
          <EventsPanel
            sources={[src.work]}
            empty="در این شیفت چیزی ثبت نکرده‌اید."
            items={(d?.recent_entries ?? []).map((e) => ({ key: e.entry_id, text: `${toFaDigits(e.qty)} عدد ${toneLabel(ENTRY_KIND, e.kind).label}${e.reversed ? " (برگشت خورد)" : ""}`, at: clockFa(e.occurred_at), tone: e.kind === "OUTPUT" ? ("ok" as const) : ("warn" as const) }))}
          />
          <RulesPanel items={["خروجی از تعداد رسیده بیشتر ثبت نمی‌شود.", "هر ثبت یک کلید یکتا دارد؛ دو بار زدن، دو بار حساب نمی‌شود.", "بدون شبکه چیزی ثبت نمی‌شود؛ اصلاح ثبت تا تحویل شیفت یا پایان روز؛ بعد فقط مدیر تولید."]} />
        </>
      }
    >
      {step === "start" ? <StartDialog act={act} current={current} ready={ready} stations={(stations.data ?? []).filter((s) => s.status === "ACTIVE").map((s) => ({ id: s.station_id, label: s.title_fa }))} source={src.stations} intent={intent} save={save} onClose={close} /> : null}
      {step === "output" && act && current ? <OutputDialog act={act} item={current} intent={intent} save={save} onClose={close} /> : null}
      {step === "pause" && act ? <PauseDialog act={act} away={notMine(current)} intent={intent} save={save} onClose={close} /> : null}
      {step === "scrap" && act && current ? <ScrapDialog act={act} item={current} intent={intent} save={save} onClose={close} /> : null}
      {step === "close" && act && current ? <CloseDialog act={act} item={current} intent={intent} save={save} onClose={close} /> : null}
      {step && step !== "start" && step !== "mine" && !(act && current) ? <GoneDialog title="این کار دیگر باز نیست" intent={intent} onClose={close}>کار در این فاصله بسته شده است. فهرست کارها تازه شد.</GoneDialog> : null}
      {step === "mine" && shiftNow ? <MineDialog shiftId={shiftNow.shift_instance_id} onClose={close} /> : null}
      {wrong && d ? <WrongDialog opened={wrong} work={d} intent={intent} save={save} onClose={close} /> : null}
    </T7Page>
  );
}

function Big({ tone, label, why, onClick, testId }: { tone: "start" | "output" | "pause" | "scrap"; label: string; why: string | null; onClick: () => void; testId: string }) {
  return (
    <button type="button" className={`btn p7big p7big--${tone}`} disabled={why !== null} title={why ?? undefined} onClick={onClick} data-testid={testId}>
      {label}
      {why ? <span className="sr-only"> — {why}</span> : null}
    </button>
  );
}

// ------------------------------------------------------------------------------------------- what the page says
function cycle(d: TerminalWork | undefined, item: WorkItem | null, act: Activity | null): CycleStep[] {
  const running = act?.state === "RUNNING";
  const some = !!item && (d?.recent_entries ?? []).some((e) => e.batch_operation_id === item.batch_operation_id && !e.reversed);
  return [
    { label: "اسکن کارت", icon: "code", state: "todo", note: "کارت‌خوان: در دست ساخت" },
    { label: "انتخاب کار", icon: "clipboard", state: item ? "done" : "now", note: item ? "انتخاب شده" : "از کارهای آماده خط" },
    { label: "شروع عملیات", icon: "bolt", state: act ? "done" : "todo", note: act ? (running ? `از ${clockFa(act.started_at)}` : "متوقف") : "منتظر" },
    { label: "ثبت خروجی", icon: "plus", state: running ? "now" : "todo", note: some ? "ثبت دارد" : "منتظر" },
    { label: "تحویل مرحله بعد", icon: "arrowLeft", state: "todo", note: "پس از ثبت خروجی" },
  ];
}

function alertsOf(d: TerminalWork | undefined, item: WorkItem | null, act: Activity | null, lineless: boolean): Alert7[] {
  const out: Alert7[] = [];
  if (lineless) out.push({ key: "line", tone: "danger", text: "حساب شما به فهرست نفرات هیچ خطی وصل نیست؛ سرپرست یا مدیر تولید باید خط شما را ثبت کند." });
  if (d && !lineless && !d.shift) out.push({ key: "shift", tone: "decision", text: "شیفت امروز این خط هنوز باز نشده است؛ سرپرست خط آن را باز می‌کند." });
  if (d?.shift?.corrected_by === "PRODUCTION_MANAGER") out.push({ key: "closed", tone: "decision", text: `${d.shift.status === "OPEN" ? "روز این شیفت تمام شده و شیفت تحویل داده نشده است" : `شیفت: ${toneLabel(SHIFT_STATUS, d.shift.status).label}`}؛ اصلاح ثبت‌ها فقط با مدیر تولید است.` });
  if (act?.state === "PAUSED") out.push({ key: "paused", tone: "decision", text: notMine(item) ?? "کار شما متوقف است؛ برای ثبت خروجی «ادامه» را بزنید." });
  for (const w of act?.warnings ?? []) out.push({ key: `w-${w}`, tone: "decision", text: reason7(w) });
  if (act?.overlap_flag) out.push({ key: "overlap", tone: "decision", text: "در همین زمان کار باز دیگری هم دارید." });
  const blocked = (d?.items ?? []).filter((x) => x.running_activity_id === null && x.start_blockers.length > 0);
  if (!item && blocked.length > 0) out.push({ key: "blocked", tone: "danger", text: `${toFaDigits(blocked.length)} کار این خط هنوز قابل شروع نیست؛ دلیل هر کدام در «شروع» آمده است.` });
  if (d?.truncated) out.push({ key: "cut", tone: "decision", text: "کارهای بیشتری هست؛ فقط ۱۰۰ کار اول نشان داده شده است." });
  return out;
}

// ------------------------------------------------------------------------------------------- the own entries
function Recent({ work, source, mayFix, blocked, onWrong, onMine, canMine }: { work: ReturnType<typeof useTerminalWork>; source: Source; mayFix: boolean; blocked: string | null; onWrong: (e: TerminalEntry) => void; onMine: () => void; canMine: boolean }) {
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const t = term.trim();
  return (
    <Table7
      title="ریز ثبت‌های اخیر اپراتور"
      titleId="recent-title"
      actions={
        <>
          <button type="button" className="btn btn--outline btn--compact" onClick={onMine} disabled={!canMine} title={canMine ? undefined : "شیفت بازی نیست."} data-testid="my-figures">کارکرد من</button>
          <RefreshButton query={work} />
        </>
      }
      filters={
        <>
          <SearchField value={term} onChange={setTerm} placeholder="سریال یا عملیات" />
          <StatusFilter value={status} onChange={setStatus} options={ENTRY_STATUS} />
        </>
      }
      note={<DataTime query={work} at={work.data?.server_time} />}
    >
      <Read7 sources={[{ name: "ثبت‌های شما", q: source.q }]} loading="در حال دریافت ثبت‌ها…">
        {(missing) => {
          const x = work.data;
          const rows = (x?.recent_entries ?? []).filter((e) => (!t || e.serial_number.includes(t) || toFaDigits(e.serial_number).includes(toFaDigits(t)) || e.operation_title_fa.includes(t)) && (!status || (status === "REVERSED") === e.reversed));
          return (
            <>
            {x?.recent_truncated ? <p className="field__hint p7cut" data-testid="recent-cut">فقط ۱۰۰ ثبت آخر نشان داده شده است.</p> : null}
            <ScrollBox className="p3tablewrap" label="جدول ثبت‌های اخیر" what="ردیف" items="tbody tr" table>
              {missing}
              <table className="p3table p7table" data-testid="recent-table">
                <thead><tr><th scope="col">زمان</th><th scope="col">سریال</th><th scope="col">عملیات</th><th scope="col">خروجی سالم</th><th scope="col">ضایعات</th><th scope="col">توقف (دقیقه)</th><th scope="col">وضعیت</th></tr></thead>
                <tbody>
                  {rows.map((e) => (
                    <tr key={e.entry_id} data-testid="recent-row">
                      <td>{clockFa(e.occurred_at)}</td>
                      <td><bdi dir="ltr">{toFaDigits(e.serial_number)}</bdi></td>
                      <td className={cellFor(e.operation_title_fa)}>{e.operation_title_fa}</td>
                      <td>{e.kind === "OUTPUT" ? toFaDigits(e.qty) : "—"}</td>
                      <td>{e.kind === "SCRAP" ? toFaDigits(e.qty) : e.kind === "REWORK_OPEN" ? `${toFaDigits(e.qty)} (دوباره‌کاری)` : "—"}</td>
                      <td title="توقف روی هر ثبت جدا نگه داشته نمی‌شود؛ دقیقه‌ها در «کارکرد من» است.">—</td>
                      <td>
                        <StatusChip {...toneLabel(ENTRY_STATUS, e.reversed ? "REVERSED" : "RECORDED")} />{" "}
                        {!e.reversed && mayFix ? <button type="button" className="btn btn--outline btn--small" disabled={blocked !== null} title={blocked ?? undefined} onClick={() => { onWrong(e); }} data-testid="recent-fix">اصلاح</button> : null}
                      </td>
                    </tr>
                  ))}
                  {rows.length === 0 ? <tr><td colSpan={7} className="table__empty" data-testid="recent-empty">{!x ? NOT_KNOWN : x.recent_entries.length > 0 ? "ثبتی با این جستجو نیست." : x.shift ? "در این شیفت هنوز چیزی ثبت نکرده‌اید." : "شیفت بازی برای خط شما نیست."}</td></tr> : null}
                </tbody>
              </table>
            </ScrollBox>
            </>
          );
        }}
      </Read7>
    </Table7>
  );
}

function MineDialog({ shiftId, onClose }: { shiftId: string; onClose: () => void }) {
  const q = usePerformance(shiftId);
  const none = q.error instanceof ApiError && q.error.status === 404;
  return (
    <Dialog title="کارکرد من در این شیفت" onClose={onClose} testId="mine-dialog">
      {none ? <p className="lead" data-testid="mine-none">در این شیفت هنوز کاری شروع نکرده‌اید.</p> : (
        <DataView query={q} loading="در حال دریافت کارکرد شما…" errorTitle="کارکرد شما دریافت نشد">
          {(x) => (
            <TableWrap>
              <table className="p3table p7table" data-testid="mine-table">
                <thead><tr><th scope="col">عملیات</th><th scope="col">سالم</th><th scope="col">ضایعات</th><th scope="col">دقیقه کار</th><th scope="col">از آن، دوباره‌کاری</th><th scope="col">توقف خارج از کنترل (دقیقه)</th><th scope="col">SWU</th></tr></thead>
                <tbody>
                  {x.rows.map((r) => (
                    <tr key={r.opc_operation_id}>
                      <td className={cellFor(r.operation_title_fa)}>{r.operation_title_fa}{r.group_work ? <small className="cell-sub">کار گروهی</small> : null}</td>
                      <td>{toFaDigits(r.good_qty)}</td>
                      <td>{toFaDigits(r.scrap_qty)}</td>
                      <td>{minutesFa(r.worked_person_min)}</td>
                      <td data-testid="mine-rework">{minutesFa(r.rework_person_min)}</td>
                      <td>{minutesFa(r.excluded_stop_min)}</td>
                      <td><NoSwu /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </DataView>
      )}
      <p className="field__hint">این ارقام را شما، سرپرست خط، مدیر تولید و مدیریت می‌بینند. {NO_SWU_WHY}</p>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- one action per step
function StartDialog({ act, current, ready, stations, source, intent, save, onClose }: { act: Activity | null; current: WorkItem | null; ready: WorkItem[]; stations: { id: string; label: string }[]; source: Source; intent: Intent; save: Save; onClose: () => void }) {
  const [other, setOther] = useState(false);
  const [id, setId] = useState("");
  const [at, setAt] = useState<"pick" | "confirm">("pick");
  const [station, setStation] = useState("");
  const item = ready.find((x) => x.batch_operation_id === id) ?? null;
  if (act?.state === "PAUSED" && current && !other) {
    return <ResumeDialog act={act} item={current} other={ready.length > 0 ? () => { setOther(true); } : null} intent={intent} save={save} onClose={onClose} />;
  }
  if (at === "confirm" && item) {
    return (
      <StepDialog key="confirm" title="شروع کار" onClose={onClose} intent={intent} testId="start-dialog" submit="شروع کن" onSubmit={() => save("شروع کار", `کار روی سریال ${toFaDigits(item.serial_number)} شروع شد.`, (key) => send7(`/production/batch-operations/${item.batch_operation_id}/activities`, g7.activity, { member_ids: [], ...(station ? { station_id: station } : {}) }, key))}>
        <p className="lead" data-testid="start-what">سریال <bdi dir="ltr">{toFaDigits(item.serial_number)}</bdi> · {item.operation_title_fa} · مانده {toFaDigits(item.remaining_qty)} عدد</p>
        {stations.length > 0 ? (
          <Field label="ایستگاه (اختیاری)">
            {(fid) => (
              <select id={fid} className="input p7select" value={station} onChange={(e) => { setStation(e.target.value); }} data-testid="start-station">
                <option value="">بدون ایستگاه</option>
                {stations.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            )}
          </Field>
        ) : <ReadNote sources={[source]} />}
        <button type="button" className="btn btn--link" onClick={() => { intent.reset(); setAt("pick"); }}>انتخاب کار دیگر</button>
      </StepDialog>
    );
  }
  return (
    <StepDialog key="pick" title="انتخاب کار" onClose={onClose} intent={intent} testId="start-dialog" submit="بعدی" disabled={!item} onSubmit={() => { setAt("confirm"); return Promise.resolve(true); }}>
      <Choices
        legend="کارهای آماده خط شما"
        value={id}
        onChange={setId}
        testId="work-choice"
        empty="کار آماده‌ای روی خط شما نیست."
        options={ready.map((x) => ({
          id: x.batch_operation_id,
          label: <>سریال <bdi dir="ltr">{toFaDigits(x.serial_number)}</bdi> · {x.operation_title_fa}</>,
          disabled: x.start_blockers.length > 0,
          note: x.start_blockers.length > 0 ? `قابل شروع نیست: ${x.start_blockers.map(reason7).join(" ")}` : <>مانده {toFaDigits(x.remaining_qty)} عدد · دسته <BatchNo no={x.batch_no} /></>,
        }))}
      />
    </StepDialog>
  );
}

function OutputDialog({ act, item, intent, save, onClose }: { act: Activity; item: WorkItem; intent: Intent; save: Save; onClose: () => void }) {
  const [text, setText] = useState("");
  const qty = pieces(text);
  return (
    <StepDialog title="ثبت خروجی سالم" onClose={onClose} intent={intent} testId="output-dialog" submit={qty ? `ثبت ${toFaDigits(qty)} عدد سالم` : "ثبت"} disabled={qty === null} onSubmit={() => save(`${toFaDigits(qty ?? 0)} عدد خروجی سالم`, `${toFaDigits(qty ?? 0)} عدد سالم ثبت شد.`, (key) => send7(`/production/activities/${act.activity_id}/outputs`, g7.posting, { good_qty: qty }, key))}>
      <p className="lead">سریال <bdi dir="ltr">{toFaDigits(item.serial_number)}</bdi> · {item.operation_title_fa}</p>
      <PiecesField label="تعداد سالم" value={text} onChange={setText} max={item.remaining_qty} />
    </StepDialog>
  );
}

const STATE_FA: Record<Activity["state"], string> = { RUNNING: "در حال انجام", PAUSED: "متوقف", CLOSED: "بسته" };
/** The own work as it was when the dialog opened, and what is different since. */
function useSeenWork(act: Activity) {
  const { seen, changed, look } = useSeen(act);
  return { version: (seen ?? act).row_version, changed: changed ? { lines: [moved("وضعیت کار", seen ? STATE_FA[seen.state] : null, STATE_FA[act.state])], look } : null };
}

function PauseDialog({ act, away, intent, save, onClose }: { act: Activity; away: string | null; intent: Intent; save: Save; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const { version, changed } = useSeenWork(act);
  return (
    <StepDialog title="توقف کار من" onClose={onClose} intent={intent} changed={changed} testId="pause-dialog" submit="ثبت توقف" disabled={!reason} onSubmit={() => save("توقف کار", `توقف ثبت شد. ${away ?? "برای کار دوباره «ادامه» را بزنید."}`, (key) => send7(`/production/activities/${act.activity_id}/pause`, g7.activity, { reason_code_id: reason }, key, version))}>
      <ReasonChoices kind="PAUSE" legend="علت توقف" value={reason} onChange={setReason} empty="فهرست علت‌های توقف هنوز از کارخانه گرفته نشده است؛ توقف بدون علت ثبت نمی‌شود." />
      <p className="field__hint">توقف کل خط را سرپرست خط ثبت می‌کند.</p>
    </StepDialog>
  );
}

function CloseDialog({ act, item, intent, save, onClose }: { act: Activity; item: WorkItem; intent: Intent; save: Save; onClose: () => void }) {
  const { version, changed } = useSeenWork(act);
  return (
    <StepDialog title="پایان این کار" onClose={onClose} intent={intent} changed={changed} testId="close-dialog" submit="کار تمام شد" onSubmit={() => save("پایان کار", "کار بسته شد.", (key) => send7(`/production/activities/${act.activity_id}/close`, g7.activity, undefined, key, version))}>
      <p className="lead">سریال <bdi dir="ltr">{toFaDigits(item.serial_number)}</bdi> · {item.operation_title_fa}. اول خروجی و ضایعات را ثبت کنید؛ بعد از پایان، برای کار دوباره باید شروع بزنید.</p>
    </StepDialog>
  );
}

function ResumeDialog({ act, item, other, intent, save, onClose }: { act: Activity; item: WorkItem; other: (() => void) | null; intent: Intent; save: Save; onClose: () => void }) {
  const { version, changed } = useSeenWork(act);
  const no = notMine(item);
  return (
    <StepDialog title="ادامه کار متوقف" onClose={onClose} intent={intent} changed={changed} testId="start-dialog" submit="ادامه بده" disabled={no !== null} onSubmit={() => save("ادامه کار", "کار ادامه یافت.", (key) => send7(`/production/activities/${act.activity_id}/resume`, g7.activity, undefined, key, version))}>
      <p className="lead">سریال <bdi dir="ltr">{toFaDigits(item.serial_number)}</bdi> · {item.operation_title_fa}</p>
      {no ? <p className="field__hint" data-testid="resume-why">{no}</p> : null}
      {other ? <button type="button" className="btn btn--link" onClick={other}>کار دیگری را شروع می‌کنم</button> : null}
    </StepDialog>
  );
}

/** The correction of an own entry (DEC-117 (a)). It carries the version of the operation the person saw; when a colleague
 * recorded on the same operation meanwhile, the figures before and now are shown and confirmed first (REV-1056). */
function WrongDialog({ opened, work, intent, save, onClose }: { opened: TerminalEntry; work: TerminalWork; intent: Intent; save: Save; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const entry = work.recent_entries.find((e) => e.entry_id === opened.entry_id);
  const at = work.items.find((x) => x.batch_operation_id === opened.batch_operation_id);
  const { seen, changed, look } = useSeen(entry ? { row_version: entry.batch_operation_row_version, done: at?.done_qty, left: at?.remaining_qty } : { row_version: opened.batch_operation_row_version, done: at?.done_qty, left: at?.remaining_qty });
  if (!entry || entry.reversed) {
    return <GoneDialog title="اصلاح ثبت اشتباه" intent={intent} onClose={onClose}>{entry ? "این ثبت برگشت خورده است؛ دوباره برگردانده نمی‌شود." : "این ثبت دیگر در شیفت باز شما نیست؛ اصلاح آن با مدیر تولید است."}</GoneDialog>;
  }
  return (
    <StepDialog
      title="اصلاح ثبت اشتباه"
      onClose={onClose}
      intent={intent}
      changed={changed ? { lines: [moved("سالم این عملیات", seen?.done, at?.done_qty), moved("مانده این عملیات", seen?.left, at?.remaining_qty)], look } : null}
      testId="reverse-dialog"
      submit="برگرداندن این ثبت"
      disabled={reason.trim().length < 3}
      onSubmit={() => save("برگرداندن ثبت", "ثبت اشتباه برگشت خورد. تعداد درست را ثبت کنید.", (key) => send7(`/production/ledger-entries/${entry.entry_id}/reverse`, g7.posting, { reason: reason.trim() }, key, seen?.row_version ?? null))}
    >
      <p className="lead">ثبت {toFaDigits(entry.qty)} عدد «{toneLabel(ENTRY_KIND, entry.kind).label}» ساعت {clockFa(entry.occurred_at)} برگشت می‌خورد و در سابقه می‌ماند. بعد، تعداد درست را دوباره ثبت کنید.</p>
      {work.shift ? <p className="field__hint" data-testid="fix-until">اصلاح با خود شما یا سرپرست خط است تا تحویل شیفت، و حداکثر تا {formatJalaliDateTime(work.shift.line_corrects_until)}؛ بعد از آن فقط با مدیر تولید.</p> : null}
      <WhyField value={reason} onChange={setReason} />
    </StepDialog>
  );
}

function ScrapDialog({ act, item, intent, save, onClose }: { act: Activity; item: WorkItem; intent: Intent; save: Save; onClose: () => void }) {
  const [text, setText] = useState("");
  const [reason, setReason] = useState("");
  const [at, setAt] = useState<"qty" | "reason">("qty");
  const qty = pieces(text);
  if (at === "qty") {
    return (
      <StepDialog key="qty" title="ضایعات — تعداد" onClose={onClose} intent={intent} testId="scrap-dialog" submit="بعدی: علت" disabled={qty === null} onSubmit={() => { setAt("reason"); return Promise.resolve(true); }}>
        <p className="lead">سریال <bdi dir="ltr">{toFaDigits(item.serial_number)}</bdi> · {item.operation_title_fa}</p>
        <PiecesField label="تعداد ضایعات" value={text} onChange={setText} max={item.remaining_qty} />
      </StepDialog>
    );
  }
  return (
    <StepDialog key="reason" title="ضایعات — علت" onClose={onClose} intent={intent} testId="scrap-dialog" submit={`ثبت ${toFaDigits(qty ?? 0)} عدد ضایعات`} disabled={!reason || qty === null} onSubmit={() => save(`${toFaDigits(qty ?? 0)} عدد ضایعات`, `${toFaDigits(qty ?? 0)} عدد ضایعات ثبت شد.`, (key) => send7(`/production/activities/${act.activity_id}/scraps`, g7.posting, { qty, reason_code_id: reason }, key))}>
      <ReasonChoices kind="SCRAP" legend="علت ضایعات" value={reason} onChange={setReason} empty="فهرست علت‌های ضایعات هنوز از کارخانه گرفته نشده است؛ ضایعات بدون علت ثبت نمی‌شود." />
      <button type="button" className="btn btn--link" onClick={() => { intent.reset(); setAt("qty"); }}>تغییر تعداد</button>
    </StepDialog>
  );
}

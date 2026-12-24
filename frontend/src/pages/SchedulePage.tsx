// Page 31 «زمان‌بندی تفصیلی و صف عملیات» (MOCK_UI_BINDING §10.3): the COMMITTED schedule as an accessible Gantt
// (by line or by resource; frozen and blocked operations marked; a selected WHAT_IF / candidate run can be shown
// next to it, labelled and in its own colour, never mixed into the committed rows), commitments with their
// firmness (TENTATIVE vs FIRM) and unverified constraints, FastTrack requests (request / withdraw / reject; the
// approval is CLOSED until the open part of the approved DEC-014 - FastTrack limit and freeze period - is given) and the repair of the committed version (MANUAL trigger).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { CLOSED5, g5, get5, K5, PERM5, send5, type OperationRow, type ResourceAllocation } from "../api/phase05";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, isoToJalaliInput, jalaliInputToIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { BLOCKED_REASON, COMMIT_STATUS, decShare, decSum, faTime, FT_STATUS, pctText, tehranDayStartIso, tehranIsoDate } from "../lib/labels05";
import { fetchAllOptions } from "../lib/paging";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { lineName, n, useLines } from "../lib/queries05";
import { FirmnessChip, Gantt, GanttLegend, KindBadge, P5Tabs, SerialRef, ToggleBar, UnverifiedChips, type GanttBar, type GanttLane } from "./phase05Shared";

const DAY = 86_400_000;

export function SchedulePage() {
  const { can } = useAuth();
  if (!can(PERM5.scheduleRead)) {
    return (
      <div className="page" data-testid="page-schedule">
        <PageHead page="برنامه‌ریزی و کنترل · صفحه ۳۱" title="زمان‌بندی تفصیلی و صف عملیات" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p5fit--p31" data-testid="page-schedule">
      <ScheduleBody />
    </div>
  );
}

function ScheduleBody() {
  const { can } = useAuth();
  const versions = useQuery({
    queryKey: [...K5.schedule, "versions"],
    queryFn: async ({ signal }) => (await get5("/planning/schedule-versions", g5.schedulePage, { status: "COMMITTED", page_size: 1 }, signal)).data,
  });
  const committed = versions.data?.items[0] ?? null;
  const [startText, setStartText] = useState<string | null>(null);
  const [daysPick, setDays] = useState<number | null>(null);
  const [view, setView] = useState<"lines" | "resources">("lines");
  const [runId, setRunId] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [repair, setRepair] = useState(false);
  // default window: the committed horizon start (or today, Tehran) for `days` days
  const [now] = useState(() => Date.now());
  const defaultStart = committed ? tehranIsoDate(Date.parse(committed.horizon_from)) : tehranIsoDate(now);
  // default span: the committed horizon (whole days, at most 14), otherwise one week
  const horizonDays = committed ? Math.min(14, Math.max(1, Math.ceil((Date.parse(committed.horizon_to) - Date.parse(tehranDayStartIso(defaultStart))) / DAY))) : 7;
  const days = daysPick ?? horizonDays;
  const dayOptions = Array.from(new Set([1, 3, 7, 14, horizonDays])).sort((a, b) => a - b);
  const startIso = (startText !== null ? jalaliInputToIso(startText) : null) ?? defaultStart;
  const from = Date.parse(tehranDayStartIso(startIso));
  const to = from + days * DAY;
  const fromUtc = new Date(from).toISOString().replace(/\.\d{3}Z$/, "Z");
  const toUtc = new Date(to).toISOString().replace(/\.\d{3}Z$/, "Z");
  const ops = useQuery({
    queryKey: [...K5.schedule, "ops", fromUtc, toUtc],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/planning/operation-schedule", g5.opPage, { ...p, from: fromUtc, to: toUtc }, signal)).data, 10),
  });
  const commitments = useQuery({
    queryKey: [...K5.schedule, "commitments"],
    queryFn: async ({ signal }) => (await get5("/planning/commitments", g5.commitmentPage, { page_size: 50 }, signal)).data,
  });
  const tower = useQuery({
    queryKey: [...K5.tower],
    queryFn: async ({ signal }) => (await get5("/planning/control-tower", g5.tower, undefined, signal)).data,
    retry: false,
  });
  const scenarios = useQuery({
    queryKey: [...K5.scenarios, "list"],
    enabled: can(PERM5.scenarioRead),
    queryFn: async ({ signal }) => (await get5("/planning/capacity-scenarios", g5.scenarioPage, { page_size: 25, status: "DRAFT" }, signal)).data,
  });
  const runs = (scenarios.data?.items ?? []).filter((s) => s.latest_run_id);
  const alloc = useQuery({
    queryKey: [...K5.scenarios, "allocations", runId],
    enabled: runId !== "",
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5(`/planning/scenario-runs/${runId}/allocations`, g5.allocationPage, p, signal)).data, 20),
  });
  const runScenario = runs.find((s) => s.latest_run_id === runId) ?? null;
  const lines = useLines();
  const rows = ops.data?.items ?? [];
  const atRisk = commitments.data ? commitments.data.items.filter((c) => c.status === "AT_RISK" || c.status === "LATE").length : null;
  const load = tower.data?.line_load ?? [];
  const used = load.length ? decShare(decSum(load.map((l) => l.demand_person_min)), decSum(load.map((l) => l.available_person_min))) : null;
  const mayManage = can(PERM5.scenarioManage);
  const sel = rows.find((o) => o.operation_instance_id === selected) ?? null;
  const selA = (alloc.data?.items ?? []).find((a) => a.allocation_id === selected) ?? null;
  return (
    <>
      <PageHead
        page="برنامه‌ریزی و کنترل · صفحه ۳۱"
        title="زمان‌بندی تفصیلی و صف عملیات"
        lead="Gantt برنامه متعهد، تعهدهای موقت یا قطعی و درخواست مسیر سریع."
        actions={
          <>
            <PageInfoButtons
              help={<p>برنامه متعهد مستقیم ویرایش نمی‌شود: «اجرای تحلیل بازبرنامه‌ریزی» یک سناریوی ترمیم روی نسخه متعهد می‌سازد که پس از اجرا و تأیید جایگزین می‌شود. با کلید Tab و جهت‌نماها بین میله‌های Gantt حرکت کنید.</p>}
              owner="برنامه‌ریزی و کنترل"
              sources={[
                { label: "برنامه متعهد", detail: "ScheduleVersion (COMMITTED) و OperationInstance" },
                { label: "تعهدها", detail: "Commitment — تا تصویب قواعد تعهد قطعی، فقط موقت (TENTATIVE)" },
                { label: "مسیر سریع", detail: "FastTrackRequest — تأیید تا تعیین سقف و دوره فریز بسته است (بخش باز DEC-014)" },
              ]}
            />
            {!mayManage ? (
              <DisabledAction primary label="اجرای تحلیل بازبرنامه‌ریزی" reason="ساخت سناریوی ترمیم نقش برنامه‌ریز می‌خواهد." testId="repair-open" />
            ) : !committed ? (
              <DisabledAction primary label="اجرای تحلیل بازبرنامه‌ریزی" reason="هنوز برنامه متعهدی وجود ندارد." testId="repair-open" />
            ) : (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setRepair(true); }} data-testid="repair-open">اجرای تحلیل بازبرنامه‌ریزی</button>
            )}
          </>
        }
      />
      <P5Tabs current="schedule" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های زمان‌بندی">
        <Kpi label="عملیات در برنامه" value={ops.isError ? "—" : ops.data ? n(rows.length) : "…"} note={`برنامه متعهد · ${toFaDigits(days)} روز از ${formatJalaliDate(startIso)}`} testId="kpi-ops" />
        <Kpi label="تعهدهای در خطر" value={commitments.isError ? "—" : n(atRisk)} note="در معرض ریسک یا دیرکرد" tone="critical" testId="kpi-risk" />
        <Kpi label="ظرفیت استفاده‌شده" value={tower.isError ? "—" : tower.data ? pctText(used) : "…"} note={used === null ? "نامشخص — تقویم تأییدشده برای همه روزها نیست" : "نفر-دقیقه برنامه ÷ نفر-دقیقه در دسترس"} testId="kpi-used" />
        <Kpi label="سناریوهای باز" value={scenarios.isError || !can(PERM5.scenarioRead) ? "—" : scenarios.data ? `${n(scenarios.data.items.length)}${scenarios.data.page.next_cursor ? "+" : ""}` : "…"} note="پیش‌نویس، هنوز اعمال نشده" testId="kpi-scenarios" />
      </ul>
      <section className="panel" aria-labelledby="gantt-title" data-fid="gantt" data-testid="schedule-gantt">
        <div className="panel__head panel__head--wrap">
          <h2 id="gantt-title">زمان‌بندی محدود به ظرفیت — Gantt</h2>
          {committed ? <span className="chip chip--info chip--inline" data-testid="committed-version">برنامه متعهد · نسخه {toFaDigits(committed.version_no)}</span> : <span className="chip chip--neutral chip--inline">برنامه متعهدی ثبت نشده</span>}
        </div>
        <div className="ganttbar5">
          <ToggleBar value={view} onChange={setView} label="گروه‌بندی ردیف‌ها" options={[{ id: "lines", label: "بر اساس خط" }, { id: "resources", label: "بر اساس منابع" }]} testId="gantt-view" />
          <div className="ganttbar5__tools">
            <label className="mini-field">
              <span>از تاریخ</span>
              <input className="input input--narrow" dir="ltr" value={startText ?? isoToJalaliInput(startIso)} onChange={(e) => { setStartText(e.target.value); }} aria-label="شروع بازه (تاریخ شمسی)" data-testid="gantt-from" />
            </label>
            <label className="mini-field">
              <span>بازه</span>
              <select className="input input--narrow" value={days} onChange={(e) => { setDays(Number(e.target.value)); }} data-testid="gantt-days">
                {dayOptions.map((d) => <option key={d} value={d}>{toFaDigits(d)} روز</option>)}
              </select>
            </label>
            {can(PERM5.scenarioRead) ? (
              <label className="mini-field">
                <span>مقایسه با اجرا</span>
                <select className="input input--narrow" value={runId} onChange={(e) => { setRunId(e.target.value); setSelected(null); }} data-testid="gantt-run">
                  <option value="">فقط برنامه متعهد</option>
                  {runs.map((s) => <option key={s.scenario_id} value={s.latest_run_id ?? ""}>{s.code} · {s.title_fa}</option>)}
                </select>
              </label>
            ) : null}
          </div>
          <span className="chips-inline">
            <span className="chip chip--warning chip--inline" title="افق منطقه فریز هنوز قاعده مصوب ندارد (N5-5)">منطقه فریز: تصویب نشده</span>
            <span className="chip chip--info chip--inline">بقیه: قابل بازبرنامه‌ریزی</span>
          </span>
        </div>
        <DataView query={ops} loading="در حال دریافت برنامه متعهد…" errorTitle="برنامه زمان‌بندی دریافت نشد" isEmpty={(d) => d.items.length === 0 && runId === ""} empty={{ title: committed ? "در این بازه عملیاتی در برنامه متعهد نیست." : "هنوز برنامه متعهدی اعمال نشده است.", hint: "یک سناریوی نامزد تعهد را در صفحه ۳۲ اجرا، تأیید و اعمال کنید." }}>
          {(d) => <ScheduleGantt rows={d.items} view={view} from={from} to={to} lines={lines.data?.items} selected={selected} onSelect={setSelected} />}
        </DataView>
        {runId !== "" ? (
          <div className="whatif-zone" data-testid="whatif-zone">
            <div className="whatif-zone__head">
              <strong>نتیجه اجرای سناریو — جدا از برنامه متعهد</strong>
              {runScenario ? <KindBadge kind={runScenario.kind} testId="whatif-kind" /> : null}
            </div>
            <DataView query={alloc} loading="در حال دریافت تخصیص‌های اجرا…" errorTitle="تخصیص‌های اجرا دریافت نشد" isEmpty={(a) => a.items.length === 0} empty={{ title: "این اجرا تخصیصی ندارد." }}>
              {(a) => <RunGantt rows={a.items} from={from} to={to} lines={lines.data?.items} selected={selected} onSelect={setSelected} />}
            </DataView>
          </div>
        ) : null}
        <GanttLegend items={[{ tone: "plan", label: "عملیات برنامه‌ریزی‌شده" }, { tone: "later", label: "در حال انجام (فاز ۷)" }, { tone: "blocked", label: "منتظر/معلق (مسدود)" }, { tone: "fast", label: "ریسک / مسیر سریع" }, { tone: "frozen", label: "منطقه فریز" }, ...(runId ? [{ tone: "whatif" as const, label: "اجرای سناریو (تعهد نمی‌سازد)" }] : [])]} />
        {sel ? <OpDetail op={sel} lines={lines.data?.items} /> : null}
        {selA ? <AllocDetail a={selA} /> : null}
      </section>
      <div className="grid-half">
        <section className="panel" aria-labelledby="risk-title" data-fid="risk-commitments" data-testid="commitments-panel">
          <div className="panel__head panel__head--wrap"><h2 id="risk-title">ریسک و تعهدها</h2></div>
          <DataView query={commitments} loading="در حال دریافت تعهدها…" errorTitle="تعهدها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تعهد تحویلی ثبت نشده است." }}>
            {(d) => (
              <TableWrap phoneScroll>
                <table className="table table--plain" data-testid="commitments-table">
                  <thead><tr><th scope="col">سریال</th><th scope="col">موعد</th><th scope="col">پیش‌بینی</th><th scope="col">علت</th><th scope="col">اقدام</th></tr></thead>
                  <tbody>
                    {d.items.slice(0, 12).map((c) => (
                      <tr key={c.commitment_id} data-testid="commitment-row">
                        <td><SerialRef id={c.serial_id} /></td>
                        <td>{c.requested_due_date ? formatJalaliDate(c.requested_due_date) : "بدون موعد"}</td>
                        <td>{formatJalaliDate(c.committed_date)} <FirmnessChip firmness={c.firmness} /></td>
                        <td><UnverifiedChips items={c.unverified_constraints} compact /></td>
                        <td><StatusChip {...toneLabel(COMMIT_STATUS, c.status)} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        </section>
        <ReplanningRules />
      </div>
      <FastTrackPanel />
      {repair && committed ? <RepairDialog versionId={committed.schedule_version_id} version={committed.row_version} onClose={() => { setRepair(false); }} /> : null}
    </>
  );
}

function ScheduleGantt({ rows, view, from, to, lines, selected, onSelect }: { rows: OperationRow[]; view: "lines" | "resources"; from: number; to: number; lines: Parameters<typeof lineName>[0]; selected: string | null; onSelect: (id: string) => void }) {
  const laneOf = (o: OperationRow) => (view === "lines" ? (o.line_id ?? "none") : (o.resource_ids[0] ?? "none"));
  const keys = Array.from(new Set(rows.map(laneOf)));
  const lanes: GanttLane[] = keys.map((k) => ({ key: k, label: view === "lines" ? lineName(lines, k === "none" ? null : k) : k === "none" ? "بدون منبع" : `منبع ${k.slice(0, 8)}`, sub: `${toFaDigits(rows.filter((o) => laneOf(o) === k).length)} عملیات` }));
  const bars: GanttBar[] = rows.map((o) => ({
    id: o.operation_instance_id,
    lane: laneOf(o),
    start: Date.parse(o.start_at),
    end: Date.parse(o.end_at),
    label: `${o.seq_label} · ${o.serial_id.slice(0, 6)}`,
    describe: `سریال ${o.serial_id.slice(0, 8)}، عملیات ${o.seq_label} ${o.title_fa}، ${formatJalaliDateTime(o.start_at)} تا ${faTime(o.end_at)}${o.frozen ? "، منطقه فریز" : ""}${o.blocked_reason_codes.length ? `، مسدود: ${o.blocked_reason_codes.map((c) => BLOCKED_REASON[c] ?? c).join("، ")}` : ""}${o.priority_mode === "FAST_TRACK" ? "، مسیر سریع" : ""}`,
    tone: o.blocked_reason_codes.length ? "blocked" : o.frozen ? "frozen" : o.priority_mode === "FAST_TRACK" ? "fast" : "plan",
  }));
  return <Gantt lanes={lanes} bars={bars} from={from} to={to} label="برنامه متعهد عملیات" testId="gantt-committed" selected={selected} onSelect={onSelect} laneHead={view === "lines" ? "خط تولید" : "منبع"} />;
}

function RunGantt({ rows, from, to, lines, selected, onSelect }: { rows: ResourceAllocation[]; from: number; to: number; lines: Parameters<typeof lineName>[0]; selected: string | null; onSelect: (id: string) => void }) {
  const keys = Array.from(new Set(rows.map((a) => a.line_id ?? "none")));
  const lanes: GanttLane[] = keys.map((k) => ({ key: k, label: lineName(lines, k === "none" ? null : k), sub: "اجرای سناریو" }));
  const bars: GanttBar[] = rows.map((a) => ({
    id: a.allocation_id,
    lane: a.line_id ?? "none",
    start: Date.parse(a.start_at),
    end: Date.parse(a.end_at),
    label: `${a.seq_label} · ${a.serial_id.slice(0, 6)}`,
    describe: `اجرای سناریو (تعهد نمی‌سازد): سریال ${a.serial_id.slice(0, 8)}، عملیات ${a.seq_label}، ${a.resource_kind === "MACHINE" ? "ماشین" : "نفر"} ${a.resource_id.slice(0, 8)}، ${formatJalaliDateTime(a.start_at)} تا ${faTime(a.end_at)}`,
    tone: "whatif",
  }));
  return <Gantt lanes={lanes} bars={bars} from={from} to={to} label="تخصیص‌های اجرای سناریو" testId="gantt-run" selected={selected} onSelect={onSelect} laneHead="خط (سناریو)" />;
}

function OpDetail({ op, lines }: { op: OperationRow; lines: Parameters<typeof lineName>[0] }) {
  return (
    <dl className="meta meta--rows opdetail" data-testid="op-detail" aria-live="polite">
      <div><dt>عملیات</dt><dd><bdi dir="ltr">{op.seq_label}</bdi> {op.title_fa}</dd></div>
      <div><dt>سریال</dt><dd><SerialRef id={op.serial_id} /></dd></div>
      <div><dt>خط</dt><dd>{lineName(lines, op.line_id)}</dd></div>
      <div><dt>شروع / پایان</dt><dd>{formatJalaliDateTime(op.start_at)} — {faTime(op.end_at)}</dd></div>
      <div><dt>منابع</dt><dd>{op.resource_ids.map((r) => <ShortId key={r} id={r} />)}</dd></div>
      <div><dt>وضعیت</dt><dd>{op.frozen ? "منطقه فریز" : "قابل بازبرنامه‌ریزی"}{op.blocked_reason_codes.length ? ` · مسدود: ${op.blocked_reason_codes.map((c) => BLOCKED_REASON[c] ?? c).join("، ")}` : ""}</dd></div>
    </dl>
  );
}

function AllocDetail({ a }: { a: ResourceAllocation }) {
  return (
    <dl className="meta meta--rows opdetail" data-testid="alloc-detail" aria-live="polite">
      <div><dt>اجرای سناریو</dt><dd>تعهد نمی‌سازد</dd></div>
      <div><dt>عملیات</dt><dd><bdi dir="ltr">{a.seq_label}</bdi> · سریال <SerialRef id={a.serial_id} /></dd></div>
      <div><dt>بار استاندارد</dt><dd>{a.person_min !== null ? `${toFaDigits(a.person_min)} نفر-دقیقه` : "—"} · {a.machine_min !== null ? `${toFaDigits(a.machine_min)} ماشین-دقیقه` : "—"}</dd></div>
      <div><dt>منبع زمان</dt><dd>{a.time_source === "PUBLISHED_STANDARD" ? "استاندارد منتشرشده" : "برآورد برنامه‌ریزی (فقط سناریو)"}</dd></div>
    </dl>
  );
}

// ------------------------------------------------------------------------------------------- FastTrack
/** The catalogue's rule panel: how replanning and FastTrack behave (the FastTrack approval stays closed: DEC-014). */
function ReplanningRules() {
  return (
    <section className="panel" aria-labelledby="rules-title" data-fid="replanning-rules" data-testid="replanning-rules">
      <div className="panel__head panel__head--wrap"><h2 id="rules-title">قواعد Replanning و Fast Track</h2></div>
      <ul className="bullets bullets--tight">
        <li className="bullet"><strong>تغییر صف مرحله‌ای</strong><p>مسیر سریع فقط با قاعده مصوب اولویت می‌گیرد؛ تأیید آن تا تعیین سقف و دوره فریز (بخش باز DEC-014) بسته است.</p></li>
        <li className="bullet"><strong>حفظ کار انجام‌شده</strong><p>برنامه متعهد ویرایش نمی‌شود؛ هر تغییر یک سناریوی ترمیم و نسخه جدید است.</p></li>
        <li className="bullet"><strong>محافظت از کارهای عادی</strong><p>اثر هر مسیر سریع بر سفارش‌های دیگر پیش از تصمیم نمایش داده می‌شود.</p></li>
      </ul>
    </section>
  );
}

function FastTrackPanel() {
  const { can, me } = useAuth();
  const act = useAction();
  const [open, setOpen] = useState(false);
  const [dlg, setDlg] = useState<{ id: string; v: number; kind: "reject" | "withdraw" } | null>(null);
  const q = useQuery({
    queryKey: [...K5.schedule, "fasttrack"],
    queryFn: async ({ signal }) => (await get5("/planning/fasttrack-requests", g5.fasttrackPage, { page_size: 10 }, signal)).data,
  });
  return (
    <section className="panel" aria-labelledby="ft-title" data-testid="fasttrack-panel">
      <div className="panel__head panel__head--wrap">
        <h2 id="ft-title">درخواست‌های مسیر سریع (Fast Track)</h2>
        {can(PERM5.fasttrackRequest) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen(true); }} data-testid="ft-new">درخواست مسیر سریع</button> : null}
      </div>
      <p className="notice notice--blocked" data-testid="ft-closed"><strong>سقف و دوره فریز تعیین نشده (بخش باز DEC-014).</strong> {CLOSED5.fasttrackApprove.reason}</p>
      <DataView query={q} loading="در حال دریافت درخواست‌های مسیر سریع…" errorTitle="درخواست‌های مسیر سریع دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "درخواست مسیر سریعی ثبت نشده است." }}>
        {(d) => (
          <ul className="ftlist" data-testid="ft-list">
            {d.items.map((f) => (
              <li key={f.fasttrack_request_id} className="ftlist__item" data-testid="ft-row">
                <div>
                  <strong>سریال <SerialRef id={f.serial_id} /></strong> <StatusChip {...toneLabel(FT_STATUS, f.status)} />
                  <p className="field__hint">{f.reason}</p>
                </div>
                {f.status === "REQUESTED" ? (
                  <div className="actions">
                    <DisabledAction label="تأیید مسیر سریع" reason={CLOSED5.fasttrackApprove.reason} testId="ft-approve" />
                    {can(PERM5.fasttrackApprove) && f.requested_by !== me?.user.user_id ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ id: f.fasttrack_request_id, v: f.row_version, kind: "reject" }); }}>رد</button> : null}
                    {can(PERM5.fasttrackRequest) && f.requested_by === me?.user.user_id ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ id: f.fasttrack_request_id, v: f.row_version, kind: "withdraw" }); }} data-testid="ft-withdraw">انصراف</button> : null}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      <ActionError error={act.error} />
      {open ? <FastTrackDialog onClose={() => { setOpen(false); }} /> : null}
      {dlg ? (
        <ReasonDialog
          title={dlg.kind === "reject" ? "رد درخواست مسیر سریع" : "انصراف از درخواست مسیر سریع"}
          submitLabel={dlg.kind === "reject" ? "رد" : "انصراف از درخواست"}
          danger
          action={act}
          onClose={() => { setDlg(null); act.reset(); }}
          onSubmit={async (reason) => (await act.run((key) => send5(`/planning/fasttrack-requests/${dlg.id}/${dlg.kind}`, g5.fasttrack, { reason }, key, dlg.v), [K5.schedule, K5.tower])) !== undefined}
        />
      ) : null}
    </section>
  );
}

function FastTrackDialog({ onClose }: { onClose: () => void }) {
  const act = useAction();
  const [serial, setSerial] = useState("");
  const [reason, setReason] = useState("");
  const demands = useQuery({
    queryKey: [...K5.programs, "demands", "all"],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/planning/demands", g5.demandPage, p, signal)).data, 5),
  });
  const serials = (demands.data?.items ?? []).filter((d) => d.serial_id !== null);
  return (
    <Dialog title="درخواست مسیر سریع (Fast Track)" onClose={onClose} testId="ft-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5("/planning/fasttrack-requests", g5.fasttrack, { serial_id: serial, reason: reason.trim() }, key), [K5.schedule, K5.tower]).then((f) => { if (f) onClose(); });
        }}
      >
        <p className="lead">درخواست ثبت و ممیزی می‌شود؛ تأیید آن تا تعیین سقف و دوره فریز (بخش باز DEC-014) بسته است و اولویتی تغییر نمی‌کند.</p>
        <Field label="سریال">
          {(id) => (
            <select id={id} className="input" value={serial} onChange={(e) => { setSerial(e.target.value); }} required data-testid="ft-serial">
              <option value="">انتخاب سریال</option>
              {serials.map((d) => <option key={d.order_line_id} value={d.serial_id ?? ""}>{(d.serial_id ?? "").slice(0, 8)} · {toFaDigits(d.quantity)}{d.requested_due_date ? ` · موعد ${formatJalaliDate(d.requested_due_date)}` : ""}</option>)}
            </select>
          )}
        </Field>
        <Field label="دلیل (در ممیزی ثبت می‌شود)">
          {(id) => <textarea id={id} className="input" rows={3} value={reason} minLength={3} maxLength={500} onChange={(e) => { setReason(e.target.value); }} required data-testid="ft-reason" />}
        </Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!serial || reason.trim().length < 3 || act.pending} data-testid="ft-submit">ثبت درخواست</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

export function RepairDialog({ versionId, version, onClose }: { versionId: string; version: number; onClose: () => void }) {
  const act = useAction();
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const ok = /^[A-Z][A-Z0-9_-]{1,31}$/.test(code) && title.trim() !== "";
  return (
    <Dialog title="اجرای تحلیل بازبرنامه‌ریزی (سناریوی ترمیم)" onClose={onClose} testId="repair-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5(`/planning/schedule-versions/${versionId}/repair`, g5.scenario, { trigger_kind: "MANUAL", code, title_fa: title.trim() }, key, version), [K5.scenarios]).then((s) => { if (s) { onClose(); navigate(`/planning/scenarios/${s.data.scenario_id}`); } });
        }}
      >
        <p className="lead">یک سناریوی ترمیم (REPAIR) روی برنامه متعهد فعلی ساخته می‌شود؛ برنامه متعهد تا اجرای تأییدشده و اعمال آن تغییر نمی‌کند.</p>
        <Field label="کد سناریو">
          {(id) => <input id={id} className="input" dir="ltr" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} required data-testid="repair-code" />}
        </Field>
        <Field label="عنوان">
          {(id) => <input id={id} className="input" value={title} maxLength={200} onChange={(e) => { setTitle(e.target.value); }} required data-testid="repair-title" />}
        </Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="repair-submit">ساخت سناریوی ترمیم</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

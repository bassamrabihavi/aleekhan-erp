// Page 3 «اتاق کنترل برنامه‌ریزی» (MOCK_UI_BINDING §10.1): one read of getPlanningControlTower (active serials,
// commitment counts, line load in person-minutes, bottlenecks of the committed run, pending decisions) plus the
// committed operation schedule (Gantt), the at-risk commitments and open machine downtimes. Every value is read from
// the API; «تحقق برنامه» (PHASE_07), material shortages (PHASE_06) and layout editing (PHASE_11) are shown as
// «در دست ساخت». No SWU figure (DEC-012 open); unknown capacity is stated, never 0.
import { useQueries, useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useState } from "react";

import { g, get, PERM } from "../api/phase02";
import { CLOSED5, g5, get5, K5, PERM5, type Commitment, type ControlTower, type OperationRow } from "../api/phase05";
import { useAuth } from "../auth/context";
import { DataView, ForbiddenState } from "../components/DataView";
import { DisabledAction, LATER_TEXT, PageHead } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, jalaliInputToIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { COMMIT_STATUS, decShare, decSum, DECISION_KIND, faDec, minutesText, pctText, RESOURCE_KIND, tehranDayStartIso, tehranIsoDate } from "../lib/labels05";
import { useCustomerNames } from "../lib/queries02";
import { fetchAllOptions } from "../lib/paging";
import { navigate } from "../lib/router";
import { lineName, useLines } from "../lib/queries05";
import { FirmnessChip, Gantt, GanttLegend, UnverifiedChips, type GanttBar, type GanttLane } from "./phase05Shared";
import { RepairDialog } from "./SchedulePage";

const DAY = 86_400_000;
const PERIODS = [
  { id: 1, label: "روزانه" },
  { id: 7, label: "هفتگی" },
  { id: 30, label: "ماهانه" },
] as const;

export function PlanningTowerPage() {
  const { can } = useAuth();
  if (!can(PERM5.scheduleRead)) {
    return (
      <div className="page" data-testid="page-tower">
        <PageHead page="برنامه‌ریزی و کنترل · صفحه ۳" title="اتاق کنترل برنامه‌ریزی" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page tower" data-testid="tower-page">
      <TowerBody />
    </div>
  );
}

function TowerBody() {
  const { can } = useAuth();
  const lines = useLines();
  const customers = useCustomerNames();
  const tower = useQuery({
    queryKey: [...K5.tower],
    queryFn: async ({ signal }) => (await get5("/planning/control-tower", g5.tower, undefined, signal)).data,
  });
  const versions = useQuery({
    queryKey: [...K5.schedule, "versions"],
    queryFn: async ({ signal }) => (await get5("/planning/schedule-versions", g5.schedulePage, { status: "COMMITTED", page_size: 1 }, signal)).data,
  });
  const committed = versions.data?.items[0] ?? null;
  const [period, setPeriod] = useState<1 | 7 | 30>(1);
  const [dateText, setDateText] = useState("");
  const [customer, setCustomer] = useState("");
  const [line, setLine] = useState("");
  const [status, setStatus] = useState("");
  const [ganttFilter, setGanttFilter] = useState<"all" | "risk">("all");
  const [repair, setRepair] = useState(false);
  const [now] = useState(() => Date.now());
  // window start: the typed date, else today when it is inside the committed horizon, else the horizon start
  const today = tehranIsoDate(now);
  const inHorizon = committed ? Date.parse(tehranDayStartIso(today)) < Date.parse(committed.horizon_to) && now >= Date.parse(committed.horizon_from) : true;
  const typed = dateText ? jalaliInputToIso(dateText) : null;
  const startIso = typed ?? (committed && !inHorizon ? tehranIsoDate(Date.parse(committed.horizon_from)) : today);
  const from = Date.parse(tehranDayStartIso(startIso));
  const to = from + period * DAY;
  const fromUtc = new Date(from).toISOString().replace(/\.\d{3}Z$/, "Z");
  const toUtc = new Date(to).toISOString().replace(/\.\d{3}Z$/, "Z");
  const ops = useQuery({
    queryKey: [...K5.schedule, "ops", fromUtc, toUtc],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/planning/operation-schedule", g5.opPage, { ...p, from: fromUtc, to: toUtc }, signal)).data, 10),
  });
  const risky = useQuery({
    queryKey: [...K5.schedule, "commitments", "risk"],
    queryFn: async ({ signal }) => {
      const [a, l] = await Promise.all([
        get5("/planning/commitments", g5.commitmentPage, { status: "AT_RISK", page_size: 25 }, signal),
        get5("/planning/commitments", g5.commitmentPage, { status: "LATE", page_size: 25 }, signal),
      ]);
      return [...l.data.items, ...a.data.items];
    },
  });
  // customer filter: the customer's orders -> order lines (planning demands) -> operations / commitments
  const custOrders = useQuery({
    queryKey: [...K5.tower, "customer-orders", customer],
    enabled: customer !== "" && can(PERM.orderRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get("/commercial/customer-orders", g.orderPage, { ...p, customer_id: customer }, signal)).data, 5),
  });
  const demands = useQuery({
    queryKey: [...K5.programs, "demands", "all"],
    enabled: customer !== "" && can(PERM5.demandRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/planning/demands", g5.demandPage, p, signal)).data, 5),
  });
  const customerLines: Set<string> | null = (() => {
    if (customer === "") return null;
    const orderIds = new Set((custOrders.data?.items ?? []).map((o) => o.order_id));
    return new Set((demands.data?.items ?? []).filter((d) => orderIds.has(d.order_id)).map((d) => d.order_line_id));
  })();
  const riskSerials = new Set((risky.data ?? []).map((c) => c.serial_id));
  const opRows = (ops.data?.items ?? []).filter((o) => (line === "" || o.line_id === line) && (customerLines === null || customerLines.has(o.order_line_id)) && (ganttFilter === "all" || riskSerials.has(o.serial_id)));
  const riskRows = (risky.data ?? []).filter((c) => (status === "" || c.status === status) && (customerLines === null || customerLines.has(c.order_line_id)));
  const mayRepair = can(PERM5.scenarioManage);
  return (
    <>
      <div className="towerhead">
        <div className="towerhead__intro" data-fid="page-header">
          <h1>اتاق کنترل برنامه‌ریزی</h1>
          <p>نمای یکپارچه سفارش‌ها، ظرفیت، تعهدها و گلوگاه‌های تولید · برنامه‌ریزی و کنترل · صفحه ۳ · همه از برنامه متعهد و داده ثبت‌شده</p>
        </div>
        <div className="towerhead__actions" data-fid="header-actions">
          <DisabledAction label="ویرایش چیدمان" reason={CLOSED5.layoutEdit.reason} testId="layout-edit" />
          <button type="button" className="btn btn--outline btn--compact" onClick={() => { navigate("/planning/scenarios"); }} data-testid="tower-scenario">اجرای سناریو</button>
          {!mayRepair ? (
            <DisabledAction primary label="بازبرنامه‌ریزی" reason="ساخت سناریوی ترمیم نقش برنامه‌ریز می‌خواهد." testId="tower-repair" />
          ) : !committed ? (
            <DisabledAction primary label="بازبرنامه‌ریزی" reason="هنوز برنامه متعهدی وجود ندارد." testId="tower-repair" />
          ) : (
            <button type="button" className="btn btn--primary btn--compact" onClick={() => { setRepair(true); }} data-testid="tower-repair">بازبرنامه‌ریزی</button>
          )}
        </div>
      </div>
      <section className="filters5" aria-label="بازه و فیلترها" data-fid="filters" data-testid="tower-filters">
        <div className="seg5" role="group" aria-label="بازه نمایش">
          {PERIODS.map((p) => (
            <button key={p.id} type="button" className={p.id === period ? "is-on" : undefined} aria-pressed={p.id === period} onClick={() => { setPeriod(p.id); }} data-testid={`period-${String(p.id)}`}>{p.label}</button>
          ))}
        </div>
        <div className="filter5">
          <label htmlFor="tw-date">تاریخ</label>
          <input id="tw-date" className="input" dir="ltr" inputMode="numeric" placeholder={formatJalaliDate(startIso)} value={dateText} onChange={(e) => { setDateText(e.target.value); }} aria-describedby="tw-date-hint" data-testid="tower-date" />
          <span id="tw-date-hint" className="sr-only">تاریخ شمسی سال/ماه/روز؛ خالی یعنی امروز یا شروع افق برنامه متعهد</span>
        </div>
        <div className="filter5">
          <label htmlFor="tw-customer">مشتری</label>
          <select id="tw-customer" className="input" value={customer} disabled={!can(PERM.customerRead) || !can(PERM.orderRead)} title={!can(PERM.customerRead) || !can(PERM.orderRead) ? "فیلتر مشتری مجوز دیدن مشتری و سفارش می‌خواهد." : undefined} onChange={(e) => { setCustomer(e.target.value); }} data-testid="tower-customer">
            <option value="">همه مشتریان</option>
            {[...customers.values()].map((c) => <option key={c.customer_id} value={c.customer_id}>{c.display_name_fa}</option>)}
          </select>
        </div>
        <div className="filter5">
          <label htmlFor="tw-line">خط تولید</label>
          <select id="tw-line" className="input" value={line} onChange={(e) => { setLine(e.target.value); }} data-testid="tower-line">
            <option value="">همه خطوط</option>
            {(lines.data?.items ?? []).map((l) => <option key={l.line_id} value={l.line_id}>{l.title_fa}</option>)}
          </select>
        </div>
        <div className="filter5">
          <label htmlFor="tw-status">وضعیت</label>
          <select id="tw-status" className="input" value={status} onChange={(e) => { setStatus(e.target.value); }} data-testid="tower-status">
            <option value="">همه وضعیت‌ها</option>
            <option value="AT_RISK">در معرض ریسک</option>
            <option value="LATE">دیرکرد</option>
          </select>
        </div>
      </section>
      <TowerKpis tower={tower} />
      <div className="workgrid5">
        <div className="mainstack5">
          <section className="card5" aria-labelledby="tw-gantt" data-fid="gantt" data-testid="tower-gantt">
            <div className="card5__head">
              <div>
                <h2 id="tw-gantt">برنامه زمان‌بندی خطوط و ایستگاه‌ها</h2>
                <small>{committed ? `برنامه متعهد · نسخه ${toFaDigits(committed.version_no)} · ${formatJalaliDate(startIso)} · ${toFaDigits(period)} روز` : "برنامه متعهدی ثبت نشده است"}</small>
              </div>
              <div className="chips5" role="group" aria-label="فیلتر Gantt">
                <button type="button" className={ganttFilter === "all" ? "chipbtn5 is-on" : "chipbtn5"} aria-pressed={ganttFilter === "all"} onClick={() => { setGanttFilter("all"); }}>همه</button>
                <button type="button" className="chipbtn5" disabled title="اجرای واقعی عملیات در فاز ۷ ثبت می‌شود.">در حال اجرا</button>
                <button type="button" className={ganttFilter === "risk" ? "chipbtn5 is-on" : "chipbtn5"} aria-pressed={ganttFilter === "risk"} onClick={() => { setGanttFilter("risk"); }} data-testid="gantt-risk">ریسک‌دار</button>
              </div>
            </div>
            <DataView query={ops} loading="در حال دریافت برنامه متعهد…" errorTitle="برنامه زمان‌بندی دریافت نشد" isEmpty={() => opRows.length === 0} empty={{ title: committed ? "در این بازه و فیلتر عملیاتی در برنامه متعهد نیست." : "هنوز برنامه متعهدی اعمال نشده است.", hint: committed ? "بازه یا تاریخ را تغییر دهید." : "یک سناریوی نامزد تعهد را در صفحه ۳۲ اجرا، تأیید و اعمال کنید." }}>
              {() => <TowerGantt rows={opRows} lines={lines.data?.items} from={from} to={to} />}
            </DataView>
            <GanttLegend
              items={[
                { tone: "later", label: "اجرای واقعی (فاز ۷)" },
                { tone: "plan", label: "برنامه" },
                { tone: "later", label: "انحراف (فاز ۷)" },
                { tone: "blocked", label: "مسدود به علت کسری یا محدودیت" },
              ]}
            />
          </section>
          <div className="twopanels5">
            <LineLoad tower={tower} lines={lines.data?.items} />
            <Bottlenecks tower={tower} />
          </div>
          <section className="card5" aria-labelledby="tw-risk" data-fid="risk-serials" data-testid="tower-risk">
            <div className="card5__head">
              <div>
                <h2 id="tw-risk">سریال‌های در معرض خطر</h2>
                <small>تعهدهای در معرض ریسک یا دیرکرد برنامه متعهد</small>
              </div>
              <a href="#/planning/schedule" className="linkbtn">مشاهده همه تعهدها</a>
            </div>
            <DataView query={risky} loading="در حال دریافت تعهدها…" errorTitle="تعهدها دریافت نشد">
              {() => <RiskTable rows={riskRows} ops={ops.data?.items ?? []} customers={customers} />}
            </DataView>
          </section>
        </div>
        <aside className="rail5" aria-label="تصمیم‌ها و تعهدها">
          <Decisions tower={tower} />
          <CommitmentSummary tower={tower} />
        </aside>
      </div>
      {repair && committed ? <RepairDialog versionId={committed.schedule_version_id} version={committed.row_version} onClose={() => { setRepair(false); }} /> : null}
    </>
  );
}

type TowerQ = UseQueryResult<ControlTower>;

function TowerKpis({ tower }: { tower: TowerQ }) {
  const t = tower.data;
  const demand = t ? decSum(t.line_load.map((l) => l.demand_person_min)) : null;
  const avail = t ? decSum(t.line_load.map((l) => l.available_person_min)) : null;
  const wait = tower.isPending ? "…" : "—";
  return (
    <section className="kpis5" aria-label="شاخص‌های اتاق کنترل" data-fid="kpis" data-testid="tower-kpis">
      <article className="card5 kpi5" data-fid-item data-testid="kpi-serials">
        <div className="kpi5__head">سریال‌های فعال <span className="kpi5__sym" aria-hidden="true">▣</span></div>
        <div className="kpi5__val">{t ? toFaDigits(t.active_serial_count) : wait}</div>
        <div className="kpi5__foot">سریال‌های آزادشده برای برنامه‌ریزی</div>
      </article>
      <article className="card5 kpi5" data-fid-item data-testid="kpi-load">
        <div className="kpi5__head">بار برنامه از امروز تا پایان افق <span className="kpi5__sym" aria-hidden="true">◴</span></div>
        <div className="kpi5__val">{t ? (t.line_load.length === 0 ? "—" : faDec(demand) ?? "نامشخص") : wait}</div>
        <div className="kpi5__foot">{t ? (t.line_load.length === 0 ? "برنامه متعهدی نیست" : `نفر-دقیقه · ظرفیت: ${minutesText(avail, "person")}`) : "نفر-دقیقه (نه SWU)"}</div>
      </article>
      <article className="card5 kpi5 kpi5--later" data-fid-item data-testid="later-kpi">
        <div className="kpi5__head">تحقق برنامه امروز <span className="kpi5__sym" aria-hidden="true">↗</span></div>
        <div className="kpi5__val kpi5__val--later">{LATER_TEXT}</div>
        <div className="kpi5__foot">فاز مالک: <bdi dir="ltr">PHASE_07</bdi></div>
      </article>
      <article className="card5 kpi5" data-fid-item data-testid="kpi-risk">
        <div className="kpi5__head">تعهدهای در خطر <span className="kpi5__sym" aria-hidden="true">⚠</span></div>
        <div className="kpi5__val kpi5__val--bad">{t ? toFaDigits(t.commitment_counts.at_risk + t.commitment_counts.late) : wait}</div>
        <div className="kpi5__foot">{t ? `${toFaDigits(t.commitment_counts.late)} مورد دیرکرد` : "در معرض ریسک یا دیرکرد"}</div>
      </article>
      <article className="card5 kpi5 kpi5--later" data-fid-item data-testid="later-kpi">
        <div className="kpi5__head">کسری‌های بحرانی <span className="kpi5__sym" aria-hidden="true">▤</span></div>
        <div className="kpi5__val kpi5__val--later">{LATER_TEXT}</div>
        <div className="kpi5__foot">فاز مالک: <bdi dir="ltr">PHASE_06</bdi></div>
      </article>
    </section>
  );
}

function TowerGantt({ rows, lines, from: day0, to: day1 }: { rows: OperationRow[]; lines: Parameters<typeof lineName>[0]; from: number; to: number }) {
  const [selected, setSelected] = useState<string | null>(null);
  // a one-day window zooms to whole hours around the shown operations (at least 6 hours), inside that day
  const H = 3_600_000;
  let from = day0;
  let to = day1;
  if (day1 - day0 <= 86_400_000 && rows.length > 0) {
    const lo = Math.min(...rows.map((r) => Date.parse(r.start_at)));
    const hi = Math.max(...rows.map((r) => Date.parse(r.end_at)));
    from = Math.max(day0, day0 + Math.floor((lo - day0) / H) * H);
    to = Math.min(day1, Math.max(from + 6 * H, day0 + Math.ceil((hi - day0) / H) * H));
  }
  const serials = [...new Set(rows.map((r) => r.serial_id))].slice(0, 12);
  const lanes: GanttLane[] = serials.map((s) => {
    const first = rows.find((r) => r.serial_id === s);
    const lane: GanttLane = { key: s, label: `سریال ${s.slice(0, 8)}` };
    if (first) lane.sub = `${lineName(lines, first.line_id)} · ${first.title_fa}`;
    return lane;
  });
  const bars: GanttBar[] = rows
    .filter((r) => serials.includes(r.serial_id))
    .map((r) => ({
      id: r.operation_instance_id,
      lane: r.serial_id,
      start: Date.parse(r.start_at),
      end: Date.parse(r.end_at),
      label: r.seq_label,
      describe: `سریال ${r.serial_id.slice(0, 8)} · ${r.seq_label} ${r.title_fa} · ${formatJalaliDateTime(r.start_at)} تا ${formatJalaliDateTime(r.end_at)}${r.blocked_reason_codes.length ? " · مسدود" : ""}${r.frozen ? " · منطقه فریز" : ""}`,
      tone: r.blocked_reason_codes.length ? "blocked" : r.frozen ? "frozen" : r.priority_mode === "FAST_TRACK" ? "fast" : "plan",
    }));
  const more = new Set(rows.map((r) => r.serial_id)).size - serials.length;
  return (
    <>
      <Gantt lanes={lanes} bars={bars} from={from} to={to} label="برنامه متعهد سریال‌ها" testId="tower-gantt-chart" laneHead="سریال / خط" selected={selected} onSelect={setSelected} />
      {more > 0 ? <p className="field__hint">{toFaDigits(more)} سریال دیگر در این بازه — نمای کامل در صفحه ۳۱.</p> : null}
    </>
  );
}

/** The lines the card has room for on every width; the button in its head names the others and opens them (REV-1058). */
const LOAD_ROWS = 4;

export function LineLoad({ tower, lines }: { tower: TowerQ; lines: Parameters<typeof lineName>[0] }) {
  const [all, setAll] = useState(false);
  // with more lines than rows the fullest come first, and planned work without a known capacity before them
  const load = (l: ControlTower["line_load"][number]) => decShare(l.demand_person_min, l.available_person_min) ?? (Number(l.demand_person_min) > 0 ? Number.POSITIVE_INFINITY : -1);
  const every = tower.data?.line_load ?? [];
  const more = every.length - LOAD_ROWS;
  const rows = all || more <= 0 ? every : [...every].sort((a, b) => (load(a) === load(b) ? 0 : load(b) - load(a))).slice(0, LOAD_ROWS);
  return (
    <section className="card5" aria-labelledby="tw-load" data-fid="line-load" data-testid="line-load">
      <div className={more > 0 ? "card5__head card5__head--more" : "card5__head"}>
        <h2 id="tw-load">بار و ظرفیت خطوط</h2>
        {more > 0 ? (
          <button type="button" className="btn btn--link btn--small caplist5__more" aria-expanded={all} onClick={() => { setAll((x) => !x); }} data-testid="line-load-more">
            {all ? "فقط پربارترین‌ها" : `${toFaDigits(more)} خط دیگر`}
          </button>
        ) : null}
        <small>تقاضا ÷ ظرفیت قابل تخصیص<span className="card5__unit"> (نفر-دقیقه)</span></small>
      </div>
      <DataView query={tower} loading="در حال دریافت بار خطوط…" errorTitle="بار خطوط دریافت نشد" isEmpty={(t) => t.line_load.length === 0} empty={{ title: "برنامه متعهدی برای محاسبه بار نیست." }}>
        {() => (
          <ul className="caplist5">
            {rows.map((l) => {
              const share = decShare(l.demand_person_min, l.available_person_min);
              const pct = share === null ? null : Math.round(share * 100);
              const tone = share === null ? "unknown" : share > 1 ? "over" : share > 0.9 ? "caution" : "good";
              return (
                <li key={l.line_id} className="caprow5" data-testid="line-load-row">
                  <strong>{lineName(lines, l.line_id)}</strong>
                  <span className="track5" role="img" aria-label={share === null ? "ظرفیت نامشخص" : `بار ${toFaDigits(pct ?? 0)}٪ ظرفیت`}>
                    <span className={`track5__fill track5__fill--${tone}`} style={{ width: `${share === null ? 0 : Math.min(100, Math.max(0, share * 100))}%` }} />
                  </span>
                  <span className="caprow5__count" title={`${minutesText(l.demand_person_min, "person")} از ${minutesText(l.available_person_min, "person")}`}>{share === null ? "نامشخص" : pctText(share)}</span>
                  <span className="sr-only">{minutesText(l.demand_person_min, "person")} از {minutesText(l.available_person_min, "person")}</span>
                </li>
              );
            })}
          </ul>
        )}
      </DataView>
    </section>
  );
}

function Bottlenecks({ tower }: { tower: TowerQ }) {
  const { can } = useAuth();
  const machines = useQuery({
    queryKey: [...K5.machines, "list"],
    enabled: can(PERM5.machineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, p, signal)).data, 5),
  });
  const downs = useQuery({
    queryKey: [...K5.machines, "downtimes"],
    enabled: can(PERM5.machineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/maintenance/downtimes", g5.downtimePage, { ...p, status: "OPEN" }, signal)).data, 5),
  });
  const [now] = useState(() => Date.now());
  const code = (id: string) => machines.data?.items.find((m) => m.machine_id === id)?.code;
  const active = (downs.data?.items ?? []).filter((d) => Date.parse(d.start_at) <= now);
  return (
    <section className="card5" aria-labelledby="tw-bn" data-fid="bottlenecks" data-testid="bottlenecks">
      <div className="card5__head">
        <h2 id="tw-bn">گلوگاه‌ها و محدودیت‌ها</h2>
        <a href="#/maintenance/machines" className="linkbtn">همه موارد</a>
      </div>
      <DataView query={tower} loading="در حال دریافت گلوگاه‌ها…" errorTitle="گلوگاه‌ها دریافت نشد">
        {(t) => (
          <ul className="alerts5">
            {active.slice(0, 1).map((d) => (
              <li key={d.downtime_id} className="alert5" data-testid="bottleneck-downtime">
                <span className="alert5__mark alert5__mark--red" aria-hidden="true">!</span>
                <span className="alert5__text"><strong><bdi dir="ltr">{code(d.machine_id) ?? d.machine_id.slice(0, 8)}</bdi> · توقف باز</strong><span>{d.reason_text} · {d.estimated_recovery_at ? `بازگشت (برآورد) ${formatJalaliDateTime(d.estimated_recovery_at)}` : "بدون برآورد بازگشت"}</span></span>
              </li>
            ))}
            {t.bottlenecks.slice(0, active.length > 0 ? 1 : 2).map((b) => {
              const share = decShare(b.load_minutes, b.available_minutes);
              return (
                <li key={`${b.resource_kind}-${b.resource_id}`} className="alert5" data-testid="bottleneck-row">
                  <span className="alert5__mark" aria-hidden="true">!</span>
                  <span className="alert5__text">
                    <strong>{RESOURCE_KIND[b.resource_kind] ?? b.resource_kind} {b.resource_kind === "MACHINE" ? <bdi dir="ltr">{code(b.resource_id) ?? b.resource_id.slice(0, 8)}</bdi> : <bdi dir="ltr">{b.resource_id.slice(0, 8)}</bdi>} · بار {share === null ? "نامشخص" : pctText(share)}</strong>
                    <span>{minutesText(b.load_minutes, b.resource_kind === "MACHINE" ? "machine" : "person")} از {minutesText(b.available_minutes, b.resource_kind === "MACHINE" ? "machine" : "person")}</span>
                  </span>
                </li>
              );
            })}
            <li className="alert5 alert5--later">
              <span className="alert5__mark" aria-hidden="true">!</span>
              <span className="alert5__text"><strong>کسری مواد</strong><span>{LATER_TEXT} (فاز ۶)</span></span>
            </li>
            {t.bottlenecks.length === 0 && active.length === 0 ? <li className="field__hint">در برنامه متعهد گلوگاه یا توقف بازی ثبت نشده است.</li> : null}
          </ul>
        )}
      </DataView>
    </section>
  );
}

function RiskTable({ rows, ops, customers }: { rows: Commitment[]; ops: OperationRow[]; customers: ReturnType<typeof useCustomerNames> }) {
  const { can } = useAuth();
  const shown = rows.slice(0, 8);
  const serials = useQueries({
    queries: shown.map((c) => ({
      queryKey: ["p2", "serials", "one", c.serial_id],
      enabled: can(PERM.serialRead),
      queryFn: async ({ signal }: { signal: AbortSignal }) => (await get(`/identity/serials/${c.serial_id}`, g.serial, undefined, signal)).data,
      staleTime: 60_000,
    })),
  });
  const [now] = useState(() => Date.now());
  return (
    <TableWrap phoneScroll>
      <table className="table table--plain risk5" data-testid="risk-table">
        <thead><tr><th scope="col">سریال</th><th scope="col">مشتری</th><th scope="col">محصول / استایل</th><th scope="col">مرحله</th><th scope="col">تعهد</th><th scope="col">پیش‌بینی</th><th scope="col">ریسک</th><th scope="col">عملیات</th></tr></thead>
        <tbody>
          {shown.length === 0 ? (
            <tr><td colSpan={8} className="table__empty">تعهدی در معرض ریسک یا دیرکرد نیست. (آستانه «در معرض ریسک» هنوز مصوب نیست؛ فعلاً فقط دیرکرد علامت می‌خورد.)</td></tr>
          ) : (
            shown.map((c, i) => {
              const s = serials[i]?.data;
              const mine = ops.filter((o) => o.serial_id === c.serial_id).sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at));
              const next = mine.find((o) => Date.parse(o.end_at) > now) ?? mine[0];
              const last = mine[mine.length - 1];
              return (
                <tr key={c.commitment_id} data-testid="risk-row">
                  <td><a href={`#/serials/${c.serial_id}`} className="code-id" dir="ltr">{s?.serial_number ?? c.serial_id.slice(0, 8)}</a></td>
                  <td>{s ? (customers.get(s.customer_id)?.display_name_fa ?? "—") : "—"}</td>
                  <td dir="auto">{s?.product_code ?? "—"}</td>
                  <td>{next ? `${next.seq_label} ${next.title_fa} (برنامه)` : "خارج از بازه نمایش"}</td>
                  <td>{formatJalaliDate(c.committed_date)} <FirmnessChip firmness={c.firmness} /></td>
                  <td>{last ? formatJalaliDateTime(last.end_at) : "خارج از بازه نمایش"}</td>
                  <td><StatusChip {...toneLabel(COMMIT_STATUS, c.status)} /> <UnverifiedChips items={c.unverified_constraints} /></td>
                  <td><a href="#/planning/schedule" className="linkbtn">بررسی</a></td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </TableWrap>
  );
}

function Decisions({ tower }: { tower: TowerQ }) {
  const items = tower.data?.decisions_pending ?? [];
  return (
    <section className="card5 railcard5" aria-labelledby="tw-dec" data-fid="decisions" data-testid="tower-decisions">
      <div className="card5__head">
        <h2 id="tw-dec">تصمیم‌های لازم</h2>
        <span className="pill5 pill5--bad">{tower.data ? `${toFaDigits(items.length)} مورد` : "…"}</span>
      </div>
      <DataView query={tower} loading="در حال دریافت تصمیم‌ها…" errorTitle="تصمیم‌ها دریافت نشد">
        {() => (
          <>
            {items.length === 0 ? <p className="field__hint">تصمیم در انتظاری نیست.</p> : null}
            <ul className="decisions5">
              {items.slice(0, 3).map((d) => {
                const k = DECISION_KIND[d.kind] ?? { title: d.kind, href: "#/work", action: "بررسی" };
                return (
                  <li key={`${d.kind}-${d.ref_id}`} className={d.kind === "FAST_TRACK" ? "decision5 decision5--critical" : "decision5"} data-testid="decision-item">
                    <div className="decision5__label"><strong>{k.title}</strong><span className="pill5">از {formatJalaliDate(d.since.slice(0, 10))}</span></div>
                    <p>مرجع <bdi dir="ltr">{d.ref_id.slice(0, 8)}</bdi>{d.kind === "FAST_TRACK" ? ` — تأیید مسیر سریع بسته است (${CLOSED5.fasttrackApprove.decision}).` : ""}</p>
                    <a href={k.href} className="btn btn--outline btn--small">{k.action}</a>
                  </li>
                );
              })}
            </ul>
            <p className="railfoot5">{items.length > 3 ? `${toFaDigits(items.length - 3)} تصمیم دیگر در کارها و تأییدها. ` : ""}تصمیم‌ها بدون تأیید برنامه‌ریزی اعمال نمی‌شوند. کسری مواد: فاز ۶.</p>
          </>
        )}
      </DataView>
    </section>
  );
}

function CommitmentSummary({ tower }: { tower: TowerQ }) {
  const c = tower.data?.commitment_counts;
  const total = c ? c.on_track + c.at_risk + c.late : null;
  return (
    <section className="card5" aria-labelledby="tw-com" data-fid="commitments" data-testid="tower-commitments">
      <div className="card5__head">
        <h2 id="tw-com">وضعیت تعهدها</h2>
        {tower.data ? <small>به‌روز تا {formatJalaliDateTime(tower.data.as_of)}</small> : null}
      </div>
      <DataView query={tower} loading="در حال دریافت تعهدها…" errorTitle="وضعیت تعهدها دریافت نشد">
        {() => (
          <>
            <dl className="sumlist5">
              <div className="sumrow5"><dt>تعهدهای جاری این برنامه</dt><dd data-testid="sum-total">{total === null ? "—" : toFaDigits(total)}</dd></div>
              <div className="sumrow5"><dt>طبق برنامه</dt><dd className="sumrow5--good">{c ? toFaDigits(c.on_track) : "—"}</dd></div>
              <div className="sumrow5"><dt>در معرض ریسک</dt><dd className="sumrow5--warn">{c ? toFaDigits(c.at_risk) : "—"}</dd></div>
              <div className="sumrow5"><dt>دیرکرد قطعی</dt><dd className="sumrow5--bad">{c ? toFaDigits(c.late) : "—"}</dd></div>
              <div className="sumrow5"><dt>موقت (TENTATIVE)</dt><dd data-testid="sum-tentative">{c ? toFaDigits(c.tentative) : "—"}</dd></div>
            </dl>
            <p className="railnote5">تا تصویب قواعد تعهد قطعی (DEC-013) همه تعهدها موقت‌اند؛ وضعیت از برنامه متعهد و رویدادهای ثبت‌شده خوانده می‌شود.</p>
          </>
        )}
      </DataView>
    </section>
  );
}

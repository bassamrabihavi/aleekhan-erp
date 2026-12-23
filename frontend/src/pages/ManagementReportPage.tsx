// Page 35 «گزارش‌ها و داشبورد مدیریتی» (PHASE_10_DISCOVERY §9): only what exists. A figure is shown only for a metric
// with a PUBLISHED definition and a stored value, with its state, coverage, sources and calculation time, and it can
// be followed to its source records. No metric is approved yet (P10-D7), so the cards and charts of the prototype
// stay without a number; «فروش/وصول» has no source at all and is UNAVAILABLE. Nothing is calculated in the browser.
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g10, get10, K10, PERM10, read10, type MetricRevision, type MetricValue } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, isoToJalali, jalaliMonthLength, toGregorian, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { METRIC_STATE, METRIC_STATUS, OPEN10 } from "../lib/labels10";
import { faNumber } from "../lib/money10";
import { useMetrics } from "../lib/queries10";
import { Section, ToggleBar } from "./phase05Shared";
import { ActionError10, DeniedPage } from "./phase10Shared";

const PAGE = "گزارش‌ها و تحلیل · صفحه ۳۵";
const TITLE = "گزارش‌ها و داشبورد مدیریتی";
const NOT_DEFINED = "تعریف مصوب ندارد";

export type Span = "day" | "week" | "month";
const iso = (d: Date): string => d.toISOString().slice(0, 10);

/** The period of a toggle that contains `day` (Tehran calendar day): the day, the week from Saturday, the Jalali month. */
export function periodOf(span: Span, day: string): { from: string; to: string } {
  const d = new Date(`${day}T00:00:00Z`);
  if (span === "day") return { from: day, to: day };
  if (span === "week") {
    const from = new Date(d.getTime() - ((d.getUTCDay() + 1) % 7) * 86_400_000);
    return { from: iso(from), to: iso(new Date(from.getTime() + 6 * 86_400_000)) };
  }
  const j = isoToJalali(day) ?? [1, 1, 1];
  const at = (n: number): string => {
    const [y, m, dd] = toGregorian(j[0], j[1], n);
    return `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
  };
  return { from: at(1), to: at(jalaliMonthLength(j[0], j[1])) };
}

export function ManagementReportPage() {
  const { can } = useAuth();
  if (!can(PERM10.metricRead)) return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به گزارش‌های مدیریتی برای نقش شما تعریف نشده است (analytics.metric.read)." testId="page-report" />;
  return <Report />;
}

const RAILS = ["تحویل به‌موقع", "قبولی QC", "بهره‌گیری منابع"];
const REPORTS: readonly (readonly [string, string])[] = [
  ["مشتری × SWU", "بارکاری و خروجی"],
  ["Style × ضایعات", "رتبه ریسک کیفیت"],
  ["خط × بهره‌وری", "استاندارد در مقابل واقعی"],
  ["ماده × مصرف", "BOM و پرت"],
  ["تعهد × تأخیر", "اصل / اصلاح‌شده"],
  ["قیمت × تیراژ", "هزینه و حاشیه"],
];

function Report() {
  const metrics = useMetrics(true);
  const all = [...(metrics.data?.items ?? [])].sort((a, b) => a.metric_code.localeCompare(b.metric_code) || b.revision_no - a.revision_no);
  const published = all.filter((m) => m.status === "PUBLISHED");
  const [lineage, setLineage] = useState<MetricValue | null>(null);
  const none = "شاخص منتشرشده‌ای نیست";
  return (
    <div className="page p5page p5fit p10fit p10fit--p35" data-testid="page-report">
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="هر عدد با تعریف مصوب، منبع، پوشش و زمان محاسبه؛ بدون آن، عددی نیست."
        actions={
          <>
            <PageInfoButtons
              help={<p>این صفحه فقط مقدار ذخیره‌شده شاخص‌های منتشرشده را نشان می‌دهد. هر مقدار وضعیت (به‌روز، کهنه، بدون داده)، پوشش، منبع و زمان محاسبه دارد و تا رکورد منبع قابل پیگیری است. هنوز شاخصی تصویب نشده است؛ بنابراین کارت‌ها عدد ندارند.</p>}
              owner="مدیریت؛ مالک هر شاخص در تعریف آن نوشته می‌شود"
              sources={[{ label: "مقدار شاخص", detail: "Snapshot محاسبه‌شده در سرور؛ صفحه چیزی محاسبه نمی‌کند" }, { label: "فروش و وصول", detail: "منبع ندارد؛ فایل مالی تعریف نشده است" }]}
            />
            <DisabledAction primary label="ذخیره گزارش انتخابی" reason="ذخیره گزارش عملیات سرور ندارد و تا انتشار اولین شاخص ساخته نمی‌شود." testId="report-save-disabled" />
          </>
        }
      />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های مدیریتی">
        <Kpi label="سریال فعال" value="—" note={NOT_DEFINED} testId="kpi-serials" />
        <Kpi label="تحقق خروجی استاندارد" value="—" note={NOT_DEFINED} testId="kpi-output" />
        <Kpi label="تعهدهای در خطر" value="—" note={NOT_DEFINED} testId="kpi-commitments" />
        <Kpi label="فروش/وصول" value="— در دسترس نیست" note="منبع مالی ندارد (UNAVAILABLE)" tone="critical" testId="kpi-sales" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Trend published={published} loading={metrics.isLoading} failed={metrics.isError} onLineage={setLineage} />
        <Section fid="quality" title="کیفیت / تحویل / منابع" titleId="p35-quality" testId="quality">
          <ul className="p10rails">
            {RAILS.map((r) => <li key={r}><span>{r}</span><span className="p10rails__rail" data-fid-bar aria-hidden="true" /><b>—<span className="sr-only"> {NOT_DEFINED}</span></b></li>)}
          </ul>
          <h3 className="p10part">اعتبار داده</h3>
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>راهکاران / موجودی</strong><p>زمان Snapshot هر منبع کنار مقدار شاخص نوشته می‌شود؛ منبع کهنه، شاخص را «کهنه» می‌کند.</p></li>
            <li className="bullet"><strong>وصول نقدی / فاکتور</strong><p>بدون فایل مالی، ارزش سفارش «وصول واقعی» نامیده نمی‌شود.</p></li>
          </ul>
        </Section>
      </div>
      <div className="grid-half">
        <Section fid="reports" title="گزارش‌های قابل انتخاب" titleId="p35-reports" testId="reports">
          <div className="p10reports">
            {REPORTS.map(([t, s]) => <button key={t} type="button" className="p10report" disabled title={`${none} (${OPEN10.metrics.id})`}><b>{t}</b><small>{s}</small></button>)}
          </div>
          <p className="p10hint" data-testid="reports-why">این گزارش‌ها تا تصویب شاخص‌هایشان باز نمی‌شوند ({OPEN10.metrics.id}).</p>
        </Section>
        <Section fid="definitions" title="شفافیت تعریف شاخص‌ها" titleId="p35-definitions" testId="definitions">
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>SWU</strong><p>دقیقه استاندارد کسب‌شده بر پایه نسخه OPC؛ شمارش خام مبنای رتبه‌بندی نیست.</p></li>
            <li className="bullet"><strong>OTD</strong><p>«کل سفارش» و «وزنی بر پایه تعداد» دو شاخص جدا هستند و هرکدام تعریف خود را دارند.</p></li>
            <li className="bullet"><strong>Drill-down</strong><p>هر عدد تا رکوردهای منبع قابل پیگیری است؛ رکوردهای بیرون از دسترس شما فقط شمرده می‌شوند.</p></li>
          </ul>
        </Section>
      </div>
      <Section title="دیکشنری شاخص‌ها" titleId="p35-dictionary" testId="metric-dictionary">
        <DataView query={metrics} loading="در حال دریافت تعریف شاخص‌ها…" errorTitle="تعریف شاخص‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز شاخصی تعریف نشده است.", hint: `کارفرما هنوز شاخص‌های اول و منبع آن‌ها را تصویب نکرده است (${OPEN10.metrics.id}). پس از تصویب، تعریف، مالک و مقدار هر شاخص همین‌جا می‌آید.` }}>
          {() => (
            <TableWrap>
              <table className="table table--plain" data-testid="metric-table">
                <thead><tr><th scope="col">شاخص</th><th scope="col">نسخه</th><th scope="col">فرمول</th><th scope="col">واحد</th><th scope="col">منبع</th><th scope="col">مالک</th><th scope="col">وضعیت</th></tr></thead>
                <tbody>
                  {all.map((m) => (
                    <tr key={m.id} data-testid="metric-row"><td>{m.name_fa}<small className="cell-sub" dir="ltr">{m.metric_code}</small></td><td>{toFaDigits(m.revision_no)}</td><td>{m.formula_text}</td><td>{m.unit}</td><td><bdi dir="ltr">{m.required_sources.join(", ")}</bdi></td><td>{m.owner_unit}</td><td><StatusChip {...toneLabel(METRIC_STATUS, m.status)} /></td></tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </DataView>
      </Section>
      {lineage ? <LineageDialog value={lineage} onClose={() => { setLineage(null); }} /> : null}
    </div>
  );
}

function Trend({ published, loading, failed, onLineage }: { published: MetricRevision[]; loading: boolean; failed: boolean; onLineage: (v: MetricValue) => void }) {
  const [span, setSpan] = useState<Span>("day");
  const [code, setCode] = useState("");
  const [day, setDay] = useState<string | null>(() => todayTehranIso());
  const m = published.find((x) => x.metric_code === code) ?? published[0] ?? null;
  const period = day ? periodOf(span, day) : null;
  const q = useQuery({
    queryKey: [...K10.metrics, "query", m?.id, period?.from, period?.to],
    enabled: !!m && !!period,
    queryFn: async ({ signal }) => (await read10("/analytics/query", g10.metricValues, { metric_code: m?.metric_code, period_from: period?.from, period_to: period?.to }, signal)).data,
  });
  return (
    <Section fid="trend" title="روند خروجی استاندارد و برنامه" titleId="p35-trend" testId="trend">
      <div className="p10bar">
        <ToggleBar value={span} options={[{ id: "day", label: "روزانه" }, { id: "week", label: "هفتگی" }, { id: "month", label: "ماهانه" }]} onChange={setSpan} label="دوره" testId="report-span" />
        <span className="p10hint">{period ? `${formatJalaliDate(period.from)}${period.to === period.from ? "" : ` تا ${formatJalaliDate(period.to)}`}` : "تاریخ معتبر نیست"}</span>
      </div>
      {m ? (
        <>
          <div className="formgrid formgrid--two">
            <Field label="شاخص">{(id) => <select id={id} className="input" value={m.metric_code} onChange={(e) => { setCode(e.target.value); }} data-testid="metric-select">{published.map((x) => <option key={x.id} value={x.metric_code}>{x.name_fa}</option>)}</select>}</Field>
            <JalaliDateField label="روز درون دوره" value={day} onChange={setDay} testId="metric-day" />
          </div>
          {q.isPending ? <p className="state state--loading" role="status">در حال دریافت مقدار…</p> : q.isError ? <ActionError10 error={q.error} /> : q.data.items.length === 0 ? <p className="state" role="status" data-testid="metric-no-value">برای این دوره مقداری ذخیره نشده است؛ این به معنی صفر نیست.</p> : (
            <ul className="p10values">{q.data.items.map((v) => <Value key={v.snapshot_id} v={v} unit={m.unit} onLineage={onLineage} />)}</ul>
          )}
        </>
      ) : (
        <div className="p10chart p10chart--empty" data-testid="trend-empty" role="status">
          <span className="p10chart__empty">{loading ? "در حال دریافت شاخص‌ها…" : failed ? "شاخص‌ها دریافت نشد؛ عددی نمایش داده نمی‌شود." : <>— هنوز شاخصی منتشر نشده است؛ نموداری از داده نمونه ساخته نمی‌شود.</>}</span>
        </div>
      )}
      <p className="p10legend"><span>برنامه</span><span>عملکرد واقعی</span></p>
    </Section>
  );
}

/** One stored value with everything that says how far it can be trusted. */
export function Value({ v, unit, onLineage }: { v: MetricValue; unit: string; onLineage: (v: MetricValue) => void }) {
  const usable = v.state === "OK" || v.state === "STALE";
  return (
    <li className="p10value" data-testid="metric-value" data-state={v.state}>
      <p className="p10value__head"><StatusChip {...toneLabel(METRIC_STATE, v.state)} testId="metric-state" /> <span>پوشش: {toFaDigits(v.coverage_known)} از {toFaDigits(v.coverage_total)} رکورد</span> <span>محاسبه: {formatJalaliDateTime(v.computed_at)}</span></p>
      {v.state === "STALE" ? <p className="ruleline ruleline--warning ruleline--tight">این مقدار کهنه است؛ یک یا چند منبع پس از محاسبه به‌روز نشده‌اند.</p> : null}
      <ul className="p10value__points">
        {v.points.map((p, i) => <li key={`${p.dimension_values.join("|")}-${String(i)}`}>{p.dimension_values.length > 0 ? <span>{p.dimension_values.join(" · ")}: </span> : null}<strong>{usable && p.value !== null ? faNumber(p.value) : "بدون مقدار"}</strong>{usable && p.value !== null ? ` ${unit}` : ""}</li>)}
      </ul>
      <p className="p10hint">منبع: {v.source_watermarks.length === 0 ? "ثبت نشده" : v.source_watermarks.map((s, i) => <span key={s.source}>{i > 0 ? "، " : ""}<bdi dir="ltr">{s.source}</bdi> ({s.as_of ? formatJalaliDateTime(s.as_of) : "زمان نامعلوم"}{s.stale ? "، کهنه" : ""})</span>)}</p>
      <button type="button" className="btn btn--outline btn--small" onClick={() => { onLineage(v); }} data-testid="metric-lineage">پیگیری تا منبع</button>
    </li>
  );
}

function LineageDialog({ value, onClose }: { value: MetricValue; onClose: () => void }) {
  const q = useInfiniteQuery({
    queryKey: [...K10.metrics, "lineage", value.snapshot_id],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam, signal }) => (await get10(`/analytics/snapshots/${value.snapshot_id}/lineage`, g10.lineage, { cursor: pageParam, page_size: 50 }, signal)).data,
    getNextPageParam: (last) => last.page.next_cursor ?? undefined,
  });
  const rows = q.data?.pages.flatMap((p) => p.rows) ?? [];
  const hidden = q.data?.pages[0]?.hidden_row_count ?? 0;
  return (
    <Dialog title="رکوردهای منبع این مقدار" onClose={onClose} testId="lineage-dialog">
      {q.isPending ? <p className="state state--loading" role="status">در حال دریافت…</p> : q.isError && rows.length === 0 ? <ActionError10 error={q.error} /> : (
        <>
          {hidden > 0 ? <p className="notice notice--warning" role="status" data-testid="lineage-hidden">{toFaDigits(hidden)} رکورد منبع برای نقش شما قابل دیدن نیست.</p> : null}
          <TableWrap>
            <table className="table table--plain">
              <thead><tr><th scope="col">نوع رکورد</th><th scope="col">شناسه</th><th scope="col">سهم در مقدار</th></tr></thead>
              <tbody>
                {rows.map((r) => <tr key={`${r.source_type}:${r.source_id}`} data-testid="lineage-row"><td><bdi dir="ltr">{r.source_type}</bdi></td><td><code dir="ltr" title={r.source_id}>{shortId(r.source_id)}</code></td><td>{faNumber(r.contribution)}</td></tr>)}
                {rows.length === 0 ? <tr><td colSpan={3} className="table__empty">رکورد قابل دیدنی نیست.</td></tr> : null}
              </tbody>
            </table>
          </TableWrap>
          {q.hasNextPage ? <button type="button" className="btn btn--link btn--small" disabled={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>موارد بیشتر</button> : null}
        </>
      )}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

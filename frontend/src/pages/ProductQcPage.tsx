// Page 25 «کنترل کیفیت نهایی و درجه‌بندی (QC)» (PHASE_08 / 08.5; mockup of the 21_28 template approved by DEC-163, centred by
// G-1). Submissions of Production with what Quality decided on each, the required grade beside the actual one, releases with
// their holds, and returned goods. The layout is the one of page 24 (classes p6qa / p3page--p24). Figures are sums of recorded
// rows; what cannot be read is «—». Where a role may not read batches, a short id stands for the number of the serial.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g8, get8, K8, PERM8, type Inspection, type QcSubmission, type ReleaseRecord, type RequiredGrade, type ReturnReinspection } from "../api/phase08";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { Icon, type IconName } from "../components/Icon";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { toneLabel, type ToneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { INSPECTION_STATUS, RELEASE_STATE, RETURN_ORIGIN, RETURN_STATE } from "../lib/labels08qa";
import { pieces } from "../lib/qcSplit";
import { placeOf, type Place } from "../lib/qaLinks";
import { useAllPages, usePaging } from "../lib/queries06";
import { navigate } from "../lib/router";
import { goodsNames, useBatchNames, useGrades, useRequiredGrades, useSerialInspections, type Goods, type Names } from "../lib/queries08";
import { Events, type QaEvent } from "./QaEvents";
import { Denied, InfoButtons, Kpis, SearchField } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { P6Pager, ProductionChips } from "./phase06Shared";
import { NotRead } from "./notRead";
import { ProductInspection, StartInspection } from "./qcInspection";
import { ActualGrade, RequiredGradeText } from "./qcParts";
import { ReleaseDialog } from "./qcRelease";
import { GoodsCases } from "./qualityInspection";

const RULES = "همه کالای تحویل‌شده بازرسی می‌شود. بازرس استاندارد همان مشتری را انتخاب می‌کند، نتیجه را ثبت می‌کند و گرید پیشنهاد می‌دهد. مدیر کیفیت که روی آن بازرسی کار نکرده، تعداد را به سالم، بازکاری، نگه‌داری و ضایعات تقسیم می‌کند. گرید برابر یا بالاتر از سفارش آزاد است؛ گرید پایین‌تر مجوز تأییدشده مدیر کیفیت و مدیر بازرگانی می‌خواهد. عیب بحرانی تا باز شدن پرونده عدم انطباق هیچ تصمیمی نمی‌پذیرد و کالایش ترخیص نمی‌شود. کالای بازکاری‌شده دوباره بازرسی می‌شود.";
const NO_NAME = "شماره سریال دریافت نشد یا برای نقش شما قابل مشاهده نیست؛ شناسه کوتاه نشان داده می‌شود.";

/** `at`: a submission or returned goods that a case leads back to, with the inspection that waits. */
export function ProductQcPage({ at = null }: { at?: Place | null }) {
  const { can } = useAuth();
  if (!can(PERM8.inspectionRead)) return <Denied testId="qc-page" page="صفحه ۲۵ · کنترل کیفیت" title="کنترل کیفیت نهایی و درجه‌بندی (QC)" />;
  return <QcView at={at} />;
}

type Open = { sub: string } | { back: string } | { release: string };
const left = (s: QcSubmission): number => s.undecided_quantity + s.held_quantity;

/** Where a submission stands now; `read`: the inspections are known, otherwise nobody can say it (REV-1411). */
function stateOf(s: QcSubmission, newest: Inspection | undefined, read: boolean): ToneLabel {
  if (!read) return { tone: "neutral", label: "نامعلوم" };
  if (newest?.status === "SUBMITTED") return { tone: "warning", label: "در انتظار تصمیم" };
  if (newest?.status === "DRAFT") return { tone: "info", label: "در حال بازرسی" };
  if (s.undecided_quantity > 0) return { tone: "warning", label: "در انتظار بازرسی" };
  if (s.held_quantity > 0) return { tone: "danger", label: "نگه‌داشته" };
  return { tone: "success", label: "تصمیم گرفته شد" };
}

function SerialName({ id, names }: { id: string; names: Names }) {
  const no = names.serial(id);
  return no ? <bdi dir="ltr">{no}</bdi> : <bdi dir="ltr" className="muted" title={NO_NAME}>{shortId(id)}</bdi>;
}

function QcView({ at }: { at: Place | null }) {
  const { can } = useAuth();
  const grades = useGrades();
  const [status, setStatus] = useState<"open" | "all">("open");
  const [term, setTerm] = useState("");
  const [open, setOpen] = useState<Open | null>(at ? (at.kind === "products/return" ? { back: at.id } : at.kind === "products/release" ? { release: at.id } : { sub: at.id }) : null);
  const close = () => { setOpen(null); if (at) navigate("/qa/products"); };
  const [tool, setTool] = useState<"start" | "sample" | "check" | "history" | null>(null);
  const paging = usePaging({ status });
  const table = useQuery({
    queryKey: [...K8.submissions, "page", status, paging.cursor],
    queryFn: async ({ signal }) => (await get8("/quality/qc-submissions", g8.submissionPage, { open_only: status === "open" ? "true" : undefined, cursor: paging.cursor, page_size: 50 }, signal)).data,
  });
  // every figure reads whole lists (refused past the cap: then «—»), never the visible page
  const subs = useAllPages([...K8.submissions, "all"], "/quality/qc-submissions", g8.submissionPage);
  const inspections = useAllPages([...K8.inspections, "product"], "/quality/inspections", g8.inspectionPage, { kind: "PRODUCT" });
  const seesReleases = can(PERM8.releaseRead);
  const releases = useAllPages([...K8.releases, "records"], "/quality/release-records", g8.recordPage, {}, seesReleases);
  const returns = useAllPages([...K8.returns, "list"], "/quality/return-reinspections", g8.returnPage);

  const rows = table.data?.items ?? [];
  const all = subs.data?.items ?? [];
  const records = releases.data?.items ?? [];
  const standing = records.filter((r) => r.state !== "WITHDRAWN");
  const back = returns.data?.items ?? [];
  const live = (inspections.data?.items ?? []).filter((i) => i.status !== "CANCELLED");
  const newest = new Map<string, Inspection>();
  for (const i of live) {
    const seen = newest.get(i.qc_submission_id ?? "");
    if (i.qc_submission_id && (!seen || seen.created_at < i.created_at)) newest.set(i.qc_submission_id, i);
  }
  const shownReleases = [...standing].sort((a, b) => b.released_at.localeCompare(a.released_at)).slice(0, 20);
  const held = standing.filter((r) => r.state === "ON_HOLD");
  const given = goodsNames([...all, ...rows]);
  const batches = useBatchNames([...shownReleases, ...held], subs.isError);
  const names: Names = { batch: (id) => given.batch(id) ?? batches.batch(id), serial: (id) => given.serial(id) ?? batches.serial(id) };
  const required = useRequiredGrades([...rows, ...shownReleases, ...back.slice(0, 20)].map((r) => r.serial_id));
  // the grade that stood in the order when the goods were inspected
  const atInspection = (r: ReleaseRecord): RequiredGrade | null => live.find((i) => i.inspection_id === r.inspection_id)?.required_grade ?? required.get(r.serial_id) ?? null;
  const lower = standing.filter((r) => grades.lower(r.grade_id, atInspection(r)) === true);
  const best = grades.ranked[0];

  const fig = (q: { isPending: boolean; isSuccess: boolean }, n: number, on = true) => (!on ? "—" : q.isPending ? "…" : q.isSuccess ? toFaDigits(n) : "—");
  // what waits for an inspection needs both lists
  const both = { isPending: subs.isPending || inspections.isPending, isSuccess: subs.isSuccess && inspections.isSuccess };
  const sum = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0);
  const waiting = live.filter((i) => i.status === "SUBMITTED");
  const drafts = live.filter((i) => i.status === "DRAFT");
  const toInspect = all.filter((s) => s.undecided_quantity > 0 && !["DRAFT", "SUBMITTED"].includes(newest.get(s.qc_submission_id)?.status ?? ""));
  const openBack = back.filter((b) => b.state !== "DECIDED");
  // a sum with an unread part would be a wrong number
  const parts = [inspections, returns, ...(seesReleases ? [releases] : [])];
  const unread = !seesReleases || parts.some((q) => q.isError);
  const followUp = unread ? "—" : parts.every((q) => q.isSuccess) && grades.ready ? toFaDigits(waiting.length + held.length + openBack.length + lower.length) : "…";
  const gradedOf = (s: QcSubmission, pick: (rank: number) => boolean): string => {
    if (!releases.isSuccess || !inspections.isSuccess || !grades.ready) return "—";
    const mine = new Set(live.filter((i) => i.qc_submission_id === s.qc_submission_id).map((i) => i.inspection_id));
    return toFaDigits(sum(standing.filter((r) => mine.has(r.inspection_id) && pick(grades.of(r.grade_id)?.rank ?? 0)).map((r) => r.quantity)));
  };
  const t = toLatinDigits(term).trim();
  const shown = rows.filter((s) => !t || [names.serial(s.serial_id), names.batch(s.work_batch_id), s.serial_id].some((x) => x?.includes(t)));

  const flow: readonly (readonly [string, IconName, string])[] = [
    ["دریافت بچ", "inbox", `${fig(both, toInspect.length)} تحویل تازه`],
    ["بازرسی", "clipboard", `${fig(inspections, drafts.length)} در حال بازرسی`],
    ["طبقه‌بندی عیب", "alert", `${fig(subs, sum(all.map((s) => s.held_quantity)))} عدد نگه‌داشته`],
    ["تخصیص گرید", "layers", `${fig(inspections, waiting.length)} منتظر تصمیم`],
    ["بسته‌بندی / بازکاری", "check", `${fig(releases, sum(standing.filter((r) => r.state === "ACTIVE").map((r) => r.quantity)), seesReleases)} عدد ترخیص‌شده`],
  ];
  const nameOf = (s: QcSubmission): string => names.serial(s.serial_id) ?? shortId(s.serial_id);
  const pick = all.find((s) => open && "sub" in open && s.qc_submission_id === open.sub) ?? rows.find((s) => open && "sub" in open && s.qc_submission_id === open.sub) ?? null;
  const pickBack = back.find((b) => open && "back" in open && b.return_reinspection_id === open.back) ?? null;
  const pickRelease = records.find((r) => open && "release" in open && r.release_record_id === open.release) ?? null;
  const goodsOf = (serialId: string, there: string, place: string): Goods => ({
    place,
    pieces: true,
    title: `سریال ${names.serial(serialId) ?? shortId(serialId)}`,
    unit: "عدد",
    there,
    bare: "این بازرسی بدون استاندارد مشتری شروع شده است. کالا فقط بازکاری، نگه‌داری یا ضایعات می‌شود؛ گرید نمی‌گیرد و ترخیص نمی‌شود.",
    subject: { subject_kind: "SERIAL", serial_id: serialId },
  });
  const events = recent(live, standing, grades.code, names);
  const partial = inspections.isError || (seesReleases && releases.isError);
  const nothing = inspections.isSuccess && (!seesReleases || releases.isSuccess) && events.length === 0;
  // an address or an alert may name a record that did not come
  const from = !open ? null : "sub" in open ? subs : "back" in open ? returns : releases;
  const missing = !!from && !pick && !pickBack && !pickRelease && (from.isError || from.isSuccess);

  return (
    <div className="page p3page p3page--t p3page--p24 p3page--p25 p6qa" data-testid="qc-page">
      <P3Head
        page="ماژول مالک: کنترل کیفیت"
        title="کنترل کیفیت نهایی و درجه‌بندی (QC)"
        lead="بازرسی بچ تولید، ثبت عیوب، تخصیص گرید واقعی، بازکاری و ترخیص برای انبار."
        actions={
          <>
            <InfoButtons owner="مالک: کنترل کیفیت. منبع: تحویل‌های تولید، بازرسی‌ها و تصمیم‌های ثبت‌شده، ترخیص‌ها و استاندارد تأییدشده هر مشتری." rules={RULES} />
            {can(PERM8.inspectionRecord) ? (
              <button type="button" className="btn btn--primary" onClick={() => { setTool("start"); }} data-testid="qc-inspect">ثبت نتیجه بازرسی</button>
            ) : (
              <DisabledAction primary label="ثبت نتیجه بازرسی" reason="ثبت بازرسی نقش بازرس کیفیت می‌خواهد." testId="qc-inspect-disabled" />
            )}
          </>
        }
      />
      <ProductionChips active="25" />
      <Kpis label="خلاصه کنترل کیفیت">
        <IconKpi icon="inbox" label="دریافت QC" value={fig(subs, sum(all.map(left)))} note="عدد از تولید، بی‌تکلیف یا نگه‌داشته" testId="kpi-qc-open" />
        <IconKpi icon="check" label={`گرید ${best ? `\u2066${best.code}\u2069` : "بالا"}`} value={fig(releases, sum(standing.filter((r) => r.grade_id === best?.grade_id).map((r) => r.quantity)), seesReleases && !!best)} note="عدد ترخیص‌شده" tone="good" testId="kpi-qc-best" />
        <IconKpi icon="clock" label="منتظر بازکاری" value={fig(subs, sum(all.map((s) => s.rework_quantity)))} note="عدد، ارجاع‌شده به بازکاری" tone="warn" testId="kpi-qc-rework" />
        <IconKpi icon="alert" label="مغایرت گرید" value={fig(releases, sum(lower.map((r) => r.quantity)), seesReleases && grades.ready)} note="عدد با گرید پایین‌تر از سفارش" tone="critical" testId="kpi-qc-lower" />
      </Kpis>
      <div className="p6qa__grid">
        <div className="p6qa__main">
          <section className="panel p3panel p6qa__flow" aria-labelledby="qc-flow-title" data-fid="flow" data-testid="qc-flow">
            <div className="p3panel__head">
              <div>
                <h2 id="qc-flow-title">چرخه و جریان عملیاتی</h2>
                <p className="p6sub">تعداد در هر مرحله</p>
              </div>
              <span className="muted">بچ · استاندارد مشتری · عیب‌ها</span>
            </div>
            <ol className="p6cycle" aria-label="چرخه کنترل کیفیت">
              {flow.map(([label, icon, note]) => (
                <li key={label} className="p6cycle__step" title={note} data-fid-item>
                  <span className="p6cycle__dot" aria-hidden="true"><Icon name={icon} size={16} /></span>
                  <span className="p6cycle__label">{label}</span>
                  <small className="p6cycle__note">{note}</small>
                </li>
              ))}
            </ol>
            <p className="p6trace"><span className="p3pill">Traceability</span> هر تغییر وضعیت با سریال، بچ، کاربر و زمان ثبت می‌شود.</p>
          </section>
          <section className="panel p3panel" aria-labelledby="qc-table-title" data-fid="table" data-testid="qc-table-panel">
            <div className="p3panel__head">
              <div>
                <h2 id="qc-table-title">نتایج بازرسی بچ‌ها</h2>
                <p className="p6sub">تحویل‌های تولید با نتیجه کنترل کیفیت</p>
              </div>
              <div className="p3panel__actions">
                {can(PERM8.inspectionRecord) ? (
                  <button type="button" className="btn btn--outline" onClick={() => { setTool("sample"); }} data-testid="qc-sample">افزودن نمونه</button>
                ) : (
                  <DisabledAction label="افزودن نمونه" reason="ثبت نمونه نقش بازرس کیفیت می‌خواهد." testId="qc-sample-disabled" />
                )}
                <button type="button" className="btn btn--outline" onClick={() => { setTool("check"); }} data-testid="qc-check">کنترل داده‌ها</button>
              </div>
            </div>
            <div className="p6qa__filters">
              <SearchField value={term} onChange={setTerm} label="جستجو در جدول" placeholder="سریال یا بچ در همین صفحه" />
              <Field label="وضعیت">
                {(id) => (
                  <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value === "all" ? "all" : "open"); }} data-testid="status-filter">
                    <option value="open">نیازمند کار کیفیت</option>
                    <option value="all">همه وضعیت‌ها</option>
                  </select>
                )}
              </Field>
              <span className="muted p8count" data-testid="qc-shown">{table.isSuccess ? `${toFaDigits(shown.length)} ردیف` : ""}</span>
            </div>
            <DataView query={table} loading="در حال دریافت تحویل‌ها…" errorTitle="تحویل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: status === "open" ? "تحویلی منتظر کنترل کیفیت نیست." : "تولید هنوز چیزی تحویل نداده است." }}>
              {() => (
                <TableWrap>
                  <table className="p3table" data-testid="qc-table">
                    <thead><tr><th scope="col">بچ</th><th scope="col">سریال</th><th scope="col">نیاز مشتری</th><th scope="col">خروجی QC</th><th scope="col"><bdi dir="ltr">A+</bdi></th><th scope="col"><bdi dir="ltr">A</bdi></th><th scope="col"><bdi dir="ltr">B/C</bdi></th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                    <tbody>
                      {shown.map((s) => (
                        <tr key={s.qc_submission_id} data-testid="qc-row">
                          <td>{names.batch(s.work_batch_id) ? <bdi dir="ltr">{names.batch(s.work_batch_id)}</bdi> : "تحویل"} · {toFaDigits(s.submission_no)}{s.origin === "REWORK" ? <small className="cell-sub">پس از بازکاری</small> : null}</td>
                          <td><SerialName id={s.serial_id} names={names} /></td>
                          <td><RequiredGradeText r={required.get(s.serial_id)} /></td>
                          <td>{toFaDigits(s.released_quantity)}<small className="cell-sub">از {toFaDigits(s.submitted_quantity.quantity)}</small></td>
                          <td>{gradedOf(s, (r) => r === 1)}</td>
                          <td>{gradedOf(s, (r) => r === 2)}</td>
                          <td>{gradedOf(s, (r) => r > 2)}</td>
                          <td>{inspections.isPending ? "…" : <StatusChip {...stateOf(s, newest.get(s.qc_submission_id), inspections.isSuccess)} testId="qc-row-state" />}</td>
                          <td><button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ sub: s.qc_submission_id }); }} data-testid="qc-open">بررسی</button></td>
                        </tr>
                      ))}
                      {shown.length === 0 && rows.length > 0 ? <tr><td colSpan={9} className="table__empty">ردیفی با این جستجو نیست.</td></tr> : null}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
            <P6Pager paging={paging} next={table.data?.page.next_cursor} />
          </section>
        </div>
        <div className="p6qa__side">
          <section className="panel p3panel" aria-labelledby="qc-std-title" data-fid="standard" data-testid="qc-standard">
            <div className="p3panel__head">
              <div>
                <h2 id="qc-std-title">درجه‌بندی محصول</h2>
                <p className="p6sub">گریدهای مصوب، بالاترین اول</p>
              </div>
            </div>
            {grades.failed ? <p className="notice notice--error" role="alert">گریدهای مصوب دریافت نشد.</p> : null}
            {grades.ready && grades.ranked.length === 0 ? <p className="state" role="status" data-testid="qc-grades-empty">گرید تأییدشده‌ای ثبت نشده است.</p> : null}
            <ul className="p6grades" aria-label="گریدهای محصول و تعداد ترخیص‌شده">
              {grades.ranked.map((g, n) => (
                <li key={g.grade_id} className={`p6grades__card p8grades__card--${String(Math.min(n, 3))}`} data-testid="qc-grade">
                  <strong dir="ltr">{g.code}</strong>
                  <span>{fig(releases, sum(standing.filter((r) => r.grade_id === g.grade_id).map((r) => r.quantity)), seesReleases)} عدد</span>
                </li>
              ))}
            </ul>
            <p className="p6warn">گرید واقعی با گرید سفارش همان مشتری مقایسه می‌شود.</p>
            <dl className="p6facts" data-testid="qc-facts">
              <div><dt>گرید مورد نیاز</dt><dd>همان گرید سفارش</dd></div>
              <div><dt>استاندارد مشتری</dt><dd>نسخه تأییدشده هر مشتری</dd></div>
              <div><dt>عیب بحرانی</dt><dd>ترخیص نمی‌شود</dd></div>
              <div><dt>بازکاری</dt><dd>بازرسی دوباره اجباری</dd></div>
              <div><dt>گرید واقعی</dt><dd>بر اساس نتایج بازرسی</dd></div>
            </dl>
          </section>
          <section className="panel p3panel" aria-labelledby="qc-alerts-title" data-fid="alerts" data-testid="qc-alerts">
            <div className="p3panel__head">
              <h2 id="qc-alerts-title">هشدارها و تصمیم‌های لازم</h2>
              <span className="p3pill" data-testid="qc-alerts-count">{`${followUp} مورد قابل پیگیری`}</span>
            </div>
            {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard */}
            <div className="p8alerts" tabIndex={0} role="region" aria-label="فهرست هشدارها و تصمیم‌ها">
              <ul className="p6alerts">
                {unread ? <li className="p6alerts__item p6alerts__item--info" data-testid="qc-alerts-partial"><Icon name="alert" size={16} /><span>{seesReleases ? "بخشی از موارد دریافت نشد؛ این فهرست کامل نیست." : "نقش شما ترخیص‌ها را نمی‌بیند؛ این فهرست کامل نیست."}</span></li> : null}
                {lower.map((r) => (
                  <li key={`l${r.release_record_id}`} className="p6alerts__item" data-testid="qc-alert-lower">
                    <Icon name="alert" size={16} />
                    <span>سریال <SerialName id={r.serial_id} names={names} /> · {pieces(r.quantity)} با گرید <bdi dir="ltr">{grades.code(r.grade_id)}</bdi>، پایین‌تر از سفارش.</span>
                    <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ release: r.release_record_id }); }}>ترخیص</button>
                  </li>
                ))}
                {waiting.map((i) => (
                  <li key={i.inspection_id} className="p6alerts__item p6alerts__item--decision" data-testid="qc-alert-waiting">
                    <Icon name="clock" size={16} />
                    <span>بازرسی <bdi dir="ltr">{i.inspection_no}</bdi> منتظر تصمیم است.</span>
                    <button type="button" className="btn btn--outline btn--small" onClick={() => { const b = back.find((x) => x.inspection_id === i.inspection_id); if (i.qc_submission_id) setOpen({ sub: i.qc_submission_id }); else if (b) setOpen({ back: b.return_reinspection_id }); }}>{i.qc_submission_id ? "بچ" : "برگشتی"}</button>
                  </li>
                ))}
                {held.map((r) => (
                  <li key={`h${r.release_record_id}`} className="p6alerts__item" data-testid="qc-alert-hold">
                    <Icon name="alert" size={16} />
                    <span>سریال <SerialName id={r.serial_id} names={names} /> · ترخیص {pieces(r.quantity)} متوقف است.</span>
                    <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ release: r.release_record_id }); }}>ترخیص</button>
                  </li>
                ))}
                {openBack.map((b) => (
                  <li key={b.return_reinspection_id} className="p6alerts__item p6alerts__item--decision" data-testid="qc-alert-return">
                    <Icon name="clock" size={16} />
                    <span>سریال <SerialName id={b.serial_id} names={names} /> · {pieces(b.counted_quantity.quantity)} برگشتی بی‌تکلیف است.</span>
                    <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ back: b.return_reinspection_id }); }}>برگشتی</button>
                  </li>
                ))}
                <li className="p6alerts__item">
                  <Icon name="alert" size={16} />
                  <span>گرید پایین‌تر از سفارش بدون مجوز ارسال نمی‌شود.</span>
                </li>
                <li className="p6alerts__item p6alerts__item--decision">
                  <Icon name="alert" size={16} />
                  <span>نتیجه بازرسی باید با تعداد دریافتی بخواند.</span>
                </li>
              </ul>
            </div>
          </section>
        </div>
      </div>
      <div className="p6qa__bottom">
        <section className="panel p3panel" aria-labelledby="qc-tasks-title" data-fid="tasks" data-testid="tasks">
          <div className="p3panel__head">
            <h2 id="qc-tasks-title">تسک‌ها و رویدادهای اخیر</h2>
            <button type="button" className="btn btn--link btn--small" onClick={() => { setTool("history"); }} data-testid="qc-history">مشاهده تاریخچه</button>
          </div>
          <Events items={events.slice(0, 3)} empty={nothing} partial={partial} />
        </section>
        <section className="panel p3panel" aria-labelledby="qc-rules-title" data-fid="rules" data-testid="qc-rules">
          <div className="p3panel__head">
            <h2 id="qc-rules-title">قواعد تخصصی این صفحه</h2>
            <span className="muted p8small">۳ قاعده</span>
          </div>
          <ul className="p3tasks">
            {["گرید واقعی محصول جدا از گرید سفارش ذخیره می‌شود.", "عیب‌ها سه شدت دارند: بحرانی، عمده و جزئی.", "بچ بازکاری‌شده برای پذیرش دوباره به کنترل کیفیت برمی‌گردد."].map((x) => (
              <li key={x} className="p3tasks__item"><span className="p8check" aria-hidden="true"><Icon name="check" size={12} /></span>{x}</li>
            ))}
          </ul>
        </section>
      </div>

      <div className="p8below">
        <section className="panel p3panel" aria-labelledby="qc-releases-title" data-testid="qc-releases">
          <div className="p3panel__head"><h2 id="qc-releases-title">ترخیص‌ها و توقف‌ها</h2></div>
          {seesReleases ? (
            <DataView query={releases} loading="در حال دریافت ترخیص‌ها…" errorTitle="ترخیص‌ها دریافت نشد" isEmpty={() => shownReleases.length === 0} empty={{ title: "هنوز کالایی ترخیص نشده است." }}>
              {() => (
                <TableWrap phoneScroll>
                  <table className="p3table">
                    <thead><tr><th scope="col">سریال</th><th scope="col">گرید لازم</th><th scope="col">گرید واقعی</th><th scope="col">تعداد</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                    <tbody>
                      {shownReleases.map((r) => (
                        <tr key={r.release_record_id} data-testid="release-row">
                          <td><SerialName id={r.serial_id} names={names} /></td>
                          <td><RequiredGradeText r={atInspection(r)} /></td>
                          <td><ActualGrade id={r.grade_id} required={atInspection(r)} grades={grades} /></td>
                          <td>{toFaDigits(r.quantity)}</td>
                          <td><StatusChip {...toneLabel(RELEASE_STATE, r.state)} /></td>
                          <td><button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ release: r.release_record_id }); }} data-testid="release-open">مشاهده</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          ) : <p className="state" role="status">نقش شما اجازه دیدن ترخیص‌ها را ندارد.</p>}
          {standing.length > shownReleases.length ? <p className="field__hint">۲۰ ترخیص آخر از {toFaDigits(standing.length)}؛ بقیه از پنجره همان بچ باز می‌شود.</p> : null}
        </section>
        <section className="panel p3panel" aria-labelledby="qc-returns-title" data-testid="qc-returns">
          <div className="p3panel__head"><h2 id="qc-returns-title">کالای برگشتی</h2></div>
          <DataView query={returns} loading="در حال دریافت برگشتی‌ها…" errorTitle="برگشتی‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "کالای برگشتی برای بازرسی نیست.", hint: "برگشتی را انبار محصول اعلام و شمارش می‌کند." }}>
            {() => (
              <ul className="plain-list">
                {[...openBack, ...back.filter((b) => b.state === "DECIDED")].slice(0, 20).map((b) => (
                  <li key={b.return_reinspection_id} data-testid="return-row">
                    <SerialName id={b.serial_id} names={names} /> · {pieces(b.counted_quantity.quantity)} · {RETURN_ORIGIN[b.origin] ?? "برگشتی"} · <StatusChip {...toneLabel(RETURN_STATE, b.state)} />{" "}
                    <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ back: b.return_reinspection_id }); }} data-testid="return-open">بررسی</button>
                  </li>
                ))}
              </ul>
            )}
          </DataView>
        </section>
      </div>

      {tool === "start" || tool === "sample" ? (
        <PickSubmission
          mode={tool}
          items={tool === "start" ? all.filter((s) => left(s) > 0) : all.filter((s) => newest.get(s.qc_submission_id)?.status === "DRAFT")}
          loaded={subs.isSuccess && inspections.isSuccess}
          failed={subs.isError || inspections.isError}
          name={nameOf}
          onPick={(id) => { setTool(null); setOpen({ sub: id }); }}
          onClose={() => { setTool(null); }}
        />
      ) : null}
      {tool === "check" ? (
        <Dialog title="کنترل داده‌های کنترل کیفیت" onClose={() => { setTool(null); }} testId="qc-check-dialog">
          <dl className="p8facts">
            <div><dt>تحویل بدون بازرسی</dt><dd data-testid="qc-check-new">{fig(both, toInspect.length)}</dd></div>
            <div><dt>بازرسی شروع‌شده و ارسال‌نشده</dt><dd data-testid="qc-check-drafts">{fig(inspections, drafts.length)}</dd></div>
            <div><dt>بازرسی منتظر تصمیم</dt><dd>{fig(inspections, waiting.length)}</dd></div>
            <div><dt>عدد نگه‌داشته</dt><dd>{fig(subs, sum(all.map((s) => s.held_quantity)))}</dd></div>
            <div><dt>ترخیص متوقف</dt><dd>{fig(releases, held.length, seesReleases)}</dd></div>
            <div><dt>برگشتی بی‌تکلیف</dt><dd>{fig(returns, openBack.length)}</dd></div>
          </dl>
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={() => { setTool(null); }}>بستن</button></div>
        </Dialog>
      ) : null}
      {tool === "history" ? (
        <Dialog title="تاریخچه کنترل کیفیت" onClose={() => { setTool(null); }} testId="qc-history-dialog">
          <Events items={events.slice(0, 50)} empty={nothing} partial={partial} />
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={() => { setTool(null); }}>بستن</button></div>
        </Dialog>
      ) : null}
      {missing ? (
        <Dialog title="کنترل کیفیت" onClose={close} testId="qc-missing-dialog">
          {from.isError ? <NotRead of={[from]} what="این مورد" /> : <p className="notice notice--warning" role="status">این مورد پیدا نشد.</p>}
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={close}>بستن</button></div>
        </Dialog>
      ) : null}
      {pick ? <SubmissionDialog key={pick.qc_submission_id} sub={pick} goods={goodsOf(pick.serial_id, `مانده برای بازرسی: ${pieces(left(pick))}`, placeOf("products/sub", pick.qc_submission_id))} required={required.get(pick.serial_id) ?? null} records={records} releases={seesReleases ? releases : null} onRelease={(id) => { setOpen({ release: id }); }} inspection={at?.id === pick.qc_submission_id ? at.inspection : null} onClose={close} /> : null}
      {pickBack ? <ReturnDialog key={pickBack.return_reinspection_id} back={pickBack} goods={goodsOf(pickBack.serial_id, `شمارش‌شده: ${pieces(pickBack.counted_quantity.quantity)}`, placeOf("products/return", pickBack.return_reinspection_id))} required={required.get(pickBack.serial_id) ?? null} inspection={at?.id === pickBack.return_reinspection_id ? at.inspection : null} onClose={close} /> : null}
      {pickRelease ? <ReleaseDialog key={pickRelease.release_record_id} record={pickRelease} goods={goodsOf(pickRelease.serial_id, "", placeOf("products/release", pickRelease.release_record_id))} required={atInspection(pickRelease)} onClose={close} /> : null}
    </div>
  );
}

// ------------------------------------------------------------------------------------------- dialogs
function PickSubmission({ mode, items, loaded, failed, name, onPick, onClose }: { mode: "start" | "sample"; items: QcSubmission[]; loaded: boolean; failed: boolean; name: (s: QcSubmission) => string; onPick: (id: string) => void; onClose: () => void }) {
  return (
    <Dialog title={mode === "start" ? "انتخاب تحویل برای بازرسی" : "انتخاب بازرسی باز برای نمونه تازه"} onClose={onClose} testId="qc-pick-dialog">
      {failed ? <p className="notice notice--error" role="alert">تحویل‌ها دریافت نشد.</p> : null}
      {!loaded && !failed ? <p className="state--loading" role="status">در حال دریافت تحویل‌ها…</p> : null}
      {loaded && items.length === 0 ? <p className="state" role="status" data-testid="qc-pick-empty">{mode === "start" ? "تحویلی منتظر بازرسی نیست." : "بازرسی بازی نیست. اول بازرسی را شروع کنید."}</p> : null}
      <ul className="plain-list">
        {items.slice(0, 50).map((s) => (
          <li key={s.qc_submission_id} data-testid="qc-pick-row">
            <button type="button" className="btn btn--outline btn--small" onClick={() => { onPick(s.qc_submission_id); }} data-testid="qc-pick">سریال <bdi dir="ltr">{name(s)}</bdi></button>{" "}
            تحویل {toFaDigits(s.submission_no)} · {pieces(left(s))} · {formatJalaliDateTime(s.submitted_at)}
          </li>
        ))}
      </ul>
      {items.length > 50 ? <p className="field__hint">۵۰ تحویل اول نشان داده شد؛ بقیه در جدول صفحه است.</p> : null}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** It reads the inspections of its own serial: what is not known is said, and nothing is started on a list that did not come (REV-1411). */
function SubmissionDialog({ inspection, sub, goods, required, records, releases, onRelease, onClose }: { inspection: string | null; sub: QcSubmission; goods: Goods; required: RequiredGrade | null; records: ReleaseRecord[]; releases: { isError: boolean; error: unknown } | null; onRelease: (id: string) => void; onClose: () => void }) {
  const { can } = useAuth();
  const grades = useGrades();
  const [inspectionId, setInspectionId] = useState<string | null>(inspection);
  const read = useSerialInspections(sub.serial_id);
  const inspections = (read.data?.items ?? []).filter((i) => i.qc_submission_id === sub.qc_submission_id && i.status !== "CANCELLED");
  const open = inspections.some((i) => i.status === "DRAFT" || i.status === "SUBMITTED");
  const mine = records.filter((r) => inspections.some((i) => i.inspection_id === r.inspection_id));
  const rows: [string, ReactNode][] = [
    ["گرید لازم سفارش", <RequiredGradeText key="r" r={required} />],
    ["تحویل‌شده", pieces(sub.submitted_quantity.quantity)],
    ["بی‌تکلیف", pieces(sub.undecided_quantity)],
    ["سالم", pieces(sub.released_quantity)],
    ["بازکاری", pieces(sub.rework_quantity)],
    ["نگه‌داشته", pieces(sub.held_quantity)],
    ["ضایعات", pieces(sub.scrap_quantity)],
  ];
  return (
    <Dialog title={`کنترل کیفیت ${goods.title}`} onClose={onClose} testId="submission-dialog">
      <dl className="p8facts" data-testid="submission-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {sub.is_final_gate ? null : <p className="field__hint">این تحویل از ایستگاه میانی است؛ گرید نمی‌گیرد.</p>}
      <section className="p8part" aria-label="بازرسی‌ها">
        <h3 className="dialog__sub">بازرسی‌ها</h3>
        {read.isPending ? <p className="state--loading" role="status">در حال دریافت بازرسی‌ها…</p> : null}
        <NotRead of={[read]} what="بازرسی‌های این تحویل" then="معلوم نیست بازرسی شده است یا نه و بازرسی تازه شروع نمی‌شود" />
        {read.isSuccess && inspections.length === 0 ? <p className="field__hint" data-testid="submission-no-inspection">این تحویل هنوز بازرسی نشده است.</p> : null}
        <ul className="plain-list">
          {[...inspections].sort((a, b) => b.created_at.localeCompare(a.created_at)).map((i) => (
            <li key={i.inspection_id} data-testid="inspection-row">
              <bdi dir="ltr">{i.inspection_no}</bdi> · <StatusChip {...toneLabel(INSPECTION_STATUS, i.status)} /> · {formatJalaliDateTime(i.decided_at ?? i.submitted_at ?? i.created_at)}{" "}
              <button type="button" className="btn btn--outline btn--small" onClick={() => { setInspectionId(i.inspection_id); }} data-testid="inspection-open">{i.status === "SUBMITTED" && can(PERM8.dispositionDecide) ? "بررسی و تصمیم" : i.status === "DRAFT" && can(PERM8.inspectionRecord) ? "ادامه بازرسی" : "مشاهده"}</button>
            </li>
          ))}
        </ul>
        {can(PERM8.inspectionRecord) && read.isSuccess && !open && left(sub) > 0 ? <StartInspection path="/quality/product-inspections" subject={{ qc_submission_id: sub.qc_submission_id }} onStarted={setInspectionId} /> : null}
      </section>
      {releases ? <NotRead of={[releases]} what="ترخیص‌های این تحویل" /> : null}
      {mine.length > 0 ? (
        <section className="p8part" aria-label="ترخیص‌های این تحویل">
          <h3 className="dialog__sub">ترخیص‌ها</h3>
          <ul className="plain-list">{mine.map((r) => <li key={r.release_record_id}><ActualGrade id={r.grade_id} required={required} grades={grades} /> · {pieces(r.quantity)} · <StatusChip {...toneLabel(RELEASE_STATE, r.state)} />{" "}<button type="button" className="btn btn--outline btn--small" onClick={() => { onRelease(r.release_record_id); }} data-testid="submission-release">مشاهده</button></li>)}</ul>
        </section>
      ) : null}
      <GoodsCases goods={goods} />
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
      {inspectionId ? <ProductInspection goods={goods} inspectionId={inspectionId} sub={sub} back={null} onClose={() => { setInspectionId(null); }} /> : null}
    </Dialog>
  );
}

function ReturnDialog({ inspection, back, goods, required, onClose }: { inspection: string | null; back: ReturnReinspection; goods: Goods; required: RequiredGrade | null; onClose: () => void }) {
  const { can } = useAuth();
  const [inspectionId, setInspectionId] = useState<string | null>(inspection);
  const rows: [string, ReactNode][] = [
    ["وضعیت", <StatusChip key="s" {...toneLabel(RETURN_STATE, back.state)} />],
    ["گرید لازم سفارش", <RequiredGradeText key="r" r={required} />],
    ["تعداد شمارش‌شده", pieces(back.counted_quantity.quantity)],
    ["علت", RETURN_ORIGIN[back.origin] ?? "نامعلوم"],
    ["شرح", back.reason],
    ["زمان دریافت", formatJalaliDateTime(back.received_at)],
  ];
  return (
    <Dialog title={`کالای برگشتی ${goods.title}`} onClose={onClose} testId="return-dialog">
      <dl className="p8facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {back.inspection_id ? <div className="form__actions"><button type="button" className="btn btn--primary" onClick={() => { setInspectionId(back.inspection_id); }} data-testid="return-inspection">بازرسی و تصمیم</button></div>
        : can(PERM8.inspectionRecord) ? <StartInspection path="/quality/return-inspections" subject={{ return_reinspection_id: back.return_reinspection_id }} onStarted={setInspectionId} />
          : <p className="field__hint">این کالا منتظر بازرس کیفیت است.</p>}
      <GoodsCases goods={goods} />
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
      {inspectionId ? <ProductInspection goods={goods} inspectionId={inspectionId} sub={null} back={back} onClose={() => { setInspectionId(null); }} /> : null}
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- events
/** Inspections and releases in one list, the newest first. */
function recent(inspections: readonly Inspection[], records: readonly ReleaseRecord[], code: (id: string) => string, names: Names): QaEvent[] {
  const out: QaEvent[] = inspections.map((i) => ({ key: i.inspection_id, at: i.decided_at ?? i.submitted_at ?? i.created_at, text: <>بازرسی <bdi dir="ltr">{i.inspection_no}</bdi> · {toneLabel(INSPECTION_STATUS, i.status).label}</> }));
  for (const r of records) out.push({ key: r.release_record_id, at: r.released_at, text: <>سریال <SerialName id={r.serial_id} names={names} /> · گرید <bdi dir="ltr">{code(r.grade_id)}</bdi> برای {pieces(r.quantity)} ثبت شد</> });
  return out.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

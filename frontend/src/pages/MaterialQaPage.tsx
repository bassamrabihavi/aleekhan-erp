// Page 24 «تضمین کیفیت مواد و قرنطینه (QA)» (PHASE_06 / 06.5 holds and lot grade; PHASE_08 / 08.5 inspection and
// decision; mockup of the 21_28 template approved by DEC-163, texts of tables and cards centred by G-1). Lots by quality
// status with their newest inspection, starting an inspection, its content and submission (lotInspection.tsx), the decision of
// the quality manager, the mark «بدون استاندارد» (DEC-156), the cases (NCR) of a lot, quality holds and the lot grade.
// What the mockup shows and no decision or data carries stays an honest text, never a sample: the grade scale A+ / A / B / C
// is decided for products only (the list of material grades is open, DEC-019 Q2), so the four cards show the lots per quality
// status; no receipt names a supplier yet (DEC-104); a material standard has no customer (one factory standard per material).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, get6, K6, PERM6, send6, type MaterialLot, type QualityHold } from "../api/phase06";
import { g8, K8, PERM8, type Inspection } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon, type IconName } from "../components/Icon";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { HOLD_KIND, HOLD_STATUS, qty } from "../lib/labels06";
import { tehranMidnight } from "../lib/labels05";
import { DISPOSITION, FIELDS, holdSays, INSPECTION_STATUS, LOT_FORM, LOT_STATE } from "../lib/labels08qa";
import { type Place } from "../lib/qaLinks";
import { materialOf, useAllCount, useAllPages, useMaterials, usePaging } from "../lib/queries06";
import { navigate } from "../lib/router";
import { endHold, startInspection, useLotInspections } from "../lib/queries08";
import { useAction } from "../lib/useAction";
import { Events, type QaEvent } from "./QaEvents";
import { Denied, InfoButtons, Kpis, SearchField } from "./engTemplate";
import { NotRead } from "./notRead";
import { InspectionDialog, InspectionState, LotCases, StandardMark } from "./lotInspection";
import { P3Head } from "./phase03Shared";
import { FreshnessBanner, MaterialRef, P6Pager, ProductionChips, SnapshotFreshness } from "./phase06Shared";

/** `at`: a lot that a case leads back to, with the inspection that waits. */
export function MaterialQaPage({ at = null }: { at?: Place | null }) {
  const { can } = useAuth();
  if (!can(PERM6.holdRead)) return <Denied testId="qa-page" page="صفحه ۲۴ · کیفیت مواد" title="تضمین کیفیت مواد و قرنطینه (QA)" />;
  return <QaView at={at} />;
}

const RULES = "لات قرنطینه یا متوقف در موجودی آزاد، رزرو و نیازسنجی حساب نمی‌شود. هر ماده‌ای که می‌رسد پیش از مصرف بازرسی ثبت‌شده می‌خواهد. بازرس نتیجه را ثبت می‌کند و مدیر کیفیت که روی آن بازرسی کار نکرده تصمیم می‌گیرد. عیب بحرانی تا باز شدن پرونده عدم انطباق هیچ تصمیمی نمی‌پذیرد. ماده بدون استاندارد تأییدشده با بازرسی چشمی و دلیل مدیر کیفیت آزاد می‌شود و نشان «بدون استاندارد» می‌گیرد. گرید لات متن آزاد است و فقط با گرید سفارش دقیقاً هم‌خوان رزرو می‌شود.";
const SUPPLIER = "تأمین‌کننده در رسید انبار ثبت نمی‌شود (تأمین هنوز ساخته نشده است).";
type Newest = ReadonlyMap<string, Inspection>;
const OPEN_STATES = ["DRAFT", "SUBMITTED"];

/** The newest inspection of every lot that was not cancelled. */
function newestOf(all: readonly Inspection[]): Newest {
  const out = new Map<string, Inspection>();
  for (const i of all) {
    if (!i.material_lot_id || i.status === "CANCELLED") continue;
    const seen = out.get(i.material_lot_id);
    if (!seen || seen.created_at < i.created_at) out.set(i.material_lot_id, i);
  }
  return out;
}

/** Ending a hold where no inspection does it: a hold that the decided inspection covers, or a rejection. */
function HoldEnd({ h, what, open, onClick }: { h: QualityHold; what: "RELEASE" | "REJECT_LOT"; open: boolean | null; onClick: () => void }) {
  const { can } = useAuth();
  const label = what === "RELEASE" ? "آزادسازی" : "رد لات";
  const testId = what === "RELEASE" ? "qa-release" : "qa-reject";
  if (!can(PERM6.holdRelease)) return <DisabledAction label={label} reason="پایان دادن به توقف با مدیر کیفیت است." testId={`${testId}-withheld`} />;
  if (open === null) return <DisabledAction label={label} reason="بازرسی‌های این لات دریافت نشده است؛ معلوم نیست بازرسی باز دارد." testId={`${testId}-unknown`} />;
  if (open) return <DisabledAction label={label} reason="بازرسی باز است؛ تصمیم در همان بازرسی ثبت می‌شود." testId={`${testId}-waits`} />;
  return <button type="button" className={what === "RELEASE" ? "btn btn--outline btn--small" : "btn btn--danger btn--small"} onClick={onClick} data-testid={testId} data-hold={h.quality_hold_id}>{label}</button>;
}

function QaView({ at }: { at: Place | null }) {
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  const [lotId, setLotId] = useState<string | null>(at?.id ?? null);
  const [tool, setTool] = useState<"start" | "sample" | "check" | "history" | null>(null);
  // REV-0651: the lot table is cursor-paged; every figure (KPIs, status cards, alerts) reads the WHOLE list (all
  // pages, refused past the cap: then «—»), never the visible page
  const paging = usePaging({ status });
  const lots = useQuery({
    queryKey: [...K6.qa, "lots", status, paging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/lots", g6.lotPage, { quality_status: status || undefined, cursor: paging.cursor, page_size: 50 }, signal)).data,
    enabled: can(PERM6.stockRead),
  });
  const holds = useAllPages([...K6.qa, "holds"], "/qa/material-holds", g6.holdPage);
  const seesInspections = can(PERM8.inspectionRead);
  const inspections = useAllPages([...K8.inspections, "incoming"], "/quality/inspections", g8.inspectionPage, { kind: "INCOMING" }, seesInspections);
  const specs = useAllPages([...K8.ref, "material-specs"], "/quality/specs", g8.specPage, { subject: "MATERIAL" }, can(PERM8.specRead));
  const newest = newestOf(inspections.data?.items ?? []);
  const inState = (st: string) => [...newest.values()].filter((i) => i.status === st);
  const byStatus = {
    RELEASED: useAllCount([...K6.qa], "/warehouse/lots", { quality_status: "RELEASED" }, can(PERM6.stockRead)),
    QUARANTINE: useAllCount([...K6.qa], "/warehouse/lots", { quality_status: "QUARANTINE" }, can(PERM6.stockRead)),
    ON_HOLD: useAllCount([...K6.qa], "/warehouse/lots", { quality_status: "ON_HOLD" }, can(PERM6.stockRead)),
    REJECTED: useAllCount([...K6.qa], "/warehouse/lots", { quality_status: "REJECTED" }, can(PERM6.stockRead)),
  };
  const all = lots.data?.items ?? [];
  const hs = holds.data?.items ?? [];
  const active = hs.filter((h) => h.status === "ACTIVE");
  const [dayStart] = useState(() => tehranMidnight(Date.now()));
  // «امروز» = since 00:00 Asia/Tehran (REV-0653: the label and the count say the same)
  const releasedToday = hs.filter((h) => h.status === "RELEASED" && h.released_at && Date.parse(h.released_at) >= dayStart).length;
  const shown = all.filter((l) => !term.trim() || l.lot_no.includes(term.trim()) || (l.physical_tag ?? "").includes(term.trim()));
  const statusCount = (s: keyof typeof byStatus) => {
    const q = byStatus[s];
    return q.isPending && can(PERM6.stockRead) ? "…" : q.isSuccess ? toFaDigits(q.data) : "—";
  };
  const holdFig = (n: number) => (holds.isPending ? "…" : holds.isSuccess ? toFaDigits(n) : "—");
  const inspectionFig = (n: number) => (!seesInspections || inspections.isError ? "—" : inspections.isPending ? "…" : toFaDigits(n));
  const standards = !can(PERM8.specRead) || specs.isError ? "—" : specs.isPending ? "…" : toFaDigits(specs.data.items.filter((x) => x.approved_revision_id).length);
  const drafts = inState("DRAFT");
  const waiting = inState("SUBMITTED");
  const flow: readonly (readonly [string, IconName, string])[] = [
    ["ثبت رسید", "inbox", `${statusCount("QUARANTINE")} لات در قرنطینه`],
    ["نمونه‌برداری", "clipboard", `${inspectionFig(drafts.length)} بازرسی باز`],
    ["بازرسی ورودی", "quality", `${inspectionFig(waiting.length)} در انتظار تصمیم`],
    ["تخصیص گرید", "layers", "فهرست گرید تعیین نشده"],
    ["آزاد / توقف / رد", "check", `${statusCount("RELEASED")} لات مجاز`],
  ];
  // a hold names its lot by id only: the numbers come from the whole list of lots
  const names = useAllPages([...K6.qa, "names"], "/warehouse/lots", g6.lotPage, {}, can(PERM6.stockRead));
  const lotNo = (pk: string) => [...all, ...(names.data?.items ?? [])].find((l) => l.material_lot_id === pk)?.lot_no ?? null;
  const events = recent(hs, inspections.data?.items ?? [], lotNo);
  const partial = holds.isError || inspections.isError;
  const nothing = holds.isSuccess && (!seesInspections || inspections.isSuccess) && events.length === 0;
  const followUp = !holds.isSuccess || !seesInspections || inspections.isError ? "—" : inspections.isPending ? "…" : toFaDigits(active.length + waiting.length);
  // a lot opened from an alert may sit on another page of the table: read it by id
  const onPage = all.find((l) => l.material_lot_id === lotId) ?? null;
  const byId = useQuery({
    queryKey: [...K6.qa, "lot", lotId],
    enabled: !!lotId && !onPage && can(PERM6.stockRead),
    queryFn: async ({ signal }) => (await get6(`/warehouse/lots/${lotId ?? ""}`, g6.lot, undefined, signal)).data,
  });
  const lot = onPage ?? byId.data ?? null;
  return (
    <div className="page p3page p3page--t p3page--p24 p6qa" data-testid="qa-page">
      <P3Head
        page="ماژول مالک: تضمین کیفیت"
        title="تضمین کیفیت مواد و قرنطینه (QA)"
        lead="بازرسی ورودی با استاندارد کارخانه؛ فقط لات مجاز رزرو می‌شود."
        actions={
          <>
            <InfoButtons owner="مالک: تضمین کیفیت؛ اجرای جابه‌جایی با انبار. منبع: لات‌های انبار، توقف‌های کیفی، بازرسی‌های ثبت‌شده و استانداردهای تأییدشده." rules={RULES} />
            {can(PERM8.inspectionRecord) ? (
              <button type="button" className="btn btn--primary" onClick={() => { setTool("start"); }} data-testid="qa-inspect">ثبت نتیجه بازرسی</button>
            ) : (
              <DisabledAction primary label="ثبت نتیجه بازرسی" reason="ثبت بازرسی نقش بازرس کیفیت می‌خواهد." testId="qa-inspect-disabled" />
            )}
          </>
        }
      />
      <ProductionChips active="24" />
      <Kpis label="خلاصه کیفیت مواد">
        <IconKpi icon="clock" label="کالا در انتظار بازرسی" value={statusCount("QUARANTINE")} note="لات در قرنطینه" tone="warn" testId="kpi-qa-waiting" />
        <IconKpi icon="alert" label="کالا قرنطینه" value={holdFig(active.length)} note="توقف فعال روی لات" tone={active.length > 0 ? "critical" : undefined} testId="kpi-qa-holds" />
        <IconKpi icon="check" label="قبول‌شده امروز" value={holdFig(releasedToday)} note="توقف پایان‌یافته از ۰۰:۰۰ امروز (تهران)" tone="good" testId="kpi-qa-released" />
        <IconKpi icon="quality" label="استاندارد فعال" value={standards} note="ماده با استاندارد تأییدشده" testId="kpi-qa-standard" />
      </Kpis>
      <div className="p6qa__grid">
        <div className="p6qa__main">
          <section className="panel p3panel p6qa__flow" aria-labelledby="qa-flow-title" data-fid="flow" data-testid="qa-flow">
            <div className="p3panel__head">
              <div>
                <h2 id="qa-flow-title">چرخه و جریان عملیاتی</h2>
                <p className="p6sub">تعداد لات‌ها در هر مرحله</p>
              </div>
              <span className="muted">لات · رسید · نسخه استاندارد</span>
            </div>
            <ol className="p6cycle" aria-label="چرخه کیفیت مواد">
              {flow.map(([label, icon, note]) => (
                <li key={label} className="p6cycle__step" title={note} data-fid-item>
                  <span className="p6cycle__dot" aria-hidden="true"><Icon name={icon} size={16} /></span>
                  <span className="p6cycle__label">{label}</span>
                  <small className="p6cycle__note">{note}</small>
                </li>
              ))}
            </ol>
            <p className="p6trace"><span className="p3pill">ردیابی</span> هر تغییر وضعیت لات با شخص، زمان و دلیل ثبت می‌شود.</p>
          </section>
          <section className="panel p3panel" aria-labelledby="qa-table-title" data-fid="table" data-testid="qa-table-panel">
            <div className="p3panel__head">
              <div>
                <h2 id="qa-table-title">بازرسی محموله‌ها</h2>
                <p className="p6sub">لات‌ها با تازه‌ترین بازرسی ثبت‌شده</p>
              </div>
              <div className="p3panel__actions">
                {can(PERM8.inspectionRecord) ? (
                  <button type="button" className="btn btn--outline" onClick={() => { setTool("sample"); }} data-testid="qa-sample">افزودن نمونه</button>
                ) : (
                  <DisabledAction label="افزودن نمونه" reason="ثبت نمونه نقش بازرس کیفیت می‌خواهد." testId="qa-sample-disabled" />
                )}
                <button type="button" className="btn btn--outline" onClick={() => { setTool("check"); }} data-testid="qa-check">کنترل داده‌ها</button>
              </div>
            </div>
            <div className="p6qa__filters">
              <SearchField value={term} onChange={setTerm} label="جستجو در جدول" placeholder="شناسه لات در همین صفحه" />
              <Field label="وضعیت">
                {(id) => (
                  <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value); }} data-testid="status-filter">
                    <option value="">همه وضعیت‌ها</option>
                    {Object.entries(LOT_STATE).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                  </select>
                )}
              </Field>
              <span className="muted p8count" data-testid="qa-shown">{lots.isSuccess ? `${toFaDigits(shown.length)} ردیف` : ""}</span>
            </div>
            {can(PERM6.stockRead) ? (
              <DataView query={lots} loading="در حال دریافت لات‌ها…" errorTitle="لات‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "لاتی با این وضعیت ثبت نشده است." }}>
                {() => (
                  <TableWrap>
                    <table className="p3table" data-testid="qa-table">
                      <thead><tr><th scope="col">شناسه لات</th><th scope="col">ماده</th><th scope="col">تأمین‌کننده</th><th scope="col">گرید پیشنهادی</th><th scope="col">نمونه</th><th scope="col">نتیجه اولیه</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                      <tbody>
                        {shown.map((l) => {
                          const i = newest.get(l.material_lot_id);
                          return (
                            <tr key={l.material_lot_id} data-testid="qa-row">
                              <td><bdi dir="ltr">{l.lot_no}</bdi><small className="cell-sub">{LOT_FORM[l.lot_kind] ?? l.lot_kind} · {qty(l.on_hand_qty, l.uom)}</small></td>
                              <td><MaterialRef id={l.material_id} withName /></td>
                              <td><span className="muted" title={SUPPLIER}>ثبت نشده</span></td>
                              <td>{l.grade_text ? <bdi dir="ltr">{l.grade_text}</bdi> : <span className="muted">ثبت نشده</span>}</td>
                              <td>{i?.inspected_quantity_text ? qty(i.inspected_quantity_text, i.uom) : "—"}</td>
                              <td>{inspections.isSuccess ? <InspectionState i={i} /> : "—"}</td>
                              <td><StatusChip {...toneLabel(LOT_STATE, l.quality_status)} /><StandardMark lot={l} /></td>
                              <td><button type="button" className="btn btn--outline btn--small" onClick={() => { setLotId(l.material_lot_id); }} data-testid="qa-open">بررسی</button></td>
                            </tr>
                          );
                        })}
                        {lots.isSuccess && shown.length === 0 && all.length > 0 ? <tr><td colSpan={8} className="table__empty">لاتی با این جستجو نیست.</td></tr> : null}
                      </tbody>
                    </table>
                  </TableWrap>
                )}
              </DataView>
            ) : null}
            {can(PERM6.stockRead) ? <P6Pager paging={paging} next={lots.data?.page.next_cursor} /> : null}
            {can(PERM6.stockRead) ? null : (
              <p className="state" role="status">نقش شما اجازه دیدن موجودی انبار را ندارد؛ برای دسترسی به مدیر سیستم بگویید.</p>
            )}
          </section>
        </div>
        <div className="p6qa__side">
          <section className="panel p3panel" aria-labelledby="qa-std-title" data-fid="standard" data-testid="qa-standard">
            <div className="p3panel__head">
              <div>
                <h2 id="qa-std-title">استاندارد بازرسی</h2>
                <p className="p6sub">لات‌ها بر حسب وضعیت کیفی و قاعده مواد</p>
              </div>
            </div>
            <ul className="p6grades" aria-label="لات‌ها بر حسب وضعیت کیفی">
              {(["RELEASED", "QUARANTINE", "ON_HOLD", "REJECTED"] as const).map((s) => (
                <li key={s} className={`p6grades__card p6grades__card--${s.toLowerCase()}`}>
                  <strong>{statusCount(s)}</strong>
                  <span>{LOT_STATE[s]?.label}</span>
                </li>
              ))}
            </ul>
            <p className="p6warn">فهرست گرید مواد هنوز تعیین نشده است؛ گرید محصول برای لات مواد به کار نمی‌رود.</p>
            <dl className="p6facts" data-testid="qa-standard-facts">
              <div><dt>مشتری</dt><dd>ندارد؛ استاندارد کارخانه</dd></div>
              <div><dt>گرید لازم</dt><dd>همان متن سفارش</dd></div>
              <div><dt>نسخه استاندارد</dt><dd>نسخه تأییدشده هر ماده</dd></div>
              <div><dt>شیوه نمونه‌برداری</dt><dd>مقدار را بازرس ثبت می‌کند</dd></div>
              <div><dt>تخصیص مواد</dt><dd>فقط لات مجاز</dd></div>
            </dl>
            {can(PERM6.snapshotRead) ? <SnapshotFreshness compact plain /> : <StockFreshness materialId={all[0]?.material_id ?? names.data?.items[0]?.material_id ?? null} read={names.isSuccess} />}
          </section>
          <section className="panel p3panel" aria-labelledby="qa-alerts-title" data-fid="alerts" data-testid="qa-alerts">
            <div className="p3panel__head">
              <h2 id="qa-alerts-title">هشدارها و تصمیم‌های لازم</h2>
              <span className="p3pill" data-testid="qa-alerts-count">{holds.isPending ? "…" : `${followUp} مورد قابل پیگیری`}</span>
            </div>
            <DataView query={holds} loading="در حال دریافت توقف‌ها…" errorTitle="توقف‌ها دریافت نشد" isEmpty={() => false}>
              {() => (
                // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard
                <div className="p8alerts" tabIndex={0} role="region" aria-label="فهرست هشدارها و تصمیم‌ها">
                  <ul className="p6alerts">
                    {active.length === 0 ? <li className="p6alerts__item p6alerts__item--info" data-testid="qa-alerts-empty"><Icon name="check" size={16} /><span>توقف فعالی نیست.</span></li> : null}
                    {!seesInspections || inspections.isError ? <li className="p6alerts__item p6alerts__item--info" data-testid="qa-alerts-partial"><Icon name="alert" size={16} /><span>{seesInspections ? "بازرسی‌های منتظر تصمیم دریافت نشد." : "نقش شما بازرسی‌های منتظر تصمیم را نمی‌بیند."}</span></li> : null}
                    {waiting.map((i) => (
                      <li key={i.inspection_id} className="p6alerts__item p6alerts__item--decision" data-testid="qa-alert-waiting">
                        <Icon name="clock" size={16} />
                        <span>بازرسی <bdi dir="ltr">{i.inspection_no}</bdi> منتظر تصمیم است.</span>
                        <button type="button" className="btn btn--outline btn--small" onClick={() => { setLotId(i.material_lot_id); }}>لات</button>
                      </li>
                    ))}
                    {active.map((h) => (
                      <li key={h.quality_hold_id} className="p6alerts__item" data-testid="qa-alert">
                        <Icon name="alert" size={16} />
                        <span>لات <LotNo no={lotNo(h.material_lot_id)} /> · {HOLD_KIND[h.kind] ?? h.kind}: {h.reason}</span>
                        <button type="button" className="btn btn--outline btn--small" onClick={() => { setLotId(h.material_lot_id); }} data-testid="qa-alert-open">لات</button>
                      </li>
                    ))}
                    <li className="p6alerts__item p6alerts__item--decision" data-testid="qa-alert-decision">
                      <Icon name="alert" size={16} />
                      <span>آزادسازی و رد لات فقط با مدیر کیفیتی است که آن را بازرسی نکرده.</span>
                    </li>
                  </ul>
                </div>
              )}
            </DataView>
          </section>
        </div>
      </div>
      <div className="p6qa__bottom">
        <section className="panel p3panel" aria-labelledby="qa-tasks-title" data-fid="tasks" data-testid="tasks">
          <div className="p3panel__head">
            <h2 id="qa-tasks-title">تسک‌ها و رویدادهای اخیر</h2>
            <button type="button" className="btn btn--link btn--small" onClick={() => { setTool("history"); }} data-testid="qa-history">مشاهده تاریخچه</button>
          </div>
          <Events items={events.slice(0, 3)} empty={nothing} partial={partial} />
        </section>
        <section className="panel p3panel" aria-labelledby="qa-rules-title" data-fid="rules" data-testid="qa-rules">
          <div className="p3panel__head">
            <h2 id="qa-rules-title">قواعد تخصصی این صفحه</h2>
            <span className="muted p8small">۳ قاعده</span>
          </div>
          <ul className="p3tasks">
            <li className="p3tasks__item"><span className="p8check" aria-hidden="true"><Icon name="check" size={12} /></span>لات قرنطینه یا متوقف رزرو نمی‌شود.</li>
            <li className="p3tasks__item"><span className="p8check" aria-hidden="true"><Icon name="check" size={12} /></span>افزایش لات در شمارش، بازرسی تازه می‌خواهد (قاعده موقت).</li>
            <li className="p3tasks__item"><span className="p8check" aria-hidden="true"><Icon name="check" size={12} /></span>مقدار با حد پایین، هدف و حد بالا سنجیده می‌شود.</li>
          </ul>
        </section>
      </div>
      {tool === "start" || tool === "sample" ? <PickLot mode={tool} drafts={new Map(drafts.map((i) => [i.material_lot_id ?? "", i]))} from={inspections} onPick={(id) => { setTool(null); setLotId(id); }} onClose={() => { setTool(null); }} /> : null}
      {tool === "check" ? <DataCheck lots={byStatus.QUARANTINE.data} bare={names.data?.items.filter((l) => l.without_standard).length} loaded={inspections.isSuccess} drafts={drafts.length} waiting={waiting.length} onClose={() => { setTool(null); }} /> : null}
      {tool === "history" ? (
        <Dialog title="تاریخچه کیفیت مواد" onClose={() => { setTool(null); }} testId="qa-history-dialog">
          <Events items={events.slice(0, 50)} empty={nothing} partial={partial} />
          {events.length > 50 ? <p className="field__hint">۵۰ رویداد آخر نشان داده شد؛ تاریخچه کامل هر لات در پنجره همان لات است.</p> : null}
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={() => { setTool(null); }}>بستن</button></div>
        </Dialog>
      ) : null}
      {lotId && !lot && byId.isError ? (
        <Dialog title="کیفیت لات" onClose={() => { setLotId(null); if (at) navigate("/qa/materials"); }} testId="qa-lot-missing">
          <p className="notice notice--error" role="alert">این لات پیدا نشد یا دریافت نشد.</p>
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={() => { setLotId(null); if (at) navigate("/qa/materials"); }}>بستن</button></div>
        </Dialog>
      ) : null}
      {lot ? <LotQaDialog key={lot.material_lot_id} lot={lot} holds={holds.data ? hs.filter((h) => h.material_lot_id === lot.material_lot_id) : null} from={holds} inspection={at?.id === lot.material_lot_id ? at.inspection : null} onClose={() => { setLotId(null); if (at) navigate("/qa/materials"); }} /> : null}
    </div>
  );
}

/** How old the official stock is, for who may read the stock but not the stock files of Rahkaran: the stock of any material
 * carries the same note. */
function StockFreshness({ materialId, read }: { materialId: string | null; read: boolean }) {
  const q = useQuery({
    queryKey: [...K6.stock, "freshness"],
    enabled: !!materialId,
    queryFn: async ({ signal }) => (await get6("/warehouse/availability", g6.availability, { material_id: materialId ?? "" }, signal)).data,
    staleTime: 30_000,
  });
  const say = (text: string) => <p className="snapbanner snapbanner--unknown" role="status" data-testid="snapshot-banner" data-freshness="NONE">{text}</p>;
  if (!materialId) return say(read ? "لاتی ثبت نشده است؛ تازگی موجودی راهکاران با اولین لات دیده می‌شود." : "تازگی موجودی راهکاران معلوم نیست.");
  if (q.isPending) return <p className="snapbanner snapbanner--unknown state--loading" role="status">در حال دریافت تازگی موجودی…</p>;
  if (!q.data) return <p className="snapbanner snapbanner--stale" role="alert" data-testid="snapshot-banner" data-freshness="ERROR">تازگی موجودی راهکاران دریافت نشد؛ موجودی را به‌روز فرض نکنید.</p>;
  return <FreshnessBanner banner={q.data.snapshot} compact plain />;
}

/** Code and name in one line of text. */
function MaterialName({ id }: { id: string }) {
  const name = materialOf(useMaterials().data?.items, id)?.canonical_name_fa;
  return <><MaterialRef id={id} />{name ? ` ${name}` : ""}</>;
}

/** The number of a lot, or that this person cannot see it. */
function LotNo({ no }: { no: string | null }) {
  return no ? <bdi dir="ltr">{no}</bdi> : <span className="muted">نامعلوم</span>;
}

/** Holds and inspections in one list, the newest first. */
function recent(holds: readonly QualityHold[], inspections: readonly Inspection[], lotNo: (id: string) => string | null): QaEvent[] {
  const of: QaEvent[] = holds.map((h) => ({
    key: h.quality_hold_id,
    at: h.released_at ?? h.applied_at,
    text: <>لات <LotNo no={lotNo(h.material_lot_id)} /> · {HOLD_KIND[h.kind] ?? h.kind} · {toneLabel(HOLD_STATUS, h.status).label}</>,
  }));
  for (const i of inspections) {
    const end = i.incoming_disposition ? toneLabel(DISPOSITION, i.incoming_disposition).label : toneLabel(INSPECTION_STATUS, i.status).label;
    of.push({ key: i.inspection_id, at: i.decided_at ?? i.submitted_at ?? i.created_at, text: <>بازرسی <bdi dir="ltr">{i.inspection_no}</bdi> · {end}</> });
  }
  return of.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

/** «ثبت نتیجه بازرسی» / «افزودن نمونه»: choose the lot that waits, or the one whose inspection is open. */
function PickLot({ mode, drafts, from, onPick, onClose }: { mode: "start" | "sample"; drafts: ReadonlyMap<string, Inspection>; from: { isError: boolean; isSuccess: boolean; error: unknown }; onPick: (lotId: string) => void; onClose: () => void }) {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const quarantine = useAllPages([...K6.qa, "pick"], "/warehouse/lots", g6.lotPage, { quality_status: "QUARANTINE" }, can(PERM6.stockRead), 20);
  const held = useAllPages([...K6.qa, "pick"], "/warehouse/lots", g6.lotPage, { quality_status: "ON_HOLD" }, can(PERM6.stockRead), 20);
  const all = [...(quarantine.data?.items ?? []), ...(held.data?.items ?? [])];
  const found = all.filter((l) => (mode === "start" || drafts.has(l.material_lot_id)) && l.lot_no.includes(term.trim()));
  return (
    <Dialog title={mode === "start" ? "انتخاب لات برای بازرسی" : "انتخاب بازرسی باز برای نمونه تازه"} onClose={onClose} testId="qa-pick-dialog">
      <Field label="جستجو در شناسه لات">{(id) => <input id={id} className="input" dir="ltr" value={term} onChange={(e) => { setTerm(e.target.value); }} data-testid="qa-pick-search" />}</Field>
      <NotRead of={[from]} what="بازرسی‌های باز" {...(mode === "start" ? { then: "معلوم نیست کدام لات بازرسی باز دارد" } : {})} />
      <DataView query={quarantine} loading="در حال دریافت لات‌ها…" errorTitle="لات‌ها دریافت نشد">
        {() => held.isError ? <p className="notice notice--error" role="alert">لات‌های متوقف دریافت نشد.</p> : mode === "sample" && !from.isSuccess ? null : found.length === 0 && held.isSuccess ? (
          <p className="state" role="status" data-testid="qa-pick-empty">{mode === "start" ? "لاتی منتظر بازرسی نیست." : "بازرسی بازی نیست. اول بازرسی لات را شروع کنید."}</p>
        ) : (
          <ul className="plain-list">
            {found.slice(0, 50).map((l) => (
              <li key={l.material_lot_id} data-testid="qa-pick-row">
                <button type="button" className="btn btn--outline btn--small" onClick={() => { onPick(l.material_lot_id); }} data-testid="qa-pick"><bdi dir="ltr">{l.lot_no}</bdi></button>{" "}
                {toneLabel(LOT_STATE, l.quality_status).label} · <MaterialRef id={l.material_id} /> · {qty(l.on_hand_qty, l.uom)}{drafts.has(l.material_lot_id) ? " · بازرسی باز دارد" : ""}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      {found.length > 50 ? <p className="field__hint">۵۰ لات اول نشان داده شد؛ برای بقیه جستجو کنید.</p> : null}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** «کنترل داده‌ها»: what is unfinished in the recorded data. */
function DataCheck({ lots, bare, loaded, drafts, waiting, onClose }: { lots: number | undefined; bare: number | undefined; loaded: boolean; drafts: number; waiting: number; onClose: () => void }) {
  const fig = (n: number | undefined) => (loaded && n !== undefined ? toFaDigits(n) : "—");
  return (
    <Dialog title="کنترل داده‌های کیفیت مواد" onClose={onClose} testId="qa-check-dialog">
      <dl className="p8facts">
        <div><dt>لات در قرنطینه</dt><dd>{lots === undefined ? "—" : toFaDigits(lots)}</dd></div>
        <div><dt>بازرسی شروع‌شده و ارسال‌نشده</dt><dd data-testid="qa-check-drafts">{fig(drafts)}</dd></div>
        <div><dt>بازرسی منتظر تصمیم</dt><dd>{fig(waiting)}</dd></div>
        <div><dt>لات آزادشده بدون استاندارد</dt><dd data-testid="qa-check-bare">{bare === undefined ? "—" : toFaDigits(bare)}</dd></div>
      </dl>
      {loaded ? null : <p className="field__hint">بازرسی‌ها برای نقش شما قابل مشاهده نیست یا دریافت نشد.</p>}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** `holds`: null while they were not read; `from`: that read. */
function LotQaDialog({ inspection, lot, holds, from, onClose }: { inspection: string | null; lot: MaterialLot; holds: QualityHold[] | null; from: { isError: boolean; error: unknown }; onClose: () => void }) {
  const { can } = useAuth();
  const action = useAction();
  const [dialog, setDialog] = useState<"hold" | { h: QualityHold; what: "RELEASE" | "REJECT_LOT" } | null>(null);
  const [inspectionId, setInspectionId] = useState<string | null>(inspection);
  const [grade, setGrade] = useState(lot.grade_text ?? "");
  const [note, setNote] = useState("");
  const inv = [K6.qa, K6.stock, K8.inspections];
  const active = (holds ?? []).filter((h) => h.status === "ACTIVE");
  const inspections = useLotInspections(lot.material_lot_id);
  const newest = inspections.items.find((i) => i.status !== "CANCELLED");
  const open = can(PERM8.inspectionRead) && !inspections.isSuccess ? null : !!newest && OPEN_STATES.includes(newest.status);
  return (
    <Dialog title={`کیفیت لات ${lot.lot_no}`} onClose={onClose} testId="qa-lot-dialog">
      <p className="lead">
        <StatusChip {...toneLabel(LOT_STATE, lot.quality_status)} testId="qa-lot-status" /> · ماده <MaterialName id={lot.material_id} /> · {LOT_FORM[lot.lot_kind] ?? lot.lot_kind} · {qty(lot.on_hand_qty, lot.uom)}
        <StandardMark lot={lot} testId="qa-lot-without-standard" />
      </p>
      {can(PERM8.inspectionRead) ? (
        <section className="p8part" aria-label="بازرسی‌های لات" data-testid="qa-lot-inspections">
          <h3 className="dialog__sub">بازرسی‌ها</h3>
          {inspections.isPending ? <p className="state--loading" role="status">در حال دریافت بازرسی‌ها…</p> : null}
          <NotRead of={[inspections]} what="بازرسی‌های این لات" />
          {inspections.isSuccess && inspections.items.length === 0 ? <p className="field__hint" data-testid="qa-lot-inspections-empty">این لات هنوز بازرسی نشده است.</p> : null}
          <ul className="plain-list">
            {inspections.items.map((i) => (
              <li key={i.inspection_id} data-testid="inspection-row">
                <bdi dir="ltr">{i.inspection_no}</bdi> · <StatusChip {...toneLabel(INSPECTION_STATUS, i.status)} />{i.incoming_disposition ? ` · ${toneLabel(DISPOSITION, i.incoming_disposition).label}` : ""} · {formatJalaliDateTime(i.decided_at ?? i.submitted_at ?? i.created_at)}{" "}
                <button type="button" className="btn btn--outline btn--small" onClick={() => { setInspectionId(i.inspection_id); }} data-testid="inspection-open">{i.status === "SUBMITTED" && can(PERM8.incomingDecide) ? "بررسی و تصمیم" : i.status === "DRAFT" && can(PERM8.inspectionRecord) ? "ادامه بازرسی" : "مشاهده"}</button>
              </li>
            ))}
          </ul>
          {can(PERM8.inspectionRecord) && inspections.isSuccess && !open && lot.quality_status !== "REJECTED" ? (
            <div className="form__actions">
              {active.length > 0 ? (
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={action.pending}
                  onClick={() => { void action.run((key) => startInspection(lot.material_lot_id, key), inv).then((r) => { if (r) setInspectionId(r.data.inspection_id); }); }}
                  data-testid="inspection-start"
                >شروع بازرسی</button>
              ) : holds === null ? <DisabledAction label="شروع بازرسی" reason="توقف‌های این لات دریافت نشده است." testId="inspection-start-unknown" />
                : <DisabledAction label="شروع بازرسی" reason="بازرسی برای لاتی است که متوقف باشد. اول توقف کیفی ثبت کنید." testId="inspection-start-disabled" />}
            </div>
          ) : null}
        </section>
      ) : null}
      <LotCases lot={lot} />
      <h3 className="dialog__sub">توقف‌ها</h3>
      <NotRead of={[from]} what="توقف‌های این لات" />
      {holds === null ? null : holds.length === 0 ? <p className="field__hint" data-testid="qa-lot-holds-empty">توقفی برای این لات ثبت نشده است.</p> : (
        <ul className="plain-list" data-testid="qa-lot-holds">
          {holds.map((h) => (
            <li key={h.quality_hold_id}>
              {HOLD_KIND[h.kind] ?? h.kind} · <StatusChip {...toneLabel(HOLD_STATUS, h.status)} /> · {h.reason} · {formatJalaliDateTime(h.applied_at)}
              {h.release_note ? ` · ${h.release_note}` : null}
              {h.status === "ACTIVE" ? (
                <span className="p8ends">
                  {(["RELEASE", "REJECT_LOT"] as const).map((what) => <HoldEnd key={what} h={h} what={what} open={open} onClick={() => { action.reset(); setDialog({ h, what }); }} />)}
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <div className="form__actions">
        {can(PERM6.holdApply) ? (
          lot.quality_status !== "REJECTED" ? <button type="button" className="btn btn--outline" onClick={() => { action.reset(); setDialog("hold"); }} data-testid="qa-hold">ثبت توقف کیفی</button> : null
        ) : (
          <DisabledAction label="ثبت توقف کیفی" reason="ثبت توقف نقش بازرس کیفیت یا انبار مواد می‌خواهد." testId="qa-hold-disabled" />
        )}
      </div>
      <h3 className="dialog__sub">گرید لات</h3>
      {can(PERM6.gradeSet) ? (
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault();
            void action.run((key) => send6Grade(lot, grade.trim(), note.trim(), key), inv);
          }}
        >
          <Field label="گرید (متن مصوب)">{(id) => <input id={id} className="input" dir="ltr" value={grade} onChange={(e) => { setGrade(e.target.value); }} data-testid="qa-grade" />}</Field>
          <Field label="یادداشت">{(id) => <input id={id} className="input" value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
          <div className="form__actions">
            <button type="submit" className="btn btn--primary" disabled={action.pending || !grade.trim()} data-testid="qa-grade-submit">ثبت گرید</button>
          </div>
        </form>
      ) : (
        <DisabledAction label="ثبت گرید" reason="ثبت گرید لات نقش مدیر کیفیت می‌خواهد." testId="qa-grade-disabled" />
      )}
      {dialog === null ? <ActionError error={action.error} fields={FIELDS} says={holdSays(null)} plain /> : null}
      <div className="form__actions">
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>
      {inspectionId ? <InspectionDialog lot={lot} holds={holds} inspectionId={inspectionId} onClose={() => { setInspectionId(null); }} /> : null}
      {dialog !== null && dialog !== "hold" ? (
        <ReasonDialog
          plain
          title={`${dialog.what === "RELEASE" ? "آزادسازی" : "رد"} لات ${lot.lot_no}`}
          description={dialog.what === "RELEASE" ? "این توقف برداشته می‌شود. لاتی که قرنطینه یا بازرسی داشته بدون تصمیم آزادسازیِ بازرسی آزاد نمی‌شود." : "لات رد می‌شود و دیگر آزاد نمی‌شود."}
          submitLabel={dialog.what === "RELEASE" ? "آزادسازی" : "رد لات"}
          danger={dialog.what === "REJECT_LOT"}
          action={action}
          testId="qa-end-dialog"
          fields={FIELDS}
          says={holdSays(dialog.what)}
          onClose={() => { setDialog(null); }}
          onSubmit={async (note) => !!(await action.run((key) => endHold(dialog.h, dialog.what, note, key), inv))}
        />
      ) : null}
      {dialog === "hold" ? (
        <ReasonDialog
          plain
          title={`توقف کیفی لات ${lot.lot_no}`}
          description="لات از موجودی آزاد خارج می‌شود؛ رزروهای آن معلق می‌شوند."
          submitLabel="ثبت توقف"
          action={action}
          testId="qa-hold-dialog"
          fields={FIELDS}
          onClose={() => { setDialog(null); }}
          onSubmit={async (reason) => !!(await action.run((key) => send6Hold(lot.material_lot_id, reason, key), inv))}
        />
      ) : null}
    </Dialog>
  );
}

function send6Hold(lotId: string, reason: string, key: string) {
  return send6("/qa/material-holds", g6.hold, { material_lot_id: lotId, reason }, key);
}
function send6Grade(lot: MaterialLot, grade: string, note: string, key: string) {
  return send6(`/qa/material-lots/${lot.material_lot_id}/grade`, g6.lot, { grade_text: grade, note }, key, lot.row_version);
}

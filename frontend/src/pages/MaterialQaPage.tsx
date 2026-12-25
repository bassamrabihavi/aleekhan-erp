// Page 24 «تضمین کیفیت مواد و قرنطینه (QA)» — PHASE_06 part only (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.4; the
// 21_28 production / quality template): lots by quality status, quality holds (quarantine / hold), applying a hold,
// releasing / rejecting (permission qa.material_hold.release: matrix v8.0 grants it to the quality manager only,
// DEC-143, and whoever applied a hold does not release it; a lot also needs a recorded inspection first, DEC-151; the
// action itself is not built on this page yet) and the lot grade (DEC-096 (a) APPROVED: exact-match grade text, a real
// call with MFA for qa.material_grade.set, which matrix v8.0 moved to the quality manager). Incoming inspections,
// sampling plans and inspection results
// are PHASE_08: shown as «در دست ساخت», never as sample data. The product grade scale (A+ / A / B / C) is decided for
// products only; the material grade list is NOT decided, so no grade scale is drawn here.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, get6, GATED6, K6, PERM6, send6, type MaterialLot, type QualityHold } from "../api/phase06";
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
import { HOLD_KIND, HOLD_STATUS, LOT_KIND, LOT_STATUS, qty } from "../lib/labels06";
import { tehranMidnight } from "../lib/labels05";
import { useAllCount, useAllPages, usePaging } from "../lib/queries06";
import { useAction } from "../lib/useAction";
import { Denied, InfoButtons, Kpis, SearchField, StatusFilter } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { GateNote, MaterialRef, P6Pager, ProductionChips, SnapshotFreshness, WithheldAction } from "./phase06Shared";

export function MaterialQaPage() {
  const { can } = useAuth();
  if (!can(PERM6.holdRead)) return <Denied testId="qa-page" page="صفحه ۲۴ · فاز ۶" title="تضمین کیفیت مواد و قرنطینه (QA)" />;
  return <QaView />;
}

const RELEASE_LATER = "آزادسازی و رد لات در این صفحه هنوز ساخته نشده است.";
const RULES = "لات قرنطینه یا Hold در موجودی آزاد، رزرو و نیازسنجی حساب نمی‌شود. آزادسازی یا رد لات مجوز qa.material_hold.release می‌خواهد که فقط مدیر کیفیت دارد (DEC-143)؛ هرکس توقف را ثبت کرده، خودش آن را برنمی‌دارد و پیش از آزادسازی، بازرسی ثبت‌شده لازم است (DEC-151). گرید لات متن آزاد است و فقط با گرید سفارش دقیقاً هم‌خوان رزرو می‌شود (DEC-096 مصوب). بازرسی ورودی و نمونه‌برداری در فاز ۸ ساخته می‌شود.";
const LATER = "بازرسی ورودی، نمونه‌برداری و ثبت نتیجه بازرسی در فاز ۸ ساخته می‌شود.";
const FLOW: readonly (readonly [string, IconName, string])[] = [
  ["ثبت رسید", "inbox", "رسید انبار؛ لات در قرنطینه"],
  ["نمونه‌برداری", "clipboard", "فاز ۸"],
  ["بازرسی ورودی", "quality", "فاز ۸"],
  ["تخصیص گرید", "layers", "DEC-096"],
  ["آزاد / Hold / رد", "check", "مدیر کیفیت"],
];

/** Releasing or rejecting a held lot: the quality manager holds the permission, but the page has no action yet. */
function HoldEnd({ label, testId }: { label: string; testId: string }) {
  const { can } = useAuth();
  if (can(PERM6.holdRelease)) return <DisabledAction label={label} reason={RELEASE_LATER} testId={testId} />;
  return <WithheldAction label={label} perm={PERM6.holdRelease} testId={testId} />;
}

function QaView() {
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  const [lotId, setLotId] = useState<string | null>(null);
  // REV-0651: the lot table is cursor-paged; every figure (KPIs, status cards, alerts) reads the WHOLE list (all
  // pages, refused past the cap: then «—»), never the visible page
  const paging = usePaging({ status });
  const lots = useQuery({
    queryKey: [...K6.qa, "lots", status, paging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/lots", g6.lotPage, { quality_status: status || undefined, cursor: paging.cursor, page_size: 50 }, signal)).data,
    enabled: can(PERM6.stockRead),
  });
  const holds = useAllPages([...K6.qa, "holds"], "/qa/material-holds", g6.holdPage);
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
        page="صفحه ۲۴ · فاز ۶ · کیفیت مواد"
        title="تضمین کیفیت مواد و قرنطینه (QA)"
        lead="قرنطینه، Hold و آزادسازی لات مواد پیش از مصرف در تولید."
        actions={
          <>
            <InfoButtons owner="مالک: تضمین کیفیت؛ اجرای جابه‌جایی با انبار. منبع: لات‌های انبار و پرونده‌های Hold کیفی." rules={RULES} />
            <DisabledAction primary label="ثبت نتیجه بازرسی" reason={LATER} testId="qa-inspect-later" />
          </>
        }
      />
      <ProductionChips active="24" />
      <Kpis label="خلاصه کیفیت مواد">
        <IconKpi icon="clock" label="کالا در انتظار بازرسی" value={statusCount("QUARANTINE")} note="لات در وضعیت قرنطینه (همه صفحه‌ها)" tone="warn" testId="kpi-qa-waiting" />
        <IconKpi icon="alert" label="کالا قرنطینه · Hold فعال" value={holdFig(active.length)} note="Hold کیفی فعال روی لات" tone={active.length > 0 ? "critical" : undefined} testId="kpi-qa-holds" />
        <IconKpi icon="check" label="قبول‌شده امروز" value={holdFig(releasedToday)} note="Hold آزادشده از ۰۰:۰۰ امروز (تهران)" tone="good" testId="kpi-qa-released" />
        <IconKpi icon="quality" label="استاندارد فعال" value="—" note="فهرست گرید مواد هنوز تعریف نشده؛ تطبیق دقیق (DEC-096)" tone="later" testId="kpi-qa-standard" />
      </Kpis>
      <div className="p6qa__grid">
        <div className="p6qa__main">
          <section className="panel p3panel p6qa__flow" aria-labelledby="qa-flow-title" data-fid="flow" data-testid="qa-flow">
            <div className="p3panel__head">
              <h2 id="qa-flow-title">چرخه و جریان عملیاتی</h2>
              <span className="muted">Lot · رسید · استاندارد</span>
            </div>
            <ol className="p6cycle" aria-label="چرخه کیفیت مواد">
              {FLOW.map(([label, icon, note]) => (
                <li key={label} className="p6cycle__step" title={note} data-fid-item>
                  <span className="p6cycle__dot" aria-hidden="true"><Icon name={icon} size={16} /></span>
                  <span className="p6cycle__label">{label}</span>
                  <small className="p6cycle__note">{note}</small>
                </li>
              ))}
            </ol>
            <p className="p6trace"><span className="p3pill">Traceability</span> هر تغییر وضعیت لات با شخص، زمان و دلیل در ممیزی ثبت می‌شود.</p>
          </section>
          <section className="panel p3panel" aria-labelledby="qa-table-title" data-fid="table" data-testid="qa-table-panel">
            <div className="p3panel__head">
              <h2 id="qa-table-title">بازرسی محموله‌ها</h2>
              <div className="p3panel__actions">
                <DisabledAction label="افزودن نمونه" reason={LATER} testId="qa-sample-later" />
              </div>
            </div>
            <div className="p6qa__filters">
              <SearchField value={term} onChange={setTerm} label="جستجو در Lot (همین صفحه)" />
              <StatusFilter value={status} onChange={setStatus} options={LOT_STATUS} />
            </div>
            {can(PERM6.stockRead) ? (
              <DataView query={lots} loading="در حال دریافت لات‌ها…" errorTitle="لات‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "لاتی با این وضعیت ثبت نشده است." }}>
                {() => (
                  <TableWrap>
                    <table className="p3table" data-testid="qa-table">
                      <thead><tr><th scope="col">Lot</th><th scope="col">ماده</th><th scope="col">نوع</th><th scope="col">مقدار</th><th scope="col">گرید</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                      <tbody>
                        {shown.map((l) => (
                          <tr key={l.material_lot_id} data-testid="qa-row">
                            <td><bdi dir="ltr">{l.lot_no}</bdi></td>
                            <td><MaterialRef id={l.material_id} /></td>
                            <td>{LOT_KIND[l.lot_kind] ?? l.lot_kind}</td>
                            <td>{qty(l.on_hand_qty, l.uom)}</td>
                            <td>{l.grade_text ? <bdi dir="ltr">{l.grade_text}</bdi> : <span className="muted">ثبت نشده</span>}</td>
                            <td><StatusChip {...toneLabel(LOT_STATUS, l.quality_status)} /></td>
                            <td><button type="button" className="btn btn--outline btn--small" onClick={() => { setLotId(l.material_lot_id); }} data-testid="qa-open">بررسی</button></td>
                          </tr>
                        ))}
                        {lots.isSuccess && shown.length === 0 && all.length > 0 ? <tr><td colSpan={7} className="table__empty">لاتی با این جستجو نیست.</td></tr> : null}
                      </tbody>
                    </table>
                  </TableWrap>
                )}
              </DataView>
            ) : null}
            {can(PERM6.stockRead) ? <P6Pager paging={paging} next={lots.data?.page.next_cursor} /> : null}
            {can(PERM6.stockRead) ? null : (
              <p className="state" role="status">فهرست لات‌ها مجوز warehouse.stock.read می‌خواهد.</p>
            )}
          </section>
        </div>
        <div className="p6qa__side">
          <section className="panel p3panel" aria-labelledby="qa-std-title" data-fid="standard" data-testid="qa-standard">
            <div className="p3panel__head">
              <div>
                <h2 id="qa-std-title">استاندارد بازرسی</h2>
                <p className="p6sub">لات‌ها بر حسب وضعیت کیفی و قواعد گرید</p>
              </div>
            </div>
            <ul className="p6grades" aria-label="لات‌ها بر حسب وضعیت کیفی">
              {(["RELEASED", "QUARANTINE", "ON_HOLD", "REJECTED"] as const).map((s) => (
                <li key={s} className={`p6grades__card p6grades__card--${s.toLowerCase()}`}>
                  <strong>{statusCount(s)}</strong>
                  <span>{LOT_STATUS[s]?.label}</span>
                </li>
              ))}
            </ul>
            <p className="p6warn">فهرست گرید مواد و چرم هنوز تصویب نشده است؛ گرید محصول (A+ / A / B / C) به لات مواد تعمیم داده نمی‌شود.</p>
            <dl className="p6facts" data-testid="qa-standard-facts">
              <div><dt>فهرست گرید مواد</dt><dd>تعریف نشده</dd></div>
              <div><dt>تطبیق گرید با سفارش</dt><dd>دقیق (DEC-096)</dd></div>
              <div><dt>آزادسازی / رد لات</dt><dd>مدیر کیفیت فاز ۸</dd></div>
              <div><dt>بازرسی ورودی</dt><dd>فاز ۸ (در دست ساخت)</dd></div>
            </dl>
            <SnapshotFreshness compact />
          </section>
          <section className="panel p3panel" aria-labelledby="qa-alerts-title" data-fid="alerts" data-testid="qa-alerts">
            <div className="p3panel__head">
              <h2 id="qa-alerts-title">هشدارها و تصمیم‌های لازم</h2>
              <span className="p3pill" data-testid="qa-alerts-count">{holds.isSuccess ? `${toFaDigits(active.length + 1)} مورد` : "…"}</span>
            </div>
            <DataView query={holds} loading="در حال دریافت Holdها…" errorTitle="Holdها دریافت نشد" isEmpty={() => false}>
              {() => (
                <ul className="p6alerts">
                  {active.length === 0 ? <li className="p6alerts__item p6alerts__item--info" data-testid="qa-alerts-empty"><Icon name="check" size={16} /><span>Hold فعالی نیست.</span></li> : null}
                  {active.slice(0, 3).map((h) => (
                    <li key={h.quality_hold_id} className="p6alerts__item" data-testid="qa-alert">
                      <Icon name="alert" size={16} />
                      <span>{HOLD_KIND[h.kind] ?? h.kind}: {h.reason}</span>
                      <button type="button" className="btn btn--outline btn--small" onClick={() => { setLotId(h.material_lot_id); }} data-testid="qa-alert-open">لات</button>
                    </li>
                  ))}
                  <li className="p6alerts__item p6alerts__item--decision" data-testid="qa-alert-decision">
                    <Icon name="alert" size={16} />
                    <span>آزادسازی / رد لات فقط با مدیر کیفیت (DEC-143)</span>
                  </li>
                </ul>
              )}
            </DataView>
          </section>
        </div>
      </div>
      <div className="p6qa__bottom">
        <section className="panel p3panel" aria-labelledby="qa-tasks-title" data-fid="tasks" data-testid="tasks">
          <div className="p3panel__head"><h2 id="qa-tasks-title">تسک‌ها و رویدادهای اخیر</h2></div>
          <ul className="p3tasks">
            {hs.slice(0, 3).map((h) => (
              <li key={h.quality_hold_id} className="p3tasks__item">
                <span className="p3tasks__dot" aria-hidden="true" />
                {HOLD_KIND[h.kind] ?? h.kind} · {toneLabel(HOLD_STATUS, h.status).label} · {formatJalaliDateTime(h.released_at ?? h.applied_at)}
              </li>
            ))}
            {holds.isSuccess && hs.length === 0 ? <li className="p3tasks__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />رویداد کیفی ثبت نشده است.</li> : null}
          </ul>
        </section>
        <section className="panel p3panel" aria-labelledby="qa-rules-title" data-fid="rules" data-testid="qa-rules">
          <div className="p3panel__head">
            <h2 id="qa-rules-title">قواعد تخصیصی این صفحه</h2>
            <span className="p3pill">۳ قاعده</span>
          </div>
          <ul className="p3tasks">
            <li className="p3tasks__item"><span className="p3tasks__dot" aria-hidden="true" />لات قرنطینه / Hold در موجودی آزاد و رزرو حساب نمی‌شود.</li>
            <li className="p3tasks__item"><span className="p3tasks__dot" aria-hidden="true" />آزادسازی یا رد لات فقط با مدیر کیفیت است (DEC-143)؛ دکمه آن در این صفحه هنوز ساخته نشده است.</li>
            <li className="p3tasks__item"><span className="p3tasks__dot" aria-hidden="true" />رزرو فقط با گرید دقیقاً هم‌خوان سفارش (DEC-096).</li>
          </ul>
        </section>
      </div>
      {lot ? <LotQaDialog lot={lot} holds={hs.filter((h) => h.material_lot_id === lot.material_lot_id)} onClose={() => { setLotId(null); }} /> : null}
    </div>
  );
}

function LotQaDialog({ lot, holds, onClose }: { lot: MaterialLot; holds: QualityHold[]; onClose: () => void }) {
  const { can } = useAuth();
  const action = useAction();
  const [dialog, setDialog] = useState<"hold" | null>(null);
  const [grade, setGrade] = useState(lot.grade_text ?? "");
  const [note, setNote] = useState("");
  const inv = [K6.qa, K6.stock];
  const active = holds.filter((h) => h.status === "ACTIVE");
  return (
    <Dialog title={`کیفیت لات ${lot.lot_no}`} onClose={onClose} testId="qa-lot-dialog">
      <p className="lead">
        <StatusChip {...toneLabel(LOT_STATUS, lot.quality_status)} testId="qa-lot-status" /> · {LOT_KIND[lot.lot_kind] ?? lot.lot_kind} · {qty(lot.on_hand_qty, lot.uom)}
      </p>
      <h3 className="dialog__sub">Holdها</h3>
      {holds.length === 0 ? <p className="field__hint">Hold برای این لات ثبت نشده است.</p> : (
        <ul className="plain-list" data-testid="qa-lot-holds">
          {holds.map((h) => (
            <li key={h.quality_hold_id}>
              {HOLD_KIND[h.kind] ?? h.kind} · <StatusChip {...toneLabel(HOLD_STATUS, h.status)} /> · {h.reason} · {formatJalaliDateTime(h.applied_at)}
              {h.release_note ? ` · ${h.release_note}` : null}
            </li>
          ))}
        </ul>
      )}
      <div className="form__actions">
        {can(PERM6.holdApply) ? (
          lot.quality_status !== "REJECTED" ? <button type="button" className="btn btn--outline" onClick={() => { action.reset(); setDialog("hold"); }} data-testid="qa-hold">اعمال Hold کیفی</button> : null
        ) : (
          <DisabledAction label="اعمال Hold کیفی" reason="اعمال Hold نقش بازرس کیفیت یا انبار مواد می‌خواهد." testId="qa-hold-disabled" />
        )}
        {active.length > 0 ? (
          <>
            <HoldEnd label="آزادسازی" testId="qa-release-withheld" />
            <HoldEnd label="رد لات" testId="qa-reject-withheld" />
          </>
        ) : null}
      </div>
      <h3 className="dialog__sub">گرید لات</h3>
      <GateNote decisions={GATED6.setLotGrade ?? []} testId="qa-grade-gate" />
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
        <DisabledAction label="ثبت گرید" reason="ثبت گرید لات نقش مدیر کیفیت (با MFA) می‌خواهد." testId="qa-grade-disabled" />
      )}
      <ActionError error={action.error} />
      <div className="form__actions">
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>
      {dialog === "hold" ? (
        <ReasonDialog
          title={`Hold کیفی لات ${lot.lot_no}`}
          description="لات از موجودی آزاد خارج می‌شود؛ رزروهای آن معلق می‌شوند."
          submitLabel="اعمال Hold"
          action={action}
          testId="qa-hold-dialog"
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

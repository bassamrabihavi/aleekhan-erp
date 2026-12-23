// Page 27 «ارسال، حواله و تحویل مشتری» (09.5 part A; the 21_28 production / quality template): shipment plans up to
// "document matched", Rahkaran sales issues and the finished-goods locations. Pick, departure, customer receipt, return and
// closeout are part B: visible as «در دست ساخت», never with a number. «صدور فاکتور» and «افزودن نمونه» are not built.
// No permission of this page is seeded in the product, so everybody sees the no-access state there.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PERM } from "../api/phase02";
import { documentStopped, g9, get9, K9, PERM9, SHIPMENT_STATES, type FgLocation, type SalesDocument, type Shipment } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, Num } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { DOCUMENT_STATE, DOCUMENT_STOPPED, LATER9, LOCATION_KIND9, LOCATION_STATUS9, NOT_CHECKED, notChecked, REACHABLE_STATES, reasonText, SHIPMENT_STATE } from "../lib/labels09";
import { customerPick, documentNo, serialPick } from "../lib/p9pickers";
import { usePaging } from "../lib/queries06";
import { useCommand9, useEligibility } from "../lib/queries09";
import { navigate } from "../lib/router";
import { CreatePlanDialog, CustomerRef, DataControlDialog, DocumentDialog, LocationDialog, Replayed, RetireDialog, ShipmentDialog, type Commands } from "./dispatchDialogs";
import { Denied, InfoButtons, Kpis, SearchField } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { P6Pager, ProductionChips } from "./phase06Shared";

const TITLE = "ارسال، حواله و تحویل مشتری";
const LATER = "در دست ساخت";
const RULES = "برنامه ارسال پیش‌نویس است تا حواله فروش راهکاران با آن تطبیق شود. حواله را یک نفر ثبت می‌کند و نفر دیگری تطبیق می‌دهد. یک حواله می‌تواند چند ارسال جزئی را پوشش دهد، ولی جمع آن‌ها از مقدار حواله و سفارش بیشتر نمی‌شود. هیچ کاری در این صفحه موجودی را کم نمی‌کند.";

export function DispatchPage({ shipmentId }: { shipmentId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM9.shipmentRead)) return <Denied testId="dispatch-page" page="صفحه ۲۷ · فاز ۹" title={TITLE} />;
  return <DispatchView shipmentId={shipmentId} />;
}

function DispatchView({ shipmentId }: { shipmentId: string | null }) {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const [state, setState] = useState("");
  const [serial, setSerial] = useState("");
  const [customer, setCustomer] = useState("");
  const [openId, setOpenId] = useState(shipmentId);
  const [shownId, setShownId] = useState(shipmentId);
  const [dialog, setDialog] = useState<"plan" | "document" | "data" | null>(null);
  const commands: Commands = { plan: useCommand9(), edit: useCommand9(), document: useCommand9(), match: useCommand9(), step: useCommand9(), location: useCommand9() };
  const filters = { state: state || undefined, serial_id: serial || undefined, customer_id: customer || undefined };
  const paging = usePaging(filters);
  const list = useQuery({
    queryKey: [...K9.shipments, "list", filters, paging.cursor],
    queryFn: async ({ signal }) => (await get9("/dispatch/shipments", g9.shipmentPage, { ...filters, cursor: paging.cursor, page_size: 20 }, signal)).data,
  });
  const all = list.data?.items ?? [];
  const wanted = toLatinDigits(term).trim().toLowerCase();
  const rows = all.filter((s) => !wanted || s.shipment_no.toLowerCase().includes(wanted) || s.lines.some((l) => l.serial_number.includes(wanted)));
  const shown = all.find((s) => s.shipment_id === shownId) ?? all[0] ?? null;
  const open = (id: string) => { setShownId(id); setOpenId(id); };
  const start = (what: "plan" | "document") => { commands[what].reset(); setDialog(what); };
  return (
    <>
      <div className="page p3page p3page--t p3page--p27" data-testid="dispatch-page">
        <div className="p9ship">
          <P3Head
            page="صفحه ۲۷ · فاز ۹ · انبار محصول و ارسال"
            title={TITLE}
            lead="برنامه ارسال جزئی و کامل و تطبیق آن با حواله فروش راهکاران."
            actions={
              <>
                <InfoButtons owner="مالک: انبار محصول و ارسال؛ ثبت حواله با بازرگانی. منبع: برنامه‌های ارسال، سفارش‌های تأییدشده و حواله‌هایی که از روی راهکاران ثبت می‌شود." rules={RULES} />
                {can(PERM9.shipmentPlan) ? (
                  <button type="button" className="btn btn--primary btn--compact" onClick={() => { start("plan"); }} data-testid="plan-new">ایجاد برنامه ارسال</button>
                ) : <DisabledAction primary label="ایجاد برنامه ارسال" reason="ایجاد برنامه مجوز برنامه ارسال (انبار یا بازرگانی) می‌خواهد." testId="plan-new-denied" />}
              </>
            }
          />
          <ProductionChips active="27" />
          <Replayed commands={commands} />
          <Kpis label="خلاصه ارسال — در دست ساخت">
            {(["درخواست‌های ارسال", "ارسال کامل", "ارسال جزئی", "مسدود کیفی"] as const).map((label) => (
              <IconKpi key={label} icon="truck" label={label} value={<span title={LATER9.summary}>—<span className="sr-only"> {LATER9.summary}</span></span>} note={LATER} tone="later" testId="kpi-later" />
            ))}
          </Kpis>
          <div className="p6qa__grid p9grid">
            <div className="p6qa__main">
              <Flow shipment={shown} />
              <section className="panel p3panel" aria-labelledby="p27-table" data-fid="table" data-testid="shipments-panel">
                <div className="p3panel__head">
                  <h2 id="p27-table">ارسال‌ها و مدارک مرتبط{rows.length > 1 ? <small className="p9count"> ({toFaDigits(rows.length)} ردیف)</small> : null}</h2>
                  <div className="p3panel__actions">
                    <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("data"); }} data-testid="data-control">کنترل داده‌ها</button>
                  </div>
                </div>
                <div className="p9filters">
                  <SearchField value={term} onChange={setTerm} label="جستجو (همین صفحه)" placeholder="شماره ارسال یا سریال…" />
                  <Field label="وضعیت">
                    {(id) => (
                      <select id={id} className="input" value={state} onChange={(e) => { setState(e.target.value); }} data-testid="state-filter">
                        <option value="">همه وضعیت‌ها</option>
                        {SHIPMENT_STATES.map((k) => <option key={k} value={k} disabled={!REACHABLE_STATES.includes(k)}>{SHIPMENT_STATE[k].label}{REACHABLE_STATES.includes(k) ? "" : ` (${LATER})`}</option>)}
                      </select>
                    )}
                  </Field>
                  <details className="p9more">
                    <summary data-testid="more-filters">سریال و مشتری{serial || customer ? " (فعال)" : ""}</summary>
                    <div className="p9more__box">
                      <SearchPicker label="سریال" testId="serial-filter" value={serial} onChange={setSerial} queryKey={[...K9.shipments, "serials", can(PERM.serialRead)]} fetchPage={serialPick(can(PERM.serialRead))} searchable={can(PERM.serialRead)} emptyLabel="همه سریال‌ها" />
                      {can(PERM.customerRead) ? <SearchPicker label="مشتری" testId="customer-filter" value={customer} onChange={setCustomer} queryKey={[...K9.shipments, "customers"]} fetchPage={customerPick} emptyLabel="همه مشتری‌ها" /> : <p className="field__hint">فیلتر مشتری مجوز خواندن مشتری می‌خواهد.</p>}
                    </div>
                  </details>
                </div>
                <DataView query={list} loading="در حال دریافت ارسال‌ها…" errorTitle="ارسال‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: state || serial || customer ? "ارسالی با این فیلتر نیست." : "هنوز برنامه ارسالی ثبت نشده است.", hint: state || serial || customer ? undefined : "از «ایجاد برنامه ارسال» شروع کنید." }}>
                  {() => <ShipmentTable rows={rows} shown={shown} onOpen={open} />}
                </DataView>
                <P6Pager paging={paging} next={list.data?.page.next_cursor} label="ارسال‌ها" />
              </section>
            </div>
            <div className="p6qa__side">
              <Precheck shipment={shown} />
              <Alerts shipment={shown} loading={list.isPending} onOpen={open} />
            </div>
          </div>
          <div className="p6qa__bottom">
            <OpenWork rows={all} loaded={list.isSuccess} onOpen={open} />
            <section className="panel p3panel" aria-labelledby="p27-rules" data-fid="rules" data-testid="dispatch-rules">
              <div className="p3panel__head"><h2 id="p27-rules">قواعد تخصصی این صفحه</h2></div>
              <ul className="p9rules">
                {["هر ارسال می‌تواند چند سریال و بخشی از مقدار سفارش را داشته باشد.", "ثبت‌کننده حواله نمی‌تواند همان حواله را تطبیق دهد.", "ثبت دوباره یک حواله یکسان مقدار را دو بار حساب نمی‌کند."].map((t) => (
                  <li key={t} className="p9rules__item"><span className="p9rules__tick" aria-hidden="true"><Icon name="check" size={12} /></span>{t}</li>
                ))}
              </ul>
            </section>
          </div>
        </div>
        <div className="p6qa__bottom p9lower">
          <Documents commands={commands} onNew={() => { start("document"); }} />
          <Locations commands={commands} />
        </div>
      </div>
      {openId ? <ShipmentDialog id={openId} commands={commands} onClose={() => { setOpenId(null); if (shipmentId) navigate("/dispatch/shipments"); }} /> : null}
      {dialog === "plan" ? <CreatePlanDialog command={commands.plan} onClose={() => { setDialog(null); }} onDone={(id) => { setDialog(null); open(id); }} /> : null}
      {dialog === "document" ? <DocumentDialog shipment={null} command={commands.document} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "data" ? <DataControlDialog onClose={() => { setDialog(null); }} /> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------- list
function quantities(s: Shipment): string {
  return s.lines.length > 3 ? `${toFaDigits(s.lines.length)} ردیف` : s.lines.map((l) => toFaDigits(l.qty)).join(" + ");
}

function ShipmentTable({ rows, shown, onOpen }: { rows: Shipment[]; shown: Shipment | null; onOpen: (id: string) => void }) {
  return (
    <TableWrap>
      <table className="p3table p9cards p9cards--two" data-testid="shipments">
        <thead><tr><th scope="col">ارسال</th><th scope="col">مشتری</th><th scope="col">سریال</th><th scope="col">گرید</th><th scope="col">تعداد</th><th scope="col">حواله</th><th scope="col">وضعیت</th></tr></thead>
        <tbody>
          {rows.length === 0 ? <tr><td colSpan={7} className="table__empty">در این صفحه از فهرست موردی با این جستجو نیست.</td></tr> : null}
          {rows.map((s) => (
            <tr key={s.shipment_id} data-testid="shipment-row" aria-current={s.shipment_id === shown?.shipment_id ? "true" : undefined}>
              <td data-label="ارسال"><button type="button" className="linkbtn" onClick={() => { onOpen(s.shipment_id); }} data-testid="shipment-open"><bdi dir="ltr">{s.shipment_no}</bdi></button></td>
              <td data-label="مشتری"><CustomerRef id={s.customer_id} /></td>
              <td data-label="سریال"><Num value={s.lines[0]?.serial_number} />{s.lines.length > 1 ? <small> و {toFaDigits(s.lines.length - 1)} ردیف دیگر</small> : null}</td>
              <td data-label="گرید"><span className="muted" title="گرید واقعی تا برداشت از انبار معلوم نیست.">معلوم نیست</span></td>
              <td data-label="تعداد">{quantities(s)}</td>
              <td data-label="حواله">{s.state === "CANCELLED" ? "—" : documentStopped(s) ? "متوقف" : s.lines.every((l) => l.document_line_id) ? "تطبیق شد" : "در انتظار حواله"}</td>
              <td data-label="وضعیت"><StatusChip {...(documentStopped(s) ? DOCUMENT_STOPPED : toneLabel(SHIPMENT_STATE, s.state))} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

// ------------------------------------------------------------------------------------------- panels of the shown shipment
/** The pictures of the six steps in the mockup's order; a finished step shows a tick instead. */
const STEP_ICONS = ["order", "cube", "documents", "inbox", "truck", "user"] as const;
type Step = "done" | "now" | "later" | "idle" | "stopped";
/** «تأیید موجودی» and everything after the match belong to part B: their step says so and is never ticked. */
function steps(s: Shipment | null): (readonly [string, Step, string])[] {
  const planned = s !== null && s.state !== "CANCELLED";
  const matched = planned && s.state !== "DRAFT";
  const document: readonly [string, Step, string] = s !== null && documentStopped(s)
    ? ["حواله راهکاران", "stopped", "متوقف است"]
    : ["حواله راهکاران", matched ? "done" : planned ? "now" : "idle", matched ? "تطبیق شد" : planned ? "در انتظار" : "—"];
  return [
    ["درخواست بازرگانی", planned ? "done" : "idle", planned ? "ثبت شد" : "—"],
    ["تأیید موجودی", "later", LATER],
    document,
    ["تحویل فروش", "later", LATER],
    ["ارسال", "later", LATER],
    ["تأیید مشتری", "later", LATER],
  ];
}

function Flow({ shipment }: { shipment: Shipment | null }) {
  return (
    <section className="panel p3panel p9flow" aria-labelledby="p27-flow" data-fid="flow" data-testid="flow">
      <div className="p3panel__head">
        <h2 id="p27-flow">چرخه و جریان عملیاتی</h2>
        <span className="muted" data-testid="flow-of">{shipment ? <>ارسال <bdi dir="ltr">{shipment.shipment_no}</bdi>{shipment.state === "CANCELLED" ? " (لغو شد)" : ""}</> : "ارسالی انتخاب نشده است"}</span>
      </div>
      <ol className="p9rail" aria-label="گام‌های ارسال">
        {steps(shipment).map(([label, step, note], i) => (
          <li key={label} className={`p9rail__step p9rail__step--${step}`} data-step={step} data-fid-item>
            <span className="p9rail__dot" aria-hidden="true"><Icon name={step === "done" ? "check" : step === "stopped" ? "alert" : STEP_ICONS[i] ?? "clock"} size={16} /></span>
            <span className="p9rail__label">{label}</span>
            <small className="p9rail__note">{note}</small>
          </li>
        ))}
      </ol>
      <p className="p6trace"><span className="p3pill">Traceability</span> هر تغییر وضعیت با شخص، زمان و دلیل در ممیزی ثبت می‌شود.</p>
    </section>
  );
}

function Precheck({ shipment }: { shipment: Shipment | null }) {
  const live = shipment !== null && shipment.state !== "CANCELLED";
  const q = useEligibility(live ? shipment.shipment_id : null);
  const codes = q.data?.not_checked ?? Object.keys(NOT_CHECKED);
  return (
    <section className="panel p3panel p9pre" aria-labelledby="p27-pre" data-fid="precheck" data-testid="precheck">
      <div className="p3panel__head"><h2 id="p27-pre">کنترل پیش از خروج</h2></div>
      <ol className="p9rail p9rail--small" aria-label="شرط‌هایی که هنوز بررسی نمی‌شوند" data-testid="precheck-not-checked">
        {codes.map((c) => (
          <li key={c} className="p9rail__step p9rail__step--later" title={notChecked(c).why}>
            <span className="p9rail__dot" aria-hidden="true">؟</span>
            <span className="p9rail__label">{notChecked(c).label}</span>
          </li>
        ))}
      </ol>
      <p className="p9pre__note">این شرط‌ها هنوز بررسی نمی‌شوند.</p>
      <dl className="p9facts">
        <div><dt>حواله رسمی</dt><dd>{!live ? "—" : documentStopped(shipment) ? DOCUMENT_STOPPED.label : shipment.lines.every((l) => l.document_line_id) ? "تطبیق شد" : "هنوز تطبیق نشده"}</dd></div>
        <div><dt>تحویل فروش</dt><dd title={LATER9.pick}>هنوز در دسترس نیست</dd></div>
        <div><dt>گرید قابل تحویل</dt><dd title={notChecked("GRADE").why}>بررسی نمی‌شود</dd></div>
        <div><dt>مانده سریال</dt><dd title={LATER9.dispatch}>هنوز در دسترس نیست</dd></div>
      </dl>
    </section>
  );
}

function Alerts({ shipment, loading, onOpen }: { shipment: Shipment | null; loading: boolean; onOpen: (id: string) => void }) {
  const live = shipment !== null && shipment.state !== "CANCELLED";
  const q = useEligibility(live ? shipment.shipment_id : null);
  const found = [...new Set((q.data?.findings ?? []).map((f) => f.reason))];
  // the stopped document first: it is the one that somebody has to resolve here
  const reasons = [...found.filter((r) => r === "SALES_DOCUMENT_NOT_VALID"), ...found.filter((r) => r !== "SALES_DOCUMENT_NOT_VALID")];
  return (
    <section className="panel p3panel" aria-labelledby="p27-alerts" data-fid="alerts" data-testid="dispatch-alerts">
      <div className="p3panel__head">
        <h2 id="p27-alerts">هشدارها و تصمیم‌های لازم</h2>
        {live ? <button type="button" className="btn btn--outline btn--small" onClick={() => { onOpen(shipment.shipment_id); }} data-testid="alerts-open">بررسی کامل</button> : null}
      </div>
      {live ? (
        <DataView query={q} loading="در حال بررسی…" errorTitle="بررسی آمادگی انجام نشد">
          {(e) => (
            <ul className="p6alerts">
              <li className="p6alerts__item" data-testid="alert-not-eligible"><Icon name="alert" size={16} /><span>{e.eligible && e.not_checked.length === 0 ? "قابل ارسال" : `«قابل ارسال» اعلام نمی‌شود: ${toFaDigits(e.not_checked.length)} شرط هنوز بررسی نمی‌شود.`}</span></li>
              {reasons.slice(0, 2).map((r) => <li key={r} className="p6alerts__item p6alerts__item--decision" data-code={r} data-testid="alert-finding"><Icon name="alertCircle" size={16} /><span>{reasonText(r)}</span></li>)}
              {reasons.length > 2 ? <li className="p6alerts__more" data-testid="alerts-more">و {toFaDigits(reasons.length - 2)} مورد دیگر در «بررسی کامل»</li> : null}
              {reasons.length === 0 ? <li className="p6alerts__item p6alerts__item--info"><Icon name="alertCircle" size={16} /><span>در سفارش، سریال و حواله مانعی دیده نشد.</span></li> : null}
            </ul>
          )}
        </DataView>
      ) : (
        <ul className="p6alerts"><li className="p6alerts__item p6alerts__item--info"><Icon name="alertCircle" size={16} /><span>{loading ? "در حال دریافت…" : "ارسال فعالی برای بررسی انتخاب نشده است."}</span></li></ul>
      )}
    </section>
  );
}

function OpenWork({ rows, loaded, onOpen }: { rows: Shipment[]; loaded: boolean; onOpen: (id: string) => void }) {
  const waiting = rows.filter((s) => s.state === "DRAFT").slice(0, 2);
  return (
    <section className="panel p3panel" aria-labelledby="p27-tasks" data-fid="tasks" data-testid="tasks">
      <div className="p3panel__head"><h2 id="p27-tasks">تسک‌ها و رویدادهای اخیر</h2><span className="muted">از همین صفحه فهرست</span></div>
      <ul className="p9rules">
        {waiting.map((s) => (
          <li key={s.shipment_id} className="p9rules__item"><span className="p3tasks__dot" aria-hidden="true" /><span>در انتظار تطبیق حواله: <button type="button" className="linkbtn" onClick={() => { onOpen(s.shipment_id); }}><bdi dir="ltr">{s.shipment_no}</bdi></button></span></li>
        ))}
        {loaded && waiting.length === 0 ? <li className="p9rules__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />در این صفحه از فهرست پیش‌نویسی نیست.</li> : null}
        <li className="p9rules__item" data-testid="events-later"><span className="p3tasks__dot" aria-hidden="true" />{LATER9.events}</li>
      </ul>
    </section>
  );
}

// ------------------------------------------------------------------------------------------- below the mockup content
function Documents({ commands, onNew }: { commands: Commands; onNew: () => void }) {
  const { can } = useAuth();
  const paging = usePaging("documents");
  const [cancel, setCancel] = useState<string | null>(null);
  const q = useQuery({
    queryKey: [...K9.documents, "list", paging.cursor],
    queryFn: async ({ signal }) => (await get9("/dispatch/sales-documents", g9.documentPage, { cursor: paging.cursor, page_size: 10 }, signal)).data,
  });
  // the live row, so that a reload after a 412 brings the new version into the open dialog
  const target: SalesDocument | undefined = q.data?.items.find((d) => d.sales_document_id === cancel);
  const may = can(PERM9.documentEnter);
  return (
    <section className="panel p3panel" aria-labelledby="p27-docs" data-testid="documents-panel">
      <div className="p3panel__head">
        <h2 id="p27-docs">حواله‌های فروش راهکاران</h2>
        {may ? <button type="button" className="btn btn--outline btn--compact" onClick={onNew} data-testid="document-new">ثبت حواله</button> : <DisabledAction label="ثبت حواله" reason="ثبت حواله مجوز ثبت حواله (بازرگانی) می‌خواهد." testId="document-new-denied" />}
      </div>
      <DataView query={q} loading="در حال دریافت حواله‌ها…" errorTitle="حواله‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "حواله‌ای ثبت نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="p3table p9cards" data-testid="documents">
              <thead><tr><th scope="col">شماره</th><th scope="col">مشتری</th><th scope="col">استفاده‌شده از مقدار</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
              <tbody>
                {d.items.map((x) => (
                  <tr key={x.sales_document_id} data-testid="document-row">
                    <td data-label="شماره"><Num value={documentNo(x)} />{x.similar_document_ids.length > 0 && x.state !== "CANCELLED" ? <span className="chip chip--warning chip--inline" data-testid="document-similar">شماره مشابه</span> : null}</td>
                    <td data-label="مشتری"><CustomerRef id={x.customer_id} /></td>
                    <td data-label="استفاده‌شده از مقدار">{x.lines.length > 3 ? `${toFaDigits(x.lines.length)} ردیف` : x.lines.map((l) => `${toFaDigits(l.drawn_qty)} از ${toFaDigits(l.qty)}`).join("، ")}</td>
                    <td data-label="وضعیت"><StatusChip {...toneLabel(DOCUMENT_STATE, x.state)} /></td>
                    <td data-label="عملیات">{x.state === "CANCELLED" ? "—" : may ? <button type="button" className="btn btn--outline btn--small" aria-label={`لغو حواله ${documentNo(x)}`} onClick={() => { commands.document.reset(); setCancel(x.sales_document_id); }} data-testid="document-cancel">لغو</button> : <span className="muted">مجوز ندارید</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="حواله‌ها" />
      {target ? (
        <ReasonDialog
          title={`لغو حواله ${documentNo(target)}`}
          description="شماره حواله آزاد می‌شود و می‌توان حواله درست را با همان شماره ثبت کرد. حواله‌ای که در ارسال تطبیق‌شده است لغو نمی‌شود."
          submitLabel="لغو حواله"
          danger
          action={commands.document}
          testId="document-cancel-dialog"
          onSubmit={(reason) => commands.document.send({ method: "POST", path: `/dispatch/sales-documents/${target.sales_document_id}/cancel`, body: { reason } }, g9.document, target.row_version).then((r) => r !== undefined)}
          onClose={() => { setCancel(null); }}
        />
      ) : null}
    </section>
  );
}

function Locations({ commands }: { commands: Commands }) {
  const { can } = useAuth();
  const paging = usePaging("locations");
  const [open, setOpen] = useState<{ what: "new" } | { what: "rename" | "retire"; id: string } | null>(null);
  const q = useQuery({
    queryKey: [...K9.locations, paging.cursor],
    enabled: can(PERM9.stockRead),
    queryFn: async ({ signal }) => (await get9("/fg/locations", g9.locationPage, { cursor: paging.cursor, page_size: 10 }, signal)).data,
  });
  const start = (next: Exclude<typeof open, null>) => { commands.location.reset(); setOpen(next); };
  const target: FgLocation | undefined = open && open.what !== "new" ? q.data?.items.find((l) => l.location_id === open.id) : undefined;
  const may = can(PERM9.locationManage);
  return (
    <section className="panel p3panel" aria-labelledby="p27-locs" data-testid="locations-panel">
      <div className="p3panel__head">
        <h2 id="p27-locs">محل‌های محصول نهایی</h2>
        {may ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { start({ what: "new" }); }} data-testid="location-new">محل جدید</button> : <DisabledAction label="محل جدید" reason="تعریف محل مجوز مدیر انبار می‌خواهد." testId="location-new-denied" />}
      </div>
      {can(PERM9.stockRead) ? (
        <DataView query={q} loading="در حال دریافت محل‌ها…" errorTitle="محل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "محلی تعریف نشده است." }}>
          {(d) => (
            <TableWrap>
              <table className="p3table p9cards" data-testid="locations">
                <thead><tr><th scope="col">کد</th><th scope="col">نام</th><th scope="col">نوع</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                <tbody>
                  {d.items.map((l) => (
                    <tr key={l.location_id} data-testid="location-row">
                      <td data-label="کد"><bdi dir="ltr">{l.code}</bdi></td>
                      <td data-label="نام">{l.name_fa}</td>
                      <td data-label="نوع">{LOCATION_KIND9[l.kind] ?? l.kind}</td>
                      <td data-label="وضعیت"><StatusChip {...toneLabel(LOCATION_STATUS9, l.status)} /></td>
                      <td data-label="عملیات">
                        {l.status === "ACTIVE" && may ? (
                          <span className="p9rowacts">
                            <button type="button" className="btn btn--outline btn--small" aria-label={`تغییر نام ${l.code}`} onClick={() => { start({ what: "rename", id: l.location_id }); }} data-testid="location-rename">تغییر نام</button>
                            <button type="button" className="btn btn--outline btn--small" aria-label={`بازنشسته کردن ${l.code}`} onClick={() => { start({ what: "retire", id: l.location_id }); }} data-testid="location-retire">بازنشسته</button>
                          </span>
                        ) : <span className="muted">{l.status === "ACTIVE" ? "مجوز ندارید" : "—"}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </DataView>
      ) : <p className="state" role="status" data-testid="locations-denied">فهرست محل‌ها مجوز خواندن موجودی محصول می‌خواهد.</p>}
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="محل‌ها" />
      {open?.what === "new" ? <LocationDialog location={null} command={commands.location} onClose={() => { setOpen(null); }} /> : null}
      {target && open?.what === "rename" ? <LocationDialog location={target} command={commands.location} onClose={() => { setOpen(null); }} /> : null}
      {target && open?.what === "retire" ? <RetireDialog location={target} command={commands.location} onClose={() => { setOpen(null); }} /> : null}
    </section>
  );
}

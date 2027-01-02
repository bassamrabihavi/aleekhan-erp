// Page 27 «ارسال، حواله و تحویل مشتری» (the 21_28 production / quality template): shipment plans, Rahkaran sales issues,
// pick, departure, delivery to the customer, returns and the closing history of a serial. «صدور فاکتور» and «افزودن نمونه»
// are not built. No permission of this page is seeded in the product, so everybody sees the no-access state there.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PERM } from "../api/phase02";
import { documentStopped, g9, get9, hasLeft, isPlan, K9, onTheWay, PERM9, SHIPMENT_STATES, type Eligibility, type SalesDocument, type Shipment } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, toLatinDigits } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { conditionLabel, CONDITIONS, conditionState, CONDITION_TEXT, DOCUMENT_STATE, DOCUMENT_STOPPED, reasonText, SHIPMENT_STATE, warningText } from "../lib/labels09";
import { customerPick, documentNo, serialPick } from "../lib/p9pickers";
import { usePaging } from "../lib/queries06";
import { current, useCloseout, useCommand9, useEligibility, type Reading } from "../lib/queries09";
import { navigate } from "../lib/router";
import { CloseoutDialog, ReturnDialog, ReturnTable } from "./deliveryDialogs";
import { CreatePlanDialog, DocumentDialog, ShipmentDialog, type Commands } from "./dispatchDialogs";
import { Denied, InfoButtons, Kpis, SearchField } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { CustomerRef, HiddenNote, PhoneRows, Qty, Replayed, StaleMark, SummaryKpi } from "./p9Shared";
import { P6Pager, ProductionChips } from "./phase06Shared";

const TITLE = "ارسال، حواله و تحویل مشتری";
const RULES = "برنامه ارسال پیش‌نویس است تا حواله فروش راهکاران با آن تطبیق شود. حواله را یک نفر ثبت می‌کند و نفر دیگری تطبیق می‌دهد. یک حواله می‌تواند چند ارسال جزئی را پوشش دهد، ولی جمع آن‌ها از مقدار حواله و سفارش بیشتر نمی‌شود. فقط «ثبت خروج» موجودی انبار را کم می‌کند. نتیجه تحویل همیشه جمع کل تا امروز است و کالای برگشتی تا تصمیم QC در قرنطینه می‌ماند.";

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
  const [history, setHistory] = useState<string | null>(null);
  const [back, setBack] = useState<string | null>(null);
  const [allRows, setAllRows] = useState(false);
  const commands: Commands = { plan: useCommand9(), edit: useCommand9(), document: useCommand9(), match: useCommand9(), step: useCommand9(), pick: useCommand9(), depart: useCommand9(), receipt: useCommand9(), correct: useCommand9(), returns: useCommand9() };
  const summary = useQuery({ queryKey: [...K9.shipments, "summary"], queryFn: async ({ signal }) => (await get9("/dispatch/summary", g9.dispatchSummary, undefined, signal)).data });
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
      <div className="page p3page p3page--t p3page--ph9 p3page--p27" data-testid="dispatch-page">
        <div className="p9ship">
          <P3Head
            page="صفحه ۲۷ · فاز ۹ · انبار محصول و ارسال"
            title={TITLE}
            lead="ارسال جزئی و کامل، حواله فروش راهکاران و پذیرش نهایی مشتری."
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
          <StaleMark queries={[current(summary)]} />
          <Kpis label="خلاصه ارسال">
            {KPIS.map(([label, key, tone]) => <SummaryKpi key={key} icon="truck" label={label} tone={tone} testId={`kpi-${key}`} query={summary} of={(d) => d[key]} missing="خلاصه ارسال دریافت نشد." />)}
          </Kpis>
          <div className="p6qa__grid p9grid">
            <div className="p6qa__main">
              <Flow shipment={shown} list={list} />
              <section className={allRows ? "panel p3panel p9table--all" : "panel p3panel"} aria-labelledby="p27-table" data-fid="table" data-testid="shipments-panel">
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
                        {SHIPMENT_STATES.map((k) => <option key={k} value={k}>{SHIPMENT_STATE[k].label}</option>)}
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
                <PhoneRows rows={rows.length} all={allRows} onToggle={() => { setAllRows(!allRows); }} />
                <P6Pager paging={paging} next={list.data?.page.next_cursor} label="ارسال‌ها" />
              </section>
            </div>
            <div className="p6qa__side">
              <Precheck shipment={shown} list={list} />
              <Alerts shipment={shown} list={list} loading={list.isPending} onOpen={open} />
            </div>
          </div>
          <div className="p6qa__bottom">
            <OpenWork rows={all} list={list} loaded={list.isSuccess} onOpen={open} onHistory={shown?.lines[0] ? () => { setHistory(shown.lines[0]?.serial_id ?? null); } : null} />
            <section className="panel p3panel" aria-labelledby="p27-rules" data-fid="rules" data-testid="dispatch-rules">
              <div className="p3panel__head"><h2 id="p27-rules">قواعد تخصصی این صفحه</h2></div>
              <ul className="p9rules">
                {["هر ارسال می‌تواند چند سریال و بخشی از مقدار سفارش را داشته باشد.", "ثبت‌کننده حواله نمی‌تواند همان حواله را تطبیق دهد.", "موجودی فقط با «ثبت خروج» کم می‌شود و ثبت دوباره همان خروج دو بار حساب نمی‌شود."].map((t) => (
                  <li key={t} className="p9rules__item"><span className="p9rules__tick" aria-hidden="true"><Icon name="check" size={12} /></span>{t}</li>
                ))}
              </ul>
            </section>
          </div>
        </div>
        <div className="p6qa__bottom p9lower">
          <Documents commands={commands} onNew={() => { start("document"); }} />
          <Returns onOpen={(id) => { commands.returns.reset(); setBack(id); }} />
        </div>
        <Commitments onHistory={setHistory} />
      </div>
      {openId ? <ShipmentDialog id={openId} commands={commands} onHistory={setHistory} onClose={() => { setOpenId(null); if (shipmentId) navigate("/dispatch/shipments"); }} /> : null}
      {dialog === "plan" ? <CreatePlanDialog command={commands.plan} onClose={() => { setDialog(null); }} onDone={(id) => { setDialog(null); open(id); }} /> : null}
      {dialog === "document" ? <DocumentDialog shipment={null} command={commands.document} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "data" ? <DataControlDialog onClose={() => { setDialog(null); }} /> : null}
      {back ? <ReturnDialog id={back} command={commands.returns} onClose={() => { setBack(null); }} /> : null}
      {history ? <CloseoutDialog serial={history} onClose={() => { setHistory(null); }} /> : null}
    </>
  );
}

const KPIS = [["درخواست‌های ارسال", "open_shipments", undefined], ["ارسال کامل", "complete_shipments", "good"], ["ارسال جزئی", "partial_shipments", "warn"], ["مسدود کیفی", "quality_blocked_shipments", "critical"]] as const;

/** Where the figures of this page come from and what they do not say («کنترل داده‌ها» of the mockup). */
function DataControlDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="کنترل داده‌ها" onClose={onClose} testId="data-control-dialog">
      <ul className="plain-list">
        {["برنامه، حواله، خروج، تحویل و برگشت از همین سامانه خوانده می‌شود. شماره حواله را بازرگانی دستی از راهکاران وارد می‌کند؛ سامانه آن را با راهکاران مقایسه نمی‌کند.", "«ارسال کامل» و «ارسال جزئی» از مقدار سفارش و خروج ثبت‌شده حساب می‌شود، نه از فاکتور.", "«مسدود کیفی» یعنی کالای آن ارسال آزادسازی فعال ندارد یا در توقف کیفی است.", "اگر خلاصه یا بررسی آمادگی دریافت نشود، به‌جای عدد «—» و به‌جای نتیجه «نامعلوم» نوشته می‌شود، نه صفر."].map((t) => <li key={t}>{t}</li>)}
      </ul>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- list
function quantities(s: Shipment): string {
  return s.lines.length > 3 ? `${toFaDigits(s.lines.length)} ردیف` : s.lines.map((l) => toFaDigits(l.qty)).join(" + ");
}

const gradesOf = (s: Shipment): string => [...new Set(s.lines.flatMap((l) => l.actual_grades))].join("، ");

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
              <td data-label="گرید">{gradesOf(s) ? <bdi dir="ltr">{gradesOf(s)}</bdi> : <span className="muted" title="گرید واقعی تا برداشت از انبار معلوم نیست.">معلوم نیست</span>}</td>
              <td data-label="تعداد">{quantities(s)}</td>
              <td data-label="حواله">{s.state === "CANCELLED" ? "—" : isPlan(s) && documentStopped(s) ? "متوقف" : s.lines.every((l) => l.document_line_id) ? "تطبیق شد" : "در انتظار حواله"}</td>
              <td data-label="وضعیت"><StatusChip {...(isPlan(s) && documentStopped(s) ? DOCUMENT_STOPPED : toneLabel(SHIPMENT_STATE, s.state))} /></td>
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
/** A step is ticked only for what is recorded. The answer of the customer is `delivery`: goods of a departure recorded by mistake
 * are not on the way any more either, but no customer has answered for them (REV-1928). «تأیید موجودی» of a plan is what the store could give at this moment. */
function steps(s: Shipment | null, e: Eligibility | undefined): (readonly [string, Step, string])[] {
  const live = s !== null && s.state !== "CANCELLED";
  const idle = (label: string): readonly [string, Step, string] => [label, "idle", "—"];
  if (!live) return ["درخواست بازرگانی", "تأیید موجودی", "حواله راهکاران", "تحویل فروش", "ارسال", "تأیید مشتری"].map(idle);
  const gone = hasLeft(s);
  const picked = gone || s.state === "PICKED";
  const matched = s.state !== "DRAFT";
  const stock = e ? conditionState(e, "STOCK") : "unknown";
  const waiting = s.lines.reduce((n, l) => n + onTheWay(l), 0);
  return [
    ["درخواست بازرگانی", "done", "ثبت شد"],
    picked ? ["تأیید موجودی", "done", "برداشت شد"] : stock === "ok" ? ["تأیید موجودی", "now", "موجود است"] : stock === "broken" ? ["تأیید موجودی", "stopped", "کافی نیست"] : ["تأیید موجودی", "idle", "نامعلوم"],
    !gone && documentStopped(s) ? ["حواله راهکاران", "stopped", "متوقف است"] : ["حواله راهکاران", matched ? "done" : "now", matched ? "تطبیق شد" : "در انتظار"],
    ["تحویل فروش", picked ? "done" : matched ? "now" : "idle", picked ? "انجام شد" : matched ? "در انتظار" : "—"],
    ["ارسال", gone ? "done" : s.state === "PICKED" ? "now" : "idle", gone ? "خارج شد" : s.state === "PICKED" ? "آماده خروج" : "—"],
    ["تأیید مشتری", !gone ? "idle" : waiting > 0 ? "now" : s.delivery ? "done" : "idle", !gone ? "—" : waiting > 0 ? `${toFaDigits(waiting)} در راه` : s.delivery ? "ثبت شد" : "پاسخی ثبت نشده"],
  ];
}

function Flow({ shipment, list }: { shipment: Shipment | null; list: Reading }) {
  const plan = shipment !== null && isPlan(shipment);
  const q = current(useEligibility(plan ? shipment.shipment_id : null));
  return (
    <section className="panel p3panel p9flow" aria-labelledby="p27-flow" data-fid="flow" data-testid="flow">
      <div className="p3panel__head">
        <h2 id="p27-flow">چرخه و جریان عملیاتی</h2>
        <span className="muted" data-testid="flow-of">{shipment ? <>ارسال <bdi dir="ltr">{shipment.shipment_no}</bdi>{shipment.state === "CANCELLED" ? " (لغو شد)" : ""}</> : "ارسالی انتخاب نشده است"}</span>
      </div>
      <StaleMark queries={[list, q]} />
      <ol className="p9rail" aria-label="گام‌های ارسال">
        {steps(shipment, q.data).map(([label, step, note], i) => (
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

const MARK = { ok: "✓", broken: "✕", warning: "!", unknown: "؟" } as const;
const MARK_STEP = { ok: "done", broken: "stopped", warning: "now", unknown: "idle" } as const;

function Precheck({ shipment, list }: { shipment: Shipment | null; list: Reading }) {
  const plan = shipment !== null && isPlan(shipment);
  const live = shipment !== null && shipment.state !== "CANCELLED";
  const q = useEligibility(plan ? shipment.shipment_id : null);
  const serials = [...new Set(live ? shipment.lines.map((l) => l.serial_id) : [])];
  const close = useCloseout(serials.length === 1 ? serials[0] ?? null : null);
  const checked = current(q);
  const owed = current(close);
  const e = plan ? checked.data : undefined;
  return (
    <section className="panel p3panel p9pre" aria-labelledby="p27-pre" data-fid="precheck" data-testid="precheck">
      <div className="p3panel__head"><h2 id="p27-pre">کنترل پیش از خروج</h2></div>
      <StaleMark queries={[list, checked, owed]} />
      <ol className="p9rail p9rail--small" aria-label="شرط‌های خروج" data-testid="precheck-conditions">
        {Object.keys(CONDITIONS).map((c) => {
          const st = e ? conditionState(e, c) : "unknown";
          return (
            <li key={c} className={`p9rail__step p9rail__step--${MARK_STEP[st]}`} title={`${conditionLabel(c)}: ${CONDITION_TEXT[st]}`} data-code={c} data-state={st}>
              <span className="p9rail__dot" aria-hidden="true">{MARK[st]}</span>
              <span className="p9rail__label">{conditionLabel(c)}<span className="sr-only">: {CONDITION_TEXT[st]}</span></span>
            </li>
          );
        })}
      </ol>
      <p className="p9pre__note" data-testid="precheck-note">{shipment !== null && hasLeft(shipment) ? "این ارسال خارج شده است؛ شرط‌ها پیش از خروج بررسی شد." : !plan ? "ارسال فعالی انتخاب نشده است." : e ? "هنگام خروج دوباره بررسی می‌شود." : q.isPending ? "در حال بررسی…" : "بررسی انجام نشد؛ شرط‌ها نامعلوم است."}</p>
      <dl className="p9facts">
        <div><dt>حواله رسمی</dt><dd>{!live ? "—" : plan && documentStopped(shipment) ? DOCUMENT_STOPPED.label : shipment.lines.every((l) => l.document_line_id) ? "تطبیق شد" : "هنوز تطبیق نشده"}</dd></div>
        <div><dt>تحویل فروش</dt><dd>{!live ? "—" : shipment.state === "PICKED" || hasLeft(shipment) ? "برداشت شد" : "هنوز برداشت نشده"}</dd></div>
        <div><dt>گرید قابل تحویل</dt><dd data-testid="precheck-grade">{live && gradesOf(shipment) ? <bdi dir="ltr">{gradesOf(shipment)}</bdi> : live ? "تا برداشت معلوم نیست" : "—"}</dd></div>
        <div><dt>مانده سریال</dt><dd data-testid="precheck-outstanding">{!live ? "—" : serials.length > 1 ? "چند سریال؛ در جزئیات" : owed.data ? toFaDigits(owed.data.quantities.outstanding_qty) : close.isPending ? "…" : "نامعلوم"}</dd></div>
      </dl>
    </section>
  );
}

function Alerts({ shipment, list, loading, onOpen }: { shipment: Shipment | null; list: Reading; loading: boolean; onOpen: (id: string) => void }) {
  const live = shipment !== null && shipment.state !== "CANCELLED";
  const plan = shipment !== null && isPlan(shipment);
  const q = useEligibility(plan ? shipment.shipment_id : null);
  const found = [...new Set((q.data?.findings ?? []).map((f) => f.reason))];
  // the stopped document first: it is the one that somebody has to resolve here
  const reasons = [...found.filter((r) => r === "SALES_DOCUMENT_NOT_VALID"), ...found.filter((r) => r !== "SALES_DOCUMENT_NOT_VALID")];
  const warnings = [...new Set((q.data?.warnings ?? []).map((w) => w.warning))];
  const info = (text: string) => <li className="p6alerts__item p6alerts__item--info"><Icon name="alertCircle" size={16} /><span>{text}</span></li>;
  return (
    <section className="panel p3panel" aria-labelledby="p27-alerts" data-fid="alerts" data-testid="dispatch-alerts">
      <div className="p3panel__head">
        <h2 id="p27-alerts">هشدارها و تصمیم‌های لازم</h2>
        {live ? <button type="button" className="btn btn--outline btn--small" onClick={() => { onOpen(shipment.shipment_id); }} data-testid="alerts-open">بررسی کامل</button> : null}
      </div>
      {plan ? (
        <DataView query={q} loading="در حال بررسی…" errorTitle="بررسی آمادگی انجام نشد">
          {(e) => {
            const ready = e.eligible && e.not_checked.length === 0;
            const all = [...reasons.map((r) => [r, reasonText(r)] as const), ...warnings.map((w) => [w, warningText(w)] as const)];
            return (
              <ul className="p6alerts">
                <li className={ready ? "p6alerts__item p6alerts__item--info" : "p6alerts__item"} data-testid="alert-verdict" data-ready={ready}><Icon name={ready ? "check" : "alert"} size={16} /><span>{ready ? "در این لحظه قابل ارسال است." : `هنوز قابل ارسال نیست${all.length > 0 ? `؛ ${toFaDigits(all.length)} مورد در «بررسی کامل»` : ""}.`}</span></li>
                {all.slice(0, 1).map(([c, t]) => <li key={c} className="p6alerts__item p6alerts__item--decision" data-code={c} data-testid="alert-finding"><Icon name="alertCircle" size={16} /><span>{t}</span></li>)}
              </ul>
            );
          }}
        </DataView>
      ) : (
        <>
        <StaleMark queries={[list]} />
        <ul className="p6alerts" data-testid="alerts-after">
          {!live ? info(loading ? "در حال دریافت…" : "ارسال فعالی برای بررسی انتخاب نشده است.") : null}
          {live && shipment.state === "RETURN_PENDING" ? <li className="p6alerts__item" data-testid="alert-return"><Icon name="alert" size={16} /><span>این ارسال برگشت باز دارد یا برگشت آن تازه بسته شده است؛ بعد از بسته شدن همه برگشت‌ها آن را تسویه کنید.</span></li> : null}
          {live && shipment.lines.some((l) => onTheWay(l) > 0) ? <li className="p6alerts__item p6alerts__item--decision"><Icon name="alertCircle" size={16} /><span>{toFaDigits(shipment.lines.reduce((n, l) => n + onTheWay(l), 0))} عدد در راه است و نتیجه تحویل آن ثبت نشده است.</span></li> : null}
          {live && !shipment.delivery?.document_revision_id && shipment.delivery ? <li className="p6alerts__item p6alerts__item--decision"><Icon name="alertCircle" size={16} /><span>تحویل مشتری بدون مدرک ثبت شده است.</span></li> : null}
          {live && shipment.state === "RECONCILED" ? info("این ارسال تسویه شده است.") : null}
        </ul>
        </>
      )}
    </section>
  );
}

const NEXT: Partial<Record<Shipment["state"], string>> = { DRAFT: "تطبیق حواله", DOCUMENT_MATCHED: "برداشت از انبار", PICKED: "ثبت خروج", DISPATCHED: "ثبت تحویل مشتری", CUSTOMER_RECEIVED: "تسویه", RETURN_PENDING: "بستن برگشت و تسویه" };

function OpenWork({ rows, list, loaded, onOpen, onHistory }: { rows: Shipment[]; list: Reading; loaded: boolean; onOpen: (id: string) => void; onHistory: (() => void) | null }) {
  const waiting = rows.filter((s) => NEXT[s.state]).slice(0, 3);
  return (
    <section className="panel p3panel" aria-labelledby="p27-tasks" data-fid="tasks" data-testid="tasks">
      <div className="p3panel__head">
        <h2 id="p27-tasks">تسک‌ها و رویدادهای اخیر</h2>
        <button type="button" className="btn btn--outline btn--small" disabled={onHistory === null} onClick={() => { onHistory?.(); }} data-testid="history-open">مشاهده تاریخچه</button>
      </div>
      <StaleMark queries={[list]} />
      <ul className="p9rules">
        {waiting.map((s) => (
          <li key={s.shipment_id} className="p9rules__item" data-testid="task"><span className="p3tasks__dot" aria-hidden="true" /><span>در انتظار {NEXT[s.state]}: <button type="button" className="linkbtn" onClick={() => { onOpen(s.shipment_id); }}><bdi dir="ltr">{s.shipment_no}</bdi></button></span></li>
        ))}
        {loaded && waiting.length === 0 ? <li className="p9rules__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />در این صفحه از فهرست کار بازی نیست.</li> : null}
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

function Returns({ onOpen }: { onOpen: (id: string) => void }) {
  const paging = usePaging("returns");
  const q = useQuery({
    queryKey: [...K9.returns, "list", paging.cursor],
    queryFn: async ({ signal }) => (await get9("/dispatch/returns", g9.returnPage, { cursor: paging.cursor, page_size: 10 }, signal)).data,
  });
  return (
    <section className="panel p3panel" aria-labelledby="p27-returns" data-testid="returns-panel">
      <div className="p3panel__head"><h2 id="p27-returns">برگشت‌ها</h2><span className="muted">شمارش در قرنطینه و تصمیم QC</span></div>
      <DataView query={q} loading="در حال دریافت برگشت‌ها…" errorTitle="برگشت‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "برگشتی ثبت نشده است.", hint: "برگشت از پنجره همان ارسال ثبت می‌شود." }}>
        {(d) => <ReturnTable rows={d.items} onOpen={onOpen} />}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="برگشت‌ها" />
    </section>
  );
}

/** Confirmed order lines that are not completely shipped. */
function Commitments({ onHistory }: { onHistory: (serial: string) => void }) {
  const paging = usePaging("commitments");
  const q = useQuery({
    queryKey: [...K9.commitments, "panel", paging.cursor],
    queryFn: async ({ signal }) => (await get9("/dispatch/commitments", g9.commitmentPage, { cursor: paging.cursor, page_size: 5 }, signal)).data,
  });
  return (
    <section className="panel p3panel p9full" aria-labelledby="p27-commitments" data-testid="commitments-panel">
      <div className="p3panel__head"><h2 id="p27-commitments">تعهدهای باز</h2><span className="muted">سفارش‌هایی که هنوز کامل ارسال نشده‌اند</span></div>
      <DataView query={q} loading="در حال دریافت تعهدهای باز…" errorTitle="تعهدهای باز دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تعهد بازی وجود ندارد." }}>
        {(d) => (
          <>
          <HiddenNote rows={d.items} />
          <TableWrap>
            <table className="p3table p9cards" data-testid="open-commitments">
              <thead><tr><th scope="col">سریال</th><th scope="col">مشتری</th><th scope="col">سفارش</th><th scope="col">برنامه‌شده</th><th scope="col">در راه</th><th scope="col">تحویل‌شده</th><th scope="col">مانده</th><th scope="col">آماده در انبار</th><th scope="col">موعد</th><th scope="col">سابقه</th></tr></thead>
              <tbody>
                {d.items.map((c) => (
                  <tr key={c.order_line_id} data-testid="open-commitment">
                    <td data-label="سریال"><Num value={c.serial_number} /></td>
                    <td data-label="مشتری"><CustomerRef id={c.customer_id} /></td>
                    <td data-label="سفارش">{toFaDigits(c.ordered_qty)}</td>
                    <td data-label="برنامه‌شده">{toFaDigits(c.planned_qty)}</td>
                    <td data-label="در راه">{toFaDigits(c.quantities.in_transit_qty)}</td>
                    <td data-label="تحویل‌شده">{toFaDigits(c.quantities.delivered_qty)}</td>
                    <td data-label="مانده">{toFaDigits(c.quantities.outstanding_qty)}</td>
                    <td data-label="آماده در انبار"><Qty value={c.dispatchable_qty} /></td>
                    <td data-label="موعد">{c.requested_due_date ? formatJalaliDate(c.requested_due_date) : "ثبت نشده"}</td>
                    <td data-label="سابقه"><button type="button" className="btn btn--outline btn--small" aria-label={`سابقه سریال ${c.serial_number}`} onClick={() => { onHistory(c.serial_id); }} data-testid="commitment-history">سابقه</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="تعهدهای باز" />
    </section>
  );
}

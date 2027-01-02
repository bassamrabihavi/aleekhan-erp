// Page 26 «انبار محصول نهایی و تحویل از پروژه» (the 21_28 production / quality template): receipts of goods that QC released,
// their Rahkaran numbers, discrepancies, stock by place, blind counts, the stock ledger and the locations. «افزودن نمونه» is
// not built. No permission of this page is seeded in the product, so everybody sees the no-access state there.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { PERM } from "../api/phase02";
import { g9, get9, K9, PERM9, RECEIPT_STATES, type FgDiscrepancy, type FgLocation, type FgReceipt, type FgStockRow } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId, TabPanel, Tabs } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { COUNT_STATE, LEDGER_KIND9, LOCATION_KIND9, LOCATION_STATUS9, reasonText, RECEIPT_STATE, RELEASE_STATE, RESOLUTION } from "../lib/labels09";
import { serialPick } from "../lib/p9pickers";
import { usePaging } from "../lib/queries06";
import { current, useCommand9, useStockOf, type Command9, type Reading } from "../lib/queries09";
import { Denied, InfoButtons, Kpis, SearchField } from "./engTemplate";
import { CountDialog, IssueBlockedDialog, LocationDialog, MoveDialog, ReceiptDialog, ReceiveDialog, ResolveDialog, RetireDialog, StartCountDialog } from "./fgDialogs";
import { HiddenNote, PhoneRows, PlaceRef, Qty, Replayed, StaleMark, SummaryKpi } from "./p9Shared";
import { P3Head } from "./phase03Shared";
import { P6Pager, ProductionChips } from "./phase06Shared";

const TITLE = "انبار محصول نهایی و تحویل از پروژه";
const RULES = "فقط کالایی دریافت می‌شود که QC آزاد کرده است و هیچ‌وقت بیشتر از آن. انبار کالا را می‌شمارد و گرید همان گرید QC است. شماره رسید راهکاران بعداً ثبت می‌شود؛ نبود آن هشدار است و مانع ارسال نمی‌شود. کمبود در شمارش نهایی یک مغایرت باز می‌کند. موجودی دستی تغییر نمی‌کند: هر تغییر یک ردیف دفتر دارد. شمارش محل کور است و شخص دیگری آن را تأیید می‌کند.";

type Commands = Record<"receive" | "match" | "back" | "resolve" | "move" | "grade" | "issue" | "count" | "location", Command9>;
type Tab = "stock" | "receivable" | "discrepancies" | "counts" | "ledger" | "locations";
const TABS: { id: Tab; label: string }[] = [
  { id: "stock", label: "موجودی در محل‌ها" },
  { id: "receivable", label: "آماده دریافت" },
  { id: "discrepancies", label: "مغایرت‌ها" },
  { id: "counts", label: "شمارش‌ها" },
  { id: "ledger", label: "دفتر موجودی" },
  { id: "locations", label: "محل‌ها" },
];

export function FinishedGoodsPage() {
  const { can } = useAuth();
  if (!can(PERM9.stockRead)) return <Denied testId="fg-page" page="صفحه ۲۶ · فاز ۹" title={TITLE} />;
  return <StoreView />;
}

function useSummary(blind: boolean) {
  return useQuery({ enabled: !blind, queryKey: [...K9.store, "summary"], queryFn: async ({ signal }) => (await get9("/fg/summary", g9.fgSummary, undefined, signal)).data });
}

function StoreView() {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const [state, setState] = useState("");
  const [serial, setSerial] = useState("");
  const [shownId, setShownId] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [receive, setReceive] = useState<string | null>(null);
  const [data, setData] = useState(false);
  const [tab, setTab] = useState<Tab>("stock");
  const [counting, setCounting] = useState<string | null>(null);
  const [allRows, setAllRows] = useState(false);
  const commands: Commands = { receive: useCommand9(), match: useCommand9(), back: useCommand9(), resolve: useCommand9(), move: useCommand9(), grade: useCommand9(), issue: useCommand9(), count: useCommand9(), location: useCommand9() };
  const filters = { state: state || undefined, serial_id: serial || undefined };
  const paging = usePaging(filters);
  // While a count is open on the screen, nothing that has a quantity of the books is read (REV-1924).
  const blind = counting !== null;
  const list = useQuery({
    enabled: !blind,
    queryKey: [...K9.store, "receipts", filters, paging.cursor],
    queryFn: async ({ signal }) => (await get9("/fg/receipts", g9.receiptPage, { ...filters, cursor: paging.cursor, page_size: 20 }, signal)).data,
  });
  const summary = useSummary(blind);
  const all = list.data?.items ?? [];
  const wanted = toLatinDigits(term).trim().toLowerCase();
  const rows = all.filter((r) => !wanted || [r.receipt_no, r.serial_number, r.erp_document_ref ?? ""].some((x) => x.toLowerCase().includes(wanted)));
  const shown = all.find((r) => r.receipt_id === shownId) ?? all[0] ?? null;
  const open = (id: string) => { commands.match.reset(); commands.back.reset(); setShownId(id); setOpenId(id); };
  const start = (release: string) => { commands.receive.reset(); setReceive(release); };
  const goTo = (t: Tab) => { setTab(t); document.getElementById("p26-store")?.scrollIntoView({ block: "start" }); };
  const filtered = state !== "" || serial !== "";
  const pickSerial = can(PERM.serialRead) || can(PERM9.shipmentRead);
  return (
    <>
      <div className="page p3page p3page--t p3page--ph9 p3page--p26" data-testid="fg-page">
        <div className="p9store">
          <P3Head
            page="صفحه ۲۶ · فاز ۹ · انبار محصول"
            title={TITLE}
            lead="تطبیق خروجی تأییدشده QC با دریافت فیزیکی محصول و اسناد راهکاران."
            actions={
              <>
                <InfoButtons owner="مالک: انبار محصول. منبع: آزادسازی QC، شمارش انبار، و شماره رسیدی که از روی راهکاران ثبت می‌شود." rules={RULES} />
                {can(PERM9.receiptPost) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { start(""); }} data-testid="receive-new">ثبت دریافت فیزیکی</button>
                  : <DisabledAction primary label="ثبت دریافت فیزیکی" reason="ثبت رسید مجوز دریافت محصول (انبار) می‌خواهد." testId="receive-new-denied" />}
              </>
            }
          />
          <ProductionChips active="26" />
          <Replayed commands={commands} />
          <StaleMark queries={[current(summary)]} />
          <Kpis label="خلاصه انبار محصول">
            {([["آماده دریافت", "receivable_qty", "warn", "عدد آزادشده QC"], ["موجودی قابل ارسال", "dispatchable_qty", "good", "عدد آزاد در انبار"], ["مغایرت دریافت", "open_discrepancies", "critical", "مغایرت باز"], ["رسیدهای امروز", "receipts_today", undefined, "رسید ثبت‌شده"]] as const).map(([label, key, tone, note]) => (
              <SummaryKpi key={key} icon="cube" label={label} tone={tone} note={note} testId={`kpi-${key}`} query={summary} of={(d) => d[key]} missing="خلاصه انبار دریافت نشد." />
            ))}
          </Kpis>
          <div className="p6qa__grid p9grid">
            <div className="p6qa__main">
              <Flow receipt={shown} list={list} paused={blind} />
              <section className={allRows ? "panel p3panel p9table--all" : "panel p3panel"} aria-labelledby="p26-table" data-fid="table" data-testid="receipts-panel">
                <div className="p3panel__head">
                  <h2 id="p26-table">رسیدها و موجودی محصول نهایی{rows.length > 1 ? <small className="p9count"> ({toFaDigits(rows.length)} ردیف)</small> : null}</h2>
                  <div className="p3panel__actions"><button type="button" className="btn btn--outline btn--compact" onClick={() => { setData(true); }} data-testid="data-control">کنترل داده‌ها</button></div>
                </div>
                <div className="p9filters">
                  <SearchField value={term} onChange={setTerm} label="جستجو (همین صفحه)" placeholder="رسید، سریال یا شماره راهکاران…" />
                  <Field label="وضعیت">{(id) => <select id={id} className="input" value={state} onChange={(e) => { setState(e.target.value); }} data-testid="state-filter"><option value="">همه وضعیت‌ها</option>{RECEIPT_STATES.map((k) => <option key={k} value={k}>{RECEIPT_STATE[k].label}</option>)}</select>}</Field>
                  {pickSerial ? (
                    <details className="p9more">
                      <summary data-testid="more-filters">سریال{serial ? " (فعال)" : ""}</summary>
                      <div className="p9more__box"><SearchPicker label="سریال" testId="serial-filter" value={serial} onChange={setSerial} queryKey={[...K9.store, "serials", can(PERM.serialRead)]} fetchPage={serialPick(can(PERM.serialRead))} searchable={can(PERM.serialRead)} emptyLabel="همه سریال‌ها" /></div>
                    </details>
                  ) : null}
                </div>
                <DataView query={list} loading="در حال دریافت رسیدها…" errorTitle="رسیدها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: filtered ? "رسیدی با این فیلتر نیست." : "هنوز رسیدی ثبت نشده است.", hint: filtered ? undefined : "از «ثبت دریافت فیزیکی» شروع کنید." }}>
                  {() => <ReceiptTable rows={rows} shown={shown} onOpen={open} />}
                </DataView>
                <PhoneRows rows={rows.length} all={allRows} onToggle={() => { setAllRows(!allRows); }} />
                <P6Pager paging={paging} next={list.data?.page.next_cursor} label="رسیدها" />
              </section>
            </div>
            <div className="p6qa__side">
              <Matching summary={summary} />
              <Alerts onGo={goTo} summary={summary} blind={blind} />
            </div>
          </div>
          <div className="p6qa__bottom">
            <Events blind={blind} onHistory={() => { goTo("ledger"); }} />
            <section className="panel p3panel" aria-labelledby="p26-rules" data-fid="rules" data-testid="fg-rules">
              <div className="p3panel__head"><h2 id="p26-rules">قواعد تخصصی این صفحه</h2></div>
              <ul className="p9rules">
                {["گرید و تأیید بسته‌بندی با QC است؛ شمارش فیزیکی با انبار.", "نبود رسید راهکاران هشدار است و مانع ارسال نمی‌شود.", "شمارش‌کننده محل نمی‌تواند همان شمارش را تأیید کند."].map((t) => <li key={t} className="p9rules__item"><span className="p9rules__tick" aria-hidden="true"><Icon name="check" size={12} /></span>{t}</li>)}
              </ul>
            </section>
          </div>
        </div>
        <section className="panel p3panel p9full" id="p26-store" aria-label="انبار محصول" data-testid="store-panel">
          <Tabs tabs={TABS} active={tab} onChange={(t) => { setTab(t as Tab); }} label="بخش‌های انبار محصول" />
          <TabPanel id={tab}>
            {tab === "stock" ? <Stock commands={commands} /> : null}
            {tab === "receivable" ? <Receivable onReceive={start} /> : null}
            {tab === "discrepancies" ? <Discrepancies command={commands.resolve} /> : null}
            {tab === "counts" ? <Counts command={commands.count} open={counting} setOpen={setCounting} /> : null}
            {tab === "ledger" ? <Ledger /> : null}
            {tab === "locations" ? <Locations command={commands.location} /> : null}
          </TabPanel>
        </section>
      </div>
      {receive !== null ? <ReceiveDialog command={commands.receive} release={receive} onClose={() => { setReceive(null); }} /> : null}
      {openId ? <ReceiptDialog id={openId} match={commands.match} back={commands.back} onClose={() => { setOpenId(null); }} /> : null}
      {data ? (
        <Dialog title="کنترل داده‌ها" onClose={() => { setData(false); }} testId="data-control-dialog">
          <ul className="plain-list">{["رسید، شمارش و موجودی از همین سامانه خوانده می‌شود. شماره رسید راهکاران را انبار دستی وارد می‌کند؛ سامانه آن را با راهکاران مقایسه نمی‌کند.", "«موجودی قابل ارسال» کالای در توقف کیفی، در قرنطینه یا برداشته‌شده برای ارسال دیگر را ندارد.", "«آماده دریافت» کالایی است که QC آزاد کرده و انبار هنوز نشمرده است.", "عدد دریافت‌نشده به شکل «—» دیده می‌شود، نه صفر."].map((t) => <li key={t}>{t}</li>)}</ul>
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={() => { setData(false); }}>بستن</button></div>
        </Dialog>
      ) : null}
    </>
  );
}

function ReceiptTable({ rows, shown, onOpen }: { rows: FgReceipt[]; shown: FgReceipt | null; onOpen: (id: string) => void }) {
  return (
    <>
    <HiddenNote rows={rows} />
    <TableWrap>
      <table className="p3table p9cards p9cards--two" data-testid="receipts">
        <thead><tr><th scope="col">سریال</th><th scope="col">رسید</th><th scope="col">بچ</th><th scope="col">گرید</th><th scope="col">تأیید QC</th><th scope="col">شمارش انبار</th><th scope="col">رسید راهکاران</th><th scope="col">وضعیت</th></tr></thead>
        <tbody>
          {rows.length === 0 ? <tr><td colSpan={8} className="table__empty">در این صفحه از فهرست موردی با این جستجو نیست.</td></tr> : null}
          {rows.map((r) => (
            <tr key={r.receipt_id} data-testid="receipt-row" aria-current={r.receipt_id === shown?.receipt_id ? "true" : undefined}>
              <td data-label="سریال"><Num value={r.serial_number} /></td>
              <td data-label="رسید"><button type="button" className="linkbtn" onClick={() => { onOpen(r.receipt_id); }} data-testid="receipt-open"><bdi dir="ltr">{r.receipt_no}</bdi></button></td>
              <td data-label="بچ"><ShortId id={r.batch_id} /></td>
              <td data-label="گرید"><bdi dir="ltr">{r.actual_grade}</bdi></td>
              <td data-label="تأیید QC"><Qty value={r.released_qty} /></td>
              <td data-label="شمارش انبار"><Qty value={r.counted_qty} /></td>
              <td data-label="رسید راهکاران">{r.erp_document_ref ? <bdi dir="ltr">{r.erp_document_ref}</bdi> : r.state === "RETURNED" ? "—" : "در انتظار"}</td>
              <td data-label="وضعیت"><StatusChip {...toneLabel(RECEIPT_STATE, r.state)} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
    </>
  );
}

// ------------------------------------------------------------------------------------------- panels of the mockup
/** The difference between QC and the store; null while it is hidden. */
const gap = (d: FgDiscrepancy): number | null => (d.released_qty === null || d.counted_qty === null ? null : Math.abs(d.released_qty - d.counted_qty));
type Step = "done" | "now" | "idle" | "stopped";
const ICONS = ["quality", "inbox", "cube", "documents", "truck"] as const;

/** `paused` while a count is open, as every read with a quantity of the books. */
function Flow({ receipt, list, paused }: { receipt: FgReceipt | null; list: Reading; paused: boolean }) {
  const read = useStockOf(receipt ? [receipt.serial_id] : [], !paused);
  const stock = current(read);
  const mine = stock.data?.filter((s) => s.qc_release_id === receipt?.qc_release_id);
  const free = mine?.some((s) => (s.dispatchable_qty ?? 0) > 0);
  const hidden = mine?.some((s) => s.dispatchable_qty === null);
  const steps: (readonly [string, Step, string])[] = receipt === null
    ? ["QC بسته‌بندی", "اعلام به انبار", "شمارش فیزیکی", "تطبیق راهکاران", "موجودی قابل ارسال"].map((l): readonly [string, Step, string] => [l, "idle", "—"])
    : [
        ["QC بسته‌بندی", "done", receipt.released_qty === null ? "آزاد شد" : `${toFaDigits(receipt.released_qty)} عدد آزاد`],
        ["اعلام به انبار", "done", "انجام شد"],
        receipt.state === "DISCREPANCY" ? ["شمارش فیزیکی", "stopped", "مغایرت باز"] : receipt.state === "RETURNED" ? ["شمارش فیزیکی", "stopped", "برگشت خورد"] : ["شمارش فیزیکی", "done", receipt.counted_qty === null ? "شمرده شد" : `${toFaDigits(receipt.counted_qty)} عدد`],
        receipt.erp_document_ref ? ["تطبیق راهکاران", "done", "شماره ثبت شد"] : receipt.state === "RETURNED" ? ["تطبیق راهکاران", "idle", "—"] : ["تطبیق راهکاران", "now", "در انتظار"],
        free === undefined ? ["موجودی قابل ارسال", "idle", read.isError ? "نامعلوم" : "…"] : hidden ? ["موجودی قابل ارسال", "idle", "پنهان (در حال شمارش)"] : free ? ["موجودی قابل ارسال", "done", "موجود است"] : ["موجودی قابل ارسال", "idle", "کالای آزاد نیست"],
      ];
  return (
    <section className="panel p3panel p9flow" aria-labelledby="p26-flow" data-fid="flow" data-testid="flow">
      <div className="p3panel__head">
        <h2 id="p26-flow">چرخه و جریان عملیاتی</h2>
        <span className="muted" data-testid="flow-of">{receipt ? <>رسید <bdi dir="ltr">{receipt.receipt_no}</bdi></> : "رسیدی انتخاب نشده است"}</span>
      </div>
      <StaleMark queries={[list, stock]} />
      <ol className="p9rail" aria-label="گام‌های تحویل به انبار">
        {steps.map(([label, step, note], i) => (
          <li key={label} className={`p9rail__step p9rail__step--${step}`} data-step={step} data-fid-item>
            <span className="p9rail__dot" aria-hidden="true"><Icon name={step === "done" ? "check" : step === "stopped" ? "alert" : ICONS[i] ?? "clock"} size={16} /></span>
            <span className="p9rail__label">{label}</span>
            <small className="p9rail__note">{note}</small>
          </li>
        ))}
      </ol>
      <p className="p6trace"><span className="p3pill">Traceability</span> هر رسید و هر تغییر موجودی با شخص و زمان در دفتر و ممیزی ثبت می‌شود.</p>
    </section>
  );
}

type Summary = ReturnType<typeof useSummary>;

/** Share of the receipts that have their Rahkaran number. No receipts: no share. */
function Matching({ summary }: { summary: Summary }) {
  const d = current(summary).data;
  const share = d && d.total_receipts > 0 ? Math.floor((d.matched_receipts / d.total_receipts) * 100) : null;
  return (
    <section className="panel p3panel p9match" aria-labelledby="p26-match" data-fid="matching" data-testid="matching">
      <div className="p3panel__head"><h2 id="p26-match">تطبیق فیزیکی و اسنادی</h2></div>
      <StaleMark queries={[current(summary)]} />
      <div className="p9ring" data-testid="ring" role="img" aria-label={share === null ? "درصد تطبیق معلوم نیست" : `${toFaDigits(share)} درصد رسیدها شماره راهکاران دارند`}>
        <svg viewBox="0 0 100 100" aria-hidden="true"><circle className="p9ring__track" cx="50" cy="50" r="42" /><circle className="p9ring__value" cx="50" cy="50" r="42" pathLength={100} strokeDasharray={`${String(share ?? 0)} 100`} /></svg>
        <strong>{share === null ? "—" : `${toFaDigits(share)}٪`}</strong>
        <small>{d ? (d.total_receipts > 0 ? `${toFaDigits(d.matched_receipts)} از ${toFaDigits(d.total_receipts)} رسید` : "رسیدی نیست") : summary.isPending ? "در حال دریافت…" : "دریافت نشد"}</small>
      </div>
      <dl className="p9facts">
        <div><dt>دریافت از پروژه</dt><dd>آزادسازی QC</dd></div>
        <div><dt>شمارش فیزیکی</dt><dd>انبار محصول</dd></div>
        <div><dt>درجه‌بندی</dt><dd>همان گرید QC</dd></div>
        <div><dt>مرجع رسمی اسناد</dt><dd>راهکاران</dd></div>
        <div><dt>ارسال جزئی</dt><dd>مجاز با حواله</dd></div>
      </dl>
    </section>
  );
}

function useDiscrepancies(cursor: string | undefined, blind = false) {
  return useQuery({ enabled: !blind, queryKey: [...K9.store, "discrepancies", cursor], queryFn: async ({ signal }) => (await get9("/fg/discrepancies", g9.discrepancyPage, { cursor, page_size: 10 }, signal)).data });
}
function useCounts(cursor: string | undefined) {
  return useQuery({ queryKey: [...K9.store, "counts", cursor], queryFn: async ({ signal }) => (await get9("/fg/counts", g9.countPage, { cursor, page_size: 10 }, signal)).data });
}
/** The counts that wait for a decision, wherever they stand in the list. */
function useWaitingCounts() {
  return useQuery({ queryKey: [...K9.store, "counts", "waiting"], queryFn: async ({ signal }) => (await get9("/fg/counts", g9.countPage, { state: "SUBMITTED", page_size: 10 }, signal)).data });
}
function useLedger(cursor: string | undefined, blind = false) {
  return useQuery({ enabled: !blind, queryKey: [...K9.store, "ledger", cursor], queryFn: async ({ signal }) => (await get9("/fg/ledger-entries", g9.ledgerPage, { cursor, page_size: 10 }, signal)).data });
}

function Alerts({ summary, onGo, blind }: { summary: Summary; onGo: (t: Tab) => void; blind: boolean }) {
  const open = useDiscrepancies(undefined, blind);
  const counts = useWaitingCounts();
  const wrong = open.data?.items.filter((d) => d.state === "OPEN") ?? [];
  const waiting = counts.data?.items.filter((c) => c.state === "SUBMITTED") ?? [];
  const more = counts.data !== undefined && counts.data.page.next_cursor !== null;
  const figures = current(summary).data;
  const unmatched = figures ? figures.total_receipts - figures.matched_receipts : 0;
  const failed = open.isError || counts.isError || summary.isError;
  const known = open.isSuccess && counts.isSuccess && summary.isSuccess;
  const first = wrong[0];
  return (
    <section className="panel p3panel" aria-labelledby="p26-alerts" data-fid="alerts" data-testid="fg-alerts">
      <div className="p3panel__head"><h2 id="p26-alerts">هشدارها و تصمیم‌های لازم</h2><button type="button" className="btn btn--outline btn--small" onClick={() => { onGo("discrepancies"); }} data-testid="alerts-open">پیگیری</button></div>
      <StaleMark queries={[open, counts, current(summary)].map((q) => ({ ...q, isError: false }))} />
      <ul className="p6alerts">
        {failed ? <li className="p6alerts__item" role="alert" data-testid="alerts-failed"><Icon name="alert" size={16} /><span>بخشی از هشدارها دریافت نشد؛ نبود هشدار را به معنی نبود مشکل نگیرید و هشدارهای زیر را شاید قدیمی بدانید.</span></li> : null}
        {first ? <li className="p6alerts__item" data-testid="alert-discrepancy"><Icon name="alert" size={16} /><span>سریال <Num value={first.serial_number} />: {first.hidden_by_count ? "" : `${toFaDigits(gap(first) ?? 0)} عدد `}اختلاف بین QC و انبار{(figures?.open_discrepancies ?? 0) > 1 ? ` و ${toFaDigits((figures?.open_discrepancies ?? 1) - 1)} مغایرت دیگر` : ""}</span></li> : null}
        {waiting.length > 0 ? <li className="p6alerts__item p6alerts__item--decision" data-testid="alert-count"><Icon name="alertCircle" size={16} /><span>{more ? "بیش از " : ""}{toFaDigits(waiting.length)} شمارش در انتظار تأیید است.</span></li> : null}
        {unmatched > 0 ? <li className="p6alerts__item p6alerts__item--decision" data-testid="alert-unmatched"><Icon name="alertCircle" size={16} /><span>{first && waiting.length > 0 ? "و ۱ مورد دیگر: " : ""}{toFaDigits(unmatched)} رسید هنوز شماره راهکاران ندارد.</span></li> : null}
        {known && !first && waiting.length === 0 && more ? <li className="p6alerts__item p6alerts__item--decision" data-testid="alerts-cut"><Icon name="alertCircle" size={16} /><span>فقط {toFaDigits(counts.data.items.length)} شمارش تازه‌تر دیده شد؛ شاید شمارش قدیمی‌تری در انتظار تأیید باشد.</span></li> : null}
        {known && !first && waiting.length === 0 && !more && unmatched === 0 ? <li className="p6alerts__item p6alerts__item--info" data-testid="alerts-none"><Icon name="check" size={16} /><span>هشدار بازی نیست.</span></li> : null}
      </ul>
    </section>
  );
}

function Events({ onHistory, blind }: { onHistory: () => void; blind: boolean }) {
  const q = useLedger(undefined, blind);
  return (
    <section className="panel p3panel" aria-labelledby="p26-tasks" data-fid="tasks" data-testid="tasks">
      <div className="p3panel__head"><h2 id="p26-tasks">تسک‌ها و رویدادهای اخیر</h2><button type="button" className="btn btn--outline btn--small" onClick={onHistory} data-testid="history-open">مشاهده تاریخچه</button></div>
      <DataView query={q} loading="در حال دریافت رویدادها…" errorTitle="رویدادها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز تغییری در موجودی ثبت نشده است." }}>
        {(d) => <ul className="p9rules">{d.items.slice(0, 3).map((e) => <li key={e.entry_id} className="p9rules__item" data-testid="event"><span className="p3tasks__dot" aria-hidden="true" /><span>{LEDGER_KIND9[e.kind] ?? e.kind}: <Qty value={e.qty} />{e.qty === null ? "" : " عدد"}، سریال <Num value={e.serial_number} /></span><small className="p9when">{formatJalaliDateTime(e.recorded_at)}</small></li>)}</ul>}
      </DataView>
    </section>
  );
}

// ------------------------------------------------------------------------------------------- below the mockup content
function Section({ title, children }: { title?: ReactNode; children: ReactNode }) {
  return <>{title ? <div className="p9tabhead">{title}</div> : null}{children}</>;
}

function Stock({ commands }: { commands: Commands }) {
  const { can } = useAuth();
  const paging = usePaging("stock");
  const [open, setOpen] = useState<{ what: "move" | "grade"; row: FgStockRow } | "issue" | null>(null);
  const q = useQuery({ queryKey: [...K9.store, "stock", paging.cursor], queryFn: async ({ signal }) => (await get9("/fg/stock", g9.stockPage, { cursor: paging.cursor, page_size: 20 }, signal)).data });
  const start = (next: Exclude<typeof open, null>) => { commands.move.reset(); commands.grade.reset(); commands.issue.reset(); setOpen(next); };
  const close = () => { setOpen(null); };
  return (
    <Section title={can(PERM9.issueBlocked) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { start("issue"); }} data-testid="issue-open">تحویل کالای مسدود به دوباره‌کاری یا ضایعات</button> : <DisabledAction label="تحویل کالای مسدود" reason="این کار مجوز خروج کالای مسدود (انبار) می‌خواهد." />}>
      <DataView query={q} loading="در حال دریافت موجودی…" errorTitle="موجودی دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "کالایی در انبار محصول نیست." }}>
        {(d) => (
          <>
          <HiddenNote rows={d.items} />
          <TableWrap>
            <table className="p3table p9cards" data-testid="stock">
              <thead><tr><th scope="col">سریال</th><th scope="col">محل</th><th scope="col">گرید</th><th scope="col">موجود</th><th scope="col">برداشته‌شده</th><th scope="col">قابل ارسال</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={`${r.serial_id}:${r.qc_release_id ?? ""}:${r.return_id ?? ""}:${r.location_id}`} data-testid="stock-row">
                    <td data-label="سریال"><Num value={r.serial_number} /></td>
                    <td data-label="محل"><PlaceRef id={r.location_id} /></td>
                    <td data-label="گرید">{r.actual_grade ? <bdi dir="ltr">{r.actual_grade}</bdi> : "منتظر QC"}</td>
                    <td data-label="موجود"><Qty value={r.on_hand_qty} /></td>
                    <td data-label="برداشته‌شده"><Qty value={r.picked_qty} /></td>
                    <td data-label="قابل ارسال"><Qty value={r.dispatchable_qty} /></td>
                    <td data-label="وضعیت">{r.return_id ? "کالای برگشتی" : r.blocked_reasons.length > 0 ? r.blocked_reasons.map(reasonText).join(" ") : "آزاد"}</td>
                    <td data-label="عملیات">
                      <span className="p9rowacts">
                        {r.qc_release_id === null ? <span className="muted">از صفحه ارسال</span> : can(PERM9.stockMove) ? <button type="button" className="btn btn--outline btn--small" aria-label={`جابه‌جایی سریال ${r.serial_number}`} onClick={() => { start({ what: "move", row: r }); }} data-testid="stock-move">جابه‌جایی</button> : <span className="muted">مجوز ندارید</span>}
                        {r.blocked_reasons.includes("QC_HOLD_ACTIVE") && r.qc_release_id !== null && can(PERM9.receiptReturn) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { start({ what: "grade", row: r }); }} data-testid="stock-grade">گرید اشتباه</button> : null}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="موجودی" />
      {open === "issue" ? <IssueBlockedDialog command={commands.issue} onClose={close} /> : null}
      {open !== null && open !== "issue" && open.what === "move" ? <MoveDialog row={open.row} command={commands.move} onClose={close} /> : null}
      {open !== null && open !== "issue" && open.what === "grade" ? <ReasonDialog title={`گرید اشتباه: سریال ${open.row.serial_number}`} description="همه کالای این آزادسازی که هنوز در انبار است خارج می‌شود، در قرنطینه شمرده می‌شود و QC دوباره گرید می‌دهد. این کار تأیید دومرحله‌ای می‌خواهد." submitLabel="ارسال برای بررسی دوباره" danger action={commands.grade} onSubmit={(reason) => commands.grade.send({ method: "POST", path: "/fg/grade-returns", body: { qc_release_id: open.row.qc_release_id, reason } }, g9.goodsReturn).then((x) => x !== undefined)} onClose={close} testId="grade-dialog" /> : null}
    </Section>
  );
}

function Receivable({ onReceive }: { onReceive: (release: string) => void }) {
  const { can } = useAuth();
  const paging = usePaging("receivable");
  const q = useQuery({ queryKey: [...K9.store, "receivable", paging.cursor], queryFn: async ({ signal }) => (await get9("/fg/receivable-releases", g9.releasePage, { cursor: paging.cursor, page_size: 10 }, signal)).data });
  return (
    <Section>
      <DataView query={q} loading="در حال دریافت کالای آزادشده…" errorTitle="کالای آزادشده دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "کالایی در انتظار دریافت نیست." }}>
        {(d) => (
          <>
          <HiddenNote rows={d.items} />
          <TableWrap>
            <table className="p3table p9cards" data-testid="receivable">
              <thead><tr><th scope="col">سریال</th><th scope="col">بچ</th><th scope="col">گرید</th><th scope="col">آزادشده QC</th><th scope="col">دریافت‌شده</th><th scope="col">قابل دریافت</th><th scope="col">آزادسازی</th><th scope="col">عملیات</th></tr></thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={r.qc_release_id} data-testid="receivable-row">
                    <td data-label="سریال"><Num value={r.serial_number} /></td>
                    <td data-label="بچ"><ShortId id={r.batch_id} /></td>
                    <td data-label="گرید"><bdi dir="ltr">{r.actual_grade}</bdi></td>
                    <td data-label="آزادشده QC"><Qty value={r.released_qty} /></td>
                    <td data-label="دریافت‌شده"><Qty value={r.received_qty} /></td>
                    <td data-label="قابل دریافت"><Qty value={r.receivable_qty} /></td>
                    <td data-label="آزادسازی"><StatusChip {...toneLabel(RELEASE_STATE, r.release_state)} /></td>
                    <td data-label="عملیات">{r.release_state !== "ACTIVE" || r.receivable_qty === 0 ? "—" : can(PERM9.receiptPost) ? <button type="button" className="btn btn--outline btn--small" aria-label={`دریافت سریال ${r.serial_number}`} onClick={() => { onReceive(r.qc_release_id); }} data-testid="receivable-receive">دریافت</button> : <span className="muted">مجوز ندارید</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="آماده دریافت" />
    </Section>
  );
}

function Discrepancies({ command }: { command: Command9 }) {
  const { can } = useAuth();
  const paging = usePaging("discrepancies");
  const q = useDiscrepancies(paging.cursor);
  const [id, setId] = useState<string | null>(null);
  const target = q.data?.items.find((x) => x.discrepancy_id === id);
  return (
    <Section>
      <DataView query={q} loading="در حال دریافت مغایرت‌ها…" errorTitle="مغایرت‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مغایرتی ثبت نشده است." }}>
        {(d) => (
          <>
          <HiddenNote rows={d.items} />
          <TableWrap>
            <table className="p3table p9cards" data-testid="discrepancies">
              <thead><tr><th scope="col">سریال</th><th scope="col">آزادشده QC</th><th scope="col">شمارش انبار</th><th scope="col">اختلاف</th><th scope="col">نتیجه</th><th scope="col">عملیات</th></tr></thead>
              <tbody>
                {d.items.map((x) => (
                  <tr key={x.discrepancy_id} data-testid="discrepancy-row">
                    <td data-label="سریال"><Num value={x.serial_number} /></td>
                    <td data-label="آزادشده QC"><Qty value={x.released_qty} /></td>
                    <td data-label="شمارش انبار"><Qty value={x.counted_qty} /></td>
                    <td data-label="اختلاف"><Qty value={gap(x)} /></td>
                    <td data-label="نتیجه">{x.state === "OPEN" ? <StatusChip tone="warning" label="باز" /> : <>{RESOLUTION[x.resolution ?? ""] ?? x.resolution}{x.reason ? <small className="cell-sub">{x.reason}</small> : null}</>}</td>
                    <td data-label="عملیات">{x.state !== "OPEN" ? "—" : can(PERM9.discrepancyResolve) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { command.reset(); setId(x.discrepancy_id); }} data-testid="discrepancy-resolve">رفع مغایرت</button> : <span className="muted">مجوز ندارید</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="مغایرت‌ها" />
      {target ? <ResolveDialog row={target} command={command} onClose={() => { setId(null); }} /> : null}
    </Section>
  );
}

function Counts({ command, open, setOpen }: { command: Command9; open: string | null; setOpen: (id: string | null) => void }) {
  const { can } = useAuth();
  const paging = usePaging("counts");
  const q = useCounts(paging.cursor);
  return (
    <Section title={can(PERM9.countManage) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { command.reset(); setOpen("new"); }} data-testid="count-new">شروع شمارش</button> : <DisabledAction label="شروع شمارش" reason="شمارش مجوز شمارش انبار می‌خواهد." testId="count-new-denied" />}>
      <DataView query={q} loading="در حال دریافت شمارش‌ها…" errorTitle="شمارش‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "شمارشی ثبت نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="p3table p9cards" data-testid="counts">
              <thead><tr><th scope="col">شمارش</th><th scope="col">محل</th><th scope="col">کالاهای شمرده‌شده</th><th scope="col">وضعیت</th></tr></thead>
              <tbody>
                {d.items.map((c) => (
                  <tr key={c.count_id} data-testid="count-row">
                    <td data-label="شمارش"><button type="button" className="linkbtn" onClick={() => { command.reset(); setOpen(c.count_id); }} data-testid="count-open"><bdi dir="ltr">{c.count_no}</bdi></button></td>
                    <td data-label="محل"><PlaceRef id={c.location_id} /></td>
                    <td data-label="کالاهای شمرده‌شده">{toFaDigits(c.lines.length)} ردیف</td>
                    <td data-label="وضعیت"><StatusChip {...COUNT_STATE[c.state]} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="شمارش‌ها" />
      {open === "new" ? <StartCountDialog command={command} onClose={() => { setOpen(null); }} onStarted={setOpen} /> : null}
      {open !== null && open !== "new" ? <CountDialog id={open} command={command} onClose={() => { setOpen(null); }} /> : null}
    </Section>
  );
}

function Ledger() {
  const paging = usePaging("ledger");
  const q = useLedger(paging.cursor);
  return (
    <Section>
      <DataView query={q} loading="در حال دریافت دفتر…" errorTitle="دفتر موجودی دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز ردیفی در دفتر نیست." }}>
        {(d) => (
          <>
          <HiddenNote rows={d.items} />
          <TableWrap>
            <table className="p3table p9cards" data-testid="ledger">
              <thead><tr><th scope="col">زمان</th><th scope="col">نوع</th><th scope="col">سریال</th><th scope="col">تعداد</th><th scope="col">از محل</th><th scope="col">به محل</th><th scope="col">دلیل</th></tr></thead>
              <tbody>
                {d.items.map((e) => (
                  <tr key={e.entry_id} data-testid="ledger-row">
                    <td data-label="زمان">{formatJalaliDateTime(e.recorded_at)}</td>
                    <td data-label="نوع">{LEDGER_KIND9[e.kind] ?? e.kind}</td>
                    <td data-label="سریال"><Num value={e.serial_number} /></td>
                    <td data-label="تعداد"><Qty value={e.qty} /></td>
                    <td data-label="از محل"><PlaceRef id={e.from_location_id} /></td>
                    <td data-label="به محل"><PlaceRef id={e.to_location_id} /></td>
                    <td data-label="دلیل">{e.reason ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="دفتر موجودی" />
    </Section>
  );
}

function Locations({ command }: { command: Command9 }) {
  const { can } = useAuth();
  const paging = usePaging("locations");
  const [open, setOpen] = useState<{ what: "new" } | { what: "rename" | "retire"; id: string } | null>(null);
  const q = useQuery({
    queryKey: [...K9.locations, paging.cursor],
    queryFn: async ({ signal }) => (await get9("/fg/locations", g9.locationPage, { cursor: paging.cursor, page_size: 10 }, signal)).data,
  });
  const start = (next: Exclude<typeof open, null>) => { command.reset(); setOpen(next); };
  const target: FgLocation | undefined = open && open.what !== "new" ? q.data?.items.find((l) => l.location_id === open.id) : undefined;
  const may = can(PERM9.locationManage);
  return (
    <Section title={may ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { start({ what: "new" }); }} data-testid="location-new">محل جدید</button> : <DisabledAction label="محل جدید" reason="تعریف محل مجوز مدیر انبار می‌خواهد." testId="location-new-denied" />}>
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
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="محل‌ها" />
      {open?.what === "new" ? <LocationDialog location={null} command={command} onClose={() => { setOpen(null); }} /> : null}
      {target && open?.what === "rename" ? <LocationDialog location={target} command={command} onClose={() => { setOpen(null); }} /> : null}
      {target && open?.what === "retire" ? <RetireDialog location={target} command={command} onClose={() => { setOpen(null); }} /> : null}
    </Section>
  );
}

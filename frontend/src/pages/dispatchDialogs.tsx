// Dialogs of page 27 up to the departure: the lines of a plan or a sales issue from the open commitments, create / change a
// DRAFT, enter a Rahkaran sales issue (حواله) with its warnings, match, the eligibility check, and the shipment itself with
// everything that its state allows. Pick, departure, delivery and returns: deliveryDialogs.tsx. The server decides every
// rule; what is shown here only explains it before the click.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode, type SyntheticEvent } from "react";

import { ApiError } from "../api/client";
import { documentStopped, g9, get9, hasLeft, isPlan, K9, PERM9, type OpenCommitment, type SalesDocument, type Shipment } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction, JalaliDateField, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { conditionLabel, CONDITIONS, conditionState, CONDITION_TEXT, DOCUMENT_STATE, DOCUMENT_STOPPED, DOCUMENT_WARNING, REPLAYED9, reasonText, SHIPMENT_STATE, warningText, wholeNumber } from "../lib/labels09";
import { documentNo, hasInvalidField } from "../lib/p9pickers";
import { usePaging } from "../lib/queries06";
import { useDocumentsOf, useEligibility, useShipment, useWrongEntries, type Command9 } from "../lib/queries09";
import { CustomerReceiptDialog, DepartDialog, PickDialog, ReturnDialog, ReturnRequestDialog, ReturnsOfShipment } from "./deliveryDialogs";
import { Buttons, CustomerRef, Failure, HiddenNote, PlaceRef, Qty, Replayed } from "./p9Shared";
import { P6Pager } from "./phase06Shared";

// ------------------------------------------------------------------------------------------- lines from commitments
export interface DraftLine {
  key: string;
  serial_id: string;
  serial_number: string;
  line_no: string;
  qty: string;
}
/** `line_no` stays empty: only the paper knows it, and a wrong one would stop a right document (DEC-148). */
const newLine = (serial_id: string, serial_number: string, qty = ""): DraftLine => ({
  key: crypto.randomUUID(),
  serial_id,
  serial_number,
  line_no: "",
  qty,
});
const linesOf = (s: Shipment): DraftLine[] => s.lines.map((l) => ({ key: l.shipment_line_id, serial_id: l.serial_id, serial_number: l.serial_number, line_no: String(l.line_no), qty: String(l.qty) }));
const complete = (lines: readonly DraftLine[]): boolean => lines.length > 0 && lines.every((l) => wholeNumber(l.qty) !== null);

/** The lines so far, then the open commitments to add from. All lines belong to one customer: after the first line the server
 * is asked for the commitments of that customer only. */
function LineEditor({ lines, onLines, customer, onCustomer, numbered = false }: { lines: DraftLine[]; onLines: (l: DraftLine[]) => void; customer: string | null; onCustomer: (id: string | null) => void; numbered?: boolean }) {
  const paging = usePaging({ customer });
  const q = useQuery({
    queryKey: [...K9.commitments, customer, paging.cursor],
    queryFn: async ({ signal }) => (await get9("/dispatch/commitments", g9.commitmentPage, { customer_id: customer ?? undefined, cursor: paging.cursor, page_size: 10 }, signal)).data,
  });
  const set = (key: string, change: Partial<DraftLine>) => { onLines(lines.map((l) => (l.key === key ? { ...l, ...change } : l))); };
  const add = (c: OpenCommitment) => {
    onCustomer(c.customer_id);
    onLines([...lines, newLine(c.serial_id, c.serial_number)]);
  };
  const remove = (key: string) => {
    const rest = lines.filter((l) => l.key !== key);
    onLines(rest);
    if (rest.length === 0) onCustomer(null);
  };
  return (
    <>
      <h3 className="dialog__sub">ردیف‌ها{customer ? <> · مشتری <CustomerRef id={customer} /></> : null}</h3>
      {lines.length === 0 ? <p className="field__hint" data-testid="lines-empty">هنوز ردیفی انتخاب نشده است؛ از تعهدهای باز پایین اضافه کنید.</p> : null}
      <ul className="p9lines" data-testid="lines">
        {lines.map((l) => (
          <li key={l.key} className="p9lines__item" data-testid="line">
            <span className="p9lines__serial">سریال <Num value={l.serial_number} /></span>
            {numbered ? (
              <label className="p9lines__field">ردیف حواله
                <input className="input" inputMode="numeric" dir="ltr" aria-label={`شماره ردیف حواله برای سریال ${l.serial_number}`} value={l.line_no} aria-invalid={l.line_no !== "" && wholeNumber(l.line_no) === null} onChange={(e) => { set(l.key, { line_no: e.target.value }); }} data-testid="line-no" />
              </label>
            ) : null}
            <label className="p9lines__field">مقدار
              <input className="input" inputMode="numeric" dir="ltr" aria-label={`مقدار سریال ${l.serial_number}`} value={l.qty} aria-invalid={l.qty !== "" && wholeNumber(l.qty) === null} onChange={(e) => { set(l.key, { qty: e.target.value }); }} data-testid="line-qty" />
            </label>
            <button type="button" className="btn btn--link btn--small" aria-label={`حذف ردیف سریال ${l.serial_number}`} onClick={() => { remove(l.key); }} data-testid="line-remove">حذف</button>
          </li>
        ))}
      </ul>
      <h3 className="dialog__sub">تعهدهای باز {customer ? "همین مشتری" : ""}</h3>
      <DataView query={q} loading="در حال دریافت تعهدهای باز…" errorTitle="تعهدهای باز دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تعهد بازی وجود ندارد.", hint: "فقط ردیف سفارش تأییدشده‌ای که سریال آن باز است اینجا می‌آید." }}>
        {(d) => (
          <>
            <HiddenNote rows={d.items} />
            <TableWrap>
              <table className="p3table p9cards" data-testid="commitments">
                <thead><tr><th scope="col">سریال</th><th scope="col">مشتری</th><th scope="col">مقدار سفارش</th><th scope="col">برنامه‌شده</th><th scope="col">مانده ارسال</th><th scope="col">آماده در انبار</th><th scope="col">گرید سفارش</th><th scope="col">موعد درخواستی</th><th scope="col">عملیات</th></tr></thead>
                <tbody>
                  {d.items.map((c) => {
                    const used = lines.some((l) => l.serial_id === c.serial_id);
                    return (
                      <tr key={c.order_line_id} data-testid="commitment">
                        <td data-label="سریال"><Num value={c.serial_number} /></td>
                        <td data-label="مشتری"><CustomerRef id={c.customer_id} /></td>
                        <td data-label="مقدار سفارش">{toFaDigits(c.ordered_qty)}</td>
                        <td data-label="برنامه‌شده">{toFaDigits(c.planned_qty)}</td>
                        <td data-label="مانده ارسال">{toFaDigits(c.quantities.outstanding_qty)}</td>
                        <td data-label="آماده در انبار"><Qty value={c.dispatchable_qty} /></td>
                        <td data-label="گرید سفارش">{c.required_grade ? <bdi dir="ltr">{c.required_grade}</bdi> : "ثبت نشده"}</td>
                        <td data-label="موعد درخواستی">{c.requested_due_date ? formatJalaliDate(c.requested_due_date) : "ثبت نشده"}</td>
                        <td data-label="عملیات"><button type="button" className="btn btn--outline btn--small" disabled={used} aria-label={`${used ? "اضافه شد" : "افزودن"}: سریال ${c.serial_number}`} onClick={() => { add(c); }} data-testid="commitment-add">{used ? "اضافه شد" : "افزودن"}</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={paging} next={q.data?.page.next_cursor} label="تعهدهای باز" />
    </>
  );
}

// ------------------------------------------------------------------------------------------- create / change
export function CreatePlanDialog({ command, onClose, onDone }: { command: Command9; onClose: () => void; onDone: (id: string) => void }) {
  const [lines, setLines] = useState<DraftLine[]>([]);
  const [customer, setCustomer] = useState<string | null>(null);
  const [date, setDate] = useState<string | null>(null);
  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (hasInvalidField(e.currentTarget) || !customer) return;
    const body = { customer_id: customer, ...(date ? { planned_date: date } : {}), lines: lines.map((l) => ({ serial_id: l.serial_id, qty: wholeNumber(l.qty) })) };
    void command.send({ method: "POST", path: "/dispatch/shipments", body }, g9.shipment).then((r) => { if (r) onDone(r.data.shipment_id); });
  };
  return (
    <Dialog title="ایجاد برنامه ارسال" onClose={onClose} testId="plan-dialog">
      <form className="form p9wide" onSubmit={submit} noValidate>
        <p className="lead">این فقط برنامه است: کالایی از انبار کم نمی‌شود. جمع برنامه‌های یک سریال از مقدار سفارش بیشتر نمی‌شود.</p>
        <LineEditor lines={lines} onLines={setLines} customer={customer} onCustomer={setCustomer} />
        <JalaliDateField label="تاریخ برنامه (اختیاری)" value={null} onChange={setDate} testId="plan-date" />
        <Failure error={command.error} />
        <Buttons submit="ثبت پیش‌نویس" disabled={!complete(lines)} pending={command.pending} onClose={onClose} testId="plan-submit" />
      </form>
    </Dialog>
  );
}

/** Works on the version the user opened. When the record has changed meanwhile, his input is not sent over the change of
 * somebody else: he loads the new content into the form first. */
export function EditPlanDialog({ shipment, command, onClose }: { shipment: Shipment; command: Command9; onClose: () => void }) {
  const [base, setBase] = useState(shipment);
  const [lines, setLines] = useState(() => linesOf(shipment));
  const [customer, setCustomer] = useState<string | null>(shipment.customer_id);
  const [date, setDate] = useState(shipment.planned_date);
  const moved = shipment.row_version !== base.row_version;
  const wanted = lines.map((l) => ({ serial_id: l.serial_id, qty: wholeNumber(l.qty) }));
  const newLines = JSON.stringify(wanted) !== JSON.stringify(base.lines.map((l) => ({ serial_id: l.serial_id, qty: l.qty })));
  const newDate = date !== null && date !== base.planned_date;
  const reload = () => {
    setBase(shipment);
    setLines(linesOf(shipment));
    setCustomer(shipment.customer_id);
    setDate(shipment.planned_date);
    command.reset();
  };
  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (hasInvalidField(e.currentTarget)) return;
    const body = { ...(newDate ? { planned_date: date } : {}), ...(newLines ? { lines: wanted } : {}) };
    void command.send({ method: "PATCH", path: `/dispatch/shipments/${base.shipment_id}`, body }, g9.shipment, base.row_version).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={`ویرایش پیش‌نویس ${base.shipment_no}`} onClose={onClose} testId="edit-dialog">
      <form className="form p9wide" onSubmit={submit} noValidate>
        <LineEditor lines={lines} onLines={setLines} customer={customer} onCustomer={(id) => { setCustomer(id ?? base.customer_id); }} />
        <JalaliDateField key={base.row_version} label="تاریخ برنامه" value={base.planned_date} onChange={setDate} testId="edit-date" hint="سال/ماه/روز. تاریخ ثبت‌شده را می‌توان عوض کرد ولی نمی‌توان خالی کرد." />
        {moved ? (
          <div className="notice notice--warning" role="alert" data-testid="edit-moved">
            <strong>این پیش‌نویس در این فاصله تغییر کرده است.</strong> برای ادامه، محتوای تازه را در فرم بگذارید؛ نوشته‌های ثبت‌نشده شما پاک می‌شود.
            <div className="actions"><button type="button" className="btn btn--secondary btn--small" onClick={reload} data-testid="edit-reload">گذاشتن محتوای تازه در فرم</button></div>
          </div>
        ) : <Failure error={command.error} />}
        <Buttons submit="ثبت تغییر" disabled={moved || !complete(lines) || (!newLines && !newDate)} pending={command.pending} onClose={onClose} testId="edit-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- sales issue
function SimilarDocument({ id }: { id: string }) {
  const q = useQuery({ queryKey: [...K9.documents, "one", id], queryFn: async ({ signal }) => (await get9(`/dispatch/sales-documents/${id}`, g9.document, undefined, signal)).data });
  if (!q.data) return <li>{q.isPending ? "در حال دریافت…" : `شناسه ${id.slice(0, 8)} (جزئیات دریافت نشد)`}</li>;
  return <li><Num value={documentNo(q.data)} /> <StatusChip {...toneLabel(DOCUMENT_STATE, q.data.state)} /></li>;
}

export function DocumentWarnings({ doc }: { doc: SalesDocument }) {
  const { can } = useAuth();
  const codes = doc.warnings ?? [];
  if (codes.length === 0 && doc.similar_document_ids.length === 0) return null;
  return (
    <div className="notice notice--warning" role="alert" data-testid="document-warnings">
      <strong>پیش از تطبیق بررسی کنید:</strong>
      <ul className="notice__list">{codes.map((c) => <li key={c} data-code={c}>{DOCUMENT_WARNING[c] ?? c}</li>)}</ul>
      {can(PERM9.shipmentRead) && doc.similar_document_ids.length > 0 ? <ul className="notice__list" aria-label="حواله‌های مشابه">{doc.similar_document_ids.map((id) => <SimilarDocument key={id} id={id} />)}</ul> : null}
    </div>
  );
}

export function DocumentDialog({ shipment, command, onClose }: { shipment: Shipment | null; command: Command9; onClose: () => void }) {
  const [year, setYear] = useState("");
  const [no, setNo] = useState("");
  const [lines, setLines] = useState<DraftLine[]>(() => (shipment ? linesOf(shipment).map((l) => ({ ...l, line_no: "", qty: "" })) : []));
  const [customer, setCustomer] = useState<string | null>(shipment?.customer_id ?? null);
  const [done, setDone] = useState<{ doc: SalesDocument; known: boolean } | null>(null);
  const latinYear = wholeNumber(year);
  const yearOk = latinYear !== null && latinYear >= 1000 && latinYear <= 9999;
  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (hasInvalidField(e.currentTarget) || !customer || !yearOk) return;
    const body = { fiscal_year: String(latinYear), document_no: no.trim(), customer_id: customer, lines: lines.map((l) => ({ line_no: wholeNumber(l.line_no), serial_id: l.serial_id, qty: wholeNumber(l.qty) })) };
    void command.send({ method: "POST", path: "/dispatch/sales-documents", body }, g9.document).then((r) => { if (r) setDone({ doc: r.data, known: r.status === 200 }); });
  };
  if (done) {
    return (
      <Dialog title={`حواله ${documentNo(done.doc)}`} onClose={onClose} testId="document-done">
        <p className={command.replayed ? "notice notice--warning" : "notice notice--info"} role="status" data-testid="document-result">{command.replayed ? REPLAYED9 : done.known ? "این حواله با همین محتوا قبلاً ثبت شده بود؛ چیزی اضافه نشد." : "حواله ثبت شد."}{done.doc.state === "CONFLICT" || command.replayed ? "" : " تطبیق آن با ارسال باید به دست شخص دیگری انجام شود."}</p>
        {done.doc.state === "CONFLICT" ? <p className="notice notice--warning" data-testid="document-stopped">این حواله متوقف است، چون شماره آن با محتوای دیگری هم وارد شده است. برای رفع اختلاف، آن را لغو و حواله درست را دوباره ثبت کنید.</p> : null}
        <DocumentWarnings doc={done.doc} />
        <div className="form__actions"><button type="button" className="btn btn--primary" onClick={onClose} data-testid="document-close">بستن</button></div>
      </Dialog>
    );
  }
  return (
    <Dialog title="ثبت حواله فروش راهکاران" onClose={onClose} testId="document-dialog">
      <form className="form p9wide" onSubmit={submit} noValidate>
        <p className="lead">شماره و ردیف‌ها را دقیقاً از حواله صادرشده در راهکاران وارد کنید. حواله فقط مدرک است و موجودی را کم نمی‌کند. کسی که حواله را ثبت می‌کند نمی‌تواند آن را تطبیق دهد.</p>
        <div className="p9pair">
          <Field label="سال مالی (۴ رقم)">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" maxLength={4} value={year} aria-invalid={year !== "" && !yearOk} onChange={(e) => { setYear(e.target.value); }} data-testid="document-year" />}</Field>
          <Field label="شماره حواله">{(id) => <input id={id} className="input" dir="ltr" maxLength={64} value={no} onChange={(e) => { setNo(e.target.value); }} data-testid="document-no" />}</Field>
        </div>
        <LineEditor numbered lines={lines} onLines={setLines} customer={customer} onCustomer={setCustomer} />
        <Failure error={command.error} />
        <Buttons submit="ثبت حواله" disabled={!yearOk || no.trim() === "" || !complete(lines) || lines.some((l) => wholeNumber(l.line_no) === null)} pending={command.pending} onClose={onClose} testId="document-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- match
const OWN_DOCUMENT = { APPROVER_IS_MAKER: "شما این حواله را ثبت کرده‌اید؛ تطبیق آن را باید همکار دیگری انجام دهد." };

export function MatchDialog({ shipment, command, onClose }: { shipment: Shipment; command: Command9; onClose: () => void }) {
  const { me } = useAuth();
  const docs = useDocumentsOf(shipment.lines.map((l) => l.serial_id));
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const usable = (docs.data ?? []).filter((d) => d.customer_id === shipment.customer_id && (d.state === "ENTERED" || d.state === "MATCHED"));
  const own = usable.some((d) => d.entered_by === me?.user.user_id && d.lines.some((l) => Object.values(chosen).includes(l.document_line_id)));
  // a line replaced by somebody else has a new id: its old choice does not count
  const pairs = shipment.lines.map((l) => ({ shipment_line_id: l.shipment_line_id, document_line_id: chosen[l.shipment_line_id] ?? "" }));
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: `/dispatch/shipments/${shipment.shipment_id}/match-document`, body: { lines: pairs } }, g9.shipment, shipment.row_version).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={`تطبیق حواله با ${shipment.shipment_no}`} onClose={onClose} testId="match-dialog">
      <form className="form p9wide" onSubmit={submit}>
        <p className="lead">برای هر ردیف ارسال، ردیف حواله همان سریال را انتخاب کنید. کنترل دو نفره است: کسی که حواله را ثبت کرده نمی‌تواند آن را تطبیق دهد.</p>
        <DataView query={docs} loading="در حال دریافت حواله‌ها…" errorTitle="حواله‌ها دریافت نشد" isEmpty={() => usable.length === 0} empty={{ title: "برای سریال‌های این ارسال حواله قابل استفاده‌ای ثبت نشده است.", hint: "اول حواله فروش راهکاران را ثبت کنید." }}>
          {() => shipment.lines.map((l) => (
            <Field key={l.shipment_line_id} label={`ردیف ${toFaDigits(l.line_no)} · سریال ${l.serial_number} · مقدار ${toFaDigits(l.qty)}`}>
              {(id) => (
                <select id={id} className="input" value={chosen[l.shipment_line_id] ?? ""} onChange={(e) => { setChosen({ ...chosen, [l.shipment_line_id]: e.target.value }); }} data-testid="match-line">
                  <option value="">— انتخاب ردیف حواله —</option>
                  {usable.flatMap((d) => d.lines.filter((x) => x.serial_id === l.serial_id).map((x) => (
                    <option key={x.document_line_id} value={x.document_line_id}>
                      {`حواله ${documentNo(d)} · ردیف ${toFaDigits(x.line_no)} · باقی‌مانده ${toFaDigits(x.qty - x.drawn_qty)} از ${toFaDigits(x.qty)}${d.entered_by === me?.user.user_id ? " · ثبت خود شما" : ""}`}
                    </option>
                  )))}
                </select>
              )}
            </Field>
          ))}
        </DataView>
        {own ? <p className="notice notice--warning" role="status" data-testid="match-own">این حواله را خود شما ثبت کرده‌اید؛ سرور تطبیق آن را از شما نمی‌پذیرد. از همکار دیگری بخواهید آن را تطبیق دهد.</p> : null}
        <Failure error={command.error} reasons={OWN_DOCUMENT} />
        <Buttons submit="ثبت تطبیق" disabled={pairs.some((p) => p.document_line_id === "")} pending={command.pending} onClose={onClose} testId="match-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- eligibility
export function EligibilityReport({ shipment }: { shipment: Shipment }) {
  const q = useEligibility(shipment.shipment_id);
  const serialOf = (id: string) => shipment.lines.find((l) => l.shipment_line_id === id)?.serial_number;
  return (
    <DataView query={q} loading="در حال بررسی…" errorTitle="بررسی آمادگی انجام نشد">
      {(e) => {
        const ready = e.eligible && e.not_checked.length === 0;
        return (
          <div data-testid="eligibility">
            <p>
              <StatusChip tone={ready ? "success" : "warning"} label={ready ? "قابل ارسال" : "هنوز قابل ارسال نیست"} testId="eligibility-verdict" />{" "}
              <span className="muted">بررسی در {formatJalaliDateTime(e.checked_at)}؛ سرور هنگام برداشت و خروج دوباره بررسی می‌کند.</span>
            </p>
            {e.findings.length > 0 ? <ul className="plain-list" data-testid="findings">{e.findings.map((f, i) => <li key={`${f.shipment_line_id}:${f.reason}:${String(i)}`} data-code={f.reason}>سریال <Num value={serialOf(f.shipment_line_id)} />: {reasonText(f.reason)}</li>)}</ul> : null}
            {e.warnings.length > 0 ? <ul className="plain-list" data-testid="eligibility-warnings">{e.warnings.map((w) => <li key={`${w.shipment_line_id}:${w.warning}`} data-code={w.warning}>سریال <Num value={serialOf(w.shipment_line_id)} />: {warningText(w.warning)}</li>)}</ul> : null}
            <ul className="p9conds" aria-label="شرط‌های خروج" data-testid="conditions">{Object.keys(CONDITIONS).map((c) => <li key={c} data-code={c} data-state={conditionState(e, c)}>{conditionLabel(c)}: <strong>{CONDITION_TEXT[conditionState(e, c)]}</strong></li>)}</ul>
          </div>
        );
      }}
    </DataView>
  );
}

// ------------------------------------------------------------------------------------------- shipment
export type Commands = Record<"plan" | "edit" | "document" | "match" | "step" | "pick" | "depart" | "receipt" | "correct" | "returns", Command9>;

type Work = "edit" | "document" | "match" | "reopen" | "cancel" | "pick" | "depart" | "receipt" | "correct" | "reconcile" | "return";
const NOBODY = " این مجوز تا تصمیم DEC-019 به هیچ نقشی داده نمی‌شود.";
/** What each state offers, main action first. Only a proposal to the server, which decides again. */
function workOf(s: Shipment): readonly Work[] {
  switch (s.state) {
    case "DRAFT": return ["match", "document", "edit", "cancel"];
    case "DOCUMENT_MATCHED": return ["pick", "reopen", "cancel"];
    case "PICKED": return ["depart", "reopen", "cancel"];
    case "DISPATCHED": return s.delivery ? ["receipt", "correct", "return"] : ["receipt", "return"];
    case "CUSTOMER_RECEIVED": return ["reconcile", "correct", "return"];
    case "RETURN_PENDING": return s.delivery ? ["receipt", "reconcile", "correct", "return"] : ["receipt", "reconcile", "return"];
    case "RECONCILED": return ["return"];
    case "CANCELLED": return [];
  }
}
const WORK: Readonly<Record<Work, { label: string; perm: string; why: string }>> = {
  match: { label: "تطبیق با حواله", perm: PERM9.matchDocument, why: "مجوز تطبیق حواله (انبار) می‌خواهد." },
  document: { label: "ثبت حواله فروش", perm: PERM9.documentEnter, why: "مجوز ثبت حواله (بازرگانی) می‌خواهد." },
  edit: { label: "ویرایش پیش‌نویس", perm: PERM9.shipmentPlan, why: "مجوز برنامه ارسال می‌خواهد." },
  cancel: { label: "لغو ارسال", perm: PERM9.shipmentPlan, why: "مجوز برنامه ارسال می‌خواهد." },
  reopen: { label: "بازگشت به پیش‌نویس", perm: PERM9.shipmentPlan, why: "مجوز برنامه ارسال می‌خواهد." },
  pick: { label: "برداشت از انبار", perm: PERM9.pick, why: `مجوز برداشت (انبار) می‌خواهد.${NOBODY}` },
  depart: { label: "ثبت خروج", perm: PERM9.dispatch, why: `مجوز ثبت خروج (انبار) می‌خواهد.${NOBODY}` },
  receipt: { label: "ثبت تحویل مشتری", perm: PERM9.confirm, why: "مجوز ثبت تحویل مشتری می‌خواهد." },
  correct: { label: "اصلاح نتیجه تحویل", perm: PERM9.correct, why: "مجوز اصلاح تحویل (مدیر انبار) می‌خواهد." },
  reconcile: { label: "تسویه ارسال", perm: PERM9.reconcile, why: "مجوز تسویه (مدیر انبار) می‌خواهد." },
  return: { label: "ثبت برگشت", perm: PERM9.returnAuthorize, why: "مجوز ثبت برگشت (بازرگانی) می‌خواهد." },
};

/** What happened after the departure: time, delay, newest delivery result. */
function DepartureFacts({ s }: { s: Shipment }) {
  if (!s.dispatched_at) return null;
  return (
    <>
      <div><dt>زمان خروج</dt><dd data-testid="shipment-left">{formatJalaliDateTime(s.dispatched_at)}</dd></div>
      {s.late_entry_reason ? <div><dt>دلیل ثبت دیرتر</dt><dd data-testid="shipment-late">{s.late_entry_reason}</dd></div> : null}
      <div><dt>تحویل مشتری</dt><dd data-testid="shipment-delivery">{s.delivery ? `${formatJalaliDate(s.delivery.received_on)}${s.delivery.corrected ? " (اصلاح‌شده)" : ""}${s.delivery.document_revision_id ? " · مدرک دارد" : " · بدون مدرک"}` : "هنوز ثبت نشده است"}</dd></div>
      {s.delivery?.receiver_name_masked ? <div><dt>گیرنده</dt><dd data-testid="shipment-receiver">{s.delivery.receiver_name_masked}</dd></div> : null}
    </>
  );
}

export function ShipmentDialog({ id, commands, onClose, onHistory }: { id: string; commands: Commands; onClose: () => void; onHistory: (serial: string) => void }) {
  const { can } = useAuth();
  const q = useShipment(id);
  const s = q.data;
  const docs = useDocumentsOf(s?.lines.map((l) => l.serial_id) ?? []);
  const wrong = useWrongEntries(s);
  const [open, setOpen] = useState<Work | null>(null);
  const [back, setBack] = useState<string | null>(null);
  const [warned, setWarned] = useState<string[]>([]);
  const close = () => { setOpen(null); };
  const reset = () => { for (const c of Object.values(commands)) c.reset(); };
  const numberOf = (line: string | null): ReactNode => {
    if (!line) return "وصل نیست";
    const d = docs.data?.find((x) => x.lines.some((l) => l.document_line_id === line));
    return d ? <Num value={documentNo(d)} /> : docs.isPending ? "…" : "وصل است (شماره دریافت نشد)";
  };
  const step = (what: "reopen-draft" | "cancel", reason: string) =>
    commands.step.send({ method: "POST", path: `/dispatch/shipments/${id}/${what}`, body: { reason } }, g9.shipment, s?.row_version ?? 0).then((r) => r !== undefined);
  const reconcile = () => {
    void commands.step.send({ method: "POST", path: `/dispatch/shipments/${id}/reconcile`, body: {} }, g9.shipment, s?.row_version ?? 0).then((r) => { if (r) close(); });
  };
  return (
    <>
      <Dialog title={s ? `ارسال ${s.shipment_no}` : "ارسال"} onClose={onClose} testId="shipment-dialog">
        <div className="p9wide">
          <Replayed commands={commands} />
          {q.isError && q.error instanceof ApiError && q.error.status === 404 ? <p className="state state--empty" data-testid="shipment-missing">این ارسال پیدا نشد یا در دسترس شما نیست.</p> : (
            <DataView query={q} loading="در حال دریافت ارسال…" errorTitle="ارسال دریافت نشد">
              {(x) => (
                <>
                  <dl className="meta meta--rows">
                    <div><dt>وضعیت</dt><dd><StatusChip {...(isPlan(x) && documentStopped(x) ? DOCUMENT_STOPPED : toneLabel(SHIPMENT_STATE, x.state))} testId="shipment-state" /></dd></div>
                    <div><dt>مشتری</dt><dd><CustomerRef id={x.customer_id} /></dd></div>
                    <div><dt>تاریخ برنامه</dt><dd data-testid="shipment-date">{x.planned_date ? formatJalaliDate(x.planned_date) : "ثبت نشده"}</dd></div>
                    <DepartureFacts s={x} />
                  </dl>
                  {warned.map((w) => <p key={w} className="notice notice--warning" role="status" data-code={w} data-testid="departure-warning">{warningText(w)}</p>)}
                  {isPlan(x) ? <HiddenNote rows={x.lines.flatMap((l) => l.picks)} /> : null}
                  <TableWrap>
                    <table className="p3table p9cards" data-testid="shipment-lines">
                      <thead><tr><th scope="col">ردیف</th><th scope="col">سریال</th><th scope="col">مقدار</th><th scope="col">حواله</th><th scope="col">گرید واقعی</th>{hasLeft(x) ? <><th scope="col">تحویل</th><th scope="col">پذیرفته‌نشده</th><th scope="col">گم‌شده</th></> : <th scope="col">برداشت</th>}</tr></thead>
                      <tbody>
                        {x.lines.map((l) => (
                          <tr key={l.shipment_line_id} data-testid="shipment-line">
                            <td data-label="ردیف">{toFaDigits(l.line_no)}</td>
                            <td data-label="سریال"><button type="button" className="linkbtn" aria-label={`تاریخچه سریال ${l.serial_number}`} onClick={() => { onHistory(l.serial_id); }} data-testid="line-history"><Num value={l.serial_number} /></button></td>
                            <td data-label="مقدار">{toFaDigits(l.qty)}</td>
                            <td data-label="حواله">{numberOf(l.document_line_id)}{documentStopped(x) && l.document_state ? <small> ({DOCUMENT_STATE[l.document_state].label})</small> : null}</td>
                            <td data-label="گرید واقعی">{l.actual_grades.length > 0 ? <bdi dir="ltr">{l.actual_grades.join("، ")}</bdi> : "تا برداشت معلوم نیست"}</td>
                            {hasLeft(x) ? (
                              <>
                                <td data-label="تحویل" data-testid="line-received">{toFaDigits(l.received_qty)}</td>
                                <td data-label="پذیرفته‌نشده" data-testid="line-refused">{toFaDigits(l.refused_qty)}{wrong.of(l) > 0 ? <small> ({toFaDigits(wrong.of(l))} خروج اشتباه)</small> : wrong.unknown && l.refused_qty > 0 ? <small> (شاید با خروج اشتباه)</small> : null}</td>
                                <td data-label="گم‌شده" data-testid="line-lost">{toFaDigits(l.lost_qty)}</td>
                              </>
                            ) : <td data-label="برداشت" data-testid="line-picks">{l.picks.length === 0 ? "برداشت نشده" : l.picks.map((p, i) => <span key={`${p.qc_release_id}:${p.location_id}`}>{i > 0 ? "، " : ""}<Qty value={p.qty} /> از <PlaceRef id={p.location_id} /></span>)}</td>}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </TableWrap>
                  {isPlan(x) && documentStopped(x) ? <p className="notice notice--warning" data-testid="shipment-stopped">حواله این ارسال بعد از تطبیق متوقف شده است و این ارسال نباید خارج شود. ارسال را به پیش‌نویس برگردانید و بعد از رفع اختلاف حواله دوباره تطبیق دهید.</p> : null}
                  {workOf(x).length > 0 ? (
                    <div className="actions6" role="group" aria-label="اقدام‌های این ارسال" data-testid="shipment-actions">
                      {workOf(x).map((w, i) => (can(WORK[w].perm) ? (
                        <button key={w} type="button" className={w === "cancel" ? "btn btn--danger-outline" : i === 0 ? "btn btn--primary" : "btn btn--outline"} onClick={() => { reset(); setOpen(w); }} data-testid={`shipment-${w}`}>{WORK[w].label}</button>
                      ) : <DisabledAction key={w} label={WORK[w].label} reason={WORK[w].why} testId={`shipment-${w}-denied`} />))}
                    </div>
                  ) : null}
                  {x.state === "CANCELLED" ? <p className="notice notice--info">این ارسال لغو شده و دیگر تغییر نمی‌کند؛ مقدار آن دوباره قابل برنامه‌ریزی است.</p> : null}
                  {hasLeft(x) ? <ReturnsOfShipment shipment={x} onOpen={(r) => { reset(); setBack(r); }} /> : null}
                  {isPlan(x) ? <><h3 className="dialog__sub">بررسی آمادگی ارسال</h3><EligibilityReport shipment={x} /></> : null}
                </>
              )}
            </DataView>
          )}
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose} data-testid="shipment-close">بستن</button></div>
        </div>
      </Dialog>
      {s && open === "edit" ? <EditPlanDialog shipment={s} command={commands.edit} onClose={close} /> : null}
      {s && open === "document" ? <DocumentDialog shipment={s} command={commands.document} onClose={close} /> : null}
      {s && open === "match" ? <MatchDialog shipment={s} command={commands.match} onClose={close} /> : null}
      {s && open === "reopen" ? <ReasonDialog title={`بازگشت ${s.shipment_no} به پیش‌نویس`} description="برداشت و پیوند حواله برداشته می‌شود؛ کالا در انبار آزاد می‌شود و مقدار به حواله برمی‌گردد." submitLabel="بازگشت به پیش‌نویس" action={commands.step} onSubmit={(r) => step("reopen-draft", r)} onClose={close} testId="reopen-dialog" /> : null}
      {s && open === "cancel" ? <ReasonDialog title={`لغو ${s.shipment_no}`} description="لغو برگشت ندارد. مقدارها دوباره قابل برنامه‌ریزی و حواله قابل استفاده می‌شود." submitLabel="لغو ارسال" danger action={commands.step} onSubmit={(r) => step("cancel", r)} onClose={close} testId="cancel-dialog" /> : null}
      {s && open === "pick" ? <PickDialog shipment={s} command={commands.pick} onClose={close} /> : null}
      {s && open === "depart" ? <DepartDialog shipment={s} command={commands.depart} onClose={close} onDone={(w) => { setWarned(w); close(); }} /> : null}
      {s && (open === "receipt" || open === "correct") ? <CustomerReceiptDialog key={open} shipment={s} correcting={open === "correct"} command={commands[open]} onClose={close} /> : null}
      {s && open === "return" ? <ReturnRequestDialog shipment={s} command={commands.returns} onClose={close} /> : null}
      {s && open === "reconcile" ? (
        <Dialog title={`تسویه ${s.shipment_no}`} onClose={close} testId="reconcile-dialog">
          <p className="lead">تسویه یعنی برای همه کالاهای این ارسال پاسخ ثبت شده و برگشت بازی نمانده است. بعد از آن نتیجه تحویل اصلاح نمی‌شود. این کار تأیید دومرحله‌ای می‌خواهد.</p>
          <Failure error={commands.step.error} />
          <div className="form__actions">
            <button type="button" className="btn btn--primary" disabled={commands.step.pending} onClick={reconcile} data-testid="reconcile-submit">{commands.step.pending ? "در حال ارسال…" : "تسویه شود"}</button>
            <button type="button" className="btn btn--secondary" onClick={close}>انصراف</button>
          </div>
        </Dialog>
      ) : null}
      {back ? <ReturnDialog id={back} command={commands.returns} onClose={() => { setBack(null); }} /> : null}
    </>
  );
}

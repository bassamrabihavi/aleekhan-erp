// Dialogs of page 27 (09.5 part A): the lines of a plan or a sales issue from the open commitments, create / change a DRAFT,
// enter a Rahkaran sales issue (حواله) with its warnings, match, back to draft / cancel, the eligibility check, and the
// finished-goods locations. The server decides every rule; what is shown here only explains it before the click.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode, type SyntheticEvent } from "react";

import { ApiError } from "../api/client";
import { documentStopped, g9, get9, isDocumentConflict, K9, PERM9, type FgLocation, type OpenCommitment, type SalesDocument, type Shipment } from "../api/phase09";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { CustomerName, DisabledAction, JalaliDateField, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { CONFLICT_TITLE9, DOCUMENT_STATE, DOCUMENT_STOPPED, DOCUMENT_WARNING, LATER9, LOCATION_KIND9, NOT_AVAILABLE, NOT_AVAILABLE_WHY, notChecked, REASON9_HERE, REPLAYED9, reasonText, SHIPMENT_STATE, wholeNumber } from "../lib/labels09";
import { documentNo } from "../lib/p9pickers";
import { useCustomerNames } from "../lib/queries02";
import { usePaging } from "../lib/queries06";
import { useDocumentsOf, useEligibility, useShipment, type Command9 } from "../lib/queries09";
import { P6Pager } from "./phase06Shared";

export function Failure({ error }: { error: unknown }) {
  return <ActionError error={error} reasons={REASON9_HERE} title={isDocumentConflict(error) ? CONFLICT_TITLE9 : undefined} />;
}

/** After a lost answer the server may give the stored result of the first attempt: said, so that nobody reads it as new. */
export function Replayed({ commands }: { commands: Commands }) {
  if (!Object.values(commands).some((c: Command9) => c.replayed)) return null;
  return <p className="notice notice--warning" role="status" data-testid="replayed">{REPLAYED9}</p>;
}

/** «هنوز در دسترس نیست» for the values that the API itself names, never a 0. */
export function NotAvailable({ names, testId }: { names: readonly string[]; testId: string }) {
  if (names.length === 0) return null;
  return (
    <p className="p9note" role="note" data-testid={testId}>
      <strong>هنوز در دسترس نیست:</strong> {names.map((n) => NOT_AVAILABLE[n] ?? n).join("، ")}. {NOT_AVAILABLE_WHY}
    </p>
  );
}

export function CustomerRef({ id }: { id: string }) {
  return <CustomerName id={id} names={useCustomerNames()} />;
}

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
            <NotAvailable names={d.items[0]?.not_available ?? []} testId="commitments-not-available" />
            <TableWrap>
              <table className="p3table p9cards" data-testid="commitments">
                <thead><tr><th scope="col">سریال</th><th scope="col">مشتری</th><th scope="col">مقدار سفارش</th><th scope="col">برنامه‌شده</th><th scope="col">گرید سفارش</th><th scope="col">موعد درخواستی</th><th scope="col">عملیات</th></tr></thead>
                <tbody>
                  {d.items.map((c) => {
                    const used = lines.some((l) => l.serial_id === c.serial_id);
                    return (
                      <tr key={c.order_line_id} data-testid="commitment">
                        <td data-label="سریال"><Num value={c.serial_number} /></td>
                        <td data-label="مشتری"><CustomerRef id={c.customer_id} /></td>
                        <td data-label="مقدار سفارش">{toFaDigits(c.ordered_qty)}</td>
                        <td data-label="برنامه‌شده">{toFaDigits(c.planned_qty)}</td>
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

/** A Jalali field shows its own error and reports null; a form with such a field is not sent. */
function hasInvalidField(form: HTMLFormElement): boolean {
  const bad = form.querySelector<HTMLElement>('[aria-invalid="true"]');
  bad?.focus();
  return bad !== null;
}

function Buttons({ submit, disabled, pending, onClose, testId }: { submit: string; disabled: boolean; pending: boolean; onClose: () => void; testId: string }) {
  return (
    <div className="form__actions">
      <button type="submit" className="btn btn--primary" disabled={disabled || pending} data-testid={testId}>{pending ? "در حال ارسال…" : submit}</button>
      <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
    </div>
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
        <Failure error={command.error} />
        <Buttons submit="ثبت تطبیق" disabled={pairs.some((p) => p.document_line_id === "")} pending={command.pending} onClose={onClose} testId="match-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- eligibility
export function EligibilityReport({ shipment }: { shipment: Shipment }) {
  const q = useEligibility(shipment.shipment_id);
  const line = (id: string) => shipment.lines.find((l) => l.shipment_line_id === id);
  return (
    <DataView query={q} loading="در حال بررسی…" errorTitle="بررسی آمادگی انجام نشد">
      {(e) => (
        <div data-testid="eligibility">
          <p>
            <StatusChip tone={e.eligible && e.not_checked.length === 0 ? "success" : "warning"} label={e.eligible && e.not_checked.length === 0 ? "قابل ارسال" : "قابل ارسال اعلام نمی‌شود"} testId="eligibility-verdict" />{" "}
            <span className="muted">بررسی در {formatJalaliDateTime(e.checked_at)}</span>
          </p>
          <h4 className="dialog__sub">یافته‌ها در سفارش، سریال و حواله</h4>
          {e.findings.length === 0 ? <p className="field__hint" data-testid="findings-none">در آنچه بررسی شد مانعی نیست. این به معنی «قابل ارسال» نیست.</p> : (
            <ul className="plain-list" data-testid="findings">{e.findings.map((f, i) => <li key={`${f.shipment_line_id}:${f.reason}:${String(i)}`} data-code={f.reason}>سریال <Num value={line(f.shipment_line_id)?.serial_number} />: {reasonText(f.reason)}</li>)}</ul>
          )}
          {e.not_checked.length > 0 ? (
            <>
              <h4 className="dialog__sub">بررسی نشده — هنوز در دسترس نیست</h4>
              <ul className="plain-list" data-testid="not-checked">{e.not_checked.map((c) => <li key={c} data-code={c}><strong>{notChecked(c).label}:</strong> {notChecked(c).why}</li>)}</ul>
            </>
          ) : null}
        </div>
      )}
    </DataView>
  );
}

// ------------------------------------------------------------------------------------------- shipment
export interface Commands { plan: Command9; edit: Command9; document: Command9; match: Command9; step: Command9; location: Command9 }

const LATER_ACTIONS: readonly (readonly [string, string])[] = [
  ["برداشت", LATER9.pick],
  ["ثبت خروج", LATER9.dispatch],
  ["تحویل مشتری", LATER9.receipt],
  ["برگشت", LATER9.returns],
  ["بستن سریال", LATER9.closeout],
];

export function ShipmentDialog({ id, commands, onClose }: { id: string; commands: Commands; onClose: () => void }) {
  const { can } = useAuth();
  const q = useShipment(id);
  const s = q.data;
  const docs = useDocumentsOf(s?.lines.map((l) => l.serial_id) ?? []);
  const [open, setOpen] = useState<"edit" | "document" | "match" | "reopen" | "cancel" | null>(null);
  const close = () => { setOpen(null); };
  const start = (what: Exclude<typeof open, null>) => {
    for (const c of Object.values(commands) as Command9[]) c.reset();
    setOpen(what);
  };
  const numberOf = (line: string | null): ReactNode => {
    if (!line) return "وصل نیست";
    const d = docs.data?.find((x) => x.lines.some((l) => l.document_line_id === line));
    return d ? <Num value={documentNo(d)} /> : docs.isPending ? "…" : "وصل است (شماره دریافت نشد)";
  };
  const action = (label: string, perm: string, what: Exclude<typeof open, null>, who: string, primary = false) =>
    can(perm) ? (
      <button type="button" className={primary ? "btn btn--primary" : what === "cancel" ? "btn btn--danger-outline" : "btn btn--outline"} onClick={() => { start(what); }} data-testid={`shipment-${what}`}>{label}</button>
    ) : <DisabledAction label={label} reason={`این کار مجوز ${who} می‌خواهد.`} testId={`shipment-${what}-denied`} />;
  const step = (what: "reopen-draft" | "cancel", reason: string) =>
    commands.step.send({ method: "POST", path: `/dispatch/shipments/${id}/${what}`, body: { reason } }, g9.shipment, s?.row_version ?? 0).then((r) => r !== undefined);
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
                    <div><dt>وضعیت</dt><dd><StatusChip {...(documentStopped(x) ? DOCUMENT_STOPPED : toneLabel(SHIPMENT_STATE, x.state))} testId="shipment-state" /></dd></div>
                    <div><dt>مشتری</dt><dd><CustomerRef id={x.customer_id} /></dd></div>
                    <div><dt>تاریخ برنامه</dt><dd data-testid="shipment-date">{x.planned_date ? formatJalaliDate(x.planned_date) : "ثبت نشده"}</dd></div>
                  </dl>
                  <TableWrap>
                    <table className="p3table p9cards" data-testid="shipment-lines">
                      <thead><tr><th scope="col">ردیف</th><th scope="col">سریال</th><th scope="col">مقدار</th><th scope="col">حواله</th></tr></thead>
                      <tbody>
                        {x.lines.map((l) => (
                          <tr key={l.shipment_line_id} data-testid="shipment-line">
                            <td data-label="ردیف">{toFaDigits(l.line_no)}</td>
                            <td data-label="سریال"><Num value={l.serial_number} /></td>
                            <td data-label="مقدار">{toFaDigits(l.qty)}</td>
                            <td data-label="حواله">{numberOf(l.document_line_id)}{documentStopped(x) && l.document_state ? <small> ({DOCUMENT_STATE[l.document_state].label})</small> : null}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </TableWrap>
                  <NotAvailable names={x.lines[0]?.not_available ?? []} testId="lines-not-available" />
                  {documentStopped(x) ? <p className="notice notice--warning" data-testid="shipment-stopped">حواله این ارسال بعد از تطبیق متوقف شده است و این ارسال نباید انجام شود. ارسال را به پیش‌نویس برگردانید، حواله را در فهرست حواله‌ها لغو کنید و حواله درست را ثبت و تطبیق کنید.</p> : null}
                  {x.state === "DRAFT" ? (
                    <div className="actions6" role="group" aria-label="اقدام‌های پیش‌نویس">
                      {action("تطبیق حواله", PERM9.matchDocument, "match", "تطبیق حواله (کارشناس انبار)", true)}
                      {action("ثبت حواله", PERM9.documentEnter, "document", "ثبت حواله (بازرگانی)")}
                      {action("ویرایش پیش‌نویس", PERM9.shipmentPlan, "edit", "برنامه ارسال")}
                      {action("لغو ارسال", PERM9.shipmentPlan, "cancel", "برنامه ارسال")}
                    </div>
                  ) : null}
                  {x.state === "DOCUMENT_MATCHED" ? (
                    <div className="actions6" role="group" aria-label="اقدام‌های ارسال تطبیق‌شده">
                      {action("بازگشت به پیش‌نویس", PERM9.shipmentPlan, "reopen", "برنامه ارسال")}
                      {action("لغو ارسال", PERM9.shipmentPlan, "cancel", "برنامه ارسال")}
                    </div>
                  ) : null}
                  {x.state === "CANCELLED" ? <p className="notice notice--info">این ارسال لغو شده و دیگر تغییر نمی‌کند؛ مقدار آن دوباره قابل برنامه‌ریزی است.</p> : (
                    <>
                      <div className="actions6" role="group" aria-label="در دست ساخت">
                        <span className="p9later">در دست ساخت:</span>
                        {LATER_ACTIONS.map(([label, why]) => <DisabledAction key={label} label={label} reason={why} />)}
                      </div>
                      <h3 className="dialog__sub">بررسی آمادگی ارسال</h3>
                      <EligibilityReport shipment={x} />
                    </>
                  )}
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
      {s && open === "reopen" ? <ReasonDialog title={`بازگشت ${s.shipment_no} به پیش‌نویس`} description="پیوند حواله برداشته می‌شود و مقدار آن به حواله برمی‌گردد." submitLabel="بازگشت به پیش‌نویس" action={commands.step} onSubmit={(r) => step("reopen-draft", r)} onClose={close} testId="reopen-dialog" /> : null}
      {s && open === "cancel" ? <ReasonDialog title={`لغو ${s.shipment_no}`} description="لغو برگشت ندارد. مقدارها دوباره قابل برنامه‌ریزی و حواله قابل استفاده می‌شود." submitLabel="لغو ارسال" danger action={commands.step} onSubmit={(r) => step("cancel", r)} onClose={close} testId="cancel-dialog" /> : null}
    </>
  );
}

/** What this page cannot know yet, in one place («کنترل داده‌ها» of the mockup). */
export function DataControlDialog({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="کنترل داده‌ها" onClose={onClose} testId="data-control-dialog">
      <p className="lead">برنامه ارسال، حواله و محل‌ها از همین سامانه خوانده می‌شوند. این موارد هنوز در دسترس نیستند و به‌جای آن‌ها صفر یا «بدون مشکل» نشان داده نمی‌شود:</p>
      <ul className="plain-list">{Object.values(LATER9).map((t) => <li key={t}>{t}</li>)}</ul>
      <ul className="plain-list">{["QC_RELEASE", "GRADE", "STOCK", "LOCATION", "NET_SHIPPED", "RAHKARAN_RECEIPT"].map((c) => <li key={c}><strong>{notChecked(c).label}:</strong> {notChecked(c).why}</li>)}</ul>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- locations
export function LocationDialog({ location, command, onClose }: { location: FgLocation | null; command: Command9; onClose: () => void }) {
  const [code, setCode] = useState("");
  const [name, setName] = useState(location?.name_fa ?? "");
  const [kind, setKind] = useState<FgLocation["kind"]>("STORAGE");
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    const sent = location
      ? command.send({ method: "PATCH", path: `/fg/locations/${location.location_id}`, body: { name_fa: name.trim() } }, g9.location, location.row_version)
      : command.send({ method: "POST", path: "/fg/locations", body: { code: code.trim(), name_fa: name.trim(), kind } }, g9.location);
    void sent.then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={location ? `تغییر نام محل ${location.code}` : "محل جدید محصول نهایی"} onClose={onClose} testId="location-dialog">
      <form className="form" onSubmit={submit}>
        {location ? <p className="lead">کد و نوع محل تغییر نمی‌کند. نام فعلی: {location.name_fa}</p> : (
          <>
            <Field label="کد" hint="کد با حروف بزرگ ذخیره می‌شود و بعداً تغییر نمی‌کند.">{(id, hint) => <input id={id} aria-describedby={hint} className="input" dir="ltr" maxLength={32} value={code} onChange={(e) => { setCode(e.target.value); }} data-testid="location-code" />}</Field>
            <Field label="نوع">{(id) => <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value as FgLocation["kind"]); }} data-testid="location-kind">{Object.entries(LOCATION_KIND9).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
          </>
        )}
        <Field label="نام">{(id) => <input id={id} className="input" maxLength={100} value={name} onChange={(e) => { setName(e.target.value); }} data-testid="location-name" />}</Field>
        <Failure error={command.error} />
        <Buttons submit="ثبت" disabled={name.trim() === "" || (location ? name.trim() === location.name_fa : code.trim() === "")} pending={command.pending} onClose={onClose} testId="location-submit" />
      </form>
    </Dialog>
  );
}

export function RetireDialog({ location, command, onClose }: { location: FgLocation; command: Command9; onClose: () => void }) {
  return (
    <Dialog title={`بازنشسته کردن محل ${location.code}`} onClose={onClose} testId="retire-dialog">
      <p className="lead">محل بازنشسته دیگر فعال نمی‌شود و نام آن هم تغییر نمی‌کند.</p>
      <Failure error={command.error} />
      <div className="form__actions">
        <button type="button" className="btn btn--danger" disabled={command.pending} onClick={() => { void command.send({ method: "PATCH", path: `/fg/locations/${location.location_id}`, body: { status: "RETIRED" } }, g9.location, location.row_version).then((r) => { if (r) onClose(); }); }} data-testid="retire-submit">بازنشسته شود</button>
        <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
      </div>
    </Dialog>
  );
}

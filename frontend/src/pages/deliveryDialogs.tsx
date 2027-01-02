// Dialogs of page 27 from the goods on: pick, departure with the real time, what the customer got (totals so far) and its
// correction, returns (request, count into quarantine, close with the parts that QC decided) and the history of a serial.
import { useId, useState, type SyntheticEvent } from "react";

import { g9, isPlan, onTheWay, outcomeUnknown, PERM9, type DecidedPart, type DispatchReturn, type FgStockRow, type ReturnOutcome, type Shipment, type ShipmentLine, type Shown } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, JalaliDateField, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { localInputToUtc, tehranIsoDate } from "../lib/labels05";
import { CLOSE_CAUSE, DISPOSITION, reasonText, RETURN_ORIGIN, returnReason, returnState, wholeNumber } from "../lib/labels09";
import { clockTime, hasInvalidField, proofDocuments, proofRevisions } from "../lib/p9pickers";
import { serverNow, useCloseout, useEligibility, useReturn, useReturnsOf, useStockOf, useWrongEntries, type Command9 } from "../lib/queries09";
import { Buttons, Failure, HiddenNote, PlaceRef, PlaceSelect, Qty, QtyInput, Replayed } from "./p9Shared";

const sum = (values: readonly (number | null)[]): number => values.reduce<number>((a, b) => a + (b ?? 0), 0);

// ------------------------------------------------------------------------------------------- pick
const placeKey = (l: ShipmentLine, r: FgStockRow): string => `${l.shipment_line_id}:${r.qc_release_id ?? ""}:${r.location_id}`;

/** A first proposal from what is free now, line by line in the order of the list; the user may change every number. */
function proposal(lines: readonly ShipmentLine[], rows: readonly FgStockRow[]): Record<string, number> {
  const free = new Map(rows.map((r) => [r, r.dispatchable_qty ?? 0])); // hidden while he counts the place: he types it himself
  const out: Record<string, number> = {};
  for (const l of lines) {
    let need = l.qty;
    for (const r of rows.filter((x) => x.serial_id === l.serial_id)) {
      const n = Math.min(need, free.get(r) ?? 0);
      out[placeKey(l, r)] = n;
      free.set(r, (free.get(r) ?? 0) - n);
      need -= n;
    }
  }
  return out;
}

export function PickDialog({ shipment, command, onClose }: { shipment: Shipment; command: Command9; onClose: () => void }) {
  const { can } = useAuth();
  const stock = useStockOf(shipment.lines.map((l) => l.serial_id));
  const [typed, setTyped] = useState<Record<string, string>>({});
  const rows = (stock.data ?? []).filter((r) => r.qc_release_id !== null);
  const first = proposal(shipment.lines, rows);
  const text = (k: string) => typed[k] ?? (first[k] ? String(first[k]) : "");
  const lines = shipment.lines.map((l) => {
    const picks = rows.filter((r) => r.serial_id === l.serial_id).map((r) => ({ r, k: placeKey(l, r), text: text(placeKey(l, r)) }));
    return { l, picks, total: sum(picks.map((p) => wholeNumber(p.text, 0))), bad: picks.some((p) => p.text !== "" && wholeNumber(p.text, 0) === null) };
  });
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    const body = { lines: lines.map(({ l, picks }) => ({ shipment_line_id: l.shipment_line_id, picks: picks.filter((p) => (wholeNumber(p.text, 0) ?? 0) > 0).map((p) => ({ qc_release_id: p.r.qc_release_id, location_id: p.r.location_id, qty: wholeNumber(p.text) })) })) };
    void command.send({ method: "POST", path: `/dispatch/shipments/${shipment.shipment_id}/pick`, body }, g9.shipment, shipment.row_version).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={`برداشت برای ${shipment.shipment_no}`} onClose={onClose} testId="pick-dialog">
      <form className="form p9wide" onSubmit={submit}>
        <p className="lead">بنویسید از هر محل چند عدد برداشته می‌شود. جمع هر ردیف باید دقیقاً برابر مقدار همان ردیف باشد. کالا با برداشت کنار گذاشته می‌شود و با «ثبت خروج» از موجودی کم می‌شود.</p>
        {can(PERM9.stockRead) ? (
          <DataView query={stock} loading="در حال دریافت موجودی…" errorTitle="موجودی دریافت نشد">
            {() => <><HiddenNote rows={rows} />{lines.map(({ l, picks, total, bad }) => (
              <section key={l.shipment_line_id} aria-label={`ردیف ${toFaDigits(l.line_no)}`} data-testid="pick-line">
                <h3 className="dialog__sub">ردیف {toFaDigits(l.line_no)} · سریال <Num value={l.serial_number} /> · <span data-testid="pick-total" data-ok={!bad && total === l.qty}>{toFaDigits(total)} از {toFaDigits(l.qty)}</span></h3>
                {picks.length === 0 ? <p className="field__hint" data-testid="pick-none">از این سریال کالایی در انبار نیست؛ اول رسید محصول ثبت شود.</p> : (
                  <ul className="p9lines">
                    {picks.map(({ r, k, text: value }) => (
                      <li key={k} className="p9lines__item" data-testid="pick-place">
                        <span className="p9lines__serial">محل <PlaceRef id={r.location_id} /> · گرید <bdi dir="ltr">{r.actual_grade ?? "—"}</bdi> · آماده <Qty value={r.dispatchable_qty} />{r.blocked_reasons.length > 0 ? <small> ({r.blocked_reasons.map(reasonText).join(" ")})</small> : null}</span>
                        <span className="p9lines__field"><span aria-hidden="true">برداشت</span> <QtyInput low={0} label={`برداشت سریال ${l.serial_number}`} value={value} onChange={(v) => { setTyped({ ...typed, [k]: v }); }} testId="pick-qty" /></span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}</>}
          </DataView>
        ) : <p className="notice notice--warning" data-testid="pick-no-stock">برای انتخاب محل، مجوز خواندن انبار محصول هم لازم است.</p>}
        <Failure error={command.error} />
        <Buttons submit="ثبت برداشت" disabled={!stock.isSuccess || lines.some((x) => x.bad || x.total !== x.l.qty)} pending={command.pending} onClose={onClose} testId="pick-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- departure
export function DepartDialog({ shipment, command, onClose, onDone }: { shipment: Shipment; command: Command9; onClose: () => void; onDone: (warnings: string[]) => void }) {
  const clock = useEligibility(shipment.shipment_id);
  const [now, setNow] = useState(true);
  const [date, setDate] = useState<string | null>(null);
  const [time, setTime] = useState("");
  const [late, setLate] = useState("");
  const clockId = useId();
  /** «همین حالا» of an attempt without an answer: the retry has to repeat exactly that moment. */
  const [sent, setSent] = useState<string | null>(null);
  const hhmm = clockTime(time);
  const chosen = !now && date && hhmm ? localInputToUtc(`${date}T${hhmm}`) : null;
  const server = serverNow(clock);
  const repeat = command.error !== null && outcomeUnknown(command.error);
  const nowOk = server !== null || (repeat && sent !== null);
  // without the day of the server the reason is offered and not demanded: the server asks for it when it needs one
  const otherDay = !now && date !== null && (server === null || date !== tehranIsoDate(server.getTime()));
  const why = late.trim();
  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (hasInvalidField(e.currentTarget)) return;
    const again = repeat ? sent : null;
    const left_at = now ? again ?? serverNow(clock)?.toISOString() ?? null : chosen;
    if (left_at === null) return;
    if (now) setSent(left_at);
    const body = { left_at, ...(otherDay && why ? { late_entry_reason: why } : {}) };
    void command.send({ method: "POST", path: `/dispatch/shipments/${shipment.shipment_id}/dispatch`, body }, g9.shipment, shipment.row_version).then((r) => { if (r) onDone(r.data.warnings ?? []); });
  };
  return (
    <Dialog title={`ثبت خروج ${shipment.shipment_no}`} onClose={onClose} testId="depart-dialog">
      <form className="form" onSubmit={submit} noValidate>
        <p className="lead">با ثبت خروج، {toFaDigits(sum(shipment.lines.map((l) => l.qty)))} عدد از موجودی انبار کم می‌شود. زمان واقعی خروج را ثبت کنید، نه زمان ورود اطلاعات را.</p>
        <fieldset className="p9choice">
          <legend>زمان خروج</legend>
          <label><input type="radio" name="when" checked={now} disabled={!nowOk} aria-describedby={nowOk ? undefined : clockId} onChange={() => { setNow(true); }} data-testid="depart-now" /> همین حالا</label>
          <label><input type="radio" name="when" checked={!now} onChange={() => { setNow(false); }} data-testid="depart-other" /> زمان دیگر</label>
        </fieldset>
        {nowOk ? null : (
          <div className="notice notice--info" role="status" id={clockId} data-testid="depart-clock">
            {clock.isFetching ? "در حال پرسیدن زمان از سرور…" : <>زمان سرور دریافت نشد، پس «همین حالا» ممکن نیست؛ ساعت این دستگاه جای آن را نمی‌گیرد. دوباره بپرسید یا «زمان دیگر» را خودتان بنویسید. <button type="button" className="btn btn--link btn--small" onClick={() => { void clock.refetch(); }} data-testid="depart-clock-retry">پرسیدن دوباره</button></>}
          </div>
        )}
        {now ? null : (
          <div className="p9pair">
            <JalaliDateField label="روز خروج" required value={null} onChange={setDate} testId="depart-date" />
            <Field label="ساعت خروج (تهران)" hint="مثلاً ۱۴:۳۰">{(id, hint) => <input id={id} aria-describedby={hint} className="input" dir="ltr" inputMode="text" maxLength={5} value={time} aria-invalid={time !== "" && hhmm === null} onChange={(e) => { setTime(e.target.value); }} data-testid="depart-time" />}</Field>
          </div>
        )}
        {otherDay ? <Field label="دلیل ثبت در روز دیگر" hint={server === null ? "روز سرور معلوم نیست؛ اگر خروج امروز نبوده است، دلیل را بنویسید." : "خروج امروز نبوده است؛ دلیل دیر ثبت شدن در سابقه می‌ماند."}>{(id, hint) => <textarea id={id} aria-describedby={hint} className="input" rows={2} maxLength={500} value={late} onChange={(e) => { setLate(e.target.value); }} data-testid="depart-late" />}</Field> : null}
        <Failure error={command.error} />
        <Buttons submit="ثبت خروج" disabled={(!isPlan(shipment) && !repeat) || (now ? !nowOk : chosen === null || (otherDay && why.length < 3 && (server !== null || why !== "")))} pending={command.pending} onClose={onClose} testId="depart-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- customer receipt
interface Totals { received: string; refused: string; lost: string }
const totalsOf = (s: Shipment): Record<string, Totals> => Object.fromEntries(s.lines.map((l) => [l.shipment_line_id, { received: String(l.received_qty), refused: String(l.refused_qty), lost: String(l.lost_qty) }]));
const KINDS = [["received", "تحویل گرفت"], ["refused", "نپذیرفت"], ["lost", "گم شد"]] as const;

function ProofPicker({ value, onChange }: { value: string; onChange: (revision: string) => void }) {
  const { can } = useAuth();
  const [doc, setDoc] = useState("");
  if (!can(PERM9.fileRead)) return <p className="field__hint">پیوست مدرک تحویل مجوز خواندن اسناد می‌خواهد.</p>;
  return (
    <div className="p9pair">
      <SearchPicker label="مدرک تحویل (اختیاری)" testId="proof-document" value={doc} onChange={(d) => { setDoc(d); onChange(""); }} queryKey={["p9-proof"]} fetchPage={proofDocuments} searchable={false} emptyLabel="بدون مدرک تازه" noneHint="سندی با حساسیت S2 یا بالاتر در دسترس شما نیست." />
      {doc ? <SearchPicker label="نسخه مدرک" testId="proof-revision" value={value} onChange={onChange} queryKey={["p9-proof", doc]} fetchPage={proofRevisions(doc)} searchable={false} emptyLabel="— انتخاب نسخه —" /> : null}
    </div>
  );
}

/** The first result, a later one, or a correction. The numbers are always the totals of the line so far, so a second entry
 * never adds to the first. Works on the version that the user opened. */
export function CustomerReceiptDialog({ shipment, correcting, command, onClose }: { shipment: Shipment; correcting: boolean; command: Command9; onClose: () => void }) {
  const { can } = useAuth();
  const [base, setBase] = useState(shipment);
  const [totals, setTotals] = useState(() => totalsOf(shipment));
  const [on, setOn] = useState<string | null>(correcting ? shipment.delivery?.received_on ?? null : null);
  const [name, setName] = useState("");
  const [proof, setProof] = useState("");
  const [reason, setReason] = useState("");
  const [keep, setKeep] = useState(can(PERM9.fileRead));
  const old = base.delivery?.document_revision_id ?? null;
  const named = base.delivery?.receiver_name_masked ?? null;
  const wrong = useWrongEntries(base);
  const unknown = command.error !== null && outcomeUnknown(command.error);
  const moved = shipment.row_version !== base.row_version && !unknown;
  const rows = base.lines.map((l) => {
    const t = totals[l.shipment_line_id] ?? { received: "", refused: "", lost: "" };
    const n = { received: wholeNumber(t.received, 0), refused: wholeNumber(t.refused, 0), lost: wholeNumber(t.lost, 0) };
    const whole = n.received !== null && n.refused !== null && n.lost !== null;
    const left = l.qty - sum([n.received, n.refused, n.lost]);
    const lower = whole && !correcting && ((n.received ?? 0) < l.received_qty || (n.refused ?? 0) < l.refused_qty || (n.lost ?? 0) < l.lost_qty);
    const changed = n.received !== l.received_qty || n.refused !== l.refused_qty || n.lost !== l.lost_qty;
    return { l, t, n, whole, left, lower, changed };
  });
  const set = (id: string, change: Partial<Totals>) => { setTotals({ ...totals, [id]: { ...(totals[id] ?? { received: "", refused: "", lost: "" }), ...change } }); };
  const reload = () => { setBase(shipment); setTotals(totalsOf(shipment)); command.reset(); };
  const submit = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (hasInvalidField(e.currentTarget)) return;
    const revision = proof || (keep && old ? old : "");
    const body = {
      received_on: on,
      lines: rows.map(({ l, n }) => ({ shipment_line_id: l.shipment_line_id, received_qty: n.received, refused_qty: n.refused, lost_qty: n.lost })),
      ...(revision ? { proof_document_revision_id: revision } : {}),
      ...(name.trim() ? { receiver_name: name.trim() } : {}),
      ...(correcting ? { reason: reason.trim() } : {}),
    };
    void command.send({ method: "POST", path: `/dispatch/shipments/${base.shipment_id}/${correcting ? "correct" : "confirm"}-customer-receipt`, body }, g9.shipment, base.row_version).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={correcting ? `اصلاح نتیجه تحویل ${base.shipment_no}` : `ثبت تحویل مشتری ${base.shipment_no}`} onClose={onClose} testId="receipt-dialog">
      <form className="form p9wide" onSubmit={submit} noValidate>
        <p className="lead">{correcting ? "عددهای درست را جای عددهای ثبت‌شده بنویسید. اصلاح تأیید دومرحله‌ای و دلیل می‌خواهد و در سابقه می‌ماند." : "برای هر ردیف جمع کل تا امروز را بنویسید، نه فقط مقدار تازه را. کالای پذیرفته‌نشده خودکار یک برگشت باز می‌کند."}</p>
        <ul className="p9lines">
          {rows.map(({ l, t, whole, left, lower }) => (
            <li key={l.shipment_line_id} className="p9lines__item" data-testid="receipt-line">
              <span className="p9lines__serial">سریال <Num value={l.serial_number} /> · ارسال‌شده {toFaDigits(l.qty)}<br /><small data-testid="receipt-left">{!whole ? "هر سه عدد لازم است (اگر چیزی نبود، صفر)." : left < 0 ? `${toFaDigits(-left)} عدد بیشتر از مقدار ارسال است.` : left === 0 ? "برای همه پاسخ ثبت می‌شود." : `هنوز در راه: ${toFaDigits(left)}`}</small>{wrong.of(l) > 0 ? <small data-testid="receipt-wrong"> از عدد «نپذیرفت»، {toFaDigits(wrong.of(l))} عدد خروج اشتباه است و مشتری آن را رد نکرده است؛ این عدد از آن کمتر نمی‌شود.</small> : wrong.unknown && l.refused_qty > 0 ? <small data-testid="receipt-wrong-unknown"> معلوم نشد چند عدد از «نپذیرفت» خروج اشتباه است.</small> : null}{lower ? <small className="p9bad" data-testid="receipt-lower"> جمع از مقدار ثبت‌شده قبلی کمتر است؛ برای کم کردن از «اصلاح نتیجه تحویل» استفاده کنید.</small> : null}</span>
              {KINDS.map(([k, label]) => <span key={k} className="p9lines__field"><span aria-hidden="true">{label}</span> <QtyInput low={0} label={`${label}: سریال ${l.serial_number}`} value={t[k]} onChange={(v) => { set(l.shipment_line_id, { [k]: v }); }} testId={`receipt-${k}`} /></span>)}
              {left > 0 && whole ? <button type="button" className="btn btn--link btn--small" onClick={() => { set(l.shipment_line_id, { received: String((wholeNumber(t.received, 0) ?? 0) + left) }); }} data-testid="receipt-all">بقیه هم تحویل شد</button> : null}
            </li>
          ))}
        </ul>
        <div className="p9pair">
          <JalaliDateField key={base.row_version} label="روز تحویل" required value={on} onChange={setOn} testId="receipt-date" hint="از روز خروج تا امروز." />
          <Field label="نام گیرنده (اختیاری)" hint="نام کامل نگه داشته نمی‌شود؛ فقط شکل پوشیده آن.">{(id, hint) => <input id={id} aria-describedby={hint} className="input" maxLength={100} autoComplete="off" value={name} onChange={(e) => { setName(e.target.value); }} data-testid="receipt-name" />}</Field>
        </div>
        {named && name.trim() === "" ? <p className="notice notice--warning" role="status" data-testid="receipt-name-lost">گیرنده ثبت‌شده «{named}» است. نتیجه تازه فقط نامی را دارد که اینجا نوشته شود؛ اگر همان شخص گیرنده است، نام کامل او را دوباره بنویسید، وگرنه این نتیجه بدون نام گیرنده ثبت می‌شود.</p> : null}
        {old && !proof && !keep ? <p className="notice notice--warning" role="status" data-testid="receipt-proof-lost">با این انتخاب، نتیجه تازه مدرک تحویل قبلی را ندارد.</p> : null}
        {old && !proof ? <label className="p9check"><input type="checkbox" checked={keep} onChange={(e) => { setKeep(e.target.checked); }} data-testid="receipt-keep-proof" /> مدرک تحویل قبلی برای این نتیجه هم می‌ماند</label> : null}
        <ProofPicker value={proof} onChange={setProof} />
        {correcting ? <Field label="دلیل اصلاح">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="receipt-reason" />}</Field> : null}
        {moved ? (
          <div className="notice notice--warning" role="alert" data-testid="receipt-moved">
            <strong>این ارسال در این فاصله تغییر کرده است.</strong> جمع‌های تازه را در فرم بگذارید و بعد ادامه دهید.
            <div className="actions"><button type="button" className="btn btn--secondary btn--small" onClick={reload} data-testid="receipt-reload">گذاشتن جمع‌های تازه در فرم</button></div>
          </div>
        ) : <Failure error={command.error} />}
        <Buttons submit={correcting ? "ثبت اصلاح" : "ثبت تحویل"} disabled={moved || on === null || rows.some((x) => !x.whole || x.left < 0 || x.lower) || (!correcting && !rows.some((x) => x.changed)) || (correcting && reason.trim().length < 3)} pending={command.pending} onClose={onClose} testId="receipt-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- returns
export function ReturnTable({ rows, onOpen, withSerial = true }: { rows: DispatchReturn[]; onOpen: (id: string) => void; withSerial?: boolean }) {
  return (
    <TableWrap>
      <table className="p3table p9cards" data-testid="returns">
        <thead><tr><th scope="col">برگشت</th>{withSerial ? <th scope="col">سریال</th> : null}<th scope="col">نوع</th><th scope="col">مقدار</th><th scope="col">شمرده‌شده</th><th scope="col">وضعیت</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.return_id} data-testid="return-row">
              <td data-label="برگشت"><button type="button" className="linkbtn" onClick={() => { onOpen(r.return_id); }} data-testid="return-open"><bdi dir="ltr">{r.return_no}</bdi></button></td>
              {withSerial ? <td data-label="سریال"><Num value={r.serial_number} /></td> : null}
              <td data-label="نوع">{RETURN_ORIGIN[r.origin]}</td>
              <td data-label="مقدار"><Qty value={r.qty} /></td>
              <td data-label="شمرده‌شده">{r.counted_qty === null && !r.hidden_by_count ? "شمرده نشده" : <Qty value={r.counted_qty} />}</td>
              <td data-label="وضعیت"><StatusChip {...returnState(r)} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

export function ReturnsOfShipment({ shipment, onOpen }: { shipment: Shipment; onOpen: (id: string) => void }) {
  const q = useReturnsOf(shipment.lines.map((l) => l.serial_id));
  const own = new Set(shipment.lines.map((l) => l.shipment_line_id));
  const rows = (q.data ?? []).filter((r) => r.shipment_line_id !== null && own.has(r.shipment_line_id));
  return (
    <section aria-label="برگشت‌های این ارسال" data-testid="shipment-returns">
      <h3 className="dialog__sub">برگشت‌های این ارسال</h3>
      <DataView query={q} loading="در حال دریافت برگشت‌ها…" errorTitle="برگشت‌ها دریافت نشد" isEmpty={() => rows.length === 0} empty={{ title: "برگشتی ثبت نشده است." }}>
        {() => <ReturnTable rows={rows} onOpen={onOpen} withSerial={false} />}
      </DataView>
    </section>
  );
}

/** Accepted goods that come back, or a departure that was recorded by mistake. Refused goods need no request. */
export function ReturnRequestDialog({ shipment, command, onClose }: { shipment: Shipment; command: Command9; onClose: () => void }) {
  const [line, setLine] = useState(shipment.lines.length === 1 ? shipment.lines[0]?.shipment_line_id ?? "" : "");
  const [origin, setOrigin] = useState<"" | "AFTER_ACCEPTANCE" | "DISPATCH_ENTRY_ERROR">("");
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState("");
  const l = shipment.lines.find((x) => x.shipment_line_id === line);
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: "/dispatch/returns", body: { shipment_line_id: line, origin, qty: wholeNumber(qty), reason: reason.trim() } }, g9.goodsReturn).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={`ثبت برگشت برای ${shipment.shipment_no}`} onClose={onClose} testId="return-request-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">کالایی که مشتری هنگام تحویل نپذیرفته اینجا ثبت نمی‌شود؛ آن را در «ثبت تحویل مشتری» بنویسید. کالای برگشتی در قرنطینه شمرده می‌شود و QC درباره آن تصمیم می‌گیرد.</p>
        <Field label="ردیف">{(id) => <select id={id} className="input" value={line} onChange={(e) => { setLine(e.target.value); }} data-testid="return-line"><option value="">— انتخاب ردیف —</option>{shipment.lines.map((x) => <option key={x.shipment_line_id} value={x.shipment_line_id}>{`ردیف ${toFaDigits(x.line_no)} · سریال ${x.serial_number}`}</option>)}</select>}</Field>
        <Field label="نوع برگشت" hint={l ? `تحویل‌شده تا امروز ${toFaDigits(l.received_qty)} · هنوز در راه ${toFaDigits(onTheWay(l))}` : "اول ردیف را انتخاب کنید."}>
          {(id, hint) => (
            <select id={id} aria-describedby={hint} className="input" value={origin} onChange={(e) => { setOrigin(e.target.value as typeof origin); }} data-testid="return-origin">
              <option value="">— انتخاب نوع —</option>
              <option value="AFTER_ACCEPTANCE">مشتری تحویل گرفته و حالا برمی‌گرداند</option>
              <option value="DISPATCH_ENTRY_ERROR">خروج اشتباه ثبت شده و کالا نرفته است</option>
            </select>
          )}
        </Field>
        <Field label="تعداد">{(id) => <QtyInput id={id} value={qty} onChange={setQty} testId="return-qty" />}</Field>
        <Field label="دلیل">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="return-reason" />}</Field>
        <Failure error={command.error} />
        <Buttons submit="ثبت برگشت" disabled={line === "" || origin === "" || wholeNumber(qty) === null || reason.trim().length < 3} pending={command.pending} onClose={onClose} testId="return-submit" />
      </form>
    </Dialog>
  );
}

function ReceiveReturn({ back, command }: { back: DispatchReturn; command: Command9 }) {
  const [qty, setQty] = useState("");
  const [place, setPlace] = useState("");
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: `/dispatch/returns/${back.return_id}/receive`, body: { counted_qty: wholeNumber(qty, 0), location_id: place } }, g9.goodsReturn, back.row_version);
  };
  return (
    <form className="form" onSubmit={submit} data-testid="return-receive">
      <h3 className="dialog__sub">شمارش در قرنطینه</h3>
      <div className="p9pair">
        <Field label="تعداد شمرده‌شده" hint="اگر هیچ کالایی برنگشت، صفر بنویسید.">{(id) => <QtyInput id={id} low={0} value={qty} onChange={setQty} testId="receive-qty" />}</Field>
        <Field label="محل قرنطینه">{(id) => <PlaceSelect id={id} kind="QUARANTINE" value={place} onChange={setPlace} testId="receive-place" />}</Field>
      </div>
      <Failure error={command.error} />
      <div className="form__actions"><button type="submit" className="btn btn--primary" disabled={command.pending || wholeNumber(qty, 0) === null || place === ""} data-testid="receive-submit">ثبت شمارش</button></div>
    </form>
  );
}

/** The parts of a return whose quantities are not hidden. */
const known = (parts: readonly Shown<DecidedPart>[]): DecidedPart[] => parts.flatMap((p) => (p.qty === null ? [] : [{ ...p, qty: p.qty }]));

/** One row per part that QC decided. Good goods need a storage and may be split over several; nothing else can be changed. */
function CloseReturn({ back, decided, command }: { back: DispatchReturn; decided: readonly DecidedPart[]; command: Command9 }) {
  const [rows, setRows] = useState(() => decided.map((p, part) => ({ key: String(part), part, qty: String(p.qty), place: "" })));
  const parts = decided.map((p, i) => {
    const mine = rows.filter((r) => r.part === i);
    return { p, i, mine, ok: p.disposition !== "RELEASED" || (mine.every((r) => wholeNumber(r.qty) !== null && r.place !== "") && sum(mine.map((r) => wholeNumber(r.qty))) === p.qty) };
  });
  const set = (key: string, change: { qty?: string; place?: string }) => { setRows(rows.map((r) => (r.key === key ? { ...r, ...change } : r))); };
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    const outcomes: ReturnOutcome[] = parts.flatMap(({ p, mine }): ReturnOutcome[] => (p.disposition === "RELEASED"
      ? mine.map((r) => ({ disposition: p.disposition, qty: wholeNumber(r.qty) ?? 0, new_qc_release_id: p.new_qc_release_id, to_location_id: r.place }))
      : [{ disposition: p.disposition, qty: p.qty, new_qc_release_id: p.new_qc_release_id, to_location_id: null }]));
    void command.send({ method: "POST", path: `/dispatch/returns/${back.return_id}/close`, body: { outcomes } }, g9.goodsReturn, back.row_version);
  };
  return (
    <form className="form" onSubmit={submit} data-testid="return-close">
      <h3 className="dialog__sub">بستن برگشت با تصمیم QC</h3>
      <p className="lead">بخش‌ها و تعدادها تصمیم QC است و اینجا عوض نمی‌شود. فقط برای کالای سالم محل نگهداری را انتخاب کنید.</p>
      {parts.map(({ p, i, mine }) => (
        <div key={i} data-testid="close-part">
          <strong>{DISPOSITION[p.disposition]}: {toFaDigits(p.qty)}</strong>
          {p.disposition === "RELEASED" ? mine.map((r) => (
            <div key={r.key} className="p9pair">
              <Field label="تعداد در این محل">{(f) => <QtyInput id={f} value={r.qty} onChange={(v) => { set(r.key, { qty: v }); }} testId="close-qty" />}</Field>
              <Field label="محل نگهداری">{(f) => <PlaceSelect id={f} kind="STORAGE" value={r.place} onChange={(v) => { set(r.key, { place: v }); }} testId="close-place" />}</Field>
            </div>
          )) : null}
          {p.disposition === "RELEASED" && p.qty > 1 && mine.length < 10 ? <button type="button" className="btn btn--link btn--small" onClick={() => { setRows([...rows, { key: crypto.randomUUID(), part: i, qty: "", place: "" }]); }} data-testid="close-split">تقسیم بین چند محل</button> : null}
        </div>
      ))}
      <Failure error={command.error} />
      <div className="form__actions"><button type="submit" className="btn btn--primary" disabled={command.pending || parts.some((x) => !x.ok)} data-testid="close-submit">بستن برگشت</button></div>
    </form>
  );
}

export function ReturnDialog({ id, command, onClose }: { id: string; command: Command9; onClose: () => void }) {
  const { can } = useAuth();
  const q = useReturn(id);
  const [cancel, setCancel] = useState(false);
  const may = can(PERM9.returnReceive);
  return (
    <>
      <Dialog title={q.data ? `برگشت ${q.data.return_no}` : "برگشت"} onClose={onClose} testId="return-dialog">
        <div className="p9wide">
          <Replayed commands={{ command }} />
          <DataView query={q} loading="در حال دریافت برگشت…" errorTitle="برگشت دریافت نشد">
            {(r) => (
              <>
                <HiddenNote rows={[r]} />
                <dl className="meta meta--rows">
                  <div><dt>وضعیت</dt><dd><StatusChip {...returnState(r)} testId="return-state" /></dd></div>
                  <div><dt>سریال</dt><dd><Num value={r.serial_number} /></dd></div>
                  <div><dt>نوع</dt><dd>{RETURN_ORIGIN[r.origin]}</dd></div>
                  <div><dt>مقدار</dt><dd><Qty value={r.qty} />{r.hidden_by_count ? "" : r.counted_qty === null ? " (هنوز شمرده نشده)" : ` · شمرده‌شده ${toFaDigits(r.counted_qty)}`}</dd></div>
                  <div><dt>دلیل</dt><dd>{returnReason(r.reason)}</dd></div>
                </dl>
                {r.state === "AUTHORIZED" ? (may ? <ReceiveReturn back={r} command={command} /> : <DisabledAction label="ثبت شمارش" reason="شمارش برگشت مجوز دریافت برگشت (انبار) می‌خواهد." testId="return-receive-denied" />) : null}
                {r.state === "AUTHORIZED" && r.origin === "AFTER_ACCEPTANCE" ? (can(PERM9.returnAuthorize)
                  ? <button type="button" className="btn btn--danger-outline" onClick={() => { command.reset(); setCancel(true); }} data-testid="return-cancel">مشتری کالا را پس نفرستاد (لغو برگشت)</button>
                  : <DisabledAction label="لغو برگشت" reason="لغو برگشت مجوز ثبت برگشت (بازرگانی) می‌خواهد." />) : null}
                {(r.state === "RECEIVED_IN_QUARANTINE" || r.state === "REINSPECTED") && r.decided_parts.length === 0 ? <p className="notice notice--info" data-testid="return-waits-qc">کالا در قرنطینه است و QC هنوز درباره آن تصمیم نگرفته است. بعد از تصمیم، بخش‌ها همین‌جا دیده می‌شود.</p> : null}
                {(r.state === "RECEIVED_IN_QUARANTINE" || r.state === "REINSPECTED") && r.decided_parts.length > 0 ? (r.hidden_by_count ? <p className="notice notice--warning" data-testid="return-close-hidden">QC تصمیم گرفته است، ولی تعداد هر بخش تا پایان شمارش برای شما پنهان است. اول شمارش را تمام کنید، یا همکاری که در شمارش نیست برگشت را ببندد.</p> : may ? <CloseReturn key={`${String(r.row_version)}:${JSON.stringify(r.decided_parts)}`} back={r} decided={known(r.decided_parts)} command={command} /> : <DisabledAction label="بستن برگشت" reason="بستن برگشت مجوز دریافت برگشت (انبار) می‌خواهد." testId="return-close-denied" />) : null}
                {r.outcomes.length > 0 ? <ul className="plain-list" data-testid="return-outcomes">{r.outcomes.map((o, i) => <li key={String(i)}>{DISPOSITION[o.disposition]}: <Qty value={o.qty} />{o.to_location_id ? <> · محل <PlaceRef id={o.to_location_id} /></> : null}</li>)}</ul> : null}
              </>
            )}
          </DataView>
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose} data-testid="return-dialog-close">بستن پنجره</button></div>
        </div>
      </Dialog>
      {cancel && q.data ? <ReasonDialog title={`لغو برگشت ${q.data.return_no}`} description="فقط وقتی مشتری کالا را پس نفرستاده است. مقدار دوباره تحویل‌شده حساب می‌شود." submitLabel="لغو برگشت" danger action={command} onSubmit={(reason) => command.send({ method: "POST", path: `/dispatch/returns/${id}/cancel`, body: { reason } }, g9.goodsReturn, q.data.row_version).then((r) => r !== undefined)} onClose={() => { setCancel(false); }} testId="return-cancel-dialog" /> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------- closing of a serial
/** Read only: a serial closes and opens again by itself (DISCOVERY §6.2); there is no command for it. */
export function CloseoutDialog({ serial, onClose }: { serial: string; onClose: () => void }) {
  const q = useCloseout(serial);
  return (
    <Dialog title={q.data ? `بستن و سابقه سریال ${q.data.serial_number}` : "بستن و سابقه سریال"} onClose={onClose} testId="closeout-dialog">
      <div className="p9wide">
        <DataView query={q} loading="در حال دریافت سابقه…" errorTitle="سابقه این سریال دریافت نشد">
          {(c) => {
            const history = [...c.history].sort((a, b) => a.seq - b.seq);
            // the quantity of the order may have grown after the close; then something is owed again
            const closed = history.at(-1)?.action === "CLOSE" && c.quantities.outstanding_qty === 0;
            return (
              <>
                <p><StatusChip tone={closed ? "success" : "info"} label={closed ? "ارسال این سریال بسته است" : "ارسال این سریال باز است"} testId="closeout-state" /></p>
                <dl className="meta meta--rows" data-testid="closeout-quantities">
                  <div><dt>سفارش</dt><dd>{toFaDigits(c.quantities.ordered_qty)}</dd></div>
                  <div><dt>خارج‌شده (خالص)</dt><dd>{toFaDigits(c.quantities.net_shipped_qty)}</dd></div>
                  <div><dt>در راه</dt><dd>{toFaDigits(c.quantities.in_transit_qty)}</dd></div>
                  <div><dt>تحویل‌شده</dt><dd>{toFaDigits(c.quantities.delivered_qty)}</dd></div>
                  <div><dt>مانده</dt><dd data-testid="closeout-outstanding">{toFaDigits(c.quantities.outstanding_qty)}</dd></div>
                  <div><dt>برگشت باز</dt><dd>{toFaDigits(c.open_returns)}</dd></div>
                  <div><dt>مغایرت باز</dt><dd>{toFaDigits(c.open_discrepancies)}</dd></div>
                </dl>
                <h3 className="dialog__sub">تاریخچه بسته و باز شدن</h3>
                {history.length === 0 ? <p className="field__hint" data-testid="closeout-none">این سریال هنوز بسته نشده است.</p> : (
                  <ol className="plain-list" data-testid="closeout-history">{history.map((h) => <li key={h.seq}>{h.action === "CLOSE" ? "بسته شد" : "دوباره باز شد"}: {CLOSE_CAUSE[h.cause] ?? h.cause} · خارج‌شده {toFaDigits(h.net_shipped_qty)} · {formatJalaliDateTime(h.recorded_at)} · <ShortId id={h.triggered_by} /></li>)}</ol>
                )}
                <p className="field__hint">بسته شدن خودکار است: وقتی همه مقدار سفارش خارج شده و برگشت بازی نیست. دستور دستی ندارد.</p>
              </>
            );
          }}
        </DataView>
        <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose} data-testid="closeout-close">بستن</button></div>
      </div>
    </Dialog>
  );
}

// Dialogs of page 26: receive goods that QC released, a receipt (Rahkaran number, send back), a discrepancy, move, goods
// blocked by QC, a blind count, and the finished-goods locations. The server decides every rule.
import { useQuery } from "@tanstack/react-query";
import { useState, type SyntheticEvent } from "react";

import { g9, get9, K9, PERM9, type FgCount, type FgDiscrepancy, type FgLocation, type FgReceipt, type FgStockRow } from "../api/phase09";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, Num } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { COUNT_STATE, COUNTING, LOCATION_KIND9, NOT_SHOWN, RECEIPT_STATE, RESOLUTION, wholeNumber } from "../lib/labels09";
import { countGoods, goodsLabel } from "../lib/p9pickers";
import { useReceivable, type Command9 } from "../lib/queries09";
import { Buttons, Failure, HiddenNote, PlaceRef, PlaceSelect, Qty, QtyInput, Replayed } from "./p9Shared";

// ------------------------------------------------------------------------------------------- receipt
export function ReceiveDialog({ command, release: first = "", onClose }: { command: Command9; release?: string; onClose: () => void }) {
  const q = useReceivable();
  const [release, setRelease] = useState(first);
  const [qty, setQty] = useState("");
  const [place, setPlace] = useState("");
  const [last, setLast] = useState(false);
  const r = q.data?.find((x) => x.qc_release_id === release);
  const n = wholeNumber(qty);
  const short = r && n !== null && r.receivable_qty !== null ? r.receivable_qty - n : 0;
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: "/fg/receipts", body: { qc_release_id: release, counted_qty: n, location_id: place, final_count: last } }, g9.receipt).then((x) => { if (x) onClose(); });
  };
  return (
    <Dialog title="ثبت دریافت فیزیکی" onClose={onClose} testId="receive-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">کالا را بشمارید و همان تعداد شمرده‌شده را بنویسید. رسید می‌تواند بخشی از کالای آزادشده باشد. شماره رسید راهکاران بعداً ثبت می‌شود و مانع دریافت نیست.</p>
        <DataView query={q} loading="در حال دریافت کالای آزادشده…" errorTitle="فهرست کالای آزادشده دریافت نشد" isEmpty={(d) => d.length === 0} empty={{ title: "کالای آزادشده‌ای در انتظار دریافت نیست.", hint: "اول QC باید کالا را آزاد کند." }}>
          {(d) => (
            <Field label="کالای آزادشده" hint={r ? r.released_qty === null || r.received_qty === null || r.receivable_qty === null ? `${COUNTING}.` : `آزادشده ${toFaDigits(r.released_qty)} · دریافت‌شده ${toFaDigits(r.received_qty)} · قابل دریافت ${toFaDigits(r.receivable_qty)}` : "کالای در توقف کیفی دریافت نمی‌شود."}>
              {(id, hint) => (
                <select id={id} aria-describedby={hint} className="input" value={release} onChange={(e) => { setRelease(e.target.value); }} data-testid="receive-release">
                  <option value="">— انتخاب کالا —</option>
                  {d.map((x) => <option key={x.qc_release_id} value={x.qc_release_id} disabled={x.release_state !== "ACTIVE" || x.receivable_qty === 0}>{`${goodsLabel(x)}${x.release_state === "ACTIVE" ? "" : " (توقف کیفی)"}`}</option>)}
                </select>
              )}
            </Field>
          )}
        </DataView>
        <div className="p9pair">
          <Field label="تعداد شمرده‌شده">{(id) => <QtyInput id={id} value={qty} onChange={setQty} testId="receive-qty" />}</Field>
          <Field label="محل نگهداری">{(id) => <PlaceSelect id={id} kind="STORAGE" value={place} onChange={setPlace} testId="receive-place" />}</Field>
        </div>
        <label className="p9check"><input type="checkbox" checked={last} onChange={(e) => { setLast(e.target.checked); }} data-testid="receive-final" /> این شمارش نهایی است و کالای دیگری از این آزادسازی نمی‌رسد</label>
        {short > 0 ? <p className={last ? "notice notice--warning" : "field__hint"} role="status" data-testid="receive-short">{last ? `${toFaDigits(short)} عدد کمتر از مقدار قابل دریافت است؛ با این ثبت یک مغایرت باز می‌شود.` : `${toFaDigits(short)} عدد برای دریافت بعدی می‌ماند.`}</p> : null}
        {last && r?.receivable_qty === null ? <p className="notice notice--warning" role="status" data-testid="receive-short-hidden">مقدار قابل دریافت تا پایان شمارش پنهان است. اگر تعداد شما کمتر از آن باشد، با این ثبت یک مغایرت باز می‌شود.</p> : null}
        {short < 0 ? <p className="notice notice--warning" role="status" data-testid="receive-over">تعداد از مقدار قابل دریافت بیشتر است؛ سرور آن را نمی‌پذیرد. دوباره بشمارید و اگر درست است به QC خبر دهید.</p> : null}
        <Failure error={command.error} />
        <Buttons submit="ثبت رسید" disabled={release === "" || n === null || place === ""} pending={command.pending} onClose={onClose} testId="receive-submit" />
      </form>
    </Dialog>
  );
}

export function ReceiptDialog({ id, match, back, onClose }: { id: string; match: Command9; back: Command9; onClose: () => void }) {
  const { can } = useAuth();
  const q = useQuery({ queryKey: [...K9.store, "receipt", id], queryFn: async ({ signal }) => (await get9(`/fg/receipts/${id}`, g9.receipt, undefined, signal)).data });
  const [ref, setRef] = useState("");
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const submit = (e: SyntheticEvent, r: FgReceipt) => {
    e.preventDefault();
    void match.send({ method: "POST", path: `/fg/receipts/${id}/match-document`, body: { erp_document_ref: ref.trim() } }, g9.receipt, r.row_version).then((x) => { if (x) setRef(""); });
  };
  return (
    <>
      <Dialog title={q.data ? `رسید ${q.data.receipt_no}` : "رسید محصول"} onClose={onClose} testId="receipt-detail">
        <Replayed commands={{ match, back }} />
        <DataView query={q} loading="در حال دریافت رسید…" errorTitle="رسید دریافت نشد">
          {(r) => (
            <>
              <HiddenNote rows={[r]} />
              <dl className="meta meta--rows">
                <div><dt>وضعیت</dt><dd><StatusChip {...toneLabel(RECEIPT_STATE, r.state)} testId="receipt-state" /></dd></div>
                <div><dt>سریال</dt><dd><Num value={r.serial_number} /></dd></div>
                <div><dt>گرید واقعی</dt><dd><bdi dir="ltr">{r.actual_grade}</bdi></dd></div>
                <div><dt>آزادشده QC</dt><dd><Qty value={r.released_qty} /></dd></div>
                <div><dt>شمارش انبار</dt><dd><Qty value={r.counted_qty} /></dd></div>
                <div><dt>محل</dt><dd><PlaceRef id={r.location_id} /></dd></div>
                <div><dt>زمان شمارش</dt><dd>{formatJalaliDateTime(r.counted_at)}</dd></div>
                <div><dt>رسید راهکاران</dt><dd data-testid="receipt-ref">{r.erp_document_ref ? <bdi dir="ltr">{r.erp_document_ref}</bdi> : "ثبت نشده"}</dd></div>
              </dl>
              {done ? <p className="notice notice--info" role="status" data-testid="receipt-returned">برگشت <bdi dir="ltr">{done}</bdi> ثبت شد. کالا از انبار خارج شد و باید در قرنطینه شمرده شود (صفحه ارسال، بخش «برگشت‌ها»).</p> : null}
              {r.state !== "RETURNED" && !r.erp_document_ref ? (can(PERM9.receiptMatch) ? (
                <form className="form" onSubmit={(e) => { submit(e, r); }}>
                  <Field label="شماره رسید راهکاران" hint="دقیقاً از سند صادرشده در راهکاران.">{(f, hint) => <input id={f} aria-describedby={hint} className="input" dir="ltr" maxLength={64} value={ref} onChange={(e) => { setRef(e.target.value); }} data-testid="receipt-ref-input" />}</Field>
                  <Failure error={match.error} />
                  <div className="form__actions"><button type="submit" className="btn btn--primary" disabled={match.pending || ref.trim() === ""} data-testid="receipt-match">ثبت شماره</button></div>
                </form>
              ) : <DisabledAction label="ثبت شماره رسید راهکاران" reason="این کار مجوز تطبیق رسید (انبار) می‌خواهد." />) : null}
              <div className="form__actions">
                {r.state === "RETURNED" ? null : can(PERM9.receiptReturn)
                  ? <button type="button" className="btn btn--danger-outline" onClick={() => { back.reset(); setSending(true); }} data-testid="receipt-back">رسید اشتباه بود (برگشت رسید)</button>
                  : <DisabledAction label="برگشت رسید" reason="برگشت رسید مجوز مدیر انبار می‌خواهد." testId="receipt-back-denied" />}
                <button type="button" className="btn btn--secondary" onClick={onClose} data-testid="receipt-close">بستن</button>
              </div>
            </>
          )}
        </DataView>
      </Dialog>
      {sending && q.data ? <ReasonDialog title={`برگشت رسید ${q.data.receipt_no}`} description="کل کالای این رسید از موجودی خارج می‌شود، در قرنطینه شمرده می‌شود و QC دوباره درباره آن تصمیم می‌گیرد. این کار تأیید دومرحله‌ای می‌خواهد." submitLabel="برگشت رسید" danger action={back} onSubmit={(reason) => back.send({ method: "POST", path: `/fg/receipts/${id}/return`, body: { reason } }, g9.goodsReturn, q.data.row_version).then((x) => { if (x) setDone(x.data.return_no); return x !== undefined; })} onClose={() => { setSending(false); }} testId="receipt-back-dialog" /> : null}
    </>
  );
}

export function ResolveDialog({ row, command, onClose }: { row: FgDiscrepancy; command: Command9; onClose: () => void }) {
  const [how, setHow] = useState("");
  const [reason, setReason] = useState("");
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: `/fg/discrepancies/${row.discrepancy_id}/resolve`, body: { resolution: how, reason: reason.trim() } }, g9.discrepancy, row.row_version).then((x) => { if (x) onClose(); });
  };
  return (
    <Dialog title="رفع مغایرت دریافت" onClose={onClose} testId="resolve-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">سریال <Num value={row.serial_number} />{row.released_qty === null || row.counted_qty === null ? ": مقدار آزادشده و شمرده‌شده با هم اختلاف دارد." : `: QC ${toFaDigits(row.released_qty)} عدد آزاد کرده و انبار ${toFaDigits(row.counted_qty)} عدد شمرده است. اختلاف ${toFaDigits(Math.abs(row.released_qty - row.counted_qty))} عدد است.`}</p>
        <HiddenNote rows={[row]} />
        <Field label="نتیجه بررسی">{(id) => <select id={id} className="input" value={how} onChange={(e) => { setHow(e.target.value); }} data-testid="resolve-how"><option value="">— انتخاب نتیجه —</option>{Object.entries(RESOLUTION).filter(([k]) => k !== "RECEIPT_RETURNED").map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
        <Field label="توضیح">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="resolve-reason" />}</Field>
        <Failure error={command.error} />
        <Buttons submit="بستن مغایرت" disabled={how === "" || reason.trim().length < 3} pending={command.pending} onClose={onClose} testId="resolve-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- stock
export function MoveDialog({ row, command, onClose }: { row: FgStockRow; command: Command9; onClose: () => void }) {
  const [qty, setQty] = useState("");
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: "/fg/stock-moves", body: { serial_id: row.serial_id, qc_release_id: row.qc_release_id, from_location_id: row.location_id, to_location_id: to, qty: wholeNumber(qty), reason: reason.trim() } }, g9.posting).then((x) => { if (x) onClose(); });
  };
  return (
    <Dialog title={`جابه‌جایی سریال ${row.serial_number}`} onClose={onClose} testId="move-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">از محل <PlaceRef id={row.location_id} />: موجود <Qty value={row.on_hand_qty} />، برداشته‌شده برای ارسال <Qty value={row.picked_qty} />. جابه‌جایی مقدار کل را تغییر نمی‌دهد.</p>
        <HiddenNote rows={[row]} />
        <div className="p9pair">
          <Field label="تعداد">{(id) => <QtyInput id={id} value={qty} onChange={setQty} testId="move-qty" />}</Field>
          <Field label="محل مقصد">{(id) => <PlaceSelect id={id} except={row.location_id} value={to} onChange={setTo} testId="move-to" />}</Field>
        </div>
        <Field label="دلیل">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="move-reason" />}</Field>
        <Failure error={command.error} />
        <Buttons submit="ثبت جابه‌جایی" disabled={wholeNumber(qty) === null || to === "" || reason.trim().length < 3} pending={command.pending} onClose={onClose} testId="move-submit" />
      </form>
    </Dialog>
  );
}

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** PHASE_08 gives no list of these decisions over the API yet, so the store types the id that QC gives. */
export function IssueBlockedDialog({ command, onClose }: { command: Command9; onClose: () => void }) {
  const [decision, setDecision] = useState("");
  const [place, setPlace] = useState("");
  const [qty, setQty] = useState("");
  const ok = UUID.test(decision.trim());
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: "/fg/blocked-stock-issues", body: { qc_disposition_id: decision.trim(), location_id: place, qty: wholeNumber(qty) } }, g9.posting).then((x) => { if (x) onClose(); });
  };
  return (
    <Dialog title="تحویل کالای مسدود به دوباره‌کاری یا ضایعات" onClose={onClose} testId="issue-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">فقط با تصمیم ثبت‌شده QC و حداکثر به مقدار همان تصمیم. این خروج، ارسال به مشتری نیست.</p>
        <Field label="شناسه تصمیم QC" hint="تصمیم‌ها در صفحه ۲۵ برای هر ترخیص دیده می‌شود، ولی شناسه کامل هنوز در هیچ صفحه‌ای نوشته نمی‌شود؛ از QC بپرسید.">{(id, hint) => <input id={id} aria-describedby={hint} className="input" dir="ltr" maxLength={36} autoComplete="off" value={decision} aria-invalid={decision !== "" && !ok} onChange={(e) => { setDecision(e.target.value); }} data-testid="issue-decision" />}</Field>
        <div className="p9pair">
          <Field label="تعداد">{(id) => <QtyInput id={id} value={qty} onChange={setQty} testId="issue-qty" />}</Field>
          <Field label="از محل">{(id) => <PlaceSelect id={id} value={place} onChange={setPlace} testId="issue-place" />}</Field>
        </div>
        <Failure error={command.error} />
        <Buttons submit="ثبت تحویل" disabled={!ok || place === "" || wholeNumber(qty) === null} pending={command.pending} onClose={onClose} testId="issue-submit" />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- blind count
export function StartCountDialog({ command, onClose, onStarted }: { command: Command9; onClose: () => void; onStarted: (id: string) => void }) {
  const [place, setPlace] = useState("");
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: "/fg/counts", body: { location_id: place } }, g9.count).then((x) => { if (x) onStarted(x.data.count_id); });
  };
  return (
    <Dialog title="شروع شمارش یک محل" onClose={onClose} testId="count-start-dialog">
      <form className="form" onSubmit={submit}>
        <p className="lead">شمارش کور است: مقدار دفتری در پنجره شمارش نشان داده نمی‌شود و شخص دیگری آن را تأیید یا رد می‌کند. تا پایان شمارش، موجودی این محل و جمع‌هایی که آن را نشان می‌دهد برای شما پنهان است؛ دریافت، جابه‌جایی و برداشت متوقف نمی‌شود.</p>
        <Field label="محل">{(id) => <PlaceSelect id={id} value={place} onChange={setPlace} testId="count-place" />}</Field>
        <Failure error={command.error} />
        <Buttons submit="شروع شمارش" disabled={place === ""} pending={command.pending} onClose={onClose} testId="count-start" />
      </form>
    </Dialog>
  );
}

function CountEntry({ count, command }: { count: FgCount; command: Command9 }) {
  const [goods, setGoods] = useState("");
  const [typed, setTyped] = useState("");
  const [asked, setAsked] = useState("");
  const [qty, setQty] = useState("");
  const [serial = "", release = ""] = goods.split(" ");
  const ask = (n: string) => { setAsked(n); setGoods(""); };
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    void command.send({ method: "POST", path: `/fg/counts/${count.count_id}/lines`, body: { serial_id: serial, qc_release_id: release, counted_qty: wholeNumber(qty, 0) } }, g9.count, count.row_version).then((x) => { if (x) { setTyped(""); ask(""); setQty(""); } });
  };
  return (
    <form className="form" onSubmit={submit} data-testid="count-entry">
      <h3 className="dialog__sub">ثبت یک کالا</h3>
      <SearchPicker key={asked} label={asked ? `کالاهای سریال ${asked}` : "کالاهای این محل (روی برچسب کالا)"} testId="count-goods" value={goods} onChange={setGoods} queryKey={[...K9.store, "count-goods", count.count_id, asked]} fetchPage={countGoods(count.count_id, asked)} searchable={false} emptyLabel="— انتخاب کالا —" noneHint={asked ? "از این سریال هیچ رسیدی در انبار نیست؛ اول با رسید دریافت شود." : "برای این محل کالایی ثبت نشده است؛ کالای پیداشده را با شماره سریال جستجو کنید."} />
      {asked ? <button type="button" className="btn btn--link btn--small" onClick={() => { setTyped(""); ask(""); }} data-testid="count-all">برگشت به کالاهای این محل</button> : (
        <details className="p9more" data-testid="count-other">
          <summary>کالای پیداشده در فهرست نیست؟</summary>
          <Field label="شماره سریال روی برچسب">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" maxLength={32} value={typed} onChange={(e) => { setTyped(e.target.value); }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); ask(toLatinDigits(typed).trim()); } }} data-testid="count-number" />}</Field>
          <button type="button" className="btn btn--outline btn--small" disabled={typed.trim() === ""} onClick={() => { ask(toLatinDigits(typed).trim()); }} data-testid="count-find">پیدا کردن</button>
        </details>
      )}
      <Field label="تعداد شمرده‌شده" hint="اگر این کالا در محل نبود، صفر بنویسید. ثبت دوباره همان کالا، عدد خود شما را عوض می‌کند.">{(id, hint) => <span aria-describedby={hint}><QtyInput id={id} low={0} value={qty} onChange={setQty} testId="count-qty" /></span>}</Field>
      <div className="form__actions"><button type="submit" className="btn btn--outline" disabled={command.pending || release === "" || wholeNumber(qty, 0) === null} data-testid="count-add">ثبت این کالا</button></div>
    </form>
  );
}

export function CountDialog({ id, command, onClose }: { id: string; command: Command9; onClose: () => void }) {
  const { can, me } = useAuth();
  const q = useQuery({ queryKey: [...K9.store, "count", id], queryFn: async ({ signal }) => (await get9(`/fg/counts/${id}`, g9.count, undefined, signal)).data });
  const [reason, setReason] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const act = (c: FgCount, what: "submit" | "cancel" | "approve" | "reject", body: unknown) => { void command.send({ method: "POST", path: `/fg/counts/${id}/${what}`, body }, g9.count, c.row_version).then((x) => { if (x) setReason(""); }); };
  return (
    <Dialog title={q.data ? `شمارش ${q.data.count_no}` : "شمارش"} onClose={onClose} testId="count-dialog">
      <div className="p9wide">
        <Replayed commands={{ command }} />
        <DataView query={q} loading="در حال دریافت شمارش…" errorTitle="شمارش دریافت نشد">
          {(c) => {
            const open = c.state === "OPEN";
            const waits = c.state === "SUBMITTED";
            const shown = c.lines.every((l) => l.expected_qty !== null);
            const differs = c.lines.some((l) => l.expected_qty !== null && l.expected_qty !== l.counted_qty);
            const why = reason.trim();
            // only who started it, and only before the first line; then the submit and another person's decision
            const mistaken = open && c.lines.length === 0 && c.started_by === me?.user.user_id;
            return (
              <>
                <p><StatusChip {...COUNT_STATE[c.state]} testId="count-state" /> محل <PlaceRef id={c.location_id} /></p>
                <HiddenNote rows={c.lines} />
                {c.state === "CANCELLED" && c.cancelled_at ? <p className="notice notice--info" data-testid="count-cancelled">این شمارش را شروع‌کننده آن (<ShortId id={c.cancelled_by} />) در {formatJalaliDateTime(c.cancelled_at)} لغو کرد و چیزی در موجودی ثبت نشد. دلیل: {c.cancel_reason}</p> : c.lines.length === 0 ? <p className="field__hint" data-testid="count-empty">هنوز کالایی ثبت نشده است.</p> : (
                  <TableWrap>
                    <table className="p3table p9cards" data-testid="count-lines">
                      <thead><tr><th scope="col">سریال</th><th scope="col">آزادسازی</th><th scope="col">شمرده‌شده</th>{open ? null : <><th scope="col">مقدار دفتری</th><th scope="col">اختلاف</th></>}</tr></thead>
                      <tbody>
                        {c.lines.map((l) => (
                          <tr key={l.line_id} data-testid="count-line">
                            <td data-label="سریال"><Num value={l.serial_number} /></td>
                            <td data-label="آزادسازی"><ShortId id={l.qc_release_id} /></td>
                            <td data-label="شمرده‌شده"><Qty value={l.counted_qty} /></td>
                            {open ? null : (
                              <>
                                <td data-label="مقدار دفتری" data-testid="count-expected">{l.expected_qty === null ? <span className="muted">{NOT_SHOWN}</span> : toFaDigits(l.expected_qty)}</td>
                                <td data-label="اختلاف" data-testid="count-diff">{l.expected_qty === null || l.counted_qty === null ? "—" : l.counted_qty === l.expected_qty ? "بدون اختلاف" : `${toFaDigits(Math.abs(l.counted_qty - l.expected_qty))} ${l.counted_qty > l.expected_qty ? "اضافه" : "کسری"}`}</td>
                              </>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </TableWrap>
                )}
                {waits && c.uncounted_release_ids && c.uncounted_release_ids.length > 0 ? <p className="notice notice--warning" data-testid="count-uncounted">این آزادسازی‌ها در محل کالا دارند ولی شمرده نشده‌اند و برای آن‌ها چیزی ثبت نمی‌شود: {c.uncounted_release_ids.map((r) => <span key={r}><ShortId id={r} /> </span>)}</p> : null}
                {open ? (can(PERM9.countManage) ? (
                  <>
                    <CountEntry count={c} command={command} />
                    <Failure error={command.error} />
                    <div className="form__actions"><button type="button" className="btn btn--primary" disabled={command.pending || c.lines.length === 0} onClick={() => { act(c, "submit", {}); }} data-testid="count-submit">پایان شمارش و ارسال برای تأیید</button>{mistaken && !cancelling ? <button type="button" className="btn btn--danger-outline" disabled={command.pending} onClick={() => { command.reset(); setCancelling(true); }} data-testid="count-cancel">لغو شمارش</button> : null}</div>
                    {mistaken && cancelling ? (
                      <div className="form" data-testid="count-cancel-form">
                        <Field label="دلیل لغو" hint="شمارش لغوشده باز نمی‌شود و با نام شما، زمان و دلیل در فهرست می‌ماند. برای این محل می‌توان شمارش تازه شروع کرد.">{(f, hint) => <textarea id={f} aria-describedby={hint} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="count-cancel-reason" />}</Field>
                        <div className="form__actions">
                          <button type="button" className="btn btn--danger" disabled={command.pending || why.length < 3} onClick={() => { act(c, "cancel", { reason: why }); }} data-testid="count-cancel-submit">شمارش لغو شود</button>
                          <button type="button" className="btn btn--secondary" onClick={() => { setCancelling(false); setReason(""); }}>ادامه شمارش</button>
                        </div>
                      </div>
                    ) : null}
                  </>
                ) : <DisabledAction label="ثبت شمارش" reason="شمارش مجوز شمارش انبار می‌خواهد." />) : null}
                {waits ? (can(PERM9.countApprove) ? (
                  <div className="form" data-testid="count-decide">
                    <Field label="دلیل" hint={shown && !differs ? "برای تأیید بدون اختلاف لازم نیست؛ برای رد لازم است." : "برای رد، و برای تأیید شمارشی که اختلاف دارد، لازم است."}>{(f, hint) => <textarea id={f} aria-describedby={hint} className="input" rows={2} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="count-reason" />}</Field>
                    <Failure error={command.error} reasons={{ APPROVER_IS_MAKER: "شما در این شمارش شرکت داشته‌اید؛ تأیید یا رد آن را باید همکار دیگری انجام دهد." }} />
                    <div className="form__actions">
                      <button type="button" className="btn btn--primary" disabled={command.pending || (differs && why.length < 3)} onClick={() => { act(c, "approve", why ? { reason: why } : {}); }} data-testid="count-approve">تأیید و اصلاح موجودی</button>
                      <button type="button" className="btn btn--danger-outline" disabled={command.pending || why.length < 3} onClick={() => { act(c, "reject", { reason: why }); }} data-testid="count-reject">رد و شمارش دوباره</button>
                    </div>
                  </div>
                ) : <p className="notice notice--info" data-testid="count-waits">شمارش در انتظار تأیید شخص دیگری است.</p>) : null}
              </>
            );
          }}
        </DataView>
        <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose} data-testid="count-close">بستن</button></div>
      </div>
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

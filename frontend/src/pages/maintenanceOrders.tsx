// Page 51, repair and service orders (07.5): the list, one order, and its four actions. The maintenance officer writes.
// An order is work on a machine; it neither stops nor releases the machine. What the server does not have is said, not
// filled in: an open order cannot be changed, a part need gets no supply reference, and the note of an ended order is
// kept by the server but not given back to this page.
import { useState } from "react";

import { g4 } from "../api/phase04";
import type { Downtime, Machine } from "../api/phase05";
import { g7, get7, K7, send7, type MaintenanceOrder, type OrderKind, type OrderStatus } from "../api/phase07";
import { Dialog } from "../components/Dialog";
import { DataView } from "../components/DataView";
import { Field, ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { SearchPicker, type PickPage } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, jalaliInputToIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { DOWNTIME_KIND, localInputToUtc } from "../lib/labels05";
import { FIELD51, machineCode, ORDER_KIND, ORDER_STATUS, quantityFa, quantityInput } from "../lib/labels07";
import { useEndedOrders, useNeedUnits, useOpenOrders } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Save } from "../lib/useSaver";
import { moved, useSeen } from "../lib/useSeen";
import { Section } from "./phase05Shared";
import { Choices, FactLines, StepDialog, WhyField, WhyLine } from "./phase07Shared";

export interface Writer {
  intent: Intent;
  save: Save;
  onClose: () => void;
}

export function MachineRef({ machines, id }: { machines: readonly Machine[]; id: string }) {
  return <bdi dir="ltr">{machineCode(machines, id)}</bdi>;
}

export function DueText({ order, today }: { order: MaintenanceOrder; today: string }) {
  if (order.due_on === null) return <span className="muted">روز تعیین نشده</span>;
  const late = order.status === "OPEN" && order.due_on < today;
  return <span className={late ? "p51late" : undefined}>{formatJalaliDate(order.due_on)}{late ? " — گذشته" : ""}</span>;
}

/** Rows in steps of ten: a long list stays short on the page and complete on request. */
export const STEP_ROWS = 10;
export function MoreRows({ shown, total, onMore }: { shown: number; total: number; onMore: () => void }) {
  if (total <= shown) return null;
  return (
    <button type="button" className="btn btn--outline p51tap" onClick={onMore} data-testid="more-rows">
      {toFaDigits(Math.min(STEP_ROWS, total - shown))} مورد دیگر (نمایش {toFaDigits(shown)} از {toFaDigits(total)})
    </button>
  );
}

// ------------------------------------------------------------------------------------------- the list
export function OrdersSection({ machines, today, why, onNew, onOpen }: { machines: readonly Machine[]; today: string; why: string | null; onNew: () => void; onOpen: (o: MaintenanceOrder) => void }) {
  const [status, setStatus] = useState<OrderStatus>("OPEN");
  const [machine, setMachine] = useState("");
  const [rows, setRows] = useState(STEP_ROWS);
  const open = useOpenOrders();
  const ended = useEndedOrders(status, machine);
  const table = (items: readonly MaintenanceOrder[]) =>
    items.length === 0 ? (
      <p className="table__empty" data-testid="orders-empty">{status === "OPEN" ? "دستور بازی نیست." : "دستوری با این وضعیت نیست."}</p>
    ) : (
      <TableWrap>
        <table className="table table--plain p51table" data-testid="orders-table">
          <thead><tr><th scope="col">شماره</th><th scope="col">ماشین</th><th scope="col">نوع</th><th scope="col">شرح</th><th scope="col">روز برنامه</th><th scope="col">قطعه لازم</th><th scope="col">وضعیت</th><th scope="col">ثبت‌کننده</th></tr></thead>
          <tbody>
            {items.map((o) => (
              <tr key={o.maintenance_order_id} data-testid="order-row">
                <td><button type="button" className="linkbtn p51tap" onClick={() => { onOpen(o); }} data-testid="order-open"><bdi dir="ltr">{o.order_no}</bdi></button></td>
                <td><MachineRef machines={machines} id={o.machine_id} /></td>
                <td>{ORDER_KIND[o.kind] ?? o.kind}</td>
                <td className="p51long">{o.description}</td>
                <td><DueText order={o} today={today} /></td>
                <td>{o.spare_parts.length === 0 ? "—" : `${toFaDigits(o.spare_parts.length)} قلم`}</td>
                <td><StatusChip {...toneLabel(ORDER_STATUS, o.status)} />{o.closed_at ? <small className="cell-sub">{formatJalaliDateTime(o.closed_at)}</small> : null}</td>
                <td><ShortId id={o.opened_by} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    );
  return (
    <Section title="دستورهای تعمیر و سرویس" titleId="p51-orders" testId="orders-panel" extra={<button type="button" className="btn btn--outline p51tap" disabled={why !== null} onClick={onNew} data-testid="orders-new">دستور تازه</button>}>
      <WhyLine why={[why]} testId="orders-why" />
      <div className="p51filters">
        <Field label="وضعیت دستور">
          {(id) => (
            <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value as OrderStatus); setRows(STEP_ROWS); }} data-testid="orders-status">
              {Object.entries(ORDER_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          )}
        </Field>
        <Field label="ماشین">
          {(id) => (
            <select id={id} className="input" value={machine} onChange={(e) => { setMachine(e.target.value); setRows(STEP_ROWS); }} data-testid="orders-machine">
              <option value="">همه ماشین‌ها</option>
              {machines.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.code} · {m.title_fa}</option>)}
            </select>
          )}
        </Field>
      </div>
      {status === "OPEN" ? (
        <DataView query={open} loading="در حال دریافت دستورها…" errorTitle="دستورهای تعمیر دریافت نشد">
          {(d) => {
            const all = d.items.filter((o) => machine === "" || o.machine_id === machine);
            return <>{table(all.slice(0, rows))}<MoreRows shown={rows} total={all.length} onMore={() => { setRows((n) => n + STEP_ROWS); }} /></>;
          }}
        </DataView>
      ) : (
        <DataView query={ended} loading="در حال دریافت دستورها…" errorTitle="دستورهای تعمیر دریافت نشد">
          {(d) => (
            <>
              {table(d.pages.flatMap((p) => p.items))}
              {ended.hasNextPage ? <button type="button" className="btn btn--outline p51tap" disabled={ended.isFetchingNextPage} onClick={() => void ended.fetchNextPage()} data-testid="orders-older">{ended.isFetchingNextPage ? "در حال دریافت…" : "دستورهای قدیمی‌تر"}</button> : null}
            </>
          )}
        </DataView>
      )}
    </Section>
  );
}

// ------------------------------------------------------------------------------------------- one order
export function OrderDialog({ order, machines, stops, today, why, onStep, onClose }: { order: MaintenanceOrder; machines: readonly Machine[]; stops: readonly Downtime[]; today: string; why: string | null; onStep: (k: "part" | "done" | "cancel") => void; onClose: () => void }) {
  const stop = stops.find((s) => s.downtime_id === order.machine_downtime_id);
  const open = order.status === "OPEN";
  return (
    <Dialog title={`دستور ${ORDER_KIND[order.kind] ?? ""} ${order.order_no}`} onClose={onClose} testId="order-dialog">
      <FactLines
        rows={[
          { label: "ماشین", value: <MachineRef machines={machines} id={order.machine_id} /> },
          { label: "شرح", value: order.description, testId: "order-description" },
          { label: "وضعیت", value: <StatusChip {...toneLabel(ORDER_STATUS, order.status)} />, testId: "order-status" },
          { label: "روز برنامه", value: <DueText order={order} today={today} /> },
          { label: "توقف مرتبط", value: order.machine_downtime_id === null ? "ندارد" : stop ? `${DOWNTIME_KIND[stop.kind] ?? stop.kind} از ${formatJalaliDateTime(stop.start_at)}` : "دیگر باز نیست" },
          { label: "ثبت‌کننده", value: <ShortId id={order.opened_by} /> },
          ...(open ? [] : [{ label: order.status === "DONE" ? "پایان" : "لغو", value: order.closed_at ? formatJalaliDateTime(order.closed_at) : "—" }]),
        ]}
      />
      <h3 className="dialog__sub">قطعه‌های لازم</h3>
      {order.spare_parts.length === 0 ? (
        <p className="field__hint">قطعه‌ای ثبت نشده است.</p>
      ) : (
        <ul className="p51parts" data-testid="order-parts">
          {order.spare_parts.map((x) => (
            <li key={x.spare_part_need_id} data-testid="order-part">
              <span>{x.description}</span> <strong>{quantityFa(x.qty)} <bdi dir="ltr">{x.uom}</bdi></strong>
              <small>مرجع تأمین: {x.supply_reference ?? "ندارد"}</small>
            </li>
          ))}
        </ul>
      )}
      {order.spare_parts.length > 0 ? <p className="field__hint">این فقط نیاز است: چیزی از انبار رزرو یا خریده نمی‌شود و بخش تأمین هنوز مرجعی به آن نمی‌دهد.</p> : null}
      {open ? (
        <>
          <p className="field__hint">دستور باز تغییر داده نمی‌شود. اگر اشتباه است، آن را لغو کنید و دستور تازه باز کنید.</p>
          <WhyLine why={[why]} />
          <div className="form__actions">
            <button type="button" className="btn btn--primary" disabled={why !== null} onClick={() => { onStep("done"); }} data-testid="order-done">پایان کار</button>
            <button type="button" className="btn btn--outline" disabled={why !== null} onClick={() => { onStep("part"); }} data-testid="order-part-new">قطعه لازم است</button>
            <button type="button" className="btn btn--outline" disabled={why !== null} onClick={() => { onStep("cancel"); }} data-testid="order-cancel">لغو دستور</button>
            <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
          </div>
        </>
      ) : (
        <>
          <p className="field__hint" data-testid="order-note-hidden">{order.status === "DONE" ? "نتیجه کار" : "دلیل لغو"} در سرور ثبت شده است، ولی سرور آن را هنوز به این صفحه نمی‌دهد.</p>
          <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
        </>
      )}
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- actions
export function NewOrderDialog({ w, machines, stops, initial, today }: { w: Writer; machines: readonly Machine[]; stops: readonly Downtime[]; initial: string; today: string }) {
  const usable = machines.filter((m) => m.status !== "RETIRED");
  const [machine, setMachine] = useState(usable.some((m) => m.machine_id === initial) ? initial : "");
  const [kind, setKind] = useState<OrderKind>("REPAIR");
  const [text, setText] = useState("");
  const [dueText, setDueText] = useState("");
  const [stop, setStop] = useState("");
  const mine = stops.filter((s) => s.machine_id === machine);
  const due = jalaliInputToIso(dueText);
  const past = due !== null && due < today;
  const badDay = dueText.trim() !== "" && due === null;
  const ok = machine !== "" && text.trim().length >= 3 && !past && !badDay;
  const body = { machine_id: machine, kind, machine_downtime_id: stop === "" ? null : stop, due_on: due, description: text.trim() };
  return (
    <StepDialog
      title="دستور تعمیر یا سرویس" intent={w.intent} onClose={w.onClose} testId="order-new-dialog" submit="باز کردن دستور" disabled={!ok} fields={FIELD51}
      onSubmit={() => w.save(`دستور ${ORDER_KIND[kind] ?? ""} برای ماشین ${machineCode(machines, machine)}`, (out) => `دستور ${(out as { data: MaintenanceOrder }).data.order_no} باز شد.`, (key) => send7("/maintenance/orders", g7.repair, body, key))}
    >
      <Field label="ماشین">
        {(id) => (
          <select id={id} className="input p7select" value={machine} onChange={(e) => { setMachine(e.target.value); setStop(""); }} data-testid="order-machine">
            <option value="">انتخاب کنید</option>
            {usable.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.code} · {m.title_fa}</option>)}
          </select>
        )}
      </Field>
      <Choices legend="نوع کار" value={kind} onChange={(x) => { setKind(x as OrderKind); }} testId="order-kind" empty="" options={[{ id: "REPAIR", label: "تعمیر" }, { id: "PLANNED_SERVICE", label: "سرویس برنامه‌ریزی‌شده" }]} />
      <Field label="شرح کار (دست‌کم سه حرف)">
        {(id) => <textarea id={id} className="input" rows={3} maxLength={1000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="order-text" />}
      </Field>
      <DayField label="روز برنامه (اختیاری)" hint="امروز یا بعد از آن. اگر معلوم نیست خالی بگذارید؛ «روز تعیین نشده» نشان داده می‌شود." value={dueText} onChange={setDueText} testId="order-due" />
      {past ? <p className="p7bad" role="alert">روز برنامه گذشته است.</p> : null}
      {mine.length > 0 ? (
        <Field label="توقف مرتبط (اختیاری)">
          {(id) => (
            <select id={id} className="input p7select" value={stop} onChange={(e) => { setStop(e.target.value); }} data-testid="order-stop">
              <option value="">بدون توقف مرتبط</option>
              {mine.map((s) => <option key={s.downtime_id} value={s.downtime_id}>{DOWNTIME_KIND[s.kind] ?? s.kind} از {formatJalaliDateTime(s.start_at)}</option>)}
            </select>
          )}
        </Field>
      ) : null}
      <p className="field__hint">این دستور ماشین را متوقف نمی‌کند. توقف ماشین جدا ثبت می‌شود.</p>
    </StepDialog>
  );
}

/** A Jalali day as typed; `jalaliInputToIso` of the text is the day, null while it is not one. */
export function DayField({ label, hint, value, onChange, testId }: { label: string; hint: string; value: string; onChange: (v: string) => void; testId: string }) {
  const bad = value.trim() !== "" && jalaliInputToIso(value) === null;
  return (
    <Field label={label} hint={hint}>
      {(id, hintId) => (
        <>
          <input id={id} className="input p7select" dir="ltr" inputMode="numeric" autoComplete="off" placeholder="۱۴۰۵/۱۰/۰۳" maxLength={10} value={value} aria-invalid={bad} aria-describedby={hintId} onChange={(e) => { onChange(e.target.value); }} data-testid={testId} />
          {bad ? <p className="p7bad" role="alert">تاریخ شمسی درست نیست (سال/ماه/روز).</p> : null}
        </>
      )}
    </Field>
  );
}

/** What a colleague changed in the order while its dialog was open. */
function changedOrder(seen: MaintenanceOrder | null, now: MaintenanceOrder): (string | null)[] {
  if (!seen) return [];
  const fresh = now.spare_parts.filter((x) => !seen.spare_parts.some((y) => y.spare_part_need_id === x.spare_part_need_id));
  return [
    moved("تعداد قطعه‌های لازم", seen.spare_parts.length, now.spare_parts.length),
    ...fresh.map((x) => `قطعه تازه: ${x.description}، ${quantityFa(x.qty)} ${x.uom}`),
  ];
}

export function PartDialog({ w, order }: { w: Writer; order: MaintenanceOrder }) {
  const { units, why, mayMaterials } = useNeedUnits();
  const [text, setText] = useState("");
  const [qty, setQty] = useState("");
  const [unit, setUnit] = useState("");
  // «id|unit» of a listed material: the need counts in its own stock unit, nothing is converted
  const [material, setMaterial] = useState("");
  const [materialId = "", own = ""] = material.split("|");
  const amount = quantityInput(qty);
  const uom = own || unit;
  const body = { material_id: materialId || null, description: text.trim(), qty: amount, uom };
  return (
    <StepDialog
      title={`قطعه لازم برای دستور ${order.order_no}`} intent={w.intent} onClose={w.onClose} testId="part-dialog" submit="ثبت نیاز" fields={FIELD51}
      disabled={why !== null || text.trim() === "" || amount === null || uom === ""}
      onSubmit={() => w.save(`قطعه لازم برای دستور ${order.order_no}`, `قطعه لازم برای دستور ${order.order_no} ثبت شد.`, (key) => send7(`/maintenance/orders/${order.maintenance_order_id}/spare-part-needs`, g7.repair, body, key))}
    >
      {why ? <p className="p6warn" role="status" data-testid="units-why">{why}</p> : null}
      <Field label="نام یا شرح قطعه">
        {(id) => <input id={id} className="input p7select" maxLength={300} value={text} disabled={why !== null} onChange={(e) => { setText(e.target.value); }} data-testid="part-text" />}
      </Field>
      {mayMaterials ? <SearchPicker label="از فهرست مواد (اختیاری)" testId="part-material" value={material} onChange={setMaterial} queryKey={[...K7.ref, "materials"]} fetchPage={materialPage} emptyLabel="در فهرست نیست" /> : null}
      <Field label="مقدار">
        {(id) => (
          <>
            <input id={id} className="input p7select" inputMode="decimal" autoComplete="off" maxLength={25} value={qty} disabled={why !== null} aria-invalid={qty.trim() !== "" && amount === null} onChange={(e) => { setQty(toFaDigits(e.target.value)); }} data-testid="part-qty" />
            {qty.trim() !== "" && amount === null ? <p className="p7bad" role="alert">عدد بزرگ‌تر از صفر بنویسید؛ حداکثر شش رقم اعشار.</p> : null}
          </>
        )}
      </Field>
      <Field label="واحد" {...(own ? { hint: "واحد انبار همین ماده" } : {})}>
        {(id, hint) => (
          <select id={id} className="input p7select" value={uom} disabled={why !== null || own !== ""} aria-describedby={hint} onChange={(e) => { setUnit(e.target.value); }} data-testid="part-unit">
            <option value="">انتخاب کنید</option>
            {own && !units.some((u) => u.code === own) ? <option value={own}>{own}</option> : null}
            {units.map((u) => <option key={u.code} value={u.code}>{u.label_fa} ({u.code})</option>)}
          </select>
        )}
      </Field>
      <p className="field__hint">فقط نیاز ثبت می‌شود؛ چیزی رزرو یا خریده نمی‌شود. ثبت نیاز بعداً پاک نمی‌شود.</p>
    </StepDialog>
  );
}
async function materialPage(q: string, cursor: string | undefined, signal: AbortSignal): Promise<PickPage> {
  const d = (await get7("/materials/items", g4.materialPage, { q: q || undefined, cursor, page_size: 100 }, signal)).data;
  return { options: d.items.map((m) => ({ id: `${m.material_id}|${m.base_uom}`, label: `${m.canonical_name_fa} · ${m.code}`, disabled: !["ACTIVE", "IMPORTED_UNVERIFIED"].includes(m.status) })), next: d.page.next_cursor };
}

export function DoneDialog({ w, order, machines, stops }: { w: Writer; order: MaintenanceOrder; machines: readonly Machine[]; stops: readonly Downtime[] }) {
  const { seen, changed, look } = useSeen(order);
  const [note, setNote] = useState("");
  const [at, setAt] = useState("");
  const utc = localInputToUtc(at);
  const down = stops.some((s) => s.machine_id === order.machine_id);
  return (
    <StepDialog
      title={`پایان دستور ${order.order_no}`} intent={w.intent} onClose={w.onClose} testId="done-dialog" submit="پایان کار" fields={FIELD51}
      changed={changed ? { lines: changedOrder(seen, order), look } : null} disabled={note.trim().length < 3 || (at !== "" && utc === null)}
      onSubmit={() => w.save(`پایان دستور ${order.order_no}`, `دستور ${order.order_no} پایان یافت.${down ? " ماشین هنوز توقف باز دارد؛ آزادسازی جدا ثبت می‌شود." : ""}`, (key) => send7(`/maintenance/orders/${order.maintenance_order_id}/complete`, g7.repair, { result_note: note.trim(), ...(utc ? { completed_at: utc } : {}) }, key, seen?.row_version))}
    >
      <Field label="نتیجه کار (دست‌کم سه حرف)">
        {(id) => <textarea id={id} className="input" rows={3} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="done-note" />}
      </Field>
      <Field label="زمان پایان (اختیاری، به وقت تهران)" hint="خالی یعنی همین حالا، به ساعت سرور. زمان نوشته‌شده نه پیش از باز شدن دستور است و نه در آینده.">
        {(id, hint) => <input id={id} type="datetime-local" className="input p7select" value={at} aria-describedby={hint} onChange={(e) => { setAt(e.target.value); }} data-testid="done-at" />}
      </Field>
      {order.spare_parts.length > 0 ? <p className="field__hint">{toFaDigits(order.spare_parts.length)} قطعه برای این دستور لازم ثبت شده است.</p> : null}
      <p className={down ? "p6warn" : "field__hint"} data-testid="done-machine">پایان دستور ماشین <MachineRef machines={machines} id={order.machine_id} /> را آزاد نمی‌کند.{down ? " این ماشین توقف باز دارد؛ «آزادسازی» را در بخش توقف‌ها بزنید." : ""}</p>
    </StepDialog>
  );
}

export function CancelOrderDialog({ w, order }: { w: Writer; order: MaintenanceOrder }) {
  const { seen, changed, look } = useSeen(order);
  const [why, setWhy] = useState("");
  return (
    <StepDialog
      title={`لغو دستور ${order.order_no}`} intent={w.intent} onClose={w.onClose} testId="cancel-dialog" submit="لغو دستور" fields={FIELD51}
      changed={changed ? { lines: changedOrder(seen, order), look } : null} disabled={why.trim().length < 3}
      onSubmit={() => w.save(`لغو دستور ${order.order_no}`, `دستور ${order.order_no} لغو شد.`, (key) => send7(`/maintenance/orders/${order.maintenance_order_id}/cancel`, g7.repair, { reason: why.trim() }, key, seen?.row_version))}
    >
      <p className="lead">دستور لغوشده دوباره باز نمی‌شود. قطعه‌های لازم آن فقط خوانده می‌شود.</p>
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

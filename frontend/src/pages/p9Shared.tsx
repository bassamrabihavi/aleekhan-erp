// Shared parts of the pages 26 and 27: the refusal in Persian, the note after a lost answer, references that show a name
// where the API gives one and a short id otherwise, and the two buttons of a form.
import { isDocumentConflict, PERM9 } from "../api/phase09";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { STALE_AFTER_MS } from "../components/DataView";
import { ShortId } from "../components/Form";
import type { IconName } from "../components/Icon";
import { CustomerName } from "../components/Phase02";
import { IconKpi } from "../components/Phase03";
import { StaleBadge } from "../components/States";
import { toFaDigits } from "../lib/format";
import { useNow } from "../lib/hooks";
import { CONFLICT_TITLE9, COUNTING, REASON9_HERE, REPLAYED9, wholeNumber } from "../lib/labels09";
import { useCustomerNames } from "../lib/queries02";
import { current, useFgLocations, type Command9, type Reading } from "../lib/queries09";

export function Failure({ error, reasons }: { error: unknown; reasons?: Readonly<Record<string, string>> }) {
  return <ActionError error={error} reasons={{ ...REASON9_HERE, ...reasons }} title={isDocumentConflict(error) ? CONFLICT_TITLE9 : undefined} />;
}

/** After a lost answer the server may give the stored result of the first attempt: said, so that nobody reads it as new. */
export function Replayed({ commands }: { commands: Readonly<Record<string, Command9>> }) {
  if (!Object.values(commands).some((c) => c.replayed)) return null;
  return <p className="notice notice--warning" role="status" data-testid="replayed">{REPLAYED9}</p>;
}

/** Marks figures that a panel draws outside a `DataView` as old, with the time of the last good read. */
export function StaleMark({ queries }: { queries: readonly Reading[] }) {
  const now = useNow(5000);
  const shown = queries.filter((q) => q.data !== undefined);
  const failed = shown.find((q) => q.isError);
  const old = failed ?? shown.find((q) => now - q.dataUpdatedAt > STALE_AFTER_MS);
  return old ? <StaleBadge updatedAt={old.dataUpdatedAt} now={now} reason={failed ? "failed" : "age"} /> : null;
}

/** A quantity, or the word «پنهان» while this person counts the place: never an empty cell and never a 0. */
export function Qty({ value }: { value: number | null }) {
  return value === null ? <span className="muted" title={COUNTING} data-testid="qty-hidden">پنهان<span className="sr-only"> ({COUNTING})</span></span> : <>{toFaDigits(value)}</>;
}

/** Why quantities are missing in a table or dialog, and which count it is. */
export function HiddenNote({ rows }: { rows: readonly { hidden_by_count: string | null }[] }) {
  const counts = [...new Set(rows.flatMap((r) => (r.hidden_by_count === null ? [] : [r.hidden_by_count])))];
  if (counts.length === 0) return null;
  return <p className="notice notice--info" role="status" data-testid="hidden-by-count">{COUNTING} (شمارش {counts.map((c, i) => <span key={c}>{i > 0 ? "، " : ""}<bdi dir="ltr">{c}</bdi></span>)}).</p>;
}

/** One card of a summary: «…» before the first answer, «—» when the last read failed, never an old number as if it were new. */
export function SummaryKpi<T>({ query, of, missing, ...card }: { query: { data: T | undefined; isError: boolean; isPending: boolean; dataUpdatedAt: number }; of: (d: T) => number | null; missing: string; icon: IconName; label: string; tone?: "good" | "critical" | "warn" | undefined; note?: string; testId: string }) {
  const { data } = current(query);
  return <IconKpi {...card} value={data !== undefined ? <Qty value={of(data)} /> : query.isPending ? "…" : <span title={missing}>—<span className="sr-only"> دریافت نشد</span></span>} />;
}

/** On a phone the main table is a window with its own scroll: said, and one tap shows all of it (REV-1931). */
export function PhoneRows({ rows, all, onToggle }: { rows: number; all: boolean; onToggle: () => void }) {
  if (rows === 0) return null;
  return <button type="button" className="btn btn--link btn--small p9phonerows" aria-expanded={all} onClick={onToggle} data-testid="phone-rows">{all ? "کوتاه کردن جدول" : "جدول پیمایش دارد؛ نمایش کامل"}</button>;
}

export function CustomerRef({ id }: { id: string }) {
  return <CustomerName id={id} names={useCustomerNames()} />;
}

/** Code of a finished-goods location. */
export function PlaceRef({ id }: { id: string | null }) {
  const q = useFgLocations();
  const l = q.data?.items.find((x) => x.location_id === id);
  return l ? <bdi dir="ltr" className="p9code" title={l.name_fa}>{l.code}</bdi> : <ShortId id={id} />;
}

export function PlaceSelect({ id, value, onChange, kind, except, testId }: { id: string; value: string; onChange: (v: string) => void; kind?: "STORAGE" | "QUARANTINE"; except?: string; testId: string }) {
  const q = useFgLocations();
  const { can } = useAuth();
  const list = (q.data?.items ?? []).filter((l) => l.status === "ACTIVE" && (!kind || l.kind === kind) && l.location_id !== except);
  const none = !can(PERM9.stockRead) ? "— دیدن محل‌ها مجوز خواندن انبار می‌خواهد —" : q.isError ? "— فهرست محل‌ها دریافت نشد —" : q.isSuccess && list.length === 0 ? "— محل مناسبی تعریف نشده است —" : "— انتخاب محل —";
  return (
    <select id={id} className="input" value={value} aria-busy={q.isLoading} onChange={(e) => { onChange(e.target.value); }} data-testid={testId}>
      <option value="">{none}</option>
      {list.map((l) => <option key={l.location_id} value={l.location_id}>{`${l.code} · ${l.name_fa}${l.kind === "QUARANTINE" ? " (قرنطینه)" : ""}`}</option>)}
    </select>
  );
}

/** Whole number field; `low` 0 where nothing is a real answer. */
export function QtyInput({ id, value, onChange, low = 1, label, testId, placeholder }: { id?: string; value: string; onChange: (v: string) => void; low?: 0 | 1; label?: string; testId: string; placeholder?: string }) {
  return <input id={id} className="input" inputMode="numeric" dir="ltr" autoComplete="off" aria-label={label} placeholder={placeholder} value={value} aria-invalid={value !== "" && wholeNumber(value, low) === null} onChange={(e) => { onChange(e.target.value); }} data-testid={testId} />;
}

export function Buttons({ submit, disabled = false, pending, onClose, testId, danger = false }: { submit: string; disabled?: boolean; pending: boolean; onClose: () => void; testId: string; danger?: boolean }) {
  return (
    <div className="form__actions">
      <button type="submit" className={danger ? "btn btn--danger" : "btn btn--primary"} disabled={disabled || pending} data-testid={testId}>{pending ? "در حال ارسال…" : submit}</button>
      <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
    </div>
  );
}

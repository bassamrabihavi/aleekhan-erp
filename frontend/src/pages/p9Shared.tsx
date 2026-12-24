// Shared parts of the pages 26 and 27: the refusal in Persian, the note after a lost answer, references that show a name
// where the API gives one and a short id otherwise, and the two buttons of a form.
import { isDocumentConflict, PERM9 } from "../api/phase09";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { ShortId } from "../components/Form";
import { CustomerName, Num } from "../components/Phase02";
import { CONFLICT_TITLE9, REASON9_HERE, REPLAYED9, wholeNumber } from "../lib/labels09";
import { useCustomerNames } from "../lib/queries02";
import { useFgLocations, useSerialNumber, type Command9 } from "../lib/queries09";

export function Failure({ error, reasons }: { error: unknown; reasons?: Readonly<Record<string, string>> }) {
  return <ActionError error={error} reasons={{ ...REASON9_HERE, ...reasons }} title={isDocumentConflict(error) ? CONFLICT_TITLE9 : undefined} />;
}

/** After a lost answer the server may give the stored result of the first attempt: said, so that nobody reads it as new. */
export function Replayed({ commands }: { commands: Readonly<Record<string, Command9>> }) {
  if (!Object.values(commands).some((c) => c.replayed)) return null;
  return <p className="notice notice--warning" role="status" data-testid="replayed">{REPLAYED9}</p>;
}

export function CustomerRef({ id }: { id: string }) {
  return <CustomerName id={id} names={useCustomerNames()} />;
}

export function SerialRef({ id }: { id: string }) {
  const n = useSerialNumber(id);
  return n ? <Num value={n} /> : <ShortId id={id} />;
}

/** Code of a finished-goods location. */
export function PlaceRef({ id }: { id: string | null }) {
  const q = useFgLocations();
  const l = q.data?.items.find((x) => x.location_id === id);
  return l ? <bdi dir="ltr" title={l.name_fa}>{l.code}</bdi> : <ShortId id={id} />;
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

// The form of a case of nonconformity (08.5d), one for pages 24, 25 and 50: it opens a case for goods that are given or picked
// here, or changes one that is still open. Only approved defect codes of the subject are offered; the server checks the rest.
import { useState, type ReactNode } from "react";

import { g8, K8, patch8, send8, type Ncr } from "../api/phase08";
import { ActionError } from "../components/ActionError";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { toneLabel } from "../lib/labels";
import { decimal, FIELDS50, SEVERITY } from "../lib/labels08qa";
import { useDefectNames, type Goods } from "../lib/queries08";
import { useAction } from "../lib/useAction";

export interface CasePreset { severity?: string; defects?: string[] }
type Picked = Pick<Goods, "pieces" | "title" | "unit" | "subject">;

/** `goods`: what the case is about; with `choices` the person picks it here and `unread` says what is not in that list. `initial`: a case that is still open. */
export function CaseDialog({ goods, choices, unread, initial, preset, onClose, onDone }: { goods?: Picked; unread?: ReactNode; choices?: { key: string; label: string; goods: Picked }[]; initial?: Ncr; preset?: CasePreset; onClose: () => void; onDone?: (n: Ncr) => void }) {
  const action = useAction();
  const codes = useDefectNames();
  const [picked, setPicked] = useState("");
  const [severity, setSeverity] = useState<string>(initial?.severity ?? preset?.severity ?? "");
  const [title, setTitle] = useState(initial?.title_fa ?? "");
  const [text, setText] = useState(initial?.description_fa ?? "");
  const [defects, setDefects] = useState<string[]>(initial?.defect_ids ?? preset?.defects ?? []);
  const [amount, setAmount] = useState(initial?.affected_quantity_text ?? "");
  const of = goods ?? choices?.find((c) => c.key === picked)?.goods ?? null;
  const unit = of ? (of.pieces ? "PIECE" : of.unit) : "";
  const usable = (codes.data?.items ?? []).filter((c) => c.status === "APPROVED" && of && c.applies_to !== (of.pieces ? "MATERIAL" : "PRODUCT"));
  // a code that does not fit what was picked later is not sent
  const named = defects.filter((d) => usable.some((c) => c.defect_id === d));
  const ready = !!of && severity !== "" && title.trim().length >= 3 && text.trim().length >= 3;
  return (
    <Dialog title={initial ? `ویرایش پرونده ${initial.ncr_no}` : of ? `پرونده عدم انطباق ${of.title}` : "ایجاد پرونده عدم انطباق"} onClose={onClose} testId="case-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!of) return;
          const words = { severity, title_fa: title.trim(), description_fa: text.trim() };
          const q = amount.trim() ? { affected_quantity_text: decimal(amount), affected_uom: unit } : initial?.affected_quantity_text ? { affected_quantity_text: null, affected_uom: null } : {};
          void action.run((key) => initial
            ? patch8(`/quality/ncrs/${initial.ncr_id}`, g8.ncr, { ...words, ...q, ...(codes.isSuccess ? { defect_ids: named } : {}) }, key, initial.row_version)
            : send8("/quality/ncrs", g8.ncr, { ...of.subject, ...words, ...q, ...(named.length > 0 ? { defect_ids: named } : {}) }, key), [K8.ncrs]).then((r) => { if (r) { onClose(); onDone?.(r.data); } });
        }}
      >
        {choices ? unread : null}
        {choices ? (
          <Field label="لات یا سریال" {...(choices.length === 0 && !unread ? { hint: "لات یا سریالی برای نقش شما دیده نمی‌شود." } : {})}>
            {(id, hint) => (
              <select id={id} aria-describedby={hint} className="input" value={picked} onChange={(e) => { setPicked(e.target.value); }} data-testid="case-goods">
                <option value="">انتخاب کنید</option>
                {choices.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
              </select>
            )}
          </Field>
        ) : null}
        <Field label="شدت">
          {(id) => (
            <select id={id} className="input" value={severity} onChange={(e) => { setSeverity(e.target.value); }} data-testid="case-severity">
              <option value="">انتخاب کنید</option>
              {Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          )}
        </Field>
        {of ? (
          <fieldset className="p8choice p8choice--list" data-testid="case-defects">
            <legend className="field__label">عیب‌ها</legend>
            {codes.isSuccess && usable.length === 0 ? <p className="field__hint">نوع عیب تأییدشده‌ای برای {of.pieces ? "محصول" : "مواد"} نیست؛ عیب را در شرح بنویسید.</p> : null}
            {codes.isError ? <p className="field__hint">فهرست عیب‌ها دریافت نشد؛ عیب را در شرح بنویسید.</p> : null}
            {usable.map((c) => (
              <label key={c.defect_id}>
                <input type="checkbox" checked={named.includes(c.defect_id)} disabled={named.length >= 20 && !named.includes(c.defect_id)} onChange={(e) => { setDefects(e.target.checked ? [...named, c.defect_id] : named.filter((x) => x !== c.defect_id)); }} data-testid="case-defect" /> {c.name_fa} · {toneLabel(SEVERITY, c.severity).label}
              </label>
            ))}
          </fieldset>
        ) : null}
        <Field label="عنوان">{(id) => <input id={id} className="input" maxLength={200} value={title} onChange={(e) => { setTitle(e.target.value); }} data-testid="case-title" />}</Field>
        <Field label="شرح">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="case-text" />}</Field>
        {of ? <Field label={`مقدار درگیر (${of.unit})، اختیاری`}>{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="case-amount" />}</Field> : null}
        <ActionError error={action.error} fields={FIELDS50} plain />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="case-submit">{initial ? "ثبت تغییر" : "باز کردن پرونده"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// Page 24 (08.5): what is special about the inspection of a material lot - its summary lines, the mark «بدون استاندارد» and
// the decision of the quality manager on the lot. The inspection itself is qualityInspection.tsx, shared with page 25. Who
// inspected never decides (DEC-143); a critical defect needs an open case (DEC-153); a lot without an approved standard needs a
// written result and a reason (DEC-156).
import { useState, type ReactNode } from "react";

import { K6, type MaterialLot, type QualityHold } from "../api/phase06";
import { g8, K8, PERM8, send8, type Inspection, type LotDisposition } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { Field } from "../components/Form";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { HOLD_KIND, qty } from "../lib/labels06";
import { DISPOSITION, FIELDS, INSPECTION_STATUS, WITHOUT_STANDARD } from "../lib/labels08qa";
import { useCases, useCriticalSeen, type Goods } from "../lib/queries08";
import { placeOf } from "../lib/qaLinks";
import { useAction } from "../lib/useAction";
import { CaseField, GoodsCases, InspectionView, ReplacedCritical } from "./qualityInspection";

const AFTER = [K8.all, K6.qa, K6.stock];

function lotGoods(lot: MaterialLot): Goods {
  return {
    pieces: false,
    title: `لات ${lot.lot_no}`,
    unit: lot.uom,
    there: `در لات: ${qty(lot.on_hand_qty, lot.uom)}`,
    bare: "این ماده استاندارد تأییدشده ندارد. بازرس نتیجه بازرسی چشمی را می‌نویسد و مدیر کیفیت برای آزادسازی دلیل ثبت می‌کند.",
    place: placeOf("materials/lot", lot.material_lot_id),
    subject: { subject_kind: "MATERIAL_LOT", material_lot_id: lot.material_lot_id },
  };
}

/** «نتیجه اولیه» of a lot: where its newest inspection stands. */
export function InspectionState({ i }: { i: Inspection | undefined }) {
  if (!i || i.status === "CANCELLED") return <span className="muted">بازرسی نشده</span>;
  if (i.status === "DECIDED" && i.incoming_disposition) return <span>{toneLabel(DISPOSITION, i.incoming_disposition).label}</span>;
  return <span>{toneLabel(INSPECTION_STATUS, i.status).label}</span>;
}

export function WithoutStandard({ testId = "qa-without-standard" }: { testId?: string }) {
  return <span className="chip chip--warning chip--inline" data-testid={testId} title="این لات بدون استاندارد تأییدشده و با دلیل مدیر کیفیت آزاد شده است.">{WITHOUT_STANDARD}</span>;
}

/** The mark as the lot itself carries it, for everybody who may read the lot; a remnant has the one of its parent (server). */
export function StandardMark({ lot, testId }: { lot: MaterialLot; testId?: string }) {
  if (lot.without_standard === null) return <> <span className="muted">نشان استاندارد نامعلوم است</span></>;
  return lot.without_standard ? <> <WithoutStandard {...(testId ? { testId } : {})} /></> : null;
}

/** `holds`: null while the holds were not read. */
export function InspectionDialog({ lot, holds, inspectionId, onClose }: { lot: MaterialLot; holds: QualityHold[] | null; inspectionId: string; onClose: () => void }) {
  const { can } = useAuth();
  const facts = (i: Inspection): [string, ReactNode][] => {
    const rows: [string, ReactNode][] = [];
    if (i.inspected_quantity_text) rows.push(["مقدار بازرسی‌شده", `${qty(i.inspected_quantity_text, i.uom)} از ${qty(i.lot_quantity_text, i.uom)}`]);
    if (i.incoming_disposition) rows.push(["تصمیم", <StatusChip key="d" {...toneLabel(DISPOSITION, i.incoming_disposition)} testId="inspection-decision" />]);
    if (i.decision_note) rows.push(["یادداشت تصمیم", i.decision_note]);
    if (i.without_standard_reason) rows.push(["دلیل آزادسازی بدون استاندارد", i.without_standard_reason]);
    if (i.lot_without_standard) rows.push(["نشان لات", <WithoutStandard key="m" testId="inspection-without-standard" />]);
    return rows;
  };
  return <InspectionView goods={lotGoods(lot)} inspectionId={inspectionId} facts={facts} decision={can(PERM8.incomingDecide) ? (i) => <Decision i={i} lot={lot} holds={holds} /> : null} onClose={onClose} />;
}

/** The cases (NCR) of the lot. */
export function LotCases({ lot }: { lot: MaterialLot }) {
  return <GoodsCases goods={lotGoods(lot)} />;
}

// ------------------------------------------------------------------------------------------- decision
function Decision({ i, lot, holds }: { i: Inspection; lot: MaterialLot; holds: QualityHold[] | null }) {
  const action = useAction();
  const active = (holds ?? []).filter((h) => h.status === "ACTIVE");
  const covered = active.filter((h) => i.covered_hold_ids?.includes(h.quality_hold_id) ?? true);
  const [what, setWhat] = useState<LotDisposition | "">("");
  const [holdId, setHoldId] = useState("");
  const [caseId, setCaseId] = useState("");
  const [without, setWithout] = useState("");
  const [note, setNote] = useState("");
  // as the server: every inspection since the lot was last released counts, not only this one
  const seen = useCriticalSeen(lot.material_lot_id);
  const cases = useCases(lotGoods(lot));
  const critical = seen.critical;
  const hold = active.find((h) => h.quality_hold_id === (holdId || covered[0]?.quality_hold_id));
  const bare = !i.spec_revision_id && what === "RELEASE";
  const ready = what !== "" && !!hold && note.trim().length >= 3 && seen.ready && (!critical || caseId !== "") && (!bare || without.trim().length >= 3);
  return (
    <section className="p8part" aria-label="تصمیم مدیر کیفیت" data-testid="decision">
      <h3 className="dialog__sub">تصمیم مدیر کیفیت</h3>
      <ReplacedCritical i={i} goods={lotGoods(lot)} />
      <form
        className="form p8form"
        data-testid="decision-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!hold) return;
          const body = {
            disposition: what, quality_hold_id: hold.quality_hold_id, quality_hold_row_version: hold.row_version, note: note.trim(),
            ...(caseId ? { ncr_id: caseId } : {}), ...(bare ? { without_standard_reason: without.trim() } : {}),
          };
          void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/decide-incoming`, g8.inspection, body, key, i.row_version), AFTER);
        }}
      >
        <fieldset className="p8form__wide p8choice">
          <legend className="field__label">تصمیم</legend>
          {(["RELEASE", "KEEP_ON_HOLD", "REJECT_LOT"] as const).map((d) => (
            <label key={d}><input type="radio" name="disposition" value={d} checked={what === d} onChange={() => { setWhat(d); }} data-testid={`decision-${d}`} /> {DISPOSITION[d]?.label}</label>
          ))}
        </fieldset>
        {what === "REJECT_LOT" ? <p className="notice notice--warning p8form__wide">رد لات برگشت ندارد.</p> : null}
        {what === "KEEP_ON_HOLD" ? <p className="field__hint p8form__wide">لات متوقف می‌ماند و برای آزادسازی بازرسی تازه می‌خواهد.</p> : null}
        <Field label="توقفی که تصمیم برای آن است" {...(active.length === 0 ? { hint: holds === null ? "توقف‌های این لات دریافت نشده است؛ تصمیم ثبت نمی‌شود." : "توقف فعالی برای این لات نیست." } : {})}>
          {(id) => (
            <select id={id} className="input" value={hold?.quality_hold_id ?? ""} onChange={(e) => { setHoldId(e.target.value); }} data-testid="decision-hold">
              {active.map((h) => <option key={h.quality_hold_id} value={h.quality_hold_id}>{HOLD_KIND[h.kind] ?? h.kind} · {formatJalaliDateTime(h.applied_at)}</option>)}
            </select>
          )}
        </Field>
        {seen.failed ? <p className="notice notice--error p8form__wide" role="alert">عیب‌های بازرسی‌های قبلی این لات دریافت نشد؛ تصمیم ثبت نمی‌شود.</p> : null}
        <CaseField goods={lotGoods(lot)} inspectionId={i.inspection_id} from={cases} required={critical} value={caseId} onChange={setCaseId} />
        {bare ? <Field label="دلیل آزادسازی بدون استاندارد (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={without} onChange={(e) => { setWithout(e.target.value); }} data-testid="decision-without" />}</Field> : null}
        <Field label="یادداشت تصمیم (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="decision-note" />}</Field>
        <div className="form__actions p8form__wide">
          <button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="decision-submit">ثبت تصمیم</button>
        </div>
        <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
      </form>
    </section>
  );
}

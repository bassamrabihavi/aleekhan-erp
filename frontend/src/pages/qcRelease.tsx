// Page 25 (08.5): the releases of Quality - what may be received and shipped. A whole release is put on hold and lifted by another
// person, withdrawn or corrected to the right grade while nobody used it, and goods that lie in the store under a hold leave it
// only on a decision. Who inspected or handed in the pieces decides nothing here; the server says so.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g8, get8, K8, PERM8, send8, type BlockedGoods, type ProductHold, type ReleaseRecord, type RequiredGrade } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { BLOCKED_STATE, FIELDS, PRODUCT_HOLD_STATE, QC_KIND, RELEASE_STATE, rowFields, whole } from "../lib/labels08qa";
import { pieces, splitLines, splitSum, type Split, type SplitRules } from "../lib/qcSplit";
import { useAllPages } from "../lib/queries06";
import { useCases, useDefectNames, useGrades, usePermits, useRequiredGradeNow, useRevision, type Goods } from "../lib/queries08";
import { useAction, type Action } from "../lib/useAction";
import { ActualGrade, EvidenceField, RequiredGradeText, SplitRows } from "./qcParts";
import { NotRead } from "./notRead";
import { CaseField } from "./qualityInspection";

const AFTER = [K8.all];
type Step = "hold" | "lift" | "withdraw" | "correct" | "blocked" | { end: BlockedGoods };

export function ReleaseDialog({ record, goods, required, onClose }: { record: ReleaseRecord; goods: Goods; required: RequiredGrade | null; onClose: () => void }) {
  const { can, me } = useAuth();
  const myId = me?.user.user_id;
  const grades = useGrades();
  const [step, setStep] = useState<Step | null>(null);
  const holds = useAllPages([...K8.releases, "holds"], "/quality/product-holds", g8.productHoldPage, { release_record_id: record.release_record_id }, can(PERM8.productHoldRead));
  const blocked = useAllPages([...K8.releases, "blocked"], `/quality/release-records/${record.release_record_id}/blocked-goods-dispositions`, g8.blockedPage);
  const active = (holds.data?.items ?? []).find((h) => h.status === "ACTIVE") ?? null;
  const close = () => { setStep(null); };
  const rows: [string, ReactNode][] = [
    ["وضعیت", <StatusChip key="s" {...toneLabel(RELEASE_STATE, record.state)} testId="release-state" />],
    ["گرید لازم سفارش", <RequiredGradeText key="r" r={required} />],
    ["گرید واقعی", <ActualGrade key="a" id={record.grade_id} required={required} grades={grades} />],
    ["تعداد", pieces(record.quantity)],
    ["زمان ترخیص", formatJalaliDateTime(record.released_at)],
  ];
  if (record.deviation_permit_id) rows.push(["مجوز گرید پایین‌تر", "دارد"]);
  if (record.withdrawal_reason) rows.push(["دلیل پس‌گرفتن", record.withdrawal_reason]);
  const mine = !!active && active.applied_by === myId;
  return (
    <Dialog title={`ترخیص ${goods.title}`} onClose={onClose} testId="release-dialog">
      <dl className="p8facts" data-testid="release-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

      {can(PERM8.productHoldRead) ? (
        <section className="p8part" aria-label="توقف‌های این ترخیص" data-testid="release-holds">
          <h3 className="dialog__sub">توقف‌ها</h3>
          <DataView query={holds} loading="در حال دریافت توقف‌ها…" errorTitle="توقف‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "توقفی برای این ترخیص ثبت نشده است." }}>
            {(d) => <ul className="plain-list">{d.items.map((h) => <li key={h.product_hold_id} data-testid="product-hold-row"><StatusChip {...toneLabel(PRODUCT_HOLD_STATE, h.status)} /> {h.reason} · {formatJalaliDateTime(h.applied_at)}{h.release_note ? ` · ${h.release_note}` : ""}</li>)}</ul>}
          </DataView>
        </section>
      ) : null}
      <section className="p8part" aria-label="کالای متوقف در انبار" data-testid="release-blocked">
        <h3 className="dialog__sub">کالای متوقف در انبار</h3>
        <DataView query={blocked} loading="در حال دریافت تصمیم‌ها…" errorTitle="تصمیم‌های کالای متوقف دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تصمیمی برای کالای این ترخیص ثبت نشده است." }}>
          {(d) => (
            <ul className="plain-list">
              {d.items.map((b) => (
                <li key={b.blocked_goods_disposition_id} data-testid="blocked-row">
                  {toneLabel(QC_KIND, b.kind).label} · {pieces(b.quantity)}، خارج‌شده {pieces(b.issued_quantity)} · <StatusChip {...toneLabel(BLOCKED_STATE, b.state)} /> · {b.reason}{b.end_reason ? ` · ${b.end_reason}` : ""}{" "}
                  {b.state === "OPEN" && can(PERM8.dispositionDecide) ? (
                    b.decided_by === myId ? <DisabledAction label="پایان باقی‌مانده" reason="این تصمیم را شما ثبت کرده‌اید؛ پایان آن با فرد دیگری است." testId="blocked-end-mine" />
                      : <button type="button" className="btn btn--outline btn--small" onClick={() => { setStep({ end: b }); }} data-testid="blocked-end">پایان باقی‌مانده</button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </DataView>
      </section>

      <div className="form__actions" data-testid="release-actions">
        {record.state === "ACTIVE" ? (
          can(PERM8.productHoldApply) ? <button type="button" className="btn btn--danger" onClick={() => { setStep("hold"); }} data-testid="release-hold">توقف این ترخیص</button>
            : <DisabledAction label="توقف این ترخیص" reason="توقف محصول با بازرس محصول یا مدیر کیفیت است." testId="release-hold-disabled" />
        ) : null}
        {record.state === "ON_HOLD" && active && can(PERM8.dispositionDecide) ? <button type="button" className="btn btn--outline" onClick={() => { setStep("blocked"); }} data-testid="release-decide-blocked">تصمیم درباره کالای انبار</button> : null}
        {record.state === "ON_HOLD" && active ? (
          !can(PERM8.productHoldRelease) ? <DisabledAction label="برداشتن توقف" reason="برداشتن توقف با مدیر کیفیت است." testId="release-lift-disabled" />
            : mine ? <DisabledAction label="برداشتن توقف" reason="این توقف را شما ثبت کرده‌اید؛ برداشتن آن با فرد دیگری است." testId="release-lift-mine" />
              : <button type="button" className="btn btn--primary" onClick={() => { setStep("lift"); }} data-testid="release-lift">برداشتن توقف</button>
        ) : null}
        {can(PERM8.recordCorrect) ? <button type="button" className="btn btn--outline" onClick={() => { setStep("correct"); }} data-testid="release-correct">اصلاح گرید</button> : null}
        {record.state !== "WITHDRAWN" && can(PERM8.recordWithdraw) ? <button type="button" className="btn btn--outline" onClick={() => { setStep("withdraw"); }} data-testid="release-withdraw">پس‌گرفتن ترخیص</button> : null}
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>

      {step === "hold" ? <HoldDialog record={record} goods={goods} onClose={close} /> : null}
      {step === "lift" && active ? <LiftDialog hold={active} onClose={close} /> : null}
      {step === "withdraw" ? <WithdrawDialog record={record} onClose={close} /> : null}
      {step === "correct" ? <CorrectDialog record={record} required={required} onClose={close} /> : null}
      {step === "blocked" && active ? <BlockedDialog record={record} hold={active} goods={goods} onClose={close} /> : null}
      {step !== null && typeof step === "object" ? <EndBlockedDialog b={step.end} onClose={close} /> : null}
    </Dialog>
  );
}

/** One dialog with fields and one button; it closes after the server answered. */
function ActionForm({ title, testId, lead, action, ready, submit, danger = false, fields = FIELDS, onSubmit, onClose, children }: { title: string; testId: string; lead: string; action: Action; ready: boolean; submit: string; danger?: boolean; fields?: Readonly<Record<string, string>>; onSubmit: () => Promise<unknown>; onClose: () => void; children: ReactNode }) {
  return (
    <Dialog title={title} onClose={onClose} testId={testId}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); void onSubmit().then((ok) => { if (ok) onClose(); }); }}>
        <p className="lead">{lead}</p>
        {children}
        <ActionError error={action.error} fields={fields} plain />
        <div className="form__actions">
          <button type="submit" className={danger ? "btn btn--danger" : "btn btn--primary"} disabled={!ready || action.pending} data-testid={`${testId}-submit`}>{submit}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}
function WhyField({ label = "دلیل (لازم)", value, onChange }: { label?: string; value: string; onChange: (v: string) => void }) {
  return <Field label={label}>{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="why" />}</Field>;
}

function HoldDialog({ record, goods, onClose }: { record: ReleaseRecord; goods: Goods; onClose: () => void }) {
  const action = useAction();
  const cases = useCases(goods);
  const [why, setWhy] = useState("");
  const [caseId, setCaseId] = useState("");
  const body = { release_record_id: record.release_record_id, reason: why.trim(), ...(caseId ? { ncr_id: caseId } : {}) };
  return (
    <ActionForm title="توقف ترخیص" testId="product-hold-dialog" lead="همه این ترخیص متوقف می‌شود: نه به انبار می‌رود و نه ارسال می‌شود." action={action} ready={why.trim().length >= 3} submit="ثبت توقف" danger onSubmit={() => action.run((key) => send8("/quality/product-holds", g8.productHold, body, key), AFTER)} onClose={onClose}>
      <WhyField value={why} onChange={setWhy} />
      <CaseField goods={goods} from={cases} required={false} value={caseId} onChange={setCaseId} />
    </ActionForm>
  );
}

function LiftDialog({ hold, onClose }: { hold: ProductHold; onClose: () => void }) {
  const action = useAction();
  const [note, setNote] = useState("");
  const [files, setFiles] = useState<string[]>([]);
  return (
    <ActionForm title="برداشتن توقف" testId="product-lift-dialog" lead={`دلیل توقف: ${hold.reason}. بعد از آن کالا دوباره قابل دریافت و ارسال است.`} action={action} ready={note.trim().length >= 3} submit="برداشتن توقف" onSubmit={() => action.run((key) => send8(`/quality/product-holds/${hold.product_hold_id}/release`, g8.productHold, { note: note.trim(), evidence_document_revision_ids: files }, key, hold.row_version), AFTER)} onClose={onClose}>
      <WhyField label="یادداشت (لازم)" value={note} onChange={setNote} />
      <EvidenceField path={`/quality/product-holds/${hold.product_hold_id}`} value={files} onChange={setFiles} required={false} />
    </ActionForm>
  );
}

function WithdrawDialog({ record, onClose }: { record: ReleaseRecord; onClose: () => void }) {
  const action = useAction();
  return (
    <ReasonDialog
      plain
      fields={FIELDS}
      title="پس‌گرفتن ترخیص"
      description="ترخیص تا وقتی کالایش به انبار نرفته است پس گرفته می‌شود. برگشت ندارد."
      submitLabel="پس‌گرفتن"
      danger
      action={action}
      testId="withdraw-dialog"
      onClose={onClose}
      onSubmit={async (reason) => !!(await action.run((key) => send8(`/quality/release-records/${record.release_record_id}/withdraw`, g8.record, { reason }, key, record.row_version), AFTER))}
    />
  );
}

/** The right grade, or several; they cover the whole quantity and none is higher than before. */
function CorrectDialog({ record, required, onClose }: { record: ReleaseRecord; required: RequiredGrade | null; onClose: () => void }) {
  const action = useAction();
  const grades = useGrades();
  const permits = usePermits(record.serial_id);
  const inspection = useQuery({
    queryKey: [...K8.inspections, "one", record.inspection_id],
    queryFn: async ({ signal }) => (await get8(`/quality/inspections/${record.inspection_id}`, g8.inspection, undefined, signal)).data,
  });
  const spec = useRevision(inspection.data?.spec_revision_id);
  const now = useRequiredGradeNow(record.serial_id); // the server compares with the order of now
  const [split, setSplit] = useState<Split>({});
  const [why, setWhy] = useState("");
  const [files, setFiles] = useState<string[]>([]);
  const rank = grades.of(record.grade_id)?.rank ?? 0;
  const rules: SplitRules = {
    grades: grades.ranked.filter((g) => (g.rank ?? 0) >= rank && spec.data?.grade_criteria.some((c) => c.grade_id === g.grade_id)),
    noGood: null, hold: false, defects: [],
    isLower: (id) => grades.lower(id, now.data?.required_grade ?? required) === true,
    permits: (permits.data?.items ?? []).filter((p) => p.kind === "GRADE_DIFFERENCE"),
    unread: { permits: permits.isError },
  };
  const lines = splitLines(split, rules);
  const sum = splitSum(split);
  const ready = lines !== null && lines.length > 0 && sum > 0 && sum <= record.quantity && why.trim().length >= 3 && files.length > 0;
  return (
    <ActionForm
      title="اصلاح گرید ترخیص"
      testId="correct-dialog"
      lead={`ترخیص فعلی پس گرفته و با گرید درست دوباره ثبت می‌شود. جمع باید ${pieces(record.quantity)} باشد؛ اگر بخشی به انبار رفته و ترخیص متوقف است، فقط بخش دریافت‌نشده. گرید بالاتر بازرسی دوباره می‌خواهد.`}
      action={action}
      ready={ready}
      submit="ثبت اصلاح"
      fields={rowFields("replacements", (lines ?? []).map((l) => l.label))}
      onSubmit={() => action.run((key) => send8(`/quality/release-records/${record.release_record_id}/correct`, g8.correction, {
        reason: why.trim(), evidence_document_revision_ids: files,
        replacements: (lines ?? []).map((l) => ({ grade_id: l.grade_id, quantity: l.quantity, ...(l.deviation_permit_id ? { deviation_permit_id: l.deviation_permit_id } : {}) })),
      }, key, record.row_version), AFTER)}
      onClose={onClose}
    >
      <NotRead of={[inspection, spec, ...(grades.failed ? [{ isError: true, error: null }] : [])]} what="گریدهای استاندارد این کالا" then="اصلاح ثبت نمی‌شود" />
      <SplitRows legend="گرید درست" split={split} onChange={setSplit} rules={rules} testId="correct" onlyGood />
      <p className={sum > record.quantity ? "notice notice--error" : "field__hint"} role="status">تعیین‌شده: {pieces(sum)} از {pieces(record.quantity)}</p>
      <WhyField value={why} onChange={setWhy} />
      <EvidenceField path={`/quality/release-records/${record.release_record_id}`} value={files} onChange={setFiles} required />
    </ActionForm>
  );
}

function BlockedDialog({ record, hold, goods, onClose }: { record: ReleaseRecord; hold: ProductHold; goods: Goods; onClose: () => void }) {
  const action = useAction();
  const names = useDefectNames();
  const cases = useCases(goods);
  const [kind, setKind] = useState("");
  const [amount, setAmount] = useState("");
  const [defect, setDefect] = useState("");
  const [caseId, setCaseId] = useState("");
  const [scrap, setScrap] = useState(false);
  const [why, setWhy] = useState("");
  const usable = (names.data?.items ?? []).filter((d) => d.status === "APPROVED" && d.applies_to !== "MATERIAL");
  const needCase = usable.find((d) => d.defect_id === defect)?.severity === "CRITICAL";
  const n = whole(amount);
  const ready = kind !== "" && n !== null && why.trim().length >= 3 && (kind !== "SCRAP" || scrap) && (!needCase || caseId !== "");
  const body = { product_hold_id: hold.product_hold_id, kind, quantity: n, reason: why.trim(), ...(defect ? { defect_id: defect } : {}), ...(caseId ? { ncr_id: caseId } : {}), ...(kind === "SCRAP" ? { scrap_confirmed: scrap } : {}) };
  return (
    <ActionForm title="تصمیم درباره کالای متوقف در انبار" testId="blocked-dialog" lead="کالا با این تصمیم از انبار برای بازکاری یا ضایعات خارج می‌شود. خروج آن را انبار ثبت می‌کند." action={action} ready={ready} submit="ثبت تصمیم" onSubmit={() => action.run((key) => send8(`/quality/release-records/${record.release_record_id}/blocked-goods-dispositions`, g8.blocked, body, key, hold.row_version), AFTER)} onClose={onClose}>
      <fieldset className="p8choice">
        <legend className="field__label">تصمیم</legend>
        {(["REWORK", "SCRAP"] as const).map((k) => <label key={k}><input type="radio" name="blocked-kind" value={k} checked={kind === k} onChange={() => { setKind(k); }} data-testid={`blocked-${k}`} /> {QC_KIND[k]?.label}</label>)}
      </fieldset>
      <Field label="تعداد">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="blocked-qty" />}</Field>
      <NotRead of={[names]} what="نوع عیب‌ها" />
      <Field label="نوع عیب">
        {(id) => (
          <select id={id} className="input" value={defect} onChange={(e) => { setDefect(e.target.value); }}>
            <option value="">بدون نوع عیب</option>
            {usable.map((d) => <option key={d.defect_id} value={d.defect_id}>{d.name_fa}</option>)}
          </select>
        )}
      </Field>
      <CaseField goods={goods} from={cases} required={needCase} value={caseId} onChange={setCaseId} />
      {kind === "SCRAP" ? <label className="p8confirm"><input type="checkbox" checked={scrap} onChange={(e) => { setScrap(e.target.checked); }} data-testid="blocked-confirm" /> ضایعات شدن این کالا را تأیید می‌کنم؛ برگشت ندارد.</label> : null}
      <WhyField value={why} onChange={setWhy} />
    </ActionForm>
  );
}

function EndBlockedDialog({ b, onClose }: { b: BlockedGoods; onClose: () => void }) {
  const action = useAction();
  return (
    <ReasonDialog
      plain
      fields={FIELDS}
      title="پایان باقی‌مانده تصمیم"
      description="برای کالایی که دیگر در انبار نیست و خارج هم نمی‌شود. تا وقتی کالایی از این ترخیص در انبار باشد، پذیرفته نمی‌شود."
      submitLabel="پایان"
      action={action}
      testId="blocked-end-dialog"
      onClose={onClose}
      onSubmit={async (reason) => !!(await action.run((key) => send8(`/quality/blocked-goods-dispositions/${b.blocked_goods_disposition_id}/end`, g8.blocked, { reason }, key, b.row_version), AFTER))}
    />
  );
}

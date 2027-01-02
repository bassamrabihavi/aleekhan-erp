// Page 25 (08.5): the inspection of counted pieces. The inspector names the standard of the customer, records what he finds and
// proposes how many pieces have which grade; the quality manager, who did not work on it, splits the quantity into good (with a
// grade per part), rework, held and scrap. A lower grade than ordered is marked and needs an approved permit; a critical defect
// releases nothing and needs an open case. The server keeps every one of these rules.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g8, get8, K8, PERM8, send8, type Inspection, type QcDisposition, type QcSubmission, type ReturnReinspection } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { QC_KIND, rowFields, whole } from "../lib/labels08qa";
import { lineBody, pieces, splitLines, splitSum, type Split, type SplitLine, type SplitRules } from "../lib/qcSplit";
import { useCases, useCriticalOfSubmission, useDefectNames, useFoundDefects, useGrades, usePermits, useRequiredGradeNow, useRevision, type Goods, type Grades } from "../lib/queries08";
import { useAction } from "../lib/useAction";
import { NotRead } from "./notRead";
import { ActualGrade, EvidenceField, GradeCriteria, RequiredGradeText, SplitRows, StandardField } from "./qcParts";
import { CaseField, InspectionView, ReplacedCritical } from "./qualityInspection";

const AFTER = [K8.all];

/** Starts the inspection of a submission or of returned goods. */
export function StartInspection({ path, subject, onStarted }: { path: string; subject: Record<string, string>; onStarted: (id: string) => void }) {
  const action = useAction();
  const [spec, setSpec] = useState("");
  const [note, setNote] = useState("");
  return (
    <form
      className="form p8form"
      data-testid="start-form"
      onSubmit={(e) => {
        e.preventDefault();
        const body = { ...subject, spec_revision_id: spec || null, ...(note.trim() ? { note: note.trim() } : {}) };
        void action.run((key) => send8(path, g8.inspection, body, key), AFTER).then((r) => { if (r) onStarted(r.data.inspection_id); });
      }}
    >
      <StandardField value={spec} onChange={setSpec} />
      <Field label="یادداشت">{(id) => <input id={id} className="input" maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="start-note" />}</Field>
      <div className="form__actions p8form__wide"><button type="submit" className="btn btn--primary" disabled={action.pending} data-testid="inspection-start">شروع بازرسی</button></div>
      <div className="p8form__wide"><ActionError error={action.error} fields={rowFields("lines", [])} plain /></div>
    </form>
  );
}

/** One inspection of products. `sub`: the submission it looks at; `back`: the returned goods instead. */
export function ProductInspection({ goods, inspectionId, sub, back, onClose }: { goods: Goods; inspectionId: string; sub: QcSubmission | null; back: ReturnReinspection | null; onClose: () => void }) {
  const { can } = useAuth();
  const grades = useGrades();
  const facts = (i: Inspection): [string, ReactNode][] => {
    const rows: [string, ReactNode][] = [["گرید لازم سفارش", <RequiredGradeText key="r" r={i.required_grade} />]];
    if (i.inspected_quantity !== null) rows.push(["تعداد بازرسی‌شده", pieces(i.inspected_quantity)]);
    return rows;
  };
  const gives = back !== null || (sub?.is_final_gate ?? false);
  return (
    <InspectionView
      goods={goods}
      inspectionId={inspectionId}
      facts={facts}
      extra={(i) => i.status === "DRAFT" || i.status === "SUBMITTED" ? <GradeProposal i={i} gives={gives} grades={grades} /> : null}
      decision={can(PERM8.dispositionDecide) ? (i) => back ? <ReturnDecision i={i} back={back} goods={goods} grades={grades} /> : sub ? <QcDecision i={i} sub={sub} goods={goods} grades={grades} /> : null : null}
      after={(i) => back ? <ReturnAnswer back={back} i={i} grades={grades} /> : <DecisionMade i={i} grades={grades} />}
      onClose={onClose}
    />
  );
}

// ------------------------------------------------------------------------------------------- the proposed grades
function useSheet(i: Inspection) {
  return useQuery({
    queryKey: [...K8.inspections, "grades", i.inspection_id],
    queryFn: async ({ signal }) => (await get8(`/quality/inspections/${i.inspection_id}/actual-grades`, g8.sheet, undefined, signal)).data,
  });
}

function GradeProposal({ i, gives, grades }: { i: Inspection; gives: boolean; grades: Grades }) {
  const { can } = useAuth();
  const sheet = useSheet(i);
  const spec = useRevision(i.spec_revision_id);
  const action = useAction();
  const [typed, setTyped] = useState<Readonly<Record<string, string>>>({});
  const named = spec.data?.grade_criteria ?? [];
  const offered = grades.ranked.filter((g) => named.some((c) => c.grade_id === g.grade_id));
  const rows = offered.flatMap((g) => (typed[g.grade_id] ?? "").trim() ? [{ g, n: whole(typed[g.grade_id] ?? "") }] : []);
  const ready = rows.length > 0 && rows.every((r) => r.n !== null);
  return (
    <section className="p8part" aria-label="گرید پیشنهادی" data-testid="proposal">
      <h3 className="dialog__sub">گرید واقعی، پیشنهاد بازرس</h3>
      {!gives ? <p className="field__hint" data-testid="proposal-middle">این تحویل از ایستگاه میانی است؛ گرید فقط در بازرسی نهایی داده می‌شود.</p> : null}
      {gives && !i.spec_revision_id ? <p className="field__hint">بازرسی بدون استاندارد مشتری شروع شده است؛ گریدی پیشنهاد نمی‌شود.</p> : null}
      {gives && i.spec_revision_id ? (
        <>
          {spec.isSuccess && grades.ready ? <GradeCriteria criteria={named} chars={spec.data.characteristics} grades={grades} /> : null}
          <DataView query={sheet} loading="در حال دریافت گریدها…" errorTitle="گرید پیشنهادی دریافت نشد" isEmpty={(d) => d.lines.length === 0} empty={{ title: "هنوز گریدی پیشنهاد نشده است." }}>
            {(d) => (
              <ul className="plain-list">
                {d.lines.map((x) => <li key={x.grade_result_id} data-testid="proposal-row"><ActualGrade id={x.grade_id} required={i.required_grade} grades={grades} /> · {pieces(x.quantity)}</li>)}
                {d.ungraded_quantity > 0 ? <li className="muted">بدون گرید: {pieces(d.ungraded_quantity)}</li> : null}
              </ul>
            )}
          </DataView>
          {can(PERM8.gradePropose) && offered.length > 0 ? (
            <form
              className="form p8form"
              data-testid="proposal-form"
              onSubmit={(e) => {
                e.preventDefault();
                const lines = rows.map((r) => ({ grade_id: r.g.grade_id, quantity: r.n }));
                void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/propose-grades`, g8.sheet, { lines }, key, i.row_version), [K8.inspections]).then((ok) => { if (ok) setTyped({}); });
              }}
            >
              {offered.map((g) => (
                <Field key={g.grade_id} label={`تعداد گرید \u2066${g.code}\u2069`} {...(grades.lower(g.grade_id, i.required_grade) ? { hint: "پایین‌تر از گرید سفارش" } : {})}>
                  {(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={typed[g.grade_id] ?? ""} onChange={(e) => { setTyped({ ...typed, [g.grade_id]: e.target.value }); }} data-testid="proposal-qty" data-grade={g.code} />}
                </Field>
              ))}
              <div className="form__actions p8form__wide"><button type="submit" className="btn btn--outline" disabled={!ready || action.pending} data-testid="proposal-submit">ثبت گرید پیشنهادی</button></div>
              <div className="p8form__wide"><ActionError error={action.error} fields={rowFields("lines", rows.map((r) => `گرید ${r.g.code}`))} plain /></div>
            </form>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- the decision
/** What a split may hold on this inspection, and what stands against a release. */
function useRules(i: Inspection, gives: boolean, hold: boolean, grades: Grades): { rules: SplitRules; critical: boolean; ready: boolean; said: ReactNode; again: () => void } {
  const found = useFoundDefects(i);
  const seen = useCriticalOfSubmission(i);
  const names = useDefectNames();
  const spec = useRevision(i.spec_revision_id);
  const permits = usePermits(i.serial_id ?? "");
  // the order may have changed since the inspection began; the server compares with the grade of now (REV-1414)
  const now = useRequiredGradeNow(gives ? i.serial_id : null);
  const wanted = now.data?.required_grade ?? i.required_grade;
  const all = found.data?.items ?? [];
  const replaced = new Set(all.map((d) => d.supersedes_inspection_defect_id));
  const live = all.some((d) => d.severity === "CRITICAL" && !replaced.has(d.inspection_defect_id));
  const named = spec.data?.grade_criteria ?? [];
  const noGood = live ? "عیب بحرانی ثبت شده است؛ هیچ تعدادی از این بازرسی ترخیص نمی‌شود."
    : gives && !i.spec_revision_id ? "بازرسی بدون استاندارد مشتری انجام شده است؛ کالا گرید نمی‌گیرد و ترخیص نمی‌شود." : null;
  const changed = !!now.data && !!i.required_grade && (now.data.required_grade.grade_id !== i.required_grade.grade_id || now.data.required_grade.required_grade_text !== i.required_grade.required_grade_text);
  return {
    critical: seen.critical,
    again: () => { void now.refetch(); void permits.refetch(); },
    said: (
      <>
        {found.isError || seen.failed ? <p className="notice notice--error p8form__wide" role="alert" data-testid="decision-unread">عیب‌های بازرسی‌های این کالا دریافت نشد؛ تصمیم ثبت نمی‌شود.</p> : null}
        {gives && (spec.isError || grades.failed) ? <p className="notice notice--error p8form__wide" role="alert">گریدهای استاندارد این کالا دریافت نشد؛ تصمیم ثبت نمی‌شود.</p> : null}
        {changed ? <p className="notice notice--warning p8form__wide" role="status" data-testid="decision-grade-changed">گرید سفارش بعد از شروع بازرسی تغییر کرده است. گرید فعلی: <RequiredGradeText r={wanted} />. مقایسه با گرید فعلی است.</p> : null}
        {now.isError ? <div className="p8form__wide"><NotRead of={[now]} what="گرید فعلی سفارش" then="مقایسه با گرید زمان بازرسی است و سرور با گرید فعلی می‌سنجد" /></div> : null}
      </>
    ),
    ready: found.isSuccess && seen.ready && grades.ready && (!i.spec_revision_id || !gives || spec.isSuccess),
    rules: {
      grades: gives ? grades.ranked.filter((g) => named.some((c) => c.grade_id === g.grade_id)) : null,
      noGood,
      hold,
      isLower: (id) => grades.lower(id, wanted) === true,
      permits: (permits.data?.items ?? []).filter((p) => p.kind === "GRADE_DIFFERENCE"),
      defects: (names.data?.items ?? []).filter((d) => d.status === "APPROVED" && d.applies_to !== "MATERIAL"),
      unread: { permits: permits.isError, defects: names.isError },
    },
  };
}

/** The case is compulsory after a critical defect in any inspection of the submission and with a critical code on a row. */
const criticalRow = (lines: readonly SplitLine[] | null, rules: SplitRules): boolean => (lines ?? []).some((l) => rules.defects.find((d) => d.defect_id === l.defect_id)?.severity === "CRITICAL");

function QcDecision({ i, sub, goods, grades }: { i: Inspection; sub: QcSubmission; goods: Goods; grades: Grades }) {
  const action = useAction();
  const sheet = useSheet(i);
  const { rules, critical, ready: read, said, again } = useRules(i, sub.is_final_gate, true, grades);
  const cases = useCases(goods);
  const [fresh, setFresh] = useState<Split>({});
  const [held, setHeld] = useState<Split>({});
  const [caseId, setCaseId] = useState("");
  const [note, setNote] = useState("");
  const fromHeld = { ...rules, hold: false };
  const a = splitLines(fresh, rules);
  const b = splitLines(held, fromHeld);
  const lines = a && b ? [...a.map((l) => ({ ...l, source: "UNDECIDED" })), ...b.map((l) => ({ ...l, source: "HELD" }))] : null;
  const over = splitSum(fresh) > sub.undecided_quantity || splitSum(held) > sub.held_quantity;
  const needCase = critical || criticalRow(a, rules) || criticalRow(b, rules);
  const ready = read && lines !== null && lines.length > 0 && !over && note.trim().length >= 3 && (!needCase || caseId !== "");
  const proposed = sheet.data?.lines.filter((x) => x.state === "PROPOSED") ?? [];
  return (
    <section className="p8part" aria-label="تصمیم مدیر کیفیت" data-testid="decision">
      <h3 className="dialog__sub">تصمیم مدیر کیفیت</h3>
      <ReplacedCritical i={i} goods={goods} />
      <form
        className="form p8form"
        data-testid="decision-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!lines) return;
          const body = { lines: lines.map((l) => ({ ...lineBody(l), kind: l.kind, source: l.source, ...(caseId ? { ncr_id: caseId } : {}) })), note: note.trim() };
          void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/decide-disposition`, g8.disposition, body, key, i.row_version), AFTER).then((ok) => { if (!ok) again(); });
        }}
      >
        {said}
        <div className="p8form__wide">
          <SplitRows legend={`تعداد بی‌تکلیف: ${pieces(sub.undecided_quantity)}`} split={fresh} onChange={setFresh} rules={rules} />
          {proposed.length > 0 && rules.noGood === null ? (
            <button type="button" className="btn btn--link btn--small" onClick={() => { setFresh({ ...fresh, ...Object.fromEntries(proposed.map((x) => [x.grade_id, { qty: String(x.quantity), permit: fresh[x.grade_id]?.permit ?? "", defect: "" }])) }); }} data-testid="decision-take-proposal">آوردن گرید پیشنهادی بازرس</button>
          ) : null}
          {sub.held_quantity > 0 ? <SplitRows legend={`تعداد نگه‌داشته: ${pieces(sub.held_quantity)}`} split={held} onChange={setHeld} rules={fromHeld} testId="split-held" /> : null}
          <p className={over ? "notice notice--error" : "field__hint"} role="status" data-testid="decision-sum">
            {over ? "جمع از تعداد موجود بیشتر است." : `تعیین‌شده: ${pieces(splitSum(fresh) + splitSum(held))}. باقی‌مانده بدون تغییر می‌ماند: ${pieces(sub.undecided_quantity - splitSum(fresh))} بی‌تکلیف${sub.held_quantity > 0 ? ` و ${pieces(sub.held_quantity - splitSum(held))} نگه‌داشته` : ""}.`}
          </p>
        </div>
        <CaseField goods={goods} inspectionId={i.inspection_id} from={cases} required={needCase} value={caseId} onChange={setCaseId} />
        <Field label="یادداشت تصمیم (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="decision-note" />}</Field>
        <div className="form__actions p8form__wide"><button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="decision-submit">ثبت تصمیم</button></div>
        <div className="p8form__wide"><ActionError error={action.error} fields={rowFields("lines", (lines ?? []).map((l) => l.label))} plain /></div>
      </form>
    </section>
  );
}

/** The decision that stands, and its way back: the whole decision, with evidence, while nothing of it moved on. */
function DecisionMade({ i, grades }: { i: Inspection; grades: Grades }) {
  const { can } = useAuth();
  const names = useDefectNames();
  const [undo, setUndo] = useState(false);
  const q = useQuery({
    queryKey: [...K8.inspections, "disposition", i.inspection_id],
    queryFn: async ({ signal }) => (await get8(`/quality/inspections/${i.inspection_id}/disposition`, g8.disposition, undefined, signal)).data,
  });
  return (
    <section className="p8part" aria-label="تصمیم ثبت‌شده" data-testid="decision-made">
      <h3 className="dialog__sub">تصمیم ثبت‌شده</h3>
      <DataView query={q} loading="در حال دریافت تصمیم…" errorTitle="تصمیم دریافت نشد">
        {(d) => (
          <>
            <ul className="plain-list">
              {d.lines.map((l) => (
                <li key={l.line_no} className={d.reversal ? "p8old" : undefined} data-testid="decision-line">
                  <StatusChip {...toneLabel(QC_KIND, l.kind)} /> {pieces(l.quantity)}{l.grade_id ? <> · گرید <ActualGrade id={l.grade_id} required={i.required_grade} grades={grades} /></> : null}{l.defect_id ? ` · ${names.data?.items.find((c) => c.defect_id === l.defect_id)?.name_fa ?? "عیب ثبت‌شده"}` : ""}{l.source === "HELD" ? " · از تعداد نگه‌داشته" : ""}{l.note ? ` · ${l.note}` : ""}
                </li>
              ))}
            </ul>
            <p className="field__hint">ثبت: {formatJalaliDateTime(d.decided_at)}</p>
            {d.reversal ? <p className="notice notice--warning" data-testid="decision-reversed">این تصمیم برگردانده شد: {d.reversal.reason} · {formatJalaliDateTime(d.reversal.reversed_at)}</p> : null}
            {!d.reversal && can(PERM8.dispositionReverse) ? <div className="form__actions"><button type="button" className="btn btn--danger btn--small" onClick={() => { setUndo(true); }} data-testid="decision-reverse">برگرداندن تصمیم</button></div> : null}
            {undo ? <ReverseDialog i={i} d={d} onClose={() => { setUndo(false); }} /> : null}
          </>
        )}
      </DataView>
    </section>
  );
}

function ReverseDialog({ i, d, onClose }: { i: Inspection; d: QcDisposition; onClose: () => void }) {
  const action = useAction();
  const [why, setWhy] = useState("");
  const [files, setFiles] = useState<string[]>([]);
  return (
    <Dialog title="برگرداندن تصمیم" onClose={onClose} testId="reverse-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run((key) => send8(`/quality/dispositions/${d.disposition_id}/reverse`, g8.disposition, { reason: why.trim(), evidence_document_revision_ids: files }, key, i.row_version), AFTER).then((ok) => { if (ok) onClose(); });
        }}
      >
        <p className="lead">همه تصمیم با همه ترخیص‌هایش برمی‌گردد و کالا دوباره بی‌تکلیف می‌شود. اگر کالا جابه‌جا یا بازکاری شده باشد، برگشت پذیرفته نمی‌شود.</p>
        <Field label="دلیل (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); }} data-testid="reverse-reason" />}</Field>
        <EvidenceField path={`/quality/dispositions/${d.disposition_id}`} value={files} onChange={setFiles} required />
        <ActionError error={action.error} fields={rowFields("lines", [])} plain />
        <div className="form__actions">
          <button type="submit" className="btn btn--danger" disabled={why.trim().length < 3 || files.length === 0 || action.pending} data-testid="reverse-submit">برگرداندن</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- returned goods
/** Every counted piece gets an answer; each part names the release it left with. */
function ReturnDecision({ i, back, goods, grades }: { i: Inspection; back: ReturnReinspection; goods: Goods; grades: Grades }) {
  const action = useAction();
  const { rules, critical, ready: read, said, again } = useRules(i, true, false, grades);
  const cases = useCases(goods);
  const [splits, setSplits] = useState<Readonly<Record<string, Split>>>({});
  const [scrap, setScrap] = useState(false);
  const [caseId, setCaseId] = useState("");
  const [note, setNote] = useState("");
  const from = back.original_release_record_ids;
  const per = from.map((id) => ({ id, lines: splitLines(splits[id] ?? {}, rules) }));
  const parts = per.every((x) => x.lines !== null) ? per.flatMap((x) => (x.lines ?? []).map((l) => ({ l, id: x.id }))) : null;
  const sum = from.reduce((n, id) => n + splitSum(splits[id] ?? {}), 0);
  const total = back.counted_quantity.quantity;
  const scrapped = (parts ?? []).some((p) => p.l.kind === "SCRAP");
  const needCase = critical || criticalRow(parts?.map((p) => p.l) ?? null, rules);
  const ready = read && parts !== null && sum === total && note.trim().length >= 3 && (!needCase || caseId !== "") && (!scrapped || scrap);
  return (
    <section className="p8part" aria-label="تصمیم مدیر کیفیت" data-testid="decision">
      <h3 className="dialog__sub">تصمیم درباره کالای برگشتی</h3>
      <ReplacedCritical i={i} goods={goods} />
      <form
        className="form p8form"
        data-testid="decision-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!parts) return;
          const body = {
            inspection_row_version: i.row_version,
            parts: parts.map(({ l, id }) => ({ ...lineBody(l), outcome: l.kind, original_release_record_id: id, ...(l.kind === "SCRAP" ? { scrap_confirmed: scrap } : {}) })),
            note: note.trim(),
            ...(caseId ? { ncr_id: caseId } : {}),
          };
          void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/decide-return`, g8.returnDecision, body, key, back.row_version), AFTER).then((ok) => { if (!ok) again(); });
        }}
      >
        {said}
        <div className="p8form__wide">
          {from.map((id, n) => <SplitRows key={id} legend={from.length === 1 ? `شمارش‌شده: ${pieces(total)}` : `از ترخیص ${pieces(n + 1).replace(" عدد", "")}`} split={splits[id] ?? {}} onChange={(s) => { setSplits({ ...splits, [id]: s }); }} rules={rules} />)}
          <p className={sum > total ? "notice notice--error" : "field__hint"} role="status" data-testid="decision-sum">{sum === total ? "همه تعداد برگشتی تعیین شد." : `تعیین‌شده: ${pieces(sum)} از ${pieces(total)}. همه تعداد باید تعیین شود.`}</p>
        </div>
        {scrapped ? <label className="p8form__wide p8confirm"><input type="checkbox" checked={scrap} onChange={(e) => { setScrap(e.target.checked); }} data-testid="decision-scrap" /> ضایعات شدن این کالا را تأیید می‌کنم؛ برگشت ندارد.</label> : null}
        <CaseField goods={goods} inspectionId={i.inspection_id} from={cases} required={needCase} value={caseId} onChange={setCaseId} />
        <Field label="یادداشت تصمیم (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="decision-note" />}</Field>
        <div className="form__actions p8form__wide"><button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="decision-submit">ثبت تصمیم</button></div>
        <div className="p8form__wide"><ActionError error={action.error} fields={rowFields("parts", (parts ?? []).map((p) => p.l.label))} plain /></div>
      </form>
    </section>
  );
}

function ReturnAnswer({ back, i, grades }: { back: ReturnReinspection; i: Inspection; grades: Grades }) {
  const d = back.disposition;
  if (!d) return null;
  return (
    <section className="p8part" aria-label="تصمیم ثبت‌شده" data-testid="decision-made">
      <h3 className="dialog__sub">تصمیم ثبت‌شده</h3>
      <ul className="plain-list">
        {d.parts.map((p) => <li key={p.part_no} data-testid="decision-line"><StatusChip {...toneLabel(QC_KIND, p.outcome)} /> {pieces(p.quantity)}{p.grade_id ? <> · گرید <ActualGrade id={p.grade_id} required={i.required_grade} grades={grades} /></> : null}{p.note ? ` · ${p.note}` : ""}</li>)}
      </ul>
      <p className="field__hint">ثبت: {formatJalaliDateTime(d.decided_at)}</p>
    </section>
  );
}

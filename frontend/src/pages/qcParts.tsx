// Page 25 (08.5): the parts that the decision on a submission, on returned goods and the correction of a release share - a grade
// beside the grade of the order, the split of a counted quantity (DEC-150: good, rework, held, scrap), the standard of the
// customer, and the evidence files of a record. The numbers are sums for the eye only: the server checks every line.
import { useState, type ReactNode } from "react";

import { g8, type Characteristic, type RequiredGrade } from "../api/phase08";
import { DataView } from "../components/DataView";
import { Field } from "../components/Form";
import { StatusChip } from "../components/StatusChip";
import { GOOD, NONE, pieces, WASTE, type Part, type Split, type SplitRules } from "../lib/qcSplit";
import { useAllPages } from "../lib/queries06";
import { useProductStandards, type Grades } from "../lib/queries08";
import { EvidenceUpload, ScanNote, ScanState } from "./evidenceUpload";

/** The grade the order asks for, in the words of the order. */
export function RequiredGradeText({ r }: { r: RequiredGrade | null | undefined }) {
  if (!r) return <span className="muted">نامعلوم</span>;
  if (r.mapping === "NO_REQUIREMENT") return <span className="muted">سفارش گرید ندارد</span>;
  return <><bdi dir="ltr">{r.required_grade_text}</bdi>{r.mapping === "NOT_MAPPED" ? <span className="muted"> (جزو گریدهای مصوب نیست)</span> : null}</>;
}

/** An actual grade; marked when it is lower than the grade of the order. */
export function ActualGrade({ id, required, grades }: { id: string; required: RequiredGrade | null | undefined; grades: Grades }) {
  return (
    <span className="p8grade">
      <bdi dir="ltr">{grades.code(id)}</bdi>
      {grades.lower(id, required) ? <StatusChip tone="danger" label="پایین‌تر از سفارش" testId="grade-lower" /> : null}
    </span>
  );
}

// ------------------------------------------------------------------------------------------- the standard of the customer
/** The inspector names the standard; which one a running order uses is not decided, so the page does not choose it. */
export function StandardField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const q = useProductStandards();
  const usable = (q.data?.items ?? []).filter((s) => s.approved_revision_id);
  const hint = q.isError ? "استانداردها دریافت نشد." : q.isSuccess && usable.length === 0 ? "هنوز استاندارد محصول تأییدشده‌ای ثبت نشده است؛ بدون آن کالا گرید نمی‌گیرد." : "استاندارد همان مشتری را انتخاب کنید. بدون استاندارد کالا گرید نمی‌گیرد و ترخیص نمی‌شود.";
  return (
    <Field label="استاندارد مشتری" hint={hint}>
      {(id) => (
        <select id={id} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="start-standard">
          <option value="">بدون استاندارد</option>
          {usable.map((s) => <option key={s.spec_id} value={s.approved_revision_id ?? ""}>{s.title_fa} · {s.code}</option>)}
        </select>
      )}
    </Field>
  );
}

/** The criteria of each grade, as the standard of the customer says. */
export function GradeCriteria({ criteria, chars, grades }: { criteria: { grade_id: string; characteristic_no: number | null; criterion_fa: string }[]; chars: Characteristic[]; grades: Grades }) {
  const named = grades.ranked.filter((g) => criteria.some((c) => c.grade_id === g.grade_id));
  if (named.length === 0) return <p className="field__hint" data-testid="criteria-empty">این استاندارد معیار هیچ گریدی را ندارد؛ با آن گرید داده نمی‌شود.</p>;
  return (
    <dl className="p8facts" data-testid="criteria">
      {named.map((g) => (
        <div key={g.grade_id}>
          <dt>گرید <bdi dir="ltr">{g.code}</bdi></dt>
          <dd>{criteria.filter((c) => c.grade_id === g.grade_id).map((c) => {
            const of = chars.find((x) => x.characteristic_no === c.characteristic_no)?.name_fa;
            return of ? `${of}: ${c.criterion_fa}` : c.criterion_fa;
          }).join("؛ ")}</dd>
        </div>
      ))}
    </dl>
  );
}

// ------------------------------------------------------------------------------------------- the split of a quantity
export function SplitRows({ legend, split, onChange, rules, testId = "split", onlyGood = false }: { legend: string; split: Split; onChange: (s: Split) => void; rules: SplitRules; testId?: string; onlyGood?: boolean }) {
  const set = (key: string, over: Partial<Part>) => { onChange({ ...split, [key]: { ...(split[key] ?? NONE), ...over } }); };
  const number = (key: string, label: ReactNode) => (
    <label className="p8split__qty">
      <span>{label}</span>
      <input className="input" inputMode="numeric" dir="ltr" value={split[key]?.qty ?? ""} onChange={(e) => { set(key, { qty: e.target.value }); }} data-testid={`${testId}-qty`} data-part={key} />
    </label>
  );
  return (
    <fieldset className="p8split" data-testid={testId}>
      <legend className="field__label">{legend}</legend>
      {rules.noGood !== null ? <p className="notice notice--warning" data-testid={`${testId}-no-good`}>{rules.noGood}</p> : null}
      {rules.noGood === null && rules.grades === null ? <div className="p8split__row">{number(GOOD, "سالم")}</div> : null}
      {rules.noGood === null ? rules.grades?.map((g) => {
        const lower = rules.isLower(g.grade_id);
        const used = (split[g.grade_id]?.qty ?? "").trim() !== "";
        return (
          <div key={g.grade_id} className="p8split__row">
            {number(g.grade_id, <>سالم، گرید <bdi dir="ltr">{g.code}</bdi></>)}
            {lower && used ? (
              <label className="p8split__more">
                <span>مجوز ارسال گرید پایین‌تر (لازم)</span>
                <select className="input" value={split[g.grade_id]?.permit ?? ""} onChange={(e) => { set(g.grade_id, { permit: e.target.value }); }} data-testid={`${testId}-permit`}>
                  <option value="">{rules.permits.some((p) => p.accepted_grade_id === g.grade_id) ? "انتخاب کنید" : rules.unread?.permits ? "مجوزها دریافت نشد" : "مجوز تأییدشده‌ای نیست"}</option>
                  {rules.permits.filter((p) => p.accepted_grade_id === g.grade_id).map((p) => <option key={p.deviation_permit_id} value={p.deviation_permit_id}>{p.permit_no} · مانده {pieces(p.remaining_quantity)}</option>)}
                </select>
              </label>
            ) : null}
            {lower ? <StatusChip tone="danger" label="پایین‌تر از سفارش" testId={`${testId}-lower`} /> : null}
          </div>
        );
      }) : null}
      {WASTE.filter(([k]) => !onlyGood && (k !== "HOLD" || rules.hold)).map(([k, label]) => (
        <div key={k} className="p8split__row">
          {number(k, label)}
          {k !== "HOLD" && (split[k]?.qty ?? "").trim() !== "" ? (
            <label className="p8split__more">
              <span>نوع عیب</span>
              <select className="input" value={split[k]?.defect ?? ""} onChange={(e) => { set(k, { defect: e.target.value }); }} data-testid={`${testId}-defect`} data-part={k}>
                <option value="">{rules.unread?.defects ? "نوع عیب‌ها دریافت نشد" : "بدون نوع عیب"}</option>
                {rules.defects.map((d) => <option key={d.defect_id} value={d.defect_id}>{d.name_fa}</option>)}
              </select>
            </label>
          ) : null}
        </div>
      ))}
    </fieldset>
  );
}

// ------------------------------------------------------------------------------------------- evidence of a record
/** The files of this record, brought here (DEC-169) or registered by document control; the person ticks those that prove his action. */
export function EvidenceField({ path, value, onChange, required }: { path: string; value: readonly string[]; onChange: (v: string[]) => void; required: boolean }) {
  const [asked] = useState(path); // one record per dialog
  const q = useAllPages(["p8", "files"], `${asked}/files`, g8.filePage);
  return (
    <fieldset className="p8choice p8choice--list" data-testid="evidence">
      <legend className="field__label">مدرک {required ? "(لازم)" : "(اختیاری)"}</legend>
      <DataView query={q} loading="در حال دریافت فایل‌ها…" errorTitle="فایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فایلی برای این سند ثبت نشده است.", hint: required ? "این اقدام مدرک می‌خواهد؛ فایل آن را همین‌جا بارگذاری کنید." : undefined }}>
        {(d) => (
          <>
            {d.items.map((f) => (
              <label key={f.document_revision_id}>
                <input type="checkbox" disabled={f.scan_status !== "CLEAN"} checked={value.includes(f.document_revision_id)} onChange={(e) => { onChange(e.target.checked ? [...value, f.document_revision_id] : value.filter((x) => x !== f.document_revision_id)); }} data-testid="evidence-file" />{" "}
                {f.title_fa} · <bdi dir="ltr">{f.original_name}</bdi>{" "}
                {f.scan_status === "CLEAN" ? <a href={`/api/v1${asked}/files/${f.document_revision_id}/content`} download>دانلود</a> : <ScanState f={f} />}
              </label>
            ))}
            <ScanNote files={d.items} onAgain={() => { void q.refetch(); }} />
          </>
        )}
      </DataView>
      <EvidenceUpload path={asked} after={[["p8", "files"]]} />
    </fieldset>
  );
}

// Page 24 (08.5): one inspection of a material lot on the real API of PHASE_08 - measurements against the standard of the
// material, defects, files, the submission of the inspector and the decision of the quality manager. The server keeps every
// rule (who inspected never decides, DEC-143; a critical defect needs an open case, DEC-153; a lot without an approved
// standard needs a written result and a reason, DEC-156); the dialog shows the refusal in Persian. Nothing recorded is
// changed: a correction is a new entry that names the one it replaces, and the replaced one stays visible.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { K6, type MaterialLot, type QualityHold } from "../api/phase06";
import { g7, get7, PERM7, type MeasuringInstrument } from "../api/phase07";
import { g8, get8, K8, PERM8, send8, type Characteristic, type FoundDefect, type LotDisposition, type LotInspection, type Measurement, type Ncr } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { HOLD_KIND, qty } from "../lib/labels06";
import { CALIBRATION, DISPOSITION, INSPECTION_STATUS, JUDGEMENT, NCR_STATE, SEVERITY, VISUAL, WITHOUT_STANDARD } from "../lib/labels08qa";
import { toLatinDigits } from "../lib/jalali";
import { fetchAllOptions } from "../lib/paging";
import { useAllPages } from "../lib/queries06";
import { useAction, type Action } from "../lib/useAction";

const AFTER = [K8.all, K6.qa, K6.stock];
const FIELDS: Readonly<Record<string, string>> = {
  characteristic_no: "مشخصه", sample_no: "شماره نمونه", value: "مقدار", visual_result: "نتیجه چشمی", instrument_id: "ابزار", uom: "واحد",
  defect_id: "نوع عیب", quantity: "مقدار", quantity_text: "مقدار", inspected_quantity: "مقدار بازرسی‌شده", inspected_quantity_text: "مقدار بازرسی‌شده",
  written_result: "نتیجه نوشته‌شده", note: "یادداشت", disposition: "تصمیم", quality_hold_id: "توقف", ncr_id: "پرونده عدم انطباق",
  without_standard_reason: "دلیل آزادسازی بدون استاندارد", inspection_id: "بازرسی", evidence_document_revision_ids: "فایل", material_lot_id: "لات",
};
/** Decimal text as the API takes it: Latin digits and a point. */
const decimal = (v: string): string => toLatinDigits(v).trim().replace("٫", ".").replace("/", ".");

/** «نتیجه اولیه» of a lot: where its newest inspection stands. */
export function InspectionState({ i }: { i: LotInspection | undefined }) {
  if (!i || i.status === "CANCELLED") return <span className="muted">بازرسی نشده</span>;
  if (i.status === "DECIDED" && i.incoming_disposition) return <span>{toneLabel(DISPOSITION, i.incoming_disposition).label}</span>;
  return <span>{toneLabel(INSPECTION_STATUS, i.status).label}</span>;
}

export function WithoutStandard({ testId = "qa-without-standard" }: { testId?: string }) {
  return <span className="chip chip--warning chip--inline" data-testid={testId} title="این لات بدون استاندارد تأییدشده و با دلیل مدیر کیفیت آزاد شده است.">{WITHOUT_STANDARD}</span>;
}

export function InspectionDialog({ lot, holds, inspectionId, onClose }: { lot: MaterialLot; holds: QualityHold[]; inspectionId: string; onClose: () => void }) {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K8.inspections, "one", inspectionId],
    queryFn: async ({ signal }) => (await get8(`/quality/inspections/${inspectionId}`, g8.inspection, undefined, signal)).data,
  });
  return (
    <Dialog title={`بازرسی لات ${lot.lot_no}`} onClose={onClose} testId="inspection-dialog">
      <DataView query={q} loading="در حال دریافت بازرسی…" errorTitle="بازرسی دریافت نشد">
        {(i) => {
          const write = i.status === "DRAFT" && can(PERM8.inspectionRecord);
          return (
            <>
              <Summary i={i} />
              <Measurements i={i} write={write} />
              <Defects i={i} lot={lot} write={write} />
              <Files i={i} write={write} />
              {write ? <Submission i={i} lot={lot} /> : null}
              {i.status === "SUBMITTED" && can(PERM8.incomingDecide) ? <Decision i={i} lot={lot} holds={holds} /> : null}
              {i.status === "SUBMITTED" && !can(PERM8.incomingDecide) ? <p className="notice notice--info" role="status" data-testid="inspection-waits">بازرسی ارسال شده است و تصمیم آن با مدیر کیفیت است.</p> : null}
            </>
          );
        }}
      </DataView>
      <div className="form__actions">
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>
    </Dialog>
  );
}

function Summary({ i }: { i: LotInspection }) {
  const rows: [string, ReactNode][] = [
    ["شماره", <bdi key="n" dir="ltr">{i.inspection_no}</bdi>],
    ["وضعیت", <StatusChip key="s" {...toneLabel(INSPECTION_STATUS, i.status)} testId="inspection-status" />],
    ["استاندارد", i.spec_revision_id ? "استاندارد تأییدشده این ماده" : "استاندارد تأییدشده ندارد"],
  ];
  if (i.inspected_quantity_text) rows.push(["مقدار بازرسی‌شده", `${qty(i.inspected_quantity_text, i.uom)} از ${qty(i.lot_quantity_text, i.uom)}`]);
  if (i.note) rows.push(["یادداشت بازرس", i.note]);
  if (i.written_result) rows.push(["نتیجه نوشته‌شده", i.written_result]);
  if (i.incoming_disposition) rows.push(["تصمیم", <StatusChip key="d" {...toneLabel(DISPOSITION, i.incoming_disposition)} testId="inspection-decision" />]);
  if (i.decision_note) rows.push(["یادداشت تصمیم", i.decision_note]);
  if (i.without_standard_reason) rows.push(["دلیل آزادسازی بدون استاندارد", i.without_standard_reason]);
  if (i.cancel_reason) rows.push(["دلیل لغو", i.cancel_reason]);
  return (
    <>
      <dl className="p8facts" data-testid="inspection-summary">
        {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      {i.lot_without_standard ? <p><WithoutStandard testId="inspection-without-standard" /></p> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------- measurements
const limits = (c: Characteristic): string => {
  if (c.kind === "VISUAL") return "چشمی";
  const parts = [c.lower ? `از ${toFaDigits(c.lower)}` : "", c.target ? `هدف ${toFaDigits(c.target)}` : "", c.upper ? `تا ${toFaDigits(c.upper)}` : ""].filter(Boolean);
  return parts.length > 0 ? `${parts.join("، ")}${c.uom ? ` ${c.uom}` : ""}` : "حدی تعیین نشده";
};

function Measurements({ i, write }: { i: LotInspection; write: boolean }) {
  const { can } = useAuth();
  const spec = useQuery({
    queryKey: [...K8.ref, "revision", i.spec_revision_id],
    enabled: !!i.spec_revision_id && can(PERM8.specRead),
    queryFn: async ({ signal }) => (await get8(`/quality/spec-revisions/${i.spec_revision_id ?? ""}`, g8.revision, undefined, signal)).data,
  });
  const rows = useAllPages([...K8.inspections, "measurements"], `/quality/inspections/${i.inspection_id}/measurements`, g8.measurementPage, {}, !!i.spec_revision_id);
  const [fix, setFix] = useState<Measurement | null>(null);
  if (!i.spec_revision_id) {
    return (
      <section className="p8part" aria-label="نتیجه اندازه‌گیری">
        <h3 className="dialog__sub">اندازه‌گیری‌ها</h3>
        <p className="notice notice--warning" data-testid="no-standard">این ماده استاندارد تأییدشده ندارد. بازرس نتیجه بازرسی چشمی را می‌نویسد و مدیر کیفیت برای آزادسازی دلیل ثبت می‌کند.</p>
      </section>
    );
  }
  const replaced = new Set((rows.data?.items ?? []).map((m) => m.supersedes_measurement_id));
  const chars = spec.data?.characteristics ?? [];
  const nameOf = (no: number): string => chars.find((c) => c.characteristic_no === no)?.name_fa ?? `مشخصه ${toFaDigits(no)}`;
  const missing = rows.isSuccess ? chars.filter((c) => !rows.data.items.some((m) => m.characteristic_no === c.characteristic_no)) : [];
  return (
    <section className="p8part" aria-label="اندازه‌گیری‌ها" data-testid="measurements">
      <h3 className="dialog__sub">اندازه‌گیری‌ها{spec.data ? ` · نسخه ${toFaDigits(spec.data.revision_no)} استاندارد` : ""}</h3>
      <DataView query={rows} loading="در حال دریافت اندازه‌گیری‌ها…" errorTitle="اندازه‌گیری‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز مقداری ثبت نشده است." }}>
        {(d) => (
          <TableWrap phoneScroll>
            <table className="p3table">
              <thead><tr><th scope="col">مشخصه</th><th scope="col">نمونه</th><th scope="col">مقدار</th><th scope="col">نتیجه</th><th scope="col">ابزار</th>{write ? <th scope="col">اصلاح</th> : null}</tr></thead>
              <tbody>
                {d.items.map((m) => {
                  const old = replaced.has(m.measurement_id);
                  return (
                    <tr key={m.measurement_id} className={old ? "p8old" : undefined} data-testid="measurement-row">
                      <td>{nameOf(m.characteristic_no)}</td>
                      <td>{toFaDigits(m.sample_no)}</td>
                      <td>{m.visual_result ? VISUAL[m.visual_result] : qty(m.value, m.uom)}</td>
                      <td>{old ? "جایگزین شد" : <StatusChip {...toneLabel(JUDGEMENT, m.judgement)} />}</td>
                      <td>{CALIBRATION[m.instrument_calibration] ?? "نامعلوم"}</td>
                      {write ? <td>{old ? "—" : <button type="button" className="btn btn--outline btn--small" onClick={() => { setFix(m); }} data-testid="measurement-fix">اصلاح</button>}</td> : null}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      {missing.length > 0 && spec.isSuccess ? <p className="field__hint" data-testid="measurements-missing">بدون مقدار: {missing.map((c) => c.name_fa).join("، ")}. برای آزادسازی همه مشخصه‌ها مقدار می‌خواهند.</p> : null}
      {write && chars.length > 0 ? <MeasurementForm key={fix?.measurement_id ?? "new"} i={i} chars={chars} fix={fix} onDone={() => { setFix(null); }} /> : null}
      {write && spec.isError ? <p className="notice notice--error" role="alert">مشخصه‌های استاندارد دریافت نشد؛ ثبت مقدار ممکن نیست.</p> : null}
    </section>
  );
}

function MeasurementForm({ i, chars, fix, onDone }: { i: LotInspection; chars: Characteristic[]; fix: Measurement | null; onDone: () => void }) {
  const { can } = useAuth();
  const action = useAction();
  const [no, setNo] = useState(String(fix?.characteristic_no ?? chars[0]?.characteristic_no ?? ""));
  const [sample, setSample] = useState(String(fix?.sample_no ?? 1));
  const [value, setValue] = useState("");
  const [tool, setTool] = useState("");
  const c = chars.find((x) => String(x.characteristic_no) === no);
  const visual = c?.kind === "VISUAL";
  const tools = useQuery({
    queryKey: [...K8.ref, "instruments"],
    enabled: can(PERM7.instrumentRead) && chars.some((x) => x.kind === "MEASURED"),
    queryFn: ({ signal }) => fetchAllOptions<MeasuringInstrument>(async (p) => (await get7("/maintenance/instruments", g7.instrumentPage, p, signal)).data, 20),
  });
  const sampleNo = Number(toLatinDigits(sample));
  const ready = !!c && value.trim() !== "" && Number.isInteger(sampleNo) && sampleNo > 0 && (!c.instrument_required || tool !== "");
  return (
    <form
      className="form p8form"
      data-testid="measurement-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!c) return;
        const body = {
          characteristic_no: c.characteristic_no, sample_no: sampleNo,
          ...(visual ? { visual_result: value } : { value: decimal(value), uom: c.uom }),
          ...(tool && !visual ? { instrument_id: tool } : {}),
          ...(fix ? { supersedes_measurement_id: fix.measurement_id } : {}),
        };
        void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/measurements`, g8.measurement, body, key), [K8.inspections]).then((ok) => {
          // the answer comes after the list was read again: what was typed meanwhile stays
          if (ok) { setValue((v) => (v === value ? "" : v)); onDone(); }
        });
      }}
    >
      {fix ? <p className="field__hint p8form__wide" data-testid="measurement-fixing">مقدار تازه جای مقدار قبلی را می‌گیرد؛ مقدار قبلی در سابقه می‌ماند. <button type="button" className="btn btn--link btn--small" onClick={onDone}>انصراف از اصلاح</button></p> : null}
      <Field label="مشخصه" {...(c ? { hint: limits(c) } : {})}>
        {(id) => (
          <select id={id} className="input" value={no} disabled={!!fix} onChange={(e) => { setNo(e.target.value); setValue(""); setTool(""); }} data-testid="measurement-characteristic">
            {chars.map((x) => <option key={x.characteristic_no} value={x.characteristic_no}>{x.name_fa}</option>)}
          </select>
        )}
      </Field>
      <Field label="شماره نمونه">{(id) => <input id={id} className="input" inputMode="numeric" value={sample} disabled={!!fix} onChange={(e) => { setSample(e.target.value); }} data-testid="measurement-sample" />}</Field>
      <Field label={visual ? "نتیجه چشمی" : `مقدار${c?.uom ? ` (${c.uom})` : ""}`}>
        {(id) => visual ? (
          <select id={id} className="input" value={value} onChange={(e) => { setValue(e.target.value); }} data-testid="measurement-value">
            <option value="">انتخاب کنید</option>
            {Object.entries(VISUAL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        ) : <input id={id} className="input" dir="ltr" inputMode="decimal" value={value} onChange={(e) => { setValue(e.target.value); }} data-testid="measurement-value" />}
      </Field>
      {visual ? null : (
        <Field label={c?.instrument_required ? "ابزار اندازه‌گیری (لازم)" : "ابزار اندازه‌گیری"} {...(tools.isSuccess && tools.data.items.length === 0 ? { hint: "ابزاری در سامانه ثبت نشده است." } : {})}>
          {(id) => (
            <select id={id} className="input" value={tool} onChange={(e) => { setTool(e.target.value); }} data-testid="measurement-tool">
              <option value="">بدون ابزار</option>
              {(tools.data?.items ?? []).filter((t) => t.status === "ACTIVE").map((t) => <option key={t.instrument_id} value={t.instrument_id}>{t.title_fa} · {t.instrument_no}</option>)}
            </select>
          )}
        </Field>
      )}
      <div className="form__actions p8form__wide">
        <button type="submit" className="btn btn--outline" disabled={!ready || action.pending} data-testid="measurement-submit">{fix ? "ثبت مقدار تازه" : "ثبت مقدار"}</button>
      </div>
      <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
    </form>
  );
}

// ------------------------------------------------------------------------------------------- defects
function useDefectNames() {
  const { can } = useAuth();
  return useAllPages([...K8.ref, "defects"], "/quality/defects", g8.codePage, {}, can(PERM8.defectRead));
}
function useFoundDefects(i: LotInspection) {
  return useAllPages([...K8.inspections, "defects"], `/quality/inspections/${i.inspection_id}/defects`, g8.defectPage);
}

function Defects({ i, lot, write }: { i: LotInspection; lot: MaterialLot; write: boolean }) {
  const rows = useFoundDefects(i);
  const codes = useDefectNames();
  const [fix, setFix] = useState<FoundDefect | null>(null);
  const nameOf = (d: FoundDefect): string => codes.data?.items.find((c) => c.defect_id === d.defect_id)?.name_fa ?? "عیب ثبت‌شده";
  const replaced = new Set((rows.data?.items ?? []).map((d) => d.supersedes_inspection_defect_id));
  const usable = (codes.data?.items ?? []).filter((c) => c.status === "APPROVED" && c.applies_to !== "PRODUCT");
  return (
    <section className="p8part" aria-label="عیب‌ها" data-testid="defects">
      <h3 className="dialog__sub">عیب‌ها</h3>
      <DataView query={rows} loading="در حال دریافت عیب‌ها…" errorTitle="عیب‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "عیبی ثبت نشده است." }}>
        {(d) => (
          <ul className="plain-list">
            {d.items.map((x) => {
              const old = replaced.has(x.inspection_defect_id);
              return (
                <li key={x.inspection_defect_id} className={old ? "p8old" : undefined} data-testid="defect-row">
                  <StatusChip {...toneLabel(SEVERITY, x.severity)} /> {nameOf(x)} · {qty(x.quantity_text, i.uom ?? lot.uom)}{x.note ? ` · ${x.note}` : ""}{old ? " · جایگزین شد" : ""}{" "}
                  {write && !old ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setFix(x); }} data-testid="defect-fix">اصلاح</button> : null}
                </li>
              );
            })}
          </ul>
        )}
      </DataView>
      {write && codes.isSuccess && usable.length === 0 ? <p className="field__hint" data-testid="defect-codes-empty">هنوز نوع عیب تأییدشده‌ای برای مواد تعریف نشده است؛ مدیر کیفیت آن را تأیید می‌کند.</p> : null}
      {write && usable.length > 0 ? <DefectForm key={fix?.inspection_defect_id ?? "new"} i={i} uom={i.uom ?? lot.uom} codes={usable} fix={fix} onDone={() => { setFix(null); }} /> : null}
    </section>
  );
}

function DefectForm({ i, uom, codes, fix, onDone }: { i: LotInspection; uom: string; codes: { defect_id: string; code: string; name_fa: string; severity: string }[]; fix: FoundDefect | null; onDone: () => void }) {
  const action = useAction();
  const [code, setCode] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const critical = codes.find((c) => c.defect_id === code)?.severity === "CRITICAL";
  return (
    <form
      className="form p8form"
      data-testid="defect-form"
      onSubmit={(e) => {
        e.preventDefault();
        const body = {
          defect_id: code, quantity_text: decimal(amount), note: note.trim() || null,
          ...(fix ? { supersedes_inspection_defect_id: fix.inspection_defect_id } : {}),
        };
        void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/defects`, g8.defect, body, key), [K8.inspections]).then((ok) => {
          // what was typed while the list was read again stays
          if (ok) { setCode((v) => (v === code ? "" : v)); setAmount((v) => (v === amount ? "" : v)); setNote((v) => (v === note ? "" : v)); onDone(); }
        });
      }}
    >
      {fix ? <p className="field__hint p8form__wide" data-testid="defect-fixing">ثبت تازه جای ثبت قبلی را می‌گیرد؛ ثبت قبلی در سابقه می‌ماند و مدیر کیفیت آن را می‌بیند. <button type="button" className="btn btn--link btn--small" onClick={onDone}>انصراف از اصلاح</button></p> : null}
      <Field label="نوع عیب">
        {(id) => (
          <select id={id} className="input" value={code} onChange={(e) => { setCode(e.target.value); }} data-testid="defect-code">
            <option value="">انتخاب کنید</option>
            {codes.map((c) => <option key={c.defect_id} value={c.defect_id}>{c.name_fa} · {toneLabel(SEVERITY, c.severity).label}</option>)}
          </select>
        )}
      </Field>
      <Field label={`مقدار معیوب (${uom})`}>{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="defect-quantity" />}</Field>
      <Field label="یادداشت">{(id) => <input id={id} className="input" maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="defect-note" />}</Field>
      {critical ? <p className="notice notice--warning p8form__wide" data-testid="defect-critical">عیب بحرانی لات را نگه می‌دارد: بازرسی دیگر لغو نمی‌شود و هر تصمیم یک پرونده عدم انطباق باز می‌خواهد.</p> : null}
      <div className="form__actions p8form__wide">
        <button type="submit" className="btn btn--outline" disabled={!code || !amount.trim() || action.pending} data-testid="defect-submit">ثبت عیب</button>
      </div>
      <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
    </form>
  );
}

// ------------------------------------------------------------------------------------------- files
function Files({ i, write }: { i: LotInspection; write: boolean }) {
  const q = useAllPages([...K8.inspections, "files"], `/quality/inspections/${i.inspection_id}/files`, g8.filePage);
  const action = useAction();
  return (
    <section className="p8part" aria-label="فایل‌ها" data-testid="inspection-files">
      <h3 className="dialog__sub">عکس و مدرک</h3>
      <DataView query={q} loading="در حال دریافت فایل‌ها…" errorTitle="فایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فایلی برای این بازرسی ثبت نشده است.", hint: write ? "فایل را واحد اسناد برای همین بازرسی بارگذاری می‌کند؛ بعد اینجا پیوست می‌شود." : undefined }}>
        {(d) => (
          <ul className="plain-list">
            {d.items.map((f) => (
              <li key={f.document_revision_id} data-testid="file-row">
                {f.title_fa} · <bdi dir="ltr">{f.original_name}</bdi>{" "}
                <a className="btn btn--outline btn--small" href={`/api/v1/quality/inspections/${i.inspection_id}/files/${f.document_revision_id}/content`} download data-testid="file-download">دانلود</a>{f.attached ? null : <span className="muted"> پیوست نشده </span>}{" "}
                {write && !f.attached ? (
                  <button
                    type="button"
                    className="btn btn--outline btn--small"
                    disabled={action.pending}
                    onClick={() => { void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/attach-evidence`, g8.inspection, { evidence_document_revision_ids: [f.document_revision_id] }, key, i.row_version), [K8.inspections]); }}
                    data-testid="file-attach"
                  >پیوست به بازرسی</button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      <ActionError error={action.error} fields={FIELDS} plain />
    </section>
  );
}

// ------------------------------------------------------------------------------------------- submission
function Submission({ i, lot }: { i: LotInspection; lot: MaterialLot }) {
  const action = useAction();
  const cancel = useAction();
  const [amount, setAmount] = useState("");
  const [result, setResult] = useState("");
  const [note, setNote] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const bare = !i.spec_revision_id;
  const ready = amount.trim() !== "" && note.trim().length >= 3 && (!bare || result.trim().length >= 3);
  return (
    <section className="p8part" aria-label="ارسال برای تصمیم">
      <h3 className="dialog__sub">ارسال برای تصمیم</h3>
      <form
        className="form p8form"
        data-testid="submission-form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { inspected_quantity_text: decimal(amount), note: note.trim(), ...(bare ? { written_result: result.trim() } : {}) };
          void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/submit`, g8.inspection, body, key, i.row_version), AFTER);
        }}
      >
        <Field label={`مقدار بازرسی‌شده (${i.uom ?? lot.uom})`} hint={`در لات: ${qty(lot.on_hand_qty, lot.uom)}`}>{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="submission-quantity" />}</Field>
        {bare ? <Field label="نتیجه بازرسی چشمی (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={2000} value={result} onChange={(e) => { setResult(e.target.value); }} data-testid="submission-result" />}</Field> : null}
        <Field label="یادداشت بازرس (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="submission-note" />}</Field>
        <p className="field__hint p8form__wide">بعد از ارسال، چیزی در این بازرسی تغییر نمی‌کند و کسی که روی آن کار کرده درباره لات تصمیم نمی‌گیرد.</p>
        <div className="form__actions p8form__wide">
          <button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="submission-submit">ارسال به مدیر کیفیت</button>
          <button type="button" className="btn btn--outline" onClick={() => { cancel.reset(); setCancelling(true); }} data-testid="inspection-cancel">لغو بازرسی</button>
        </div>
        <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
      </form>
      {cancelling ? (
        <ReasonDialog
          plain
          title="لغو بازرسی"
          description="بازرسی لغو می‌شود و لات متوقف می‌ماند. بازرسی‌ای که عیب بحرانی پیدا کرده لغو نمی‌شود."
          submitLabel="لغو بازرسی"
          danger
          action={cancel}
          testId="inspection-cancel-dialog"
          onClose={() => { setCancelling(false); }}
          onSubmit={async (reason) => !!(await cancel.run((key) => send8(`/quality/inspections/${i.inspection_id}/cancel`, g8.inspection, { reason }, key, i.row_version), AFTER))}
        />
      ) : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- decision
function Decision({ i, lot, holds }: { i: LotInspection; lot: MaterialLot; holds: QualityHold[] }) {
  const { can } = useAuth();
  const action = useAction();
  const active = holds.filter((h) => h.status === "ACTIVE");
  const covered = active.filter((h) => i.covered_hold_ids?.includes(h.quality_hold_id) ?? true);
  const [what, setWhat] = useState<LotDisposition | "">("");
  const [holdId, setHoldId] = useState("");
  const [caseId, setCaseId] = useState("");
  const [without, setWithout] = useState("");
  const [note, setNote] = useState("");
  const found = useFoundDefects(i);
  const names = useDefectNames();
  const cases = useAllPages(K8.ncrs, "/quality/ncrs", g8.ncrPage, { material_lot_id: lot.material_lot_id }, can(PERM8.ncrRead));
  const open = (cases.data?.items ?? []).filter((n) => n.state !== "CLOSED");
  const defects = found.data?.items ?? [];
  const critical = defects.some((d) => d.severity === "CRITICAL");
  const replaced = defects.filter((d) => i.replaced_critical_defect_ids.includes(d.inspection_defect_id));
  const hold = active.find((h) => h.quality_hold_id === (holdId || covered[0]?.quality_hold_id));
  const bare = !i.spec_revision_id && what === "RELEASE";
  const ready = what !== "" && !!hold && note.trim().length >= 3 && (!critical || caseId !== "") && (!bare || without.trim().length >= 3);
  return (
    <section className="p8part" aria-label="تصمیم مدیر کیفیت" data-testid="decision">
      <h3 className="dialog__sub">تصمیم مدیر کیفیت</h3>
      {replaced.length > 0 || i.replaced_critical_defect_ids.length > 0 ? (
        <div className="notice notice--warning" role="status" data-testid="replaced-critical">
          <p>بازرس {toFaDigits(i.replaced_critical_defect_ids.length)} ثبت بحرانی را با ثبت دیگری جایگزین کرده است. تصمیم شما این جایگزینی را هم تأیید می‌کند.</p>
          <ul className="notice__list">{replaced.map((d) => <li key={d.inspection_defect_id}>{names.data?.items.find((c) => c.defect_id === d.defect_id)?.name_fa ?? "عیب ثبت‌شده"} · {qty(d.quantity_text, i.uom)}{d.note ? ` · ${d.note}` : ""}</li>)}</ul>
        </div>
      ) : null}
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
        <Field label="توقفی که تصمیم برای آن است" {...(active.length === 0 ? { hint: "توقف فعالی برای این لات نیست." } : {})}>
          {(id) => (
            <select id={id} className="input" value={hold?.quality_hold_id ?? ""} onChange={(e) => { setHoldId(e.target.value); }} data-testid="decision-hold">
              {active.map((h) => <option key={h.quality_hold_id} value={h.quality_hold_id}>{HOLD_KIND[h.kind] ?? h.kind} · {formatJalaliDateTime(h.applied_at)}</option>)}
            </select>
          )}
        </Field>
        <CaseField cases={open} loaded={cases.isSuccess} required={critical} value={caseId} onChange={setCaseId} />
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

function CaseField({ cases, loaded, required, value, onChange }: { cases: Ncr[]; loaded: boolean; required: boolean; value: string; onChange: (v: string) => void }) {
  if (!required && cases.length === 0) return null;
  return (
    <Field label={required ? "پرونده عدم انطباق (لازم)" : "پرونده عدم انطباق"} {...(required && loaded && cases.length === 0 ? { hint: "عیب بحرانی پرونده می‌خواهد و هنوز پرونده بازی برای این لات نیست. بازرس آن را از پنجره همین لات باز می‌کند." } : {})}>
      {(id) => (
        <select id={id} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="decision-case">
          <option value="">{required ? "انتخاب کنید" : "بدون پرونده"}</option>
          {cases.map((n) => <option key={n.ncr_id} value={n.ncr_id}>{n.ncr_no} · {n.title_fa}</option>)}
        </select>
      )}
    </Field>
  );
}

// ------------------------------------------------------------------------------------------- cases of the lot
/** The cases (NCR) of the lot, and the form that opens one (the page of the cases, 50, is not built yet). */
export function LotCases({ lot }: { lot: MaterialLot }) {
  const { can } = useAuth();
  const q = useAllPages(K8.ncrs, "/quality/ncrs", g8.ncrPage, { material_lot_id: lot.material_lot_id }, can(PERM8.ncrRead));
  const action = useAction();
  const [open, setOpen] = useState(false);
  if (!can(PERM8.ncrRead)) return null;
  return (
    <section className="p8part" aria-label="پرونده‌های عدم انطباق" data-testid="lot-cases">
      <h3 className="dialog__sub">پرونده‌های عدم انطباق این لات</h3>
      <DataView query={q} loading="در حال دریافت پرونده‌ها…" errorTitle="پرونده‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "پرونده‌ای برای این لات باز نشده است." }}>
        {(d) => (
          <ul className="plain-list">
            {d.items.map((n) => <li key={n.ncr_id} data-testid="case-row"><bdi dir="ltr">{n.ncr_no}</bdi> · <StatusChip {...toneLabel(NCR_STATE, n.state)} /> · <StatusChip {...toneLabel(SEVERITY, n.severity)} /> · {n.title_fa}</li>)}
          </ul>
        )}
      </DataView>
      {can(PERM8.ncrCreate) ? <div className="form__actions"><button type="button" className="btn btn--outline" onClick={() => { action.reset(); setOpen(true); }} data-testid="case-new">باز کردن پرونده عدم انطباق</button></div> : null}
      {open ? <CaseDialog lot={lot} action={action} onClose={() => { setOpen(false); }} /> : null}
    </section>
  );
}

function CaseDialog({ lot, action, onClose }: { lot: MaterialLot; action: Action; onClose: () => void }) {
  const [severity, setSeverity] = useState("");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  return (
    <Dialog title={`پرونده عدم انطباق لات ${lot.lot_no}`} onClose={onClose} testId="case-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { subject_kind: "MATERIAL_LOT", material_lot_id: lot.material_lot_id, severity, title_fa: title.trim(), description_fa: text.trim() };
          void action.run((key) => send8("/quality/ncrs", g8.ncr, body, key), [K8.ncrs]).then((ok) => { if (ok) onClose(); });
        }}
      >
        <Field label="شدت">
          {(id) => (
            <select id={id} className="input" value={severity} onChange={(e) => { setSeverity(e.target.value); }} data-testid="case-severity">
              <option value="">انتخاب کنید</option>
              {Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          )}
        </Field>
        <Field label="عنوان">{(id) => <input id={id} className="input" maxLength={200} value={title} onChange={(e) => { setTitle(e.target.value); }} data-testid="case-title" />}</Field>
        <Field label="شرح">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="case-text" />}</Field>
        <ActionError error={action.error} plain />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!severity || title.trim().length < 3 || text.trim().length < 3 || action.pending} data-testid="case-submit">باز کردن پرونده</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

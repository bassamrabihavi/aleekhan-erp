// The inspection as pages 24 and 25 share it (08.5): measurements against a standard, defects, files, the submission of the
// inspector and the cases (NCR) of the goods. What is inspected - a material lot or counted pieces of a product - comes in as
// `Goods`; the decision is a part of each page. Nothing recorded is changed: a correction is a new entry that names the one it
// replaces, and the replaced one stays visible. The server keeps every rule; a refusal is shown in Persian.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { K6 } from "../api/phase06";
import { g7, get7, PERM7, type MeasuringInstrument } from "../api/phase07";
import { g8, get8, K8, send8, PERM8, type Characteristic, type FoundDefect, type Inspection, type Measurement } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { qty } from "../lib/labels06";
import { CALIBRATION, decimal, FIELDS, INSPECTION_STATUS, JUDGEMENT, NCR_STATE, SEVERITY, VISUAL, whole } from "../lib/labels08qa";
import { toLatinDigits } from "../lib/jalali";
import { fetchAllOptions } from "../lib/paging";
import { useAllPages } from "../lib/queries06";
import { openCases, useCases, useDefectNames, useFoundDefects, type Goods } from "../lib/queries08";
import { caseHref } from "../lib/qaLinks";
import { useAction } from "../lib/useAction";
import { CaseDialog } from "./caseForm";
import { EvidenceUpload, ScanNote, ScanState } from "./evidenceUpload";
import { NotRead } from "./notRead";

const AFTER = [K8.all, K6.qa, K6.stock];

/** One inspection. `facts`: further lines of the summary; `extra`: a part of the page between files and submission;
 * `decision`: what the person who decides sees, null for everybody else; `after`: what stands below a decided one. */
export function InspectionView({ goods, inspectionId, facts, extra, decision, after, onClose }: { goods: Goods; inspectionId: string; facts?: (i: Inspection) => [string, ReactNode][]; extra?: (i: Inspection) => ReactNode; decision: ((i: Inspection) => ReactNode) | null; after?: (i: Inspection) => ReactNode; onClose: () => void }) {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K8.inspections, "one", inspectionId],
    queryFn: async ({ signal }) => (await get8(`/quality/inspections/${inspectionId}`, g8.inspection, undefined, signal)).data,
  });
  return (
    <Dialog title={`بازرسی ${goods.title}`} onClose={onClose} testId="inspection-dialog">
      <DataView query={q} loading="در حال دریافت بازرسی…" errorTitle="بازرسی دریافت نشد">
        {(i) => {
          const write = i.status === "DRAFT" && can(PERM8.inspectionRecord);
          return (
            <>
              <Summary i={i} facts={facts?.(i) ?? []} />
              <Measurements i={i} goods={goods} write={write} />
              <Defects i={i} goods={goods} write={write} />
              {i.status === "DRAFT" || i.status === "SUBMITTED" ? <CriticalCase i={i} goods={goods} /> : null}
              <Files i={i} write={write} brings={write || (i.status === "SUBMITTED" && decision !== null)} />
              {extra?.(i)}
              {write ? <Submission i={i} goods={goods} /> : null}
              {i.status === "SUBMITTED" && decision ? decision(i) : null}
              {i.status === "SUBMITTED" && !decision ? <p className="notice notice--info" role="status" data-testid="inspection-waits">بازرسی ارسال شده است و تصمیم آن با مدیر کیفیت است.</p> : null}
              {i.status === "DECIDED" ? after?.(i) : null}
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

function Summary({ i, facts }: { i: Inspection; facts: [string, ReactNode][] }) {
  const rows: [string, ReactNode][] = [
    ["شماره", <bdi key="n" dir="ltr">{i.inspection_no}</bdi>],
    ["وضعیت", <StatusChip key="s" {...toneLabel(INSPECTION_STATUS, i.status)} testId="inspection-status" />],
    ["استاندارد", i.spec_revision_id ? "استاندارد تأییدشده" : "استاندارد تأییدشده ندارد"],
  ];
  if (i.note) rows.push(["یادداشت بازرس", i.note]);
  if (i.written_result) rows.push(["نتیجه نوشته‌شده", i.written_result]);
  rows.push(...facts);
  if (i.cancel_reason) rows.push(["دلیل لغو", i.cancel_reason]);
  return (
    <dl className="p8facts" data-testid="inspection-summary">
      {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
    </dl>
  );
}

// ------------------------------------------------------------------------------------------- measurements
const limits = (c: Characteristic): string => {
  if (c.kind === "VISUAL") return "چشمی";
  const parts = [c.lower ? `از ${toFaDigits(c.lower)}` : "", c.target ? `هدف ${toFaDigits(c.target)}` : "", c.upper ? `تا ${toFaDigits(c.upper)}` : ""].filter(Boolean);
  return parts.length > 0 ? `${parts.join("، ")}${c.uom ? ` ${c.uom}` : ""}` : "حدی تعیین نشده";
};

function Measurements({ i, goods, write }: { i: Inspection; goods: Goods; write: boolean }) {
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
        <p className="notice notice--warning" data-testid="no-standard">{goods.bare}</p>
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

function MeasurementForm({ i, chars, fix, onDone }: { i: Inspection; chars: Characteristic[]; fix: Measurement | null; onDone: () => void }) {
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
        <Field label={c?.instrument_required ? "ابزار اندازه‌گیری (لازم)" : "ابزار اندازه‌گیری"} {...(!can(PERM7.instrumentRead) ? { hint: "نقش شما ابزارها را نمی‌بیند؛ مشخصه‌ای که ابزار لازم دارد با این نقش ثبت نمی‌شود." } : tools.isSuccess && tools.data.items.length === 0 ? { hint: "ابزاری در سامانه ثبت نشده است." } : {})}>
          {(id) => (
            <select id={id} className="input" value={tool} onChange={(e) => { setTool(e.target.value); }} data-testid="measurement-tool">
              <option value="">بدون ابزار</option>
              {(tools.data?.items ?? []).filter((t) => t.status === "ACTIVE").map((t) => <option key={t.instrument_id} value={t.instrument_id}>{t.title_fa} · {t.instrument_no}</option>)}
            </select>
          )}
        </Field>
      )}
      {visual ? null : <div className="p8form__wide"><NotRead of={[tools]} what="ابزارهای اندازه‌گیری" /></div>}
      <div className="form__actions p8form__wide">
        <button type="submit" className="btn btn--outline" disabled={!ready || action.pending} data-testid="measurement-submit">{fix ? "ثبت مقدار تازه" : "ثبت مقدار"}</button>
      </div>
      <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
    </form>
  );
}

// ------------------------------------------------------------------------------------------- defects
function Defects({ i, goods, write }: { i: Inspection; goods: Goods; write: boolean }) {
  const rows = useFoundDefects(i);
  const codes = useDefectNames();
  const [fix, setFix] = useState<FoundDefect | null>(null);
  const nameOf = (d: FoundDefect): string => codes.data?.items.find((c) => c.defect_id === d.defect_id)?.name_fa ?? "عیب ثبت‌شده";
  const replaced = new Set((rows.data?.items ?? []).map((d) => d.supersedes_inspection_defect_id));
  const usable = (codes.data?.items ?? []).filter((c) => c.status === "APPROVED" && c.applies_to !== (goods.pieces ? "MATERIAL" : "PRODUCT"));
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
                  <StatusChip {...toneLabel(SEVERITY, x.severity)} /> {nameOf(x)} · {qty(goods.pieces ? String(x.quantity ?? "") : x.quantity_text, goods.unit)}{x.note ? ` · ${x.note}` : ""}{old ? " · جایگزین شد" : ""}{" "}
                  {write && !old ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setFix(x); }} data-testid="defect-fix">اصلاح</button> : null}
                </li>
              );
            })}
          </ul>
        )}
      </DataView>
      {write ? <NotRead of={[codes]} what="نوع عیب‌ها" then="ثبت عیب ممکن نیست" /> : null}
      {write && codes.isSuccess && usable.length === 0 ? <p className="field__hint" data-testid="defect-codes-empty">هنوز نوع عیب تأییدشده‌ای برای {goods.pieces ? "محصول" : "مواد"} تعریف نشده است؛ مدیر کیفیت آن را تأیید می‌کند.</p> : null}
      {write && usable.length > 0 ? <DefectForm key={fix?.inspection_defect_id ?? "new"} i={i} goods={goods} codes={usable} fix={fix} onDone={() => { setFix(null); }} /> : null}
    </section>
  );
}

function DefectForm({ i, goods, codes, fix, onDone }: { i: Inspection; goods: Goods; codes: { defect_id: string; code: string; name_fa: string; severity: string }[]; fix: FoundDefect | null; onDone: () => void }) {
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
          defect_id: code, ...(goods.pieces ? { quantity: whole(amount) } : { quantity_text: decimal(amount) }), note: note.trim() || null,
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
      <Field label={`${goods.pieces ? "تعداد" : "مقدار"} معیوب (${goods.unit})`}>{(id) => <input id={id} className="input" dir="ltr" inputMode={goods.pieces ? "numeric" : "decimal"} value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="defect-quantity" />}</Field>
      <Field label="یادداشت">{(id) => <input id={id} className="input" maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="defect-note" />}</Field>
      {critical ? <p className="notice notice--warning p8form__wide" data-testid="defect-critical">عیب بحرانی {goods.pieces ? "کالا" : "لات"} را نگه می‌دارد: بازرسی دیگر لغو نمی‌شود و هر تصمیم یک پرونده عدم انطباق باز می‌خواهد.</p> : null}
      <div className="form__actions p8form__wide">
        <button type="submit" className="btn btn--outline" disabled={!code || !amount.trim() || (goods.pieces && whole(amount) === null) || action.pending} data-testid="defect-submit">ثبت عیب</button>
      </div>
      <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS} plain /></div>
    </form>
  );
}

/** After a critical defect no decision is taken without an open case (DEC-153): open it here, or go to it and come back. An
 * entry that was replaced counts too, as on the server. */
function CriticalCase({ i, goods }: { i: Inspection; goods: Goods }) {
  const { can } = useAuth();
  const found = useFoundDefects(i);
  const cases = useCases(goods);
  const [open, setOpen] = useState(false);
  const critical = (found.data?.items ?? []).filter((d) => d.severity === "CRITICAL");
  if (critical.length === 0 || !can(PERM8.ncrRead)) return null;
  if (!cases.isSuccess) return <NotRead of={[cases]} what="پرونده‌های عدم انطباق" then="عیب بحرانی ثبت شده است و معلوم نیست پرونده باز دارد" />;
  const live = openCases(cases);
  return (
    <div className={live.length > 0 ? "notice notice--info" : "notice notice--warning"} role="status" data-testid="critical-case">
      {live.length > 0 ? (
        <p>برای این {goods.pieces ? "کالا" : "لات"} پرونده عدم انطباق باز است: {live.map((n, k) => <span key={n.ncr_id}>{k > 0 ? "، " : ""}<a href={caseHref(n.ncr_id, `${goods.place}/${i.inspection_id}`)} data-testid="critical-case-link"><bdi dir="ltr">{n.ncr_no}</bdi></a></span>)}</p>
      ) : (
        <p>عیب بحرانی ثبت شده است؛ بدون پرونده عدم انطباقِ باز هیچ تصمیمی ثبت نمی‌شود.{can(PERM8.ncrCreate) ? "" : " بازرس کیفیت پرونده را باز می‌کند."}</p>
      )}
      {live.length === 0 && can(PERM8.ncrCreate) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen(true); }} data-testid="critical-case-new">باز کردن پرونده عدم انطباق</button> : null}
      {open ? <CaseDialog goods={goods} preset={{ severity: "CRITICAL", defects: [...new Set(critical.map((d) => d.defect_id))] }} onClose={() => { setOpen(false); }} /> : null}
    </div>
  );
}

// ------------------------------------------------------------------------------------------- files
/** `brings`: who may bring a file now - the inspector of a draft, or who decides while the decision is open (DEC-169). */
function Files({ i, write, brings }: { i: Inspection; write: boolean; brings: boolean }) {
  const path = `/quality/inspections/${i.inspection_id}`;
  const q = useAllPages([...K8.inspections, "files"], `${path}/files`, g8.filePage);
  const action = useAction();
  return (
    <section className="p8part" aria-label="فایل‌ها" data-testid="inspection-files">
      <h3 className="dialog__sub">عکس و مدرک</h3>
      <DataView query={q} loading="در حال دریافت فایل‌ها…" errorTitle="فایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فایلی برای این بازرسی ثبت نشده است." }}>
        {(d) => (
          <>
          <ul className="plain-list">
            {d.items.map((f) => (
              <li key={f.document_revision_id} data-testid="file-row">
                {f.title_fa} · <bdi dir="ltr">{f.original_name}</bdi>{" "}
                <ScanState f={f} />
                {f.scan_status === "CLEAN" ? <a className="btn btn--outline btn--small" href={`/api/v1${path}/files/${f.document_revision_id}/content`} download data-testid="file-download">دانلود</a> : null}{f.attached ? null : <span className="muted"> پیوست نشده </span>}{" "}
                {write && !f.attached && f.scan_status === "CLEAN" ? (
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
          <ScanNote files={d.items} onAgain={() => { void q.refetch(); }} />
          </>
        )}
      </DataView>
      <ActionError error={action.error} fields={FIELDS} plain />
      {brings ? <EvidenceUpload path={path} after={[K8.inspections]} /> : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- submission
function Submission({ i, goods }: { i: Inspection; goods: Goods }) {
  const action = useAction();
  const cancel = useAction();
  const [amount, setAmount] = useState("");
  const [result, setResult] = useState("");
  const [note, setNote] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const bare = !goods.pieces && !i.spec_revision_id; // DEC-156 is a rule of materials
  const ready = (goods.pieces ? whole(amount) !== null : amount.trim() !== "") && note.trim().length >= 3 && (!bare || result.trim().length >= 3);
  return (
    <section className="p8part" aria-label="ارسال برای تصمیم">
      <h3 className="dialog__sub">ارسال برای تصمیم</h3>
      <form
        className="form p8form"
        data-testid="submission-form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { ...(goods.pieces ? { inspected_quantity: whole(amount) } : { inspected_quantity_text: decimal(amount) }), note: note.trim(), ...(bare ? { written_result: result.trim() } : {}) };
          void action.run((key) => send8(`/quality/inspections/${i.inspection_id}/submit`, g8.inspection, body, key, i.row_version), AFTER);
        }}
      >
        <Field label={`${goods.pieces ? "تعداد" : "مقدار"} بازرسی‌شده (${goods.unit})`} hint={goods.there}>{(id) => <input id={id} className="input" dir="ltr" inputMode={goods.pieces ? "numeric" : "decimal"} value={amount} onChange={(e) => { setAmount(e.target.value); }} data-testid="submission-quantity" />}</Field>
        {bare ? <Field label="نتیجه بازرسی چشمی (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={2000} value={result} onChange={(e) => { setResult(e.target.value); }} data-testid="submission-result" />}</Field> : null}
        <Field label="یادداشت بازرس (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="submission-note" />}</Field>
        <p className="field__hint p8form__wide">بعد از ارسال، چیزی در این بازرسی تغییر نمی‌کند و کسی که روی آن کار کرده درباره این {goods.pieces ? "کالا" : "لات"} تصمیم نمی‌گیرد.</p>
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
          description={`${goods.pieces ? "بازرسی لغو می‌شود و کالا بی‌تکلیف می‌ماند." : "بازرسی لغو می‌شود و لات متوقف می‌ماند."} بازرسی‌ای که عیب بحرانی پیدا کرده لغو نمی‌شود.`}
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

/** The critical entries that the inspector replaced: who decides confirms the replacement. */
export function ReplacedCritical({ i, goods }: { i: Inspection; goods: Goods }) {
  const found = useFoundDefects(i);
  const names = useDefectNames();
  if (i.replaced_critical_defect_ids.length === 0) return null;
  const replaced = (found.data?.items ?? []).filter((d) => i.replaced_critical_defect_ids.includes(d.inspection_defect_id));
  return (
    <div className="notice notice--warning" role="status" data-testid="replaced-critical">
      <p>بازرس {toFaDigits(i.replaced_critical_defect_ids.length)} ثبت بحرانی را با ثبت دیگری جایگزین کرده است. تصمیم شما این جایگزینی را هم تأیید می‌کند.</p>
      <NotRead of={[found]} what="شرح این ثبت‌ها" />
      <ul className="notice__list">{replaced.map((d) => <li key={d.inspection_defect_id}>{names.data?.items.find((c) => c.defect_id === d.defect_id)?.name_fa ?? "عیب ثبت‌شده"} · {qty(goods.pieces ? String(d.quantity ?? "") : d.quantity_text, goods.unit)}{d.note ? ` · ${d.note}` : ""}</li>)}</ul>
    </div>
  );
}

/** The case that a decision names; compulsory after a critical defect (DEC-153). */
export function CaseField({ goods, inspectionId, from, required, value, onChange }: { goods: Goods; inspectionId?: string; from: ReturnType<typeof useCases>; required: boolean; value: string; onChange: (v: string) => void }) {
  const cases = openCases(from);
  if (from.isError) return <NotRead of={[from]} what="پرونده‌های عدم انطباق" {...(required ? { then: "بدون انتخاب پرونده تصمیم ثبت نمی‌شود" } : {})} />;
  if (!required && cases.length === 0) return null;
  return (
    <Field label={required ? "پرونده عدم انطباق (لازم)" : "پرونده عدم انطباق"} {...(required && from.isSuccess && cases.length === 0 ? { hint: `عیب بحرانی پرونده می‌خواهد و هنوز پرونده بازی برای این ${goods.pieces ? "کالا" : "لات"} نیست. بازرس آن را از پنجره همین ${goods.pieces ? "کالا" : "لات"} باز می‌کند.` } : {})}>
      {(id) => (
        <>
        <select id={id} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="decision-case">
          <option value="">{required ? "انتخاب کنید" : "بدون پرونده"}</option>
          {cases.map((n) => <option key={n.ncr_id} value={n.ncr_id}>{n.ncr_no} · {n.title_fa}</option>)}
        </select>
        {value ? <a className="p8link" href={caseHref(value, inspectionId ? `${goods.place}/${inspectionId}` : goods.place)} data-testid="decision-case-open">دیدن پرونده</a> : null}
        </>
      )}
    </Field>
  );
}

// ------------------------------------------------------------------------------------------- cases of the goods
/** The cases (NCR) of the goods, and the form that opens one; each case leads to page 50 and back here. */
export function GoodsCases({ goods }: { goods: Goods }) {
  const { can } = useAuth();
  const q = useCases(goods);
  const [open, setOpen] = useState(false);
  if (!can(PERM8.ncrRead)) return null;
  return (
    <section className="p8part" aria-label="پرونده‌های عدم انطباق" data-testid="lot-cases">
      <h3 className="dialog__sub">پرونده‌های عدم انطباق این {goods.pieces ? "سریال" : "لات"}</h3>
      <DataView query={q} loading="در حال دریافت پرونده‌ها…" errorTitle="پرونده‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "پرونده‌ای باز نشده است." }}>
        {(d) => (
          <ul className="plain-list">
            {d.items.map((n) => <li key={n.ncr_id} data-testid="case-row"><a href={caseHref(n.ncr_id, goods.place)} data-testid="case-link"><bdi dir="ltr">{n.ncr_no}</bdi></a> · <StatusChip {...toneLabel(NCR_STATE, n.state)} /> · <StatusChip {...toneLabel(SEVERITY, n.severity)} /> · {n.title_fa}</li>)}
          </ul>
        )}
      </DataView>
      {can(PERM8.ncrCreate) ? <div className="form__actions"><button type="button" className="btn btn--outline" onClick={() => { setOpen(true); }} data-testid="case-new">باز کردن پرونده عدم انطباق</button></div> : null}
      {open ? <CaseDialog goods={goods} onClose={() => { setOpen(false); }} /> : null}
    </section>
  );
}

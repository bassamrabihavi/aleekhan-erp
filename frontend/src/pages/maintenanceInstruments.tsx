// Page 51, measuring instruments and their calibration (07.5). The maintenance officer writes, Quality reads. The end of the
// validity is typed from the certificate; the page proposes no interval and knows no «soon». A calibration without a
// certificate is recorded and carries «بدون گواهی» wherever it is shown (employer, 2026-12-24). The file comes in a step
// of its own, right after the calibration or any time later; only a file that passed the virus scan ends the warning.
import { useState } from "react";

import { g7, send7, type CalibrationRecord, type CertificateState, type MeasuringInstrument } from "../api/phase07";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, jalaliInputToIso, toLatinDigits } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { byUrgency, CALIBRATION, daysBetween, FIELD51, NO_CERTIFICATE } from "../lib/labels07";
import { useCalibrations, useInstruments } from "../lib/queries07";
import { DayField, MoreRows, STEP_ROWS, type Writer } from "./maintenanceOrders";
import { Section } from "./phase05Shared";
import { Choices, StepDialog, WhyLine } from "./phase07Shared";

export function NoCertificate() {
  return <StatusChip tone="warning" label={NO_CERTIFICATE} testId="no-certificate" />;
}

/** The warning, and where the file stands. An instrument without any calibration has no such mark (null). */
function CertificateMark({ state }: { state: CertificateState | null }) {
  if (!lacksCertificate(state)) return null;
  return (
    <>
      <NoCertificate />
      {state === "CHECKING" ? <small className="cell-sub" data-testid="certificate-checking">{CHECKING_TEXT}</small> : null}
      {state === "REJECTED" ? <small className="cell-sub p51late" data-testid="certificate-rejected">فایل در بررسی رد شد</small> : null}
    </>
  );
}
const CHECKING_TEXT = "فایل در حال بررسی است";
const lacksCertificate = (state: CertificateState | null): boolean => state !== null && state !== "ATTACHED";
/** Instruments in use whose latest calibration has no certificate (the file may still be under check). */
const withoutCertificate = (items: readonly MeasuringInstrument[]): MeasuringInstrument[] => items.filter((i) => i.status === "ACTIVE" && lacksCertificate(i.certificate_state));

export function CalibrationChip({ instrument }: { instrument: MeasuringInstrument }) {
  return <StatusChip {...(instrument.status === "RETIRED" ? { label: "کنار گذاشته", tone: "neutral" as const } : toneLabel(CALIBRATION, instrument.calibration_state))} />;
}

function Validity({ instrument, today }: { instrument: MeasuringInstrument; today: string }) {
  const end = instrument.calibration_valid_until;
  if (end === null) return <>{instrument.calibration_state === "NEVER_CALIBRATED" ? "ثبت نشده" : "اعتبار ندارد"}</>;
  const left = daysBetween(today, end);
  return <>{formatJalaliDate(end)}<small className="cell-sub">{left > 0 ? `${toFaDigits(left)} روز مانده` : left === 0 ? "امروز آخرین روز" : `${toFaDigits(-left)} روز گذشته`}</small></>;
}

const BARE = "NO_CERTIFICATE";
export function InstrumentsSection({ today, why, mayWrite, onNew, onHistory, onCalibrate }: { today: string; why: string | null; mayWrite: boolean; onNew: () => void; onHistory: (i: MeasuringInstrument) => void; onCalibrate: (i: MeasuringInstrument) => void }) {
  const q = useInstruments();
  const [state, setState] = useState("");
  const [text, setText] = useState("");
  const [rows, setRows] = useState(STEP_ROWS);
  const wanted = toLatinDigits(text.trim()).toLowerCase();
  const bare = withoutCertificate(q.data?.items ?? []).length;
  return (
    <Section title="ابزارهای اندازه‌گیری و کالیبراسیون" titleId="p51-instruments" testId="instruments-panel" extra={<button type="button" className="btn btn--outline p51tap" disabled={why !== null} onClick={onNew} data-testid="instrument-new">ثبت ابزار</button>}>
      <WhyLine why={[why]} testId="instruments-why" />
      <div className="p51filters">
        <Field label="وضعیت کالیبراسیون یا گواهی">
          {(id) => (
            <select id={id} className="input" value={state} onChange={(e) => { setState(e.target.value); setRows(STEP_ROWS); }} data-testid="instruments-state">
              <option value="">همه وضعیت‌ها</option>
              {Object.entries(CALIBRATION).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              <option value={BARE}>{NO_CERTIFICATE}</option>
            </select>
          )}
        </Field>
        <Field label="شماره یا نام ابزار">
          {(id) => <input id={id} className="input" value={text} onChange={(e) => { setText(e.target.value); setRows(STEP_ROWS); }} data-testid="instruments-text" />}
        </Field>
      </div>
      <DataView query={q} loading="در حال دریافت ابزارها…" errorTitle="فهرست ابزارها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز ابزاری ثبت نشده است." }}>
        {(d) => {
          const all = d.items.filter((i) => (state === "" || (state === BARE ? withoutCertificate([i]).length === 1 : i.calibration_state === state)) && (wanted === "" || toLatinDigits(`${i.instrument_no} ${i.title_fa}`).toLowerCase().includes(wanted))).sort(byUrgency);
          const count = bare === 0 ? null : <p className="p6warn" role="status" data-testid="no-certificate-count">آخرین کالیبراسیون {toFaDigits(bare)} ابزار فعال «{NO_CERTIFICATE}» است.</p>;
          return all.length === 0 ? <p className="table__empty">ابزاری با این مشخصات نیست.</p> : (
            <>
              {count}
              <TableWrap>
                <table className="table table--plain p51table" data-testid="instruments-table">
                  <thead><tr><th scope="col">شماره</th><th scope="col">کالیبراسیون</th><th scope="col">نام ابزار</th><th scope="col">اعتبار تا</th><th scope="col">اقدام</th></tr></thead>
                  <tbody>
                    {all.slice(0, rows).map((i) => (
                      <tr key={i.instrument_id} data-testid="instrument-row">
                        <td><bdi dir="ltr">{i.instrument_no}</bdi></td>
                        <td><span className="p51chips"><CalibrationChip instrument={i} /><CertificateMark state={i.certificate_state} /></span></td>
                        <td className="p51long">{i.title_fa}</td>
                        <td><Validity instrument={i} today={today} /></td>
                        <td>
                          <span className="p51chips p51chips--row">
                            <button type="button" className="btn btn--outline p51tap" onClick={() => { onHistory(i); }} aria-label={`سابقه ابزار ${i.instrument_no}`} data-testid="instrument-history">سابقه</button>
                            {mayWrite && i.status === "ACTIVE" ? <button type="button" className="btn btn--outline p51tap" disabled={why !== null} onClick={() => { onCalibrate(i); }} aria-label={`ثبت کالیبراسیون ابزار ${i.instrument_no}`} data-testid="instrument-calibrate">ثبت کالیبراسیون</button> : null}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <MoreRows shown={rows} total={all.length} onMore={() => { setRows((n) => n + STEP_ROWS); }} />
            </>
          );
        }}
      </DataView>
      <p className="field__hint">فقط ابزار «معتبر» برای اندازه‌گیری مجاز است. تغییر نام یا کنار گذاشتن ابزار هنوز در سامانه ممکن نیست.</p>
    </Section>
  );
}

/** `why`: null when the person may bring a certificate now. */
export function HistoryDialog({ instrument, mayWrite, why, onCertificate, onClose }: { instrument: MeasuringInstrument; mayWrite: boolean; why: string | null; onCertificate: (c: CalibrationRecord) => void; onClose: () => void }) {
  const q = useCalibrations(instrument.instrument_id);
  return (
    <Dialog title={`سابقه کالیبراسیون ${instrument.instrument_no}`} onClose={onClose} testId="history-dialog">
      <p className="lead">{instrument.title_fa} <CalibrationChip instrument={instrument} /></p>
      <DataView query={q} loading="در حال دریافت سابقه…" errorTitle="سابقه دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز کالیبراسیونی ثبت نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain p51history">
              <thead><tr><th scope="col">روز</th><th scope="col">نتیجه</th><th scope="col">اعتبار تا</th><th scope="col">گواهی</th><th scope="col">ثبت‌کننده</th></tr></thead>
              <tbody>
                {d.items.map((c) => (
                  <tr key={c.calibration_record_id} data-testid="calibration-row">
                    <td>{formatJalaliDate(c.calibrated_on)}</td>
                    <td><ResultChip result={c.result} /></td>
                    <td>{formatJalaliDate(c.valid_until)}</td>
                    <td>
                      <span className="p51chips">
                        {c.certificate_document_revision_id === null ? <CertificateMark state={c.certificate_state} /> : <span data-testid="certificate-attached">ثبت شده <ShortId id={c.certificate_document_revision_id} /></span>}
                        {mayWrite && (c.certificate_state === "NONE" || c.certificate_state === "REJECTED") ? <button type="button" className="btn btn--outline p51tap" disabled={why !== null} onClick={() => { onCertificate(c); }} aria-label={`بارگذاری گواهی کالیبراسیون ${formatJalaliDate(c.calibrated_on)}`} data-testid="certificate-open">بارگذاری گواهی</button> : null}
                      </span>
                    </td>
                    <td><ShortId id={c.recorded_by} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <p className="field__hint">ثبت کالیبراسیون پاک یا ویرایش نمی‌شود؛ ثبت درست بعد از آن اضافه می‌شود. گواهی را بعداً هم می‌شود بارگذاری کرد؛ گواهی پذیرفته‌شده عوض نمی‌شود.</p>
      {mayWrite ? <WhyLine why={[why]} /> : null}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}
function ResultChip({ result }: { result: CalibrationRecord["result"] }) {
  return result === "PASS" ? <StatusChip tone="success" label="قبول" /> : <StatusChip tone="danger" label="مردود" />;
}

// ------------------------------------------------------------------------------------------- actions
export function NewInstrumentDialog({ w }: { w: Writer }) {
  const [no, setNo] = useState("");
  const [title, setTitle] = useState("");
  const body = { instrument_no: no.trim(), title_fa: title.trim() };
  return (
    <StepDialog
      title="ثبت ابزار اندازه‌گیری" intent={w.intent} onClose={w.onClose} testId="instrument-dialog" submit="ثبت ابزار" fields={FIELD51} disabled={body.instrument_no === "" || body.title_fa === ""}
      onSubmit={() => w.save(`ثبت ابزار ${body.instrument_no}`, `ابزار ${body.instrument_no} ثبت شد. تا ثبت کالیبراسیون برای اندازه‌گیری مجاز نیست.`, (key) => send7("/maintenance/instruments", g7.instrument, body, key))}
    >
      <Field label="شماره ابزار" hint="همان شماره‌ای که روی ابزار است. هر شماره یک بار ثبت می‌شود.">
        {(id, hint) => <input id={id} className="input p7select" dir="ltr" maxLength={32} value={no} aria-describedby={hint} autoComplete="off" onChange={(e) => { setNo(e.target.value); }} data-testid="instrument-no" />}
      </Field>
      <Field label="نام ابزار">
        {(id) => <input id={id} className="input p7select" maxLength={200} value={title} autoComplete="off" onChange={(e) => { setTitle(e.target.value); }} data-testid="instrument-title" />}
      </Field>
      <p className="p6warn">شماره و نام را پیش از ثبت بررسی کنید؛ بعداً نمی‌شود آن‌ها را عوض کرد یا ابزار را کنار گذاشت.</p>
    </StepDialog>
  );
}

/** The certificate of a recorded calibration, now or later: one file, one intent. The server puts it into quarantine; the
 * warning stays until the virus scan has passed. `just`: the calibration was recorded a moment ago. */
export function CertificateDialog({ w, instrument, record, just }: { w: Writer; instrument: MeasuringInstrument; record: CalibrationRecord; just: boolean }) {
  const [file, setFile] = useState<File | null>(null);
  const big = file !== null && file.size > MAX_FILE;
  const day = formatJalaliDate(record.calibrated_on);
  return (
    <StepDialog
      title={`گواهی کالیبراسیون ${day}، ابزار ${instrument.instrument_no}`} intent={w.intent} onClose={w.onClose} testId="certificate-dialog" submit="بارگذاری گواهی" fields={FIELD51} disabled={file === null || big}
      onSubmit={() => w.save(`گواهی کالیبراسیون ${day} ابزار ${instrument.instrument_no}`, (out) => `گواهی ابزار ${instrument.instrument_no} دریافت شد. ${(out as { data: CalibrationRecord }).data.certificate_state === "ATTACHED" ? "بررسی فایل تمام شده است." : `${CHECKING_TEXT}؛ تا پایان بررسی، هشدار «${NO_CERTIFICATE}» می‌ماند.`}`, (key) => {
        const form = new FormData();
        if (file) form.set("file", file, file.name);
        return send7(`/maintenance/instruments/${instrument.instrument_id}/calibrations/${record.calibration_record_id}/certificates`, g7.calibration, form, key);
      })}
    >
      {just ? <p className="lead" role="status">کالیبراسیون ثبت شد. اگر گواهی آماده است همین حالا بارگذاری کنید؛ وگرنه «بستن» را بزنید و بعداً از «سابقه» همین ابزار آن را اضافه کنید.</p> : <p className="lead">{instrument.title_fa}</p>}
      <Field label="فایل گواهی" hint="PDF، PNG، JPG، DXF یا XLSX بدون ماکرو؛ حداکثر ۲۵ مگابایت.">
        {(id, hint) => <input id={id} type="file" className="input p7select" accept=".pdf,.png,.jpg,.jpeg,.dxf,.xlsx" aria-describedby={hint} onChange={(e) => { setFile(e.target.files?.[0] ?? null); }} data-testid="certificate-file" />}
      </Field>
      {big ? <p className="p7bad" role="alert">این فایل از ۲۵ مگابایت بزرگ‌تر است.</p> : null}
      <p className="p6warn" role="status">فایل را پیش از ارسال بررسی کنید: گواهی پذیرفته‌شده عوض نمی‌شود. هشدار «{NO_CERTIFICATE}» فقط وقتی برداشته می‌شود که فایل در بررسی ویروس پذیرفته شود.</p>
    </StepDialog>
  );
}
/** DEC-053, as on the documents page; the server decides. */
const MAX_FILE = 25 * 1024 * 1024;

export function CalibrationDialog({ w, instrument, today, next }: { w: Writer; instrument: MeasuringInstrument; today: string; next: (c: CalibrationRecord) => unknown }) {
  const [dayText, setDayText] = useState("");
  const [untilText, setUntilText] = useState("");
  const [result, setResult] = useState("");
  const day = jalaliInputToIso(dayText);
  const until = result === "PASS" ? jalaliInputToIso(untilText) : null;
  const future = day !== null && day > today;
  const wrongEnd = day !== null && until !== null && until < day;
  const ok = day !== null && !future && (result === "FAIL" || (result === "PASS" && until !== null && !wrongEnd));
  const body = { calibrated_on: day, valid_until: until, certificate_document_revision_id: null, result };
  return (
    <StepDialog
      title={`کالیبراسیون ابزار ${instrument.instrument_no}`} intent={w.intent} onClose={w.onClose} testId="calibration-dialog" submit="ثبت کالیبراسیون" fields={FIELD51} disabled={!ok}
      onSubmit={() => w.save(`کالیبراسیون ابزار ${instrument.instrument_no}`, (out) => `کالیبراسیون ابزار ${instrument.instrument_no} ثبت شد${(out as { data: CalibrationRecord }).data.certificate_document_revision_id === null ? `، ${NO_CERTIFICATE}` : ""}.`, (key) => send7(`/maintenance/instruments/${instrument.instrument_id}/calibrations`, g7.calibration, body, key), { page: "51", hint: `گواهی را از «سابقه» ابزار ${instrument.instrument_no} در صفحه نگهداری اضافه کنید.`, step: (out) => next((out as { data: CalibrationRecord }).data) })}
    >
      <p className="lead">{instrument.title_fa}</p>
      <DayField label="روز کالیبراسیون" hint="تاریخ شمسی، امروز یا پیش از آن." value={dayText} onChange={setDayText} testId="calibration-day" />
      {future ? <p className="p7bad" role="alert">این روز هنوز نرسیده است.</p> : null}
      <Choices legend="نتیجه" value={result} onChange={setResult} testId="calibration-result" empty="" options={[{ id: "PASS", label: "قبول" }, { id: "FAIL", label: "مردود", note: "ابزار تا قبول شدن در روزی بعد از این مجاز نیست." }]} />
      {result === "PASS" ? <DayField label="پایان اعتبار" hint="از روی گواهی بنویسید؛ سامانه دوره‌ای پیشنهاد نمی‌دهد." value={untilText} onChange={setUntilText} testId="calibration-until" /> : null}
      {wrongEnd ? <p className="p7bad" role="alert">پایان اعتبار پیش از روز کالیبراسیون است.</p> : null}
      {until !== null && !wrongEnd && until < today ? <p className="p6warn" role="status">این اعتبار تا امروز گذشته است.</p> : null}
      <p className="field__hint">گواهی را در گام بعد بارگذاری می‌کنید. بدون گواهی هم کالیبراسیون ثبت می‌شود و هشدار «{NO_CERTIFICATE}» کنار آن می‌ماند.</p>
    </StepDialog>
  );
}

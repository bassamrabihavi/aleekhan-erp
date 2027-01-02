// Page 50 (08.5d): one case of nonconformity - its steps, who does the next one and why somebody cannot, the actions with the
// check of their effect, and the files. Inspectors write; the quality manager approves, checks, verifies and closes, and never a
// case that he worked on (DEC-147, DEC-143). The server keeps every rule; the texts here only explain it.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { K6 } from "../api/phase06";
import { g8, get8, K8, patch8, PERM8, send8, type CapaAction, type Ncr } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { JalaliDateField } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { CASE_STEPS, mayPlan, nextStep, OWN_WORK, unanswered, workedOn } from "../lib/caseFlow";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { HOLD_KIND, qty } from "../lib/labels06";
import { CAPA_KIND, CAPA_STATE, FIELDS50, NCR_STATE, SEVERITY } from "../lib/labels08qa";
import { useAllPages } from "../lib/queries06";
import { useCaseActions, useDefectNames, useLotHolds } from "../lib/queries08";
import { dayEnd, dayOf } from "../lib/tehranDay";
import { useAction } from "../lib/useAction";
import { CaseDialog } from "./caseForm";
import { EvidenceUpload, ScanNote, ScanState } from "./evidenceUpload";
import { EvidenceField } from "./qcParts";

const AFTER = [K8.all, K6.qa];
type Open = { what: "edit" | "contain" | "investigate" | "plan" | "approve" | "verify" | "close" } | { what: "change" | "cancel" | "withdraw" | "complete" | "check"; a: CapaAction };

export function CaseView({ id, nameOf, back, onClose }: { id: string; nameOf: (n: Ncr) => ReactNode; back: string | null; onClose: () => void }) {
  const q = useQuery({
    queryKey: [...K8.ncrs, "one", id],
    queryFn: async ({ signal }) => (await get8(`/quality/ncrs/${id}`, g8.ncr, undefined, signal)).data,
  });
  return (
    <Dialog title={q.data ? `پرونده ${q.data.ncr_no}` : "پرونده عدم انطباق"} onClose={onClose} testId="ncr-dialog">
      {back ? <p className="notice notice--info" data-testid="case-back"><a href={`#${back}`} data-testid="case-back-link">بازگشت به تصمیم منتظر</a></p> : null}
      <DataView query={q} loading="در حال دریافت پرونده…" errorTitle="پرونده دریافت نشد">{(n) => <CaseBody n={n} name={nameOf(n)} />}</DataView>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن پنجره</button></div>
    </Dialog>
  );
}

function CaseBody({ n, name }: { n: Ncr; name: ReactNode }) {
  const { can, me } = useAuth();
  const self = me?.user.user_id ?? "";
  const actions = useCaseActions(n.ncr_id);
  const codes = useDefectNames();
  const [open, setOpen] = useState<Open | null>(null);
  const who = (pk: string | null): string => (pk === null ? "نامعلوم" : pk === self ? "شما" : "همکار دیگر");
  const done = (text: string, by: string | null, at: string | null): string => `${text} · ${who(by)}${at ? ` · ${formatJalaliDateTime(at)}` : ""}`;
  const rows: [string, ReactNode][] = [
    ["وضعیت", <StatusChip key="s" {...toneLabel(NCR_STATE, n.state)} testId="ncr-state" />],
    ["شدت", <StatusChip key="v" {...toneLabel(SEVERITY, n.severity)} />],
    ["موضوع", name],
    ["گرید سفارش", n.required_grade_text ? <bdi key="g" dir="ltr">{n.required_grade_text}</bdi> : "ندارد"],
    ["عیب‌ها", n.defect_ids.length === 0 ? "در شرح آمده است" : n.defect_ids.map((d) => codes.data?.items.find((c) => c.defect_id === d)?.name_fa ?? "عیب ثبت‌شده").join("، ")],
    ["بازکننده", `${who(n.created_by)} · ${formatJalaliDateTime(n.created_at)}`],
    ["عنوان", n.title_fa],
    ["شرح", n.description_fa],
  ];
  if (n.affected_quantity_text) rows.push(["مقدار درگیر", qty(n.affected_quantity_text, n.affected_uom === "PIECE" ? "عدد" : n.affected_uom)]);
  if (n.containment_note) rows.push(["مهار", done(n.containment_note, n.contained_by, n.contained_at)]);
  if (n.root_cause_fa) rows.push(["علت ریشه‌ای", done(n.root_cause_fa, n.investigated_by, n.investigated_at)]);
  if (n.verification) rows.push(["راستی‌آزمایی", `${n.verification.note} · ${who(n.verification.verified_by)} · ${formatJalaliDateTime(n.verification.verified_at)}`]);
  if (n.closure) rows.push(["بستن", `${n.closure.note} · ${who(n.closure.closed_by)} · ${formatJalaliDateTime(n.closure.closed_at)}`]);
  // without the whole list of actions nobody can say what comes next
  const next = actions.isSuccess ? nextStep(n, actions.items, self, can) : null;
  // said before the step comes: who worked on the case never checks, verifies or closes it
  const own = actions.isSuccess && n.state !== "CLOSED" && [PERM8.capaCheck, PERM8.ncrVerify, PERM8.ncrClose].some(can) && workedOn(n, actions.items, self);
  const caseWork = next?.work && next.work !== "complete" && next.work !== "check" ? next.work : null;
  return (
    <>
      {next ? (
        <ol className="steps5 p50steps" aria-label="مرحله‌های پرونده" data-testid="case-steps">
          {CASE_STEPS.map((s, k) => <li key={s} className={k < next.at ? "step5 step5--done" : k === next.at ? "step5 step5--on" : "step5"} {...(k === next.at ? { "aria-current": "step" as const } : {})}>{s}</li>)}
        </ol>
      ) : null}
      {actions.isError ? <p className="notice notice--error" role="alert">اقدام‌های پرونده دریافت نشد؛ قدم بعدی معلوم نیست.</p> : null}
      {next ? (
        <div className={next.why ? "notice notice--info" : "notice notice--warning"} role="status" data-testid="case-next">
          <p><strong>{next.work ? "قدم بعدی: " : ""}</strong>{next.text}{next.who ? ` مسئول: ${next.who}.` : ""}</p>
          {next.why ? <p data-testid="case-why">{next.why}</p> : null}
          {caseWork && !next.why ? <button type="button" className="btn btn--primary btn--small" onClick={() => { setOpen({ what: caseWork }); }} data-testid="case-do">{DO[caseWork]}</button> : null}
          {next.work && !caseWork && !next.why ? <p>از فهرست اقدام‌ها، همان اقدام را انتخاب کنید.</p> : null}
        </div>
      ) : null}
      {own && next?.why !== OWN_WORK ? <p className="notice notice--info" role="status" data-testid="case-own">شما این پرونده را باز، مهار یا ریشه‌یابی کرده‌اید، یا مسئول یا انجام‌دهنده اقدام آن بوده‌اید؛ بررسی اثر، راستی‌آزمایی و بستن آن با مدیر کیفیت دیگری است.</p> : null}
      <dl className="p8facts" data-testid="ncr-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {n.state === "OPEN" && can(PERM8.ncrManage) ? <div className="form__actions"><button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen({ what: "edit" }); }} data-testid="case-edit">ویرایش پرونده</button></div> : null}
      <Actions n={n} q={actions} self={self} who={who} onOpen={setOpen} />
      <CaseFiles n={n} />
      {open ? <CaseWork n={n} open={open} actions={actions.items} self={self} onClose={() => { setOpen(null); }} /> : null}
    </>
  );
}
const DO: Readonly<Record<"contain" | "investigate" | "plan" | "approve" | "verify" | "close", string>> = {
  contain: "ثبت مهار فوری", investigate: "ثبت علت ریشه‌ای", plan: "ثبت اقدام اصلاحی", approve: "تأیید برنامه اقدام", verify: "راستی‌آزمایی پرونده", close: "بستن پرونده",
};

// ------------------------------------------------------------------------------------------- actions
function Actions({ n, q, self, who, onOpen }: { n: Ncr; q: ReturnType<typeof useCaseActions>; self: string; who: (pk: string | null) => string; onOpen: (o: Open) => void }) {
  const { can } = useAuth();
  const numbers = new Map(q.items.map((a) => [a.capa_action_id, a.action_no]));
  const buttons = (a: CapaAction): [Open["what"], string][] => {
    const out: ["change" | "cancel" | "withdraw" | "complete" | "check", string][] = [];
    if (a.state === "PLANNED" && can(PERM8.capaManage)) out.push(["change", "ویرایش"], ["cancel", "لغو"]);
    if (a.state === "APPROVED" && a.owner_user_id === self && can(PERM8.capaComplete)) out.push(["complete", "ثبت انجام"]);
    if (a.state === "APPROVED" && a.owner_user_id !== self && a.created_by !== self && can(PERM8.ncrApprove)) out.push(["withdraw", "لغو اقدام تأییدشده"]);
    if (a.state === "DONE" && can(PERM8.capaCheck) && !workedOn(n, q.items, self)) out.push(["check", "بررسی اثر"]);
    return out;
  };
  return (
    <section className="p8part" aria-label="اقدام‌ها" data-testid="case-actions">
      <h3 className="dialog__sub">اقدام‌های اصلاحی و پیشگیرانه</h3>
      <DataView query={q} loading="در حال دریافت اقدام‌ها…" errorTitle="اقدام‌ها دریافت نشد" isEmpty={() => q.items.length === 0} empty={{ title: "اقدامی ثبت نشده است.", hint: "پرونده بدون دست‌کم یک اقدام اصلاحیِ انجام‌شده و اثربخش بسته نمی‌شود." }}>
        {() => (
          <ul className="plain-list">
            {q.items.map((a) => (
              <li key={a.capa_action_id} data-testid="action-row">
                <strong>{toFaDigits(a.action_no)}. {CAPA_KIND[a.kind]}</strong> · <StatusChip {...toneLabel(CAPA_STATE, a.state)} /> · مسئول: {who(a.owner_user_id)}{a.due_at ? ` · مهلت ${formatJalaliDateTime(a.due_at)}` : ""}
                <p className="p50text">{a.description_fa}</p>
                {a.supersedes_action_id ? <small className="muted">جایگزین اقدام {toFaDigits(numbers.get(a.supersedes_action_id) ?? "—")} که اثر نداشت. </small> : null}
                {a.cancel_reason ? <small className="muted">دلیل لغو: {a.cancel_reason}. </small> : null}
                {a.effectiveness_checks.map((c) => <small key={c.check_id} className="muted">بررسی اثر: {toneLabel(CAPA_STATE, c.result).label}، {c.note} · {formatJalaliDateTime(c.checked_at)}. </small>)}
                {buttons(a).map(([what, label]) => <button key={what} type="button" className="btn btn--outline btn--small" onClick={() => { onOpen({ what, a }); }} data-testid={`action-${what}`}>{label}</button>)}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      {q.isSuccess && mayPlan(n, q.items) && can(PERM8.capaManage) ? <div className="form__actions"><button type="button" className="btn btn--outline btn--small" onClick={() => { onOpen({ what: "plan" }); }} data-testid="action-new">اقدام تازه</button></div> : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- files
function CaseFiles({ n }: { n: Ncr }) {
  const { can } = useAuth();
  const path = `/quality/ncrs/${n.ncr_id}`;
  const q = useAllPages(["p8", "files"], `${path}/files`, g8.filePage);
  return (
    <section className="p8part" aria-label="مدرک‌ها" data-testid="case-files">
      <h3 className="dialog__sub">مدرک‌ها</h3>
      <DataView query={q} loading="در حال دریافت فایل‌ها…" errorTitle="فایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فایلی برای این پرونده ثبت نشده است." }}>
        {(d) => (
          <>
            <ul className="plain-list">
              {d.items.map((f) => (
                <li key={f.document_revision_id} data-testid="case-file">
                  {f.title_fa} · <bdi dir="ltr">{f.original_name}</bdi> <ScanState f={f} />
                  {f.scan_status === "CLEAN" ? <a className="btn btn--outline btn--small" href={`/api/v1${path}/files/${f.document_revision_id}/content`} download>دانلود</a> : null}
                  {f.attached ? null : <span className="muted"> هنوز مدرک قدمی نشده است</span>}
                </li>
              ))}
            </ul>
            <ScanNote files={d.items} onAgain={() => { void q.refetch(); }} />
          </>
        )}
      </DataView>
      {/* the server takes a file only from who works on this case or verifies it */}
      {n.state !== "CLOSED" && (can(PERM8.ncrManage) || can(PERM8.ncrVerify)) ? <EvidenceUpload path={path} after={[["p8", "files"]]} /> : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- the work of one step
function CaseWork({ n, open, actions, self, onClose }: { n: Ncr; open: Open; actions: CapaAction[]; self: string; onClose: () => void }) {
  const at = `/quality/ncrs/${n.ncr_id}`;
  const [ticked, setTicked] = useState(false);
  const [result, setResult] = useState("");
  const common = { n, onClose };
  switch (open.what) {
    case "edit":
      return <CaseDialog goods={{ pieces: n.subject_kind === "SERIAL", title: n.ncr_no, unit: n.subject_kind === "SERIAL" ? "عدد" : (n.affected_uom ?? "واحد لات"), subject: n.subject_kind === "SERIAL" ? { subject_kind: "SERIAL", serial_id: n.serial_id ?? "" } : { subject_kind: "MATERIAL_LOT", material_lot_id: n.material_lot_id ?? "" } }} initial={n} onClose={onClose} />;
    case "contain":
      return <ContainDialog {...common} />;
    case "plan":
      return <ActionDialog {...common} self={self} actions={actions} />;
    case "change":
      return <ActionDialog {...common} self={self} actions={actions} initial={open.a} />;
    case "investigate":
      return <StepDialog {...common} title="علت ریشه‌ای" about="علت اصلی عیب را بنویسید، نه نشانه آن." label="علت ریشه‌ای" long files="optional" submit="ثبت علت" send={(t, f, key) => send8(`${at}/investigate`, g8.ncr, { root_cause_fa: t, evidence_document_revision_ids: f }, key, n.row_version)} />;
    case "approve":
      return <StepDialog {...common} title="تأیید برنامه اقدام" about={`همه اقدام‌های برنامه‌ریزی‌شده با هم تأیید می‌شوند (${toFaDigits(actions.filter((a) => a.state === "PLANNED").length)} اقدام). بعد از تأیید، اقدام تغییر نمی‌کند.`} label="یادداشت تأیید" max={500} submit="تأیید برنامه" send={(t, _f, key) => send8(`${at}/approve-action`, g8.ncr, { note: t }, key, n.row_version)} />;
    case "verify":
      return <StepDialog {...common} title="راستی‌آزمایی پرونده" about="تأیید می‌کنید که عیب با این اقدام‌ها رفع شده است." label="یادداشت راستی‌آزمایی" files="required" submit="ثبت راستی‌آزمایی" send={(t, f, key) => send8(`${at}/verify`, g8.ncr, { note: t, evidence_document_revision_ids: f }, key, n.row_version)} />;
    case "close":
      return (
        <StepDialog {...common} title="بستن پرونده" about="پرونده بسته دوباره باز نمی‌شود. اگر توقف کیفی این پرونده هنوز فعال باشد، پرونده بسته نمی‌شود." label="یادداشت بستن" files="required" submit="بستن پرونده" ready={ticked} send={(t, f, key) => send8(`${at}/close`, g8.ncr, { note: t, evidence_document_revision_ids: f, verification_acknowledged: true }, key, n.row_version)}>
          <label className="p50tick"><input type="checkbox" checked={ticked} onChange={(e) => { setTicked(e.target.checked); }} data-testid="close-acknowledged" /> نتیجه راستی‌آزمایی را دیده‌ام.</label>
        </StepDialog>
      );
    case "complete":
      return <StepDialog {...common} title={`انجام اقدام ${toFaDigits(open.a.action_no)}`} about={open.a.description_fa} label="چه کاری انجام شد" files="required" submit="ثبت انجام" send={(t, f, key) => send8(`/quality/capa-actions/${open.a.capa_action_id}/complete`, g8.capa, { note: t, evidence_document_revision_ids: f }, key, open.a.row_version)} />;
    case "check":
      return (
        <StepDialog {...common} title={`بررسی اثر اقدام ${toFaDigits(open.a.action_no)}`} about={`${open.a.description_fa} — نتیجه یک بار ثبت می‌شود. اقدام بی‌اثر، اقدام تازه می‌خواهد.`} label="یادداشت بررسی" files="required" submit="ثبت نتیجه" ready={result !== ""} send={(t, f, key) => send8(`/quality/capa-actions/${open.a.capa_action_id}/effectiveness-checks`, g8.capa, { result, note: t, evidence_document_revision_ids: f }, key, open.a.row_version)}>
          <fieldset className="p8choice">
            <legend className="field__label">نتیجه</legend>
            {(["EFFECTIVE", "NOT_EFFECTIVE"] as const).map((r) => <label key={r}><input type="radio" name="effect" checked={result === r} onChange={() => { setResult(r); }} data-testid={`check-${r}`} /> {toneLabel(CAPA_STATE, r).label}</label>)}
          </fieldset>
        </StepDialog>
      );
    case "cancel":
    case "withdraw": {
      const path = `/quality/capa-actions/${open.a.capa_action_id}/${open.what === "cancel" ? "cancel" : "cancel-approved"}`;
      return <StepDialog {...common} title={`لغو اقدام ${toFaDigits(open.a.action_no)}`} about="اقدام لغوشده در سابقه پرونده می‌ماند." label="دلیل لغو" max={500} submit="لغو اقدام" danger send={(t, _f, key) => send8(path, g8.capa, { reason: t }, key, open.a.row_version)} />;
    }
  }
}

/** One text, files where the step needs them, and what else the step asks (`children`). */
function StepDialog({ n, title, about, label, long = false, max = 1000, files, submit, danger = false, ready = true, send, children, onClose }: { n: Ncr; title: string; about: string; label: string; long?: boolean; max?: number; files?: "optional" | "required"; submit: string; danger?: boolean; ready?: boolean; send: (text: string, files: string[], key: string) => Promise<unknown>; children?: ReactNode; onClose: () => void }) {
  const action = useAction();
  const [text, setText] = useState("");
  const [proof, setProof] = useState<string[]>([]);
  const ok = ready && text.trim().length >= 3 && (files !== "required" || proof.length > 0);
  return (
    <Dialog title={title} onClose={onClose} testId="step-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send(text.trim(), proof, key), AFTER).then((r) => { if (r) onClose(); }); }}>
        <p className="lead">{about}</p>
        {children}
        <Field label={`${label} (لازم)`}>{(id) => <textarea id={id} className="input" rows={3} maxLength={long ? 2000 : max} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="step-text" />}</Field>
        {files ? <EvidenceField path={`/quality/ncrs/${n.ncr_id}`} value={proof} onChange={setProof} required={files === "required"} /> : null}
        <ActionError error={action.error} fields={FIELDS50} plain />
        <div className="form__actions">
          <button type="submit" className={danger ? "btn btn--danger" : "btn btn--primary"} disabled={!ok || action.pending} data-testid="step-submit">{submit}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** An active hold of the same lot, or the reason why there is none. Goods of a serial have no such hold: there the text stands. */
function ContainDialog({ n, onClose }: { n: Ncr; onClose: () => void }) {
  const action = useAction();
  const holds = useLotHolds(n.material_lot_id);
  const [note, setNote] = useState("");
  const [holdId, setHoldId] = useState("");
  const [reason, setReason] = useState("");
  const lot = n.subject_kind === "MATERIAL_LOT";
  const active = holds.data?.items ?? [];
  const ok = note.trim().length >= 3 && (holdId !== "" || reason.trim().length >= 3);
  return (
    <Dialog title="مهار فوری" onClose={onClose} testId="step-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { containment_note: note.trim(), ...(holdId ? { quality_hold_id: holdId } : { no_hold_reason: reason.trim() }) };
          void action.run((key) => send8(`/quality/ncrs/${n.ncr_id}/contain`, g8.ncr, body, key, n.row_version), AFTER).then((r) => { if (r) onClose(); });
        }}
      >
        <Field label="چه کاری برای جلوگیری از مصرف یا ارسال انجام شد (لازم)">{(id) => <textarea id={id} className="input" rows={3} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="step-text" />}</Field>
        {lot && active.length > 0 ? (
          <Field label="توقف کیفی این لات">
            {(id) => (
              <select id={id} className="input" value={holdId} onChange={(e) => { setHoldId(e.target.value); }} data-testid="contain-hold">
                <option value="">بدون توقف، با دلیل</option>
                {active.map((h) => <option key={h.quality_hold_id} value={h.quality_hold_id}>{HOLD_KIND[h.kind] ?? "توقف"} · {formatJalaliDateTime(h.applied_at)}</option>)}
              </select>
            )}
          </Field>
        ) : null}
        {holdId === "" ? <Field label={lot ? "چرا توقف کیفی ندارد (لازم)" : "وضعیت توقف کالا (لازم)"} hint={lot ? (holds.isSuccess ? "توقف فعال را انتخاب کنید یا دلیل نبود آن را بنویسید." : "توقف‌های این لات خوانده نشد؛ دلیل یا وضعیت را بنویسید.") : "به پرونده محصول توقفی وصل نمی‌شود؛ بنویسید کالا متوقف است یا چرا لازم نیست."}>{(id) => <input id={id} className="input" maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="contain-reason" />}</Field> : null}
        <ActionError error={action.error} fields={FIELDS50} plain />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || action.pending} data-testid="step-submit">ثبت مهار</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** A planned action. Inspectors may not read the list of users, so nobody else can be named here: the owner is who plans it. */
function ActionDialog({ n, self, actions, initial, onClose }: { n: Ncr; self: string; actions: CapaAction[]; initial?: CapaAction; onClose: () => void }) {
  const action = useAction();
  const failed = unanswered(actions);
  const [kind, setKind] = useState<string>(initial?.kind ?? "CORRECTIVE");
  const [text, setText] = useState(initial?.description_fa ?? "");
  const [due, setDue] = useState<string | null>(dayOf(initial?.due_at));
  const [instead, setInstead] = useState(failed[0]?.capa_action_id ?? "");
  const other = !!initial && initial.owner_user_id !== self;
  return (
    <Dialog title={initial ? `ویرایش اقدام ${toFaDigits(initial.action_no)}` : "اقدام تازه"} onClose={onClose} testId="step-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { kind, description_fa: text.trim(), due_at: due ? dayEnd(due) : null };
          void action.run((key) => initial
            ? patch8(`/quality/capa-actions/${initial.capa_action_id}`, g8.capa, body, key, initial.row_version)
            : send8(`/quality/ncrs/${n.ncr_id}/capa-actions`, g8.capa, { ...body, owner_user_id: self, ...(instead ? { supersedes_action_id: instead } : {}) }, key), AFTER).then((r) => { if (r) onClose(); });
        }}
      >
        <Field label="نوع اقدام" hint="بستن پرونده دست‌کم یک اقدام اصلاحیِ اثربخش می‌خواهد.">
          {(id, hint) => (
            <select id={id} aria-describedby={hint} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }} data-testid="action-kind">
              {Object.entries(CAPA_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
        </Field>
        <Field label="شرح اقدام (لازم)">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="action-text" />}</Field>
        <JalaliDateField label="مهلت انجام" value={due} onChange={setDue} testId="action-due" hint="اختیاری؛ سال/ماه/روز" />
        {!initial && failed.length > 0 ? (
          <Field label="به جای اقدام بی‌اثر">
            {(id) => (
              <select id={id} className="input" value={instead} onChange={(e) => { setInstead(e.target.value); }} data-testid="action-instead">
                <option value="">هیچ‌کدام</option>
                {failed.map((a) => <option key={a.capa_action_id} value={a.capa_action_id}>اقدام {toFaDigits(a.action_no)}</option>)}
              </select>
            )}
          </Field>
        ) : null}
        <p className="field__hint" data-testid="action-owner">{other ? "مسئول این اقدام همکار دیگری است و تغییر نمی‌کند." : "مسئول اقدام: شما. نقش شما فهرست همکاران را نمی‌بیند؛ هر بازرس اقدام خودش را ثبت می‌کند."}</p>
        <ActionError error={action.error} fields={FIELDS50} plain />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={text.trim().length < 3 || action.pending} data-testid="step-submit">{initial ? "ثبت تغییر" : "ثبت اقدام"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

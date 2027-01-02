// Page 50 (08.5d): permits to send a lower grade than ordered (DEC-019 Q1, Q6). The inspector of products asks for one and brings
// the written consent of the customer; the quality manager and the commercial manager approve it, two different people. Only this
// kind is offered: who approves a permit for a material or a process is not decided (N8-8), and the server refuses those.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { g8, get8, K8, patch8, PERM8, send8, type DeviationPermit } from "../api/phase08";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { JalaliDateField } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { todayTehranIso } from "../lib/jalali";
import { CAPACITY, FIELDS50, permitState, PERMIT_KIND, whole } from "../lib/labels08qa";
import { pieces } from "../lib/qcSplit";
import { useAllPages } from "../lib/queries06";
import { useGrades, useProductStandards, useRequiredGradeNow, useRevision } from "../lib/queries08";
import { dayEnd, dayOf, dayStart } from "../lib/tehranDay";
import { useAction } from "../lib/useAction";
import { EvidenceUpload, ScanNote, ScanState } from "./evidenceUpload";
import { NotRead } from "./notRead";
import { RequiredGradeText } from "./qcParts";

const AFTER = [K8.all];
/** In which capacity a role approves (server: permits.CAPACITY_ROLES). */
const ROLE_OF: Readonly<Record<string, string>> = { QA: "quality_manager", COMMERCIAL: "commercial_manager" };

/** A new request for `serialId`, or a change of one that was not sent yet. */
export function PermitForm({ serialId, serialName, quantity = "", initial, onClose, onDone }: { serialId: string; serialName: ReactNode; quantity?: string; initial?: DeviationPermit; onClose: () => void; onDone?: (p: DeviationPermit) => void }) {
  const action = useAction();
  const grades = useGrades();
  const asked = useRequiredGradeNow(serialId);
  const required = asked.data?.required_grade;
  const specs = useProductStandards();
  const [qty, setQty] = useState(initial ? String(initial.quantity) : quantity);
  const [grade, setGrade] = useState(initial?.accepted_grade_id ?? "");
  const [spec, setSpec] = useState(initial?.spec_revision_id ?? "");
  const [from, setFrom] = useState<string | null>(dayOf(initial?.valid_from) ?? todayTehranIso());
  const [to, setTo] = useState<string | null>(dayOf(initial?.valid_to));
  const [why, setWhy] = useState(initial?.justification_fa ?? "");
  // always the grade that the order asks for now: the server takes no other (REV-1421)
  const wanted = required?.grade_id ?? null;
  const changed = !!initial && !!required && required.grade_id !== initial.required_grade_id;
  const top = grades.of(wanted)?.rank;
  const lower = top == null ? [] : grades.ranked.filter((g) => (g.rank ?? 0) > top);
  const usable = (specs.data?.items ?? []).filter((s) => s.approved_revision_id);
  const n = whole(qty);
  const ready = n !== null && !!wanted && lower.some((g) => g.grade_id === grade) && spec !== "" && !!from && !!to && from <= to && why.trim().length >= 3;
  return (
    <Dialog title={initial ? `ویرایش درخواست ${initial.permit_no}` : "درخواست مجوز انحراف"} onClose={onClose} testId="permit-form">
      <form
        className="form p8form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!from || !to) return;
          const body = { quantity: n, required_grade_id: wanted, accepted_grade_id: grade, spec_revision_id: spec, valid_from: dayStart(from), valid_to: dayEnd(to), justification_fa: why.trim() };
          void action.run((key) => initial
            ? patch8(`/quality/deviation-permits/${initial.deviation_permit_id}`, g8.permit, body, key, initial.row_version)
            : send8("/quality/deviation-permits", g8.permit, { kind: "GRADE_DIFFERENCE", serial_id: serialId, ...body }, key), AFTER).then((r) => { if (r) { onClose(); onDone?.(r.data); } });
        }}
      >
        <dl className="p8facts p8form__wide">
          <div><dt>سریال</dt><dd>{serialName}</dd></div>
          <div><dt>نوع</dt><dd>{PERMIT_KIND.GRADE_DIFFERENCE}</dd></div>
          <div><dt>گرید سفارش</dt><dd data-testid="permit-required"><RequiredGradeText r={required} /></dd></div>
        </dl>
        <div className="p8form__wide">
          <NotRead of={[asked]} what="گرید سفارش" then="درخواست ثبت نمی‌شود" />
          {grades.failed ? <p className="notice notice--error" role="alert">فهرست گریدها دریافت نشد؛ درخواست ثبت نمی‌شود.</p> : null}
          <NotRead of={[specs]} what="استانداردهای مشتری" then="درخواست ثبت نمی‌شود" />
        </div>
        {changed && required.grade_id ? <p className="notice notice--warning p8form__wide" role="status" data-testid="permit-form-changed">گرید سفارش از <bdi dir="ltr">{grades.code(initial.required_grade_id)}</bdi> به <bdi dir="ltr">{grades.code(required.grade_id)}</bdi> عوض شده است. گرید مجاز را دوباره ببینید و تغییر را ثبت کنید.</p> : null}
        {required && !required.grade_id ? <p className="notice notice--warning p8form__wide" data-testid="permit-no-grade">گرید سفارش این سریال جزو گریدهای مصوب نیست؛ برای آن مجوز گرید پایین‌تر ثبت نمی‌شود.</p> : null}
        <Field label="گرید مجاز (پایین‌تر از سفارش)" {...(wanted && grades.ready && lower.length === 0 ? { hint: "گرید پایین‌تری وجود ندارد." } : {})}>
          {(id) => (
            <select id={id} className="input" value={lower.some((g) => g.grade_id === grade) ? grade : ""} onChange={(e) => { setGrade(e.target.value); }} data-testid="permit-grade">
              <option value="">انتخاب کنید</option>
              {lower.map((g) => <option key={g.grade_id} value={g.grade_id}>{g.code}</option>)}
            </select>
          )}
        </Field>
        <Field label="تعداد (عدد)">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={qty} onChange={(e) => { setQty(e.target.value); }} data-testid="permit-quantity" />}</Field>
        <Field label="استاندارد مشتری" hint={specs.isSuccess && usable.length === 0 ? "هنوز استاندارد محصول تأییدشده‌ای نیست؛ مجوز نسخه استاندارد می‌خواهد." : "استاندارد همان مشتری؛ استاندارد مشتری دیگر پذیرفته نمی‌شود."}>
          {(id, hint) => (
            <select id={id} aria-describedby={hint} className="input" value={spec} onChange={(e) => { setSpec(e.target.value); }} data-testid="permit-standard">
              <option value="">انتخاب کنید</option>
              {usable.map((s) => <option key={s.spec_id} value={s.approved_revision_id ?? ""}>{s.title_fa} · {s.code}</option>)}
            </select>
          )}
        </Field>
        <JalaliDateField label="معتبر از" value={from} onChange={setFrom} testId="permit-from" />
        <JalaliDateField label="معتبر تا پایان" value={to} onChange={setTo} testId="permit-to" {...(from && to && from > to ? { hint: "پایان باید بعد از شروع باشد." } : {})} />
        <div className="p8form__wide"><Field label="دلیل درخواست (لازم)">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={why} onChange={(e) => { setWhy(e.target.value); }} data-testid="permit-why" />}</Field></div>
        <p className="field__hint p8form__wide">بعد از ثبت پیش‌نویس، رضایت کتبی مشتری را در همان درخواست بارگذاری کنید و آن را بفرستید.</p>
        <div className="p8form__wide"><ActionError error={action.error} fields={FIELDS50} plain /></div>
        <div className="form__actions p8form__wide">
          <button type="submit" className="btn btn--primary" disabled={!ready || action.pending} data-testid="permit-save">{initial ? "ثبت تغییر" : "ثبت پیش‌نویس"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

export function PermitView({ id, nameOf, now, onClose }: { id: string; nameOf: (serialId: string) => ReactNode; now: number; onClose: () => void }) {
  const q = useQuery({
    queryKey: [...K8.permits, "one", id],
    queryFn: async ({ signal }) => (await get8(`/quality/deviation-permits/${id}`, g8.permit, undefined, signal)).data,
  });
  return (
    <Dialog title={q.data ? `مجوز انحراف ${q.data.permit_no}` : "مجوز انحراف"} onClose={onClose} testId="permit-dialog">
      <DataView query={q} loading="در حال دریافت مجوز…" errorTitle="مجوز دریافت نشد">{(p) => <PermitBody p={p} name={nameOf(p.serial_id)} now={now} />}</DataView>
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن پنجره</button></div>
    </Dialog>
  );
}

function PermitBody({ p, name, now }: { p: DeviationPermit; name: ReactNode; now: number }) {
  const { can, me } = useAuth();
  const self = me?.user.user_id ?? "";
  const grades = useGrades();
  const spec = useRevision(p.spec_revision_id);
  const action = useAction();
  const [edit, setEdit] = useState(false);
  const [end, setEnd] = useState<"reject" | "revoke" | null>(null);
  const at = `/quality/deviation-permits/${p.deviation_permit_id}`;
  const writes = p.state === "DRAFT" && can(PERM8.deviationRequest);
  const over = Date.parse(p.valid_to) <= now;
  // while nobody has decided, the order may have changed (REV-1421)
  const pending = p.kind === "GRADE_DIFFERENCE" && (p.state === "DRAFT" || p.state === "SUBMITTED");
  const asked = useRequiredGradeNow(pending ? p.serial_id : null);
  const ordered = pending ? asked.data?.required_grade : undefined;
  const changed = !!ordered && ordered.grade_id !== p.required_grade_id;
  const rows: [string, ReactNode][] = [
    ["وضعیت", <StatusChip key="s" {...permitState(p, now)} testId="permit-state" />],
    ["نوع", PERMIT_KIND[p.kind] ?? "نامعلوم"],
    ["سریال", name],
    ["گرید سفارش", p.required_grade_id ? <bdi key="r" dir="ltr">{grades.code(p.required_grade_id)}</bdi> : "ندارد"],
    ["گرید مجاز", p.accepted_grade_id ? <bdi key="a" dir="ltr">{grades.code(p.accepted_grade_id)}</bdi> : "ندارد"],
    ["تعداد مجوز", pieces(p.quantity)],
    ["استفاده‌شده در ترخیص", pieces(p.reserved_quantity)],
    ["مانده", pieces(p.remaining_quantity)],
    ["ارسال‌شده", pieces(p.dispatched_quantity)],
    ["اعتبار", `${formatJalaliDateTime(p.valid_from)} تا ${formatJalaliDateTime(p.valid_to)}`],
    ["استاندارد مشتری", !p.spec_revision_id ? "ندارد" : spec.data ? `نسخه ${toFaDigits(spec.data.revision_no)}` : can(PERM8.specRead) ? "—" : "برای نقش شما قابل مشاهده نیست"],
    ["دلیل", p.justification_fa],
  ];
  return (
    <>
      <dl className="p8facts" data-testid="permit-facts">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {changed ? (
        <p className="notice notice--warning" role="status" data-testid="permit-grade-changed">
          گرید سفارش بعد از نوشتن این درخواست عوض شده است؛ سفارش اکنون: <RequiredGradeText r={ordered} />. {p.state === "DRAFT" ? "قبل از ارسال، درخواست باید ویرایش شود." : "این درخواست تأیید نمی‌شود و باید رد شود."}
        </p>
      ) : null}
      {pending ? <NotRead of={[asked]} what="گرید فعلی سفارش" then="سامانه هنگام ارسال و تأیید آن را بررسی می‌کند" /> : null}
      {writes ? <div className="form__actions"><button type="button" className="btn btn--outline btn--small" onClick={() => { setEdit(true); }} data-testid="permit-edit">ویرایش درخواست</button></div> : null}
      <Consent p={p} writes={writes} />
      <section className="p8part" aria-label="تأییدها" data-testid="permit-approvals">
        <h3 className="dialog__sub">تأییدها</h3>
        <ul className="plain-list">
          {p.approvals.map((a) => <li key={a.capacity} data-testid="permit-approval">{CAPACITY[a.capacity] ?? "تأییدکننده"}: {a.approved_by === self ? "شما" : "تأیید شد"} · {formatJalaliDateTime(a.approved_at)}{a.note ? ` · ${a.note}` : ""}</li>)}
          {p.missing_capacities.map((c) => <li key={c} className="muted" data-testid="permit-missing">{CAPACITY[c] ?? "تأییدکننده"}: هنوز تأیید نکرده است</li>)}
        </ul>
        {p.approvals.length + p.missing_capacities.length === 0 ? <p className="field__hint">تأییدی ثبت نشده است.</p> : null}
      </section>
      {p.state === "DRAFT" ? <SendPart p={p} writes={writes} changed={changed} /> : null}
      {p.state === "SUBMITTED" ? <Approve p={p} self={self} over={over} changed={changed} onReject={() => { action.reset(); setEnd("reject"); }} /> : null}
      {p.state === "APPROVED" || p.reserved_quantity > 0 || p.dispatched_quantity > 0 ? <Uses p={p} /> : null}
      {p.state === "APPROVED" && can(PERM8.deviationRevoke) ? (
        p.created_by === self ? <p className="field__hint">لغو مجوز با کسی غیر از درخواست‌کننده است.</p>
          : <div className="form__actions"><button type="button" className="btn btn--danger btn--small" onClick={() => { action.reset(); setEnd("revoke"); }} data-testid="permit-revoke">لغو مجوز</button></div>
      ) : null}
      {edit ? <PermitForm serialId={p.serial_id} serialName={name} initial={p} onClose={() => { setEdit(false); }} /> : null}
      {end ? (
        <ReasonDialog
          plain
          danger
          fields={FIELDS50}
          title={end === "reject" ? "رد درخواست مجوز" : "لغو مجوز"}
          label={end === "reject" ? "دلیل رد" : "دلیل لغو"}
          description={end === "reject" ? "درخواست ردشده دوباره باز نمی‌شود؛ درخواست تازه لازم است." : "بعد از لغو، هیچ محصول دیگری با این مجوز ترخیص نمی‌شود. لغو برگشت ندارد."}
          submitLabel={end === "reject" ? "رد درخواست" : "لغو مجوز"}
          action={action}
          onClose={() => { setEnd(null); }}
          onSubmit={async (reason) => !!(await action.run((key) => send8(`${at}/${end}`, g8.permit, { reason }, key, p.row_version), AFTER))}
        />
      ) : null}
    </>
  );
}

/** The written consent of the customer: a file of this request, named in it while it is a draft. */
function Consent({ p, writes }: { p: DeviationPermit; writes: boolean }) {
  const path = `/quality/deviation-permits/${p.deviation_permit_id}`;
  const q = useAllPages(["p8", "files"], `${path}/files`, g8.filePage);
  const action = useAction();
  const named = p.customer_consent_document_revision_id;
  return (
    <section className="p8part" aria-label="رضایت کتبی مشتری" data-testid="permit-consent">
      <h3 className="dialog__sub">رضایت کتبی مشتری</h3>
      <p className={named ? "field__hint" : "notice notice--warning"} data-testid="permit-consent-state">{named ? "مدرک رضایت مشتری ثبت شده است." : "مدرک رضایت مشتری هنوز ثبت نشده است؛ بدون آن مجوز تأیید نمی‌شود."}</p>
      <DataView query={q} loading="در حال دریافت فایل‌ها…" errorTitle="فایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فایلی بارگذاری نشده است." }}>
        {(d) => (
          <>
            <ul className="plain-list">
              {d.items.map((f) => (
                <li key={f.document_revision_id} data-testid="permit-file">
                  {f.document_revision_id === named ? <strong>رضایت مشتری · </strong> : null}<bdi dir="ltr">{f.original_name}</bdi> <ScanState f={f} />
                  {f.scan_status === "CLEAN" ? <a className="btn btn--outline btn--small" href={`/api/v1${path}/files/${f.document_revision_id}/content`} download>دانلود</a> : null}{" "}
                  {writes && f.scan_status === "CLEAN" && f.document_revision_id !== named ? <button type="button" className="btn btn--outline btn--small" disabled={action.pending} onClick={() => { void action.run((key) => patch8(path, g8.permit, { customer_consent_document_revision_id: f.document_revision_id }, key, p.row_version), AFTER); }} data-testid="permit-consent-set">ثبت به عنوان رضایت مشتری</button> : null}
                </li>
              ))}
            </ul>
            <ScanNote files={d.items} onAgain={() => { void q.refetch(); }} />
          </>
        )}
      </DataView>
      <ActionError error={action.error} fields={FIELDS50} plain />
      {writes ? <EvidenceUpload path={path} after={[["p8", "files"]]} /> : null}
    </section>
  );
}

function SendPart({ p, writes, changed }: { p: DeviationPermit; writes: boolean; changed: boolean }) {
  const action = useAction();
  const [note, setNote] = useState("");
  if (!writes) return <p className="notice notice--info" role="status">درخواست هنوز فرستاده نشده است؛ فرستادن آن با بازرس محصول است.</p>;
  const consent = p.customer_consent_document_revision_id !== null;
  return (
    <form className="form p8part" data-testid="permit-send" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send8(`/quality/deviation-permits/${p.deviation_permit_id}/submit`, g8.permit, { note: note.trim() }, key, p.row_version), AFTER); }}>
      <Field label="یادداشت ارسال (لازم)" hint={consent ? "بعد از ارسال، درخواست و فایل آن تغییر نمی‌کند." : "اول رضایت مشتری را ثبت کنید؛ بعد از ارسال نمی‌توان آن را اضافه کرد."}>{(id, hint) => <input id={id} aria-describedby={hint} className="input" maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="permit-send-note" />}</Field>
      <ActionError error={action.error} fields={FIELDS50} plain />
      <div className="form__actions"><button type="submit" className="btn btn--primary" disabled={!consent || changed || note.trim().length < 3 || action.pending} data-testid="permit-submit">ارسال برای تأیید</button></div>
    </form>
  );
}

function Approve({ p, self, over, changed, onReject }: { p: DeviationPermit; self: string; over: boolean; changed: boolean; onReject: () => void }) {
  const { can, rolesFor } = useAuth();
  const action = useAction();
  const [note, setNote] = useState("");
  const waits = `در انتظار تأیید: ${p.missing_capacities.map((c) => CAPACITY[c] ?? "تأییدکننده").join("، ")}.`;
  const say = (why: string) => <p className="notice notice--info" role="status" data-testid="permit-waits">{waits} {why}</p>;
  if (!can(PERM8.deviationApprove)) return say("نقش شما تأیید نمی‌کند.");
  if (p.created_by === self) return say("درخواست‌کننده، درخواست خودش را تأیید یا رد نمی‌کند.");
  const roles = rolesFor(PERM8.deviationApprove);
  const mine = p.approvals.some((a) => a.approved_by === self) ? [] : p.missing_capacities.filter((c) => roles.has(ROLE_OF[c] ?? ""));
  const capacity = mine[0];
  const reject = <button type="button" className="btn btn--danger" onClick={onReject} data-testid="permit-reject">رد درخواست</button>;
  if (!capacity || over) return <>{say(over ? "مدت این مجوز تمام شده است و دیگر تأیید نمی‌شود." : p.approvals.some((a) => a.approved_by === self) ? "تأیید شما ثبت شده است؛ تأیید دوم با فرد دیگری است." : "تأیید سمت شما ثبت شده است.")}<div className="form__actions">{reject}</div></>;
  return (
    <form className="form p8part" data-testid="permit-approve" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send8(`/quality/deviation-permits/${p.deviation_permit_id}/approve`, g8.permit, { capacity, note: note.trim() }, key, p.row_version), AFTER); }}>
      <h3 className="dialog__sub">تأیید به عنوان {CAPACITY[capacity]}</h3>
      {p.customer_consent_document_revision_id ? null : <p className="notice notice--warning">رضایت مشتری ثبت نشده است؛ این درخواست تأیید نمی‌شود و باید رد شود.</p>}
      <Field label="یادداشت تأیید (لازم)">{(id) => <textarea id={id} className="input" rows={2} maxLength={500} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="permit-note" />}</Field>
      <ActionError error={action.error} fields={FIELDS50} plain />
      <div className="form__actions">
        <button type="submit" className="btn btn--primary" disabled={!p.customer_consent_document_revision_id || changed || note.trim().length < 3 || action.pending} data-testid="permit-approve-submit">تأیید</button>
        {reject}
      </div>
    </form>
  );
}

function Uses({ p }: { p: DeviationPermit }) {
  const q = useAllPages([...K8.permits, "uses"], `/quality/deviation-permits/${p.deviation_permit_id}/uses`, g8.usePage);
  return (
    <section className="p8part" aria-label="ارسال با این مجوز" data-testid="permit-uses">
      <h3 className="dialog__sub">ارسال با این مجوز</h3>
      <DataView query={q} loading="در حال دریافت سابقه…" errorTitle="سابقه دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز چیزی با این مجوز ارسال نشده است." }}>
        {(d) => <ul className="plain-list">{d.items.map((u) => <li key={u.use_id}>{u.kind === "USE" ? "ارسال" : "برگشت به مجوز"} · {pieces(u.quantity)} · {formatJalaliDateTime(u.used_at)}</li>)}</ul>}
      </DataView>
    </section>
  );
}

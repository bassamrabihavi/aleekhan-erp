// Page 42, dynamic fields (11.5, DEC-136): define a DRAFT, change its label and options, and publish it; two people retire it (DEC-135,
// APPROVED): one asks, another one decides, and the field stays in use until then. The key
// and the type never change. Whoever wrote on a field does not publish it, the owner included; personal and payroll data
// (S3) is never a form field. A published field appears in a form only when a published layout names it.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g11, get11, K11, PERM11, send11, type DynamicField, type FieldOptions, type FieldRetirement, type FieldType } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { FIELD_STATUS, FIELD_TYPE, FORM_SCOPE, RETIREMENT_STATUS, SECURITY_CLASS } from "../lib/labels11";
import { useDynamicFields } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";
import { Action11, NOT_IN_FORMS, Who } from "./phase11Shared";
import { ReasonField, Submit } from "./RuleEditor";

const KEY = /^[a-z][a-z0-9_]{2,63}$/;

export function FieldsSection() {
  const { can } = useAuth();
  const q = useDynamicFields();
  const [open, setOpen] = useState<string | null>(null);
  const [scope, setScope] = useState("");
  const chosen = q.data?.items.find((f) => f.field_key === open);
  return (
    <Section title="فیلدهای پویای فرم‌ها" titleId="p42-fields" testId="fields-panel">
      {!can(PERM11.fieldRead) ? (
        <p className="field__hint" data-testid="fields-forbidden">دیدن فیلدها مجوز <bdi dir="ltr">{PERM11.fieldRead}</bdi> می‌خواهد.</p>
      ) : (
        <>
          <div className="toolbar11">
            <Field label="فرم">
              {(id) => (
                <select id={id} className="input" value={scope} onChange={(e) => { setScope(e.target.value); }} data-testid="fields-scope">
                  <option value="">همه فرم‌ها</option>
                  {Object.entries(FORM_SCOPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              )}
            </Field>
          </div>
          <DataView query={q} loading="در حال دریافت فیلدها…" errorTitle="فیلدهای پویا دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "فیلد پویایی تعریف نشده است." }}>
            {(d) => {
              const rows = d.items.filter((f) => scope === "" || f.entity_scope === scope);
              return (
                <TableWrap>
                  <table className="table table--plain" data-testid="fields-table">
                    <caption className="sr-only">فیلدهای پویا</caption>
                    <thead><tr><th scope="col">برچسب</th><th scope="col">کلید ثابت</th><th scope="col">فرم</th><th scope="col">نوع</th><th scope="col">طبقه</th><th scope="col">وضعیت</th></tr></thead>
                    <tbody>
                      {rows.length === 0 ? <tr><td colSpan={6} className="table__empty">این فرم فیلد پویایی ندارد.</td></tr> : null}
                      {rows.map((f) => (
                        <tr key={f.field_key} data-testid="field-row">
                          <td><button type="button" className="linkbtn" onClick={() => { setOpen(f.field_key); }} data-testid={`field-open-${f.field_key}`}>{f.label_fa}</button></td>
                          <td><code dir="ltr">{f.field_key}</code></td>
                          <td>{FORM_SCOPE[f.entity_scope] ?? <bdi dir="ltr">{f.entity_scope}</bdi>}</td>
                          <td>{FIELD_TYPE[f.datatype]}</td>
                          <td>{SECURITY_CLASS[f.security_class]}</td>
                          <td><StatusChip {...toneLabel(FIELD_STATUS, f.status)} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
              );
            }}
          </DataView>
        </>
      )}
      {chosen ? <FieldDialog field={chosen} onClose={() => { setOpen(null); }} /> : null}
    </Section>
  );
}

/** A new DRAFT of a dynamic field (PHASE_01 createDynamicField). */
export function DefineFieldDialog({ scope, onClose }: { scope: string; onClose: () => void }) {
  const action = useAction();
  const [f, setF] = useState<{ form: string; label: string; key: string; type: FieldType; cls: string; help: string }>({ form: scope, label: "", key: "", type: "STRING", cls: "S1", help: "" });
  const ready = f.label.trim() !== "" && KEY.test(f.key);
  async function create(): Promise<void> {
    const body = { field_key: f.key, entity_scope: f.form, label_fa: f.label.trim(), datatype: f.type, security_class: f.cls, ...(f.help.trim() ? { help_fa: f.help.trim() } : {}) };
    if (await action.run((key) => send11("/admin/dynamic-fields", g11.field, body, key), [K11.config])) onClose();
  }
  return (
    <Dialog title="ایجاد پارامتر جدید (فیلد فرم)" onClose={onClose} testId="define-field-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void create(); }}>
        <p className="lead">فیلد به‌صورت پیش‌نویس ثبت می‌شود. نفر دوم آن را منتشر می‌کند و پس از آن در چیدمان قابل استفاده است. پارامترهای سیاستی و فنی سامانه از این راه ساخته نمی‌شود.</p>
        <div className="formgrid">
          <Field label="برچسب فارسی">{(id) => <input id={id} className="input" required maxLength={200} value={f.label} onChange={(e) => { setF({ ...f, label: e.target.value }); }} data-testid="field-label" />}</Field>
          <Field label="کلید ثابت (System Key)" hint="حرف کوچک لاتین، رقم و خط زیر؛ بعداً تغییر نمی‌کند">
            {(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required value={f.key} aria-invalid={f.key !== "" && !KEY.test(f.key)} onChange={(e) => { setF({ ...f, key: e.target.value.trim() }); }} data-testid="field-key" />}
          </Field>
          <Field label="فرم">
            {(id) => <select id={id} className="input" value={f.form} onChange={(e) => { setF({ ...f, form: e.target.value }); }} data-testid="field-form">{Object.entries(FORM_SCOPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}
          </Field>
          <Field label="نوع داده">
            {(id) => <select id={id} className="input" value={f.type} onChange={(e) => { setF({ ...f, type: e.target.value as FieldType }); }} data-testid="field-type">{Object.entries(FIELD_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}
          </Field>
          <Field label="طبقه امنیتی" hint="داده شخصی و حقوقی (S3) در فیلد فرم نمی‌آید">
            {(id, h) => <select id={id} aria-describedby={h} className="input" value={f.cls} onChange={(e) => { setF({ ...f, cls: e.target.value }); }} data-testid="field-class">{["S0", "S1", "S2"].map((k) => <option key={k} value={k}>{SECURITY_CLASS[k]}</option>)}</select>}
          </Field>
          <Field label="راهنما (اختیاری)">{(id) => <input id={id} className="input" maxLength={500} value={f.help} onChange={(e) => { setF({ ...f, help: e.target.value }); }} />}</Field>
        </div>
        <ActionError error={action.error} />
        <Submit label="ثبت پیش‌نویس فیلد" pending={action.pending} disabled={!ready} onClose={onClose} testId="define-field-submit" />
      </form>
    </Dialog>
  );
}

const MOVE = {
  publish: { title: "انتشار فیلد", text: `فیلد منتشر می‌شود، دیگر تغییر نمی‌کند و می‌توان آن را در چیدمان گذاشت. ${NOT_IN_FORMS} این کار فرم‌ها را تغییر نمی‌دهد.`, button: "انتشار" },
  retire: { title: "درخواست بازنشستگی فیلد", text: "درخواست ثبت می‌شود و نفر دوم تصمیم می‌گیرد. تا آن زمان فیلد در استفاده می‌ماند.", button: "ثبت درخواست" },
  approve: { title: "تأیید بازنشستگی", text: `فیلد بازنشسته می‌شود و دیگر در چیدمان تازه نمی‌آید؛ برگشت ندارد. مقدارهای ثبت‌شده حذف نمی‌شود. ${NOT_IN_FORMS} این کار فرم‌ها را تغییر نمی‌دهد.`, button: "تأیید و بازنشستگی" },
  reject: { title: "رد بازنشستگی", text: "درخواست بسته می‌شود و فیلد در استفاده می‌ماند.", button: "رد درخواست" },
  withdraw: { title: "پس گرفتن درخواست", text: "درخواست شما بسته می‌شود و فیلد در استفاده می‌ماند.", button: "پس گرفتن" },
} as const;
const DANGER: readonly string[] = ["retire", "approve"];

function FieldDialog({ field, onClose }: { field: DynamicField; onClose: () => void }) {
  const { me, can } = useAuth();
  const action = useAction();
  const [move, setMove] = useState<keyof typeof MOVE | null>(null);
  const q = useQuery({
    queryKey: [...K11.config, "options", field.field_key, field.row_version],
    queryFn: async ({ signal }) => (await get11(`/admin/dynamic-fields/${field.field_key}/options`, g11.fieldOptions, undefined, signal)).data,
  });
  const asked = useQuery({
    queryKey: [...K11.config, "retirements", field.field_key, field.row_version],
    queryFn: async ({ signal }) => (await get11(`/admin/dynamic-fields/${field.field_key}/retirements`, g11.retirementPage, undefined, signal)).data,
    enabled: field.status !== "DRAFT" && can(PERM11.fieldRead),
  });
  const last = asked.data?.items[0];
  const open = last?.status === "PENDING" ? last : undefined;
  const own = me !== null && q.data?.author_ids.includes(me.user.user_id) === true;
  const path = `/admin/dynamic-fields/${field.field_key}`;
  const start = (m: keyof typeof MOVE) => () => { action.reset(); setMove(m); };
  if (move) {
    const onRequest = open !== undefined && (move === "approve" || move === "reject" || move === "withdraw");
    return (
      <ReasonDialog
        title={`${MOVE[move].title}: ${field.label_fa}`}
        description={MOVE[move].text}
        submitLabel={MOVE[move].button}
        danger={DANGER.includes(move)}
        action={action}
        onClose={() => { setMove(null); }}
        onSubmit={async (reason) =>
          (await action.run<unknown>(
            (key) =>
              onRequest
                ? send11(`${path}/retirements/${open.retirement_id}/${move}`, g11.retirement, { reason }, key, open.row_version)
                : move === "retire"
                  ? send11(`${path}/retire`, g11.retirement, { reason }, key, field.row_version)
                  : send11(`${path}/publish`, g11.field, { reason }, key, field.row_version),
            [K11.config],
          )) !== undefined
        }
        testId="field-move-dialog"
      />
    );
  }
  return (
    <Dialog title={`فیلد «${field.label_fa}»`} onClose={onClose} testId="field-dialog">
      <dl className="meta meta--rows">
        <div><dt>کلید ثابت</dt><dd><code dir="ltr">{field.field_key}</code></dd></div>
        <div><dt>فرم / نوع / طبقه</dt><dd>{FORM_SCOPE[field.entity_scope] ?? field.entity_scope} / {FIELD_TYPE[field.datatype]} / {SECURITY_CLASS[field.security_class]}</dd></div>
        <div><dt>وضعیت</dt><dd><StatusChip {...toneLabel(FIELD_STATUS, field.status)} testId="field-status" /></dd></div>
      </dl>
      <DataView query={q} loading="در حال دریافت گزینه‌ها…" errorTitle="گزینه‌های فیلد دریافت نشد">
        {(o) => (field.status === "DRAFT" ? <DraftFieldForm key={o.row_version} field={field} options={o} /> : <OptionsText o={o} />)}
      </DataView>
      <div className="actions6">
        <Action11
          label="انتشار"
          perm={PERM11.fieldPublish}
          blocked={field.status !== "DRAFT" ? "فقط پیش‌نویس منتشر می‌شود." : q.isError ? "نویسندگان فیلد دریافت نشد؛ دوباره تلاش کنید." : !q.isSuccess ? "نویسندگان فیلد هنوز دریافت نشده است." : own ? "شما در نوشتن این فیلد نقش داشته‌اید؛ نفر دوم منتشر می‌کند و مالک هم استثنا نیست (DEC-136)." : null}
          tone="primary"
          onClick={start("publish")}
          testId="field-publish"
        />
        <Action11
          label="درخواست بازنشستگی"
          perm={PERM11.fieldPublish}
          blocked={field.status !== "PUBLISHED" ? "فقط فیلد منتشرشده بازنشسته می‌شود." : asked.isError ? "درخواست‌های این فیلد دریافت نشد؛ دوباره تلاش کنید." : !asked.isSuccess ? "درخواست‌های این فیلد هنوز دریافت نشده است." : open ? "یک درخواست بازنشستگی منتظر تصمیم است." : null}
          tone="danger"
          onClick={start("retire")}
          testId="field-retire"
        />
      </div>
      {own && field.status === "DRAFT" ? <p className="gatenote" data-testid="field-author-note">شما در نوشتن این فیلد نقش داشته‌اید؛ نفر دوم باید آن را منتشر کند (DEC-136).</p> : null}
      {field.status === "PUBLISHED" ? <p className="gatenote" data-testid="field-retire-note">بازنشسته کردن دو نفر می‌خواهد: یکی درخواست می‌دهد و نفر دوم تصمیم می‌گیرد (DEC-135).</p> : null}
      {field.status === "DRAFT" ? null : (
        <DataView query={asked} loading="در حال دریافت درخواست‌ها…" errorTitle="درخواست‌های بازنشستگی دریافت نشد">
          {() => (last ? <Retirement r={last} start={start} /> : null)}
        </DataView>
      )}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** The newest request: who asked and why; approve or reject by a second person, taken back by who asked. */
function Retirement({ r, start }: { r: FieldRetirement; start: (m: "approve" | "reject" | "withdraw") => () => void }) {
  const { me } = useAuth();
  const id = me?.user.user_id ?? "";
  const who = (x: string, name?: string | null) => <Who id={x} name={name} me={id} />;
  const barred = r.barred_ids.includes(id) ? `شما این درخواست را داده‌اید یا در نوشتن فیلد نقش داشته‌اید؛ نفر دوم تصمیم می‌گیرد و مالک هم استثنا نیست (DEC-135).` : null;
  return (
    <section aria-labelledby="field-retirement" data-testid="field-retirement">
      <h3 id="field-retirement" className="panel__sub">درخواست بازنشستگی <StatusChip {...toneLabel(RETIREMENT_STATUS, r.status)} testId="retirement-status" /></h3>
      <dl className="meta meta--rows">
        <div><dt>درخواست‌دهنده</dt><dd data-testid="retirement-people">{who(r.requested_by, r.requested_by_name)}، {formatJalaliDateTime(r.requested_at)}</dd></div>
        <div><dt>دلیل</dt><dd>{r.reason}</dd></div>
        {r.decided_by && r.status !== "WITHDRAWN" ? <div><dt>تصمیم‌گیرنده</dt><dd>{who(r.decided_by, r.decided_by_name)}: {r.decision_reason}</dd></div> : null}
      </dl>
      {r.status === "PENDING" ? (
        <>
          <div className="actions6">
            <Action11 label="تأیید بازنشستگی" perm={PERM11.fieldPublish} blocked={barred} tone="danger" onClick={start("approve")} testId="retirement-approve" />
            <Action11 label="رد" perm={PERM11.fieldPublish} blocked={barred} onClick={start("reject")} testId="retirement-reject" />
            <Action11 label="پس گرفتن" perm={PERM11.fieldPublish} blocked={r.requested_by === id ? null : "فقط درخواست‌دهنده آن را پس می‌گیرد."} onClick={start("withdraw")} testId="retirement-withdraw" />
          </div>
          {barred ? <p className="gatenote" data-testid="retirement-barred-note">{barred}</p> : null}
        </>
      ) : null}
    </section>
  );
}

function OptionsText({ o }: { o: FieldOptions }) {
  if (o.allowed_values) return <p>گزینه‌ها: {o.allowed_values.join("، ")}</p>;
  if (o.reference_scope) return <p>ارجاع به رکوردهای {FORM_SCOPE[o.reference_scope] ?? o.reference_scope}</p>;
  return <p className="field__hint">این نوع فیلد گزینه‌ای ندارد.</p>;
}

/** Label and options of a DRAFT: two operations of the API, so two buttons. */
function DraftFieldForm({ field, options }: { field: DynamicField; options: FieldOptions }) {
  const action = useAction();
  const { can } = useAuth();
  const [label, setLabel] = useState(field.label_fa);
  const [list, setList] = useState((options.allowed_values ?? []).join("\n"));
  const [form, setForm] = useState(options.reference_scope ?? "customer");
  const [reason, setReason] = useState("");
  const path = `/admin/dynamic-fields/${field.field_key}`;
  const mayWrite = can(PERM11.fieldDefine);
  const values = list.split("\n").map((x) => x.trim()).filter(Boolean);
  const hasOptions = field.datatype === "ENUM" || field.datatype === "REFERENCE";
  if (!mayWrite) return <><OptionsText o={options} /><p className="field__hint">تغییر پیش‌نویس مجوز <bdi dir="ltr">{PERM11.fieldDefine}</bdi> می‌خواهد.</p></>;
  return (
    <div className="form">
      <div className="toolbar11">
        <Field label="برچسب فارسی">{(id) => <input id={id} className="input" maxLength={200} value={label} onChange={(e) => { setLabel(e.target.value); }} data-testid="draft-label" />}</Field>
        <button type="button" className="btn btn--outline btn--small" disabled={action.pending || label.trim() === "" || label.trim() === field.label_fa} onClick={() => { void action.run((key) => send11(path, g11.field, { label_fa: label.trim() }, key, field.row_version, "PATCH"), [K11.config]); }} data-testid="draft-label-save">ذخیره برچسب</button>
      </div>
      {hasOptions ? (
        <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send11(`${path}/options`, g11.fieldOptions, { ...(field.datatype === "ENUM" ? { allowed_values: values } : { reference_scope: form }), reason: reason.trim() }, key, options.row_version, "PATCH"), [K11.config]); }}>
          {field.datatype === "ENUM" ? (
            <Field label="گزینه‌ها (هر خط یک گزینه)" hint="بدون گزینه، فیلد منتشر نمی‌شود">{(id, h) => <textarea id={id} aria-describedby={h} className="input" rows={4} value={list} onChange={(e) => { setList(e.target.value); }} data-testid="draft-options" />}</Field>
          ) : (
            <Field label="ارجاع به رکوردهای">{(id) => <select id={id} className="input" value={form} onChange={(e) => { setForm(e.target.value); }} data-testid="draft-reference">{Object.entries(FORM_SCOPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
          )}
          <ReasonField value={reason} onChange={setReason} />
          <button type="submit" className="btn btn--outline btn--small" disabled={action.pending || reason.trim().length < 3 || (field.datatype === "ENUM" && values.length === 0)} data-testid="draft-options-save">ذخیره گزینه‌ها</button>
        </form>
      ) : null}
      <ActionError error={action.error} />
    </div>
  );
}

// Page 42 «پارامترها» (MOCK_UI_BINDING §6.4, PHASE_01 part): parameter catalogue, value history, propose and
// publish by classification. OWNER_POLICY: the owner alone, one step (Q-0103). TECHNICAL: proposed, then
// published by a config approver. BUSINESS_RULE: maker-checker AND blocked until its decision is approved - the
// server answers 409 RULE_NOT_APPROVED, which is shown as is (never computed client-side).
// 11.5: the layout of the mockup with the form layout designer (LayoutDesigner / LayoutHistory) and the dynamic fields
// (DynamicFields); the PHASE_01 list of parameters is below them.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { paramGuards, read, write, type Parameter, type ParameterValue } from "../api/phase01";
import { OWNER_ROLE, PERM11 } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { CLASSIFICATION, toneLabel, VALUE_STATUS, type ToneLabel } from "../lib/labels";
import { localInputToUtc, nowUtc, QK } from "../lib/queries";
import { fetchAllOptions } from "../lib/paging";
import { useAllLayoutRevisions, useDynamicFields, useLayouts } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { DefineFieldDialog, FieldsSection } from "./DynamicFields";
import { LayoutWorkspace } from "./LayoutDesigner";
import { Section } from "./phase05Shared";
import { Action11, P11Tabs } from "./phase11Shared";

const C = { propose: "platform.config.parameter.propose", publish: "platform.config.parameter.publish" };

function show(v: ParameterValue["value"] | undefined): string {
  if (!v) return "—";
  if (v.value === null) return "(خالی)";
  if (typeof v.value === "boolean") return v.value ? "بله" : "خیر";
  if (v.datatype === "BOOLEAN") return v.value === "true" ? "بله" : v.value === "false" ? "خیر" : v.value;
  return v.value;
}

const CLASS_HINT: Record<Parameter["classification"], string> = {
  OWNER_POLICY: "سیاست مالک: فقط مالک سامانه، در یک گام، با دلیل و تأیید دومرحله‌ای (Q-0103).",
  TECHNICAL: "فنی: پیشنهاد می‌شود و تأییدکننده پارامترها منتشر می‌کند.",
  BUSINESS_RULE: "قاعده کسب‌وکار: نفر دوم منتشر می‌کند و تا تصویب تصمیم مربوط، سرور ثبت/انتشار را مسدود می‌کند.",
};

const TITLE = "مدیریت پارامترها و چیدمان صفحه‌ها";
const OWNER = "مدیریت سیستم · پیکربندی فیلد و UI · صفحه ۴۲";

export function ParametersPage() {
  const { can, canAny } = useAuth();
  const [defining, setDefining] = useState(false);
  if (!canAny([PERM11.parameterRead, PERM11.layoutRead, PERM11.fieldRead])) {
    return (
      <div className="page" data-testid="page-parameters">
        <PageHead page={OWNER} title={TITLE} />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p11fit p11fit--p42" data-testid="page-parameters">
      <PageHead
        page={OWNER}
        title={TITLE}
        lead="فیلد فرم، محل و ترتیب نمایش، دسترسی، پیش‌نمایش و انتشار نسخه‌دار."
        actions={
          <>
            <PageInfoButtons
              help={<p>فقط چیدمان پنج فرم تنظیم می‌شود: مشتری، محصول، استایل، سفارش و سریال. نویسنده پیش‌نویس می‌سازد، پیش‌نمایش می‌بیند و ارسال می‌کند؛ نفر دوم تأیید و منتشر می‌کند و هیچ‌کس، حتی مالک، کار خودش را تأیید نمی‌کند (DEC-136). چیدمان دسترسی را بیشتر نمی‌کند؛ سرور هر بار دوباره بررسی می‌کند.</p>}
              owner="مدیریت سیستم · پیکربندی فیلد و UI"
              sources={[
                { label: "فیلدهای ماژول", detail: "تعریف خود ماژول؛ این‌جا فقط محل، ترتیب و محدودیت آن تنظیم می‌شود" },
                { label: "فیلدهای پویا", detail: "تعریف همین سامانه با کلید ثابت" },
                { label: "پارامترها", detail: "مقدارهای نسخه‌دار با تصمیم مبنا" },
              ]}
            />
            <Action11 label="ایجاد پارامتر جدید" perm={PERM11.fieldDefine} tone="primary" onClick={() => { setDefining(true); }} testId="field-new" />
          </>
        }
      />
      <P11Tabs current="parameters" />
      <ConfigKpis />
      <LayoutWorkspace>
        <ControlTable />
      </LayoutWorkspace>
      <FieldsSection />
      {can(PERM11.parameterRead) ? <ParameterList /> : null}
      {defining ? <DefineFieldDialog scope="order" onClose={() => { setDefining(false); }} /> : null}
    </div>
  );
}

function useParameterList() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...QK.parameters, "list"],
    enabled: can(PERM11.parameterRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await read("/admin/parameters", paramGuards.paramPage, p, signal)).data),
  });
}

function ConfigKpis() {
  const { can } = useAuth();
  const params = useParameterList();
  const layouts = useLayouts();
  const fields = useDynamicFields();
  const revisions = useAllLayoutRevisions((layouts.data?.items ?? []).map((l) => l.layout_id));
  const known = layouts.isSuccess ? revisions : null;
  const waiting = known?.filter((r) => r.status === "IN_REVIEW") ?? [];
  const risky = waiting.filter((r) => r.fields.some((f) => f.required || f.required_if !== null)).length;
  const items = params.data?.items;
  const none = (perm: string, text: string) => (can(perm) ? text : "مجوز دیدن ندارید");
  return (
    <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های پیکربندی">
      <Kpi label="پارامترهای فعال" value={items ? toFaDigits(items.filter((p) => p.active_value).length) : "—"} note={items ? `از ${toFaDigits(items.length)} پارامتر سامانه` : none(PERM11.parameterRead, "دریافت نشده")} testId="kpi-params" />
      <Kpi label="چیدمان در حال بررسی" value={known ? `${toFaDigits(waiting.length)} نسخه` : "—"} note={known ? "منتظر نفر دوم" : none(PERM11.layoutRead, "دریافت نشده")} testId="kpi-review" />
      <Kpi label="تغییر پرریسک" value={known ? toFaDigits(risky) : "—"} note={known ? "نسخه منتظر با فیلد اجباری" : none(PERM11.layoutRead, "دریافت نشده")} tone="critical" testId="kpi-risky" />
      <Kpi label="فیلدهای تاریخی محفوظ" value={fields.data ? toFaDigits(fields.data.items.filter((f) => f.status === "RETIRED").length) : "—"} note={fields.data ? "بازنشسته؛ مقدارها حذف نمی‌شود" : none(PERM11.fieldRead, "دریافت نشده")} testId="kpi-retired" />
    </ul>
  );
}

/** What the server does today for each control of the mockup; what does not exist says so. */
const CONTROLS: readonly (readonly [string, string, ToneLabel])[] = [
  ["نوع داده و UOM", "متن، عدد، تاریخ، گزینه، ارجاع؛ بدون واحد", { label: "سنجش نوع در سرور", tone: "success" }],
  ["قابل جستجو و گزارش", "فیلد پویا هنوز در جستجو و گزارش نمی‌آید", { label: "هنوز ساخته نشده", tone: "neutral" }],
  ["وابستگی فرمول", "شرط اجباری بودن فقط از فیلدهای همان چیدمان", { label: "مانع ارسال و انتشار", tone: "warning" }],
  ["Field Permissions", "مخفی / فقط خواندنی / قابل ویرایش", { label: "در سرور اعمال می‌شود", tone: "success" }],
  ["نسخه UI", "تأیید نفر دوم، انتشار و بازگشت", { label: "ثبت در ممیزی", tone: "info" }],
];

function ControlTable() {
  return (
    <Section fid="config-control" title="کنترل پیکربندی و دسترسی" titleId="p42-control" testId="config-control">
      <TableWrap>
        <table className="table table--plain">
          <caption className="sr-only">کنترل‌های پیکربندی</caption>
          <thead><tr><th scope="col">کنترل</th><th scope="col">کاربرد</th><th scope="col">سیاست</th></tr></thead>
          <tbody>
            {CONTROLS.map(([name, use, st]) => <tr key={name}><td>{name}</td><td>{use}</td><td><StatusChip tone={st.tone} label={st.label} /></td></tr>)}
          </tbody>
        </table>
      </TableWrap>
    </Section>
  );
}

function ParameterList() {
  const list = useParameterList();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Section title="پارامترهای سامانه" titleId="p42-params" testId="parameters-panel">
      <p className="field__hint">مقادیر نسخه‌دار با تاریخ اثر و تصمیم مبنا.</p>
      <DataView query={list} loading="در حال دریافت پارامترها…" errorTitle="پارامترها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "پارامتری تعریف نشده است." }}>
        {(d) => (
          <table className="table table--cards" data-testid="parameters-table">
            <caption className="sr-only">فهرست پارامترها</caption>
            <thead>
              <tr>
                <th scope="col">کلید</th>
                <th scope="col">عنوان</th>
                <th scope="col">دسته</th>
                <th scope="col">تصمیم مبنا</th>
                <th scope="col">مقدار فعال</th>
                <th scope="col">از</th>
                <th scope="col"><span className="sr-only">اقدام</span></th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((p) => {
                const c = toneLabel(CLASSIFICATION, p.classification);
                return (
                  <tr key={p.parameter_key}>
                    <td data-label="کلید"><code dir="ltr">{p.parameter_key}</code></td>
                    <td data-label="عنوان">{p.label_fa}</td>
                    <td data-label="دسته"><StatusChip tone={c.tone} label={c.label} /></td>
                    <td data-label="تصمیم مبنا"><bdi dir="ltr">{p.decision_id ?? "—"}</bdi></td>
                    <td data-label="مقدار فعال"><bdi dir="ltr">{show(p.active_value?.value)}</bdi></td>
                    <td data-label="از">{p.active_value ? formatJalaliDateTime(p.active_value.effective_from) : "—"}</td>
                    <td data-label="اقدام"><button type="button" className="btn btn--secondary" onClick={() => { setOpen(p.parameter_key); }} data-testid={`param-open-${p.parameter_key}`}>تاریخچه و تغییر</button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </DataView>
      {open ? <ParameterDetail paramKey={open} onClose={() => { setOpen(null); }} /> : null}
    </Section>
  );
}

// DEC-056 v1.2 (server: params.service): the owner's publish grant counts for BUSINESS_RULE values only. For a
// TECHNICAL value the button is shown only if publish is held through another role (e.g. config_approver).
function ParameterDetail({ paramKey, onClose }: { paramKey: string; onClose: () => void }) {
  const { can, rolesFor } = useAuth();
  const canPublish = (classification: Parameter["classification"]): boolean =>
    classification === "TECHNICAL" ? [...rolesFor(C.publish)].some((r) => r !== OWNER_ROLE) : can(C.publish);
  const action = useAction();
  const [proposing, setProposing] = useState(false);
  const [publish, setPublish] = useState<ParameterValue | null>(null);
  const param = useQuery({
    queryKey: [...QK.parameters, "detail", paramKey],
    queryFn: async ({ signal }) => (await read(`/admin/parameters/${paramKey}`, paramGuards.param, undefined, signal)).data,
  });
  const values = useQuery({
    queryKey: [...QK.parameters, "values", paramKey],
    queryFn: async ({ signal }) => (await read(`/admin/parameters/${paramKey}/values`, paramGuards.valuePage, { page_size: 50 }, signal)).data,
  });
  return (
    <Dialog title={`پارامتر ${paramKey}`} onClose={onClose} testId="parameter-detail">
      <DataView query={param} loading="در حال دریافت پارامتر…" errorTitle="پارامتر دریافت نشد">
        {(p) => (
          <>
            <p className="lead">{p.label_fa}</p>
            <p className={p.classification === "BUSINESS_RULE" ? "notice notice--warning" : "notice notice--info"} data-testid="param-class-hint">
              {CLASS_HINT[p.classification]}
              {p.decision_id ? <> تصمیم مبنا: <bdi dir="ltr">{p.decision_id}</bdi>.</> : null}
            </p>
            {can(C.propose) ? <button type="button" className="btn btn--primary" onClick={() => { action.reset(); setProposing(true); }} data-testid="param-propose-open">{p.classification === "OWNER_POLICY" ? "ثبت و انتشار مقدار تازه" : "پیشنهاد مقدار تازه"}</button> : null}
            {proposing ? <ProposeForm param={p} onDone={() => { setProposing(false); }} /> : null}
          </>
        )}
      </DataView>
      <h3>تاریخچه مقدارها</h3>
      <DataView query={values} loading="در حال دریافت تاریخچه…" errorTitle="تاریخچه دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مقداری ثبت نشده است." }}>
        {(d) => (
          <ul className="list" data-testid="param-values">
            {d.items.map((v) => {
              const st = toneLabel(VALUE_STATUS, v.status);
              return (
                <li key={v.value_revision_id}>
                  <StatusChip tone={st.tone} label={st.label} /> <bdi dir="ltr">{show(v.value)}</bdi> · از {formatJalaliDateTime(v.effective_from)}
                  {v.published_at ? ` · انتشار ${formatJalaliDateTime(v.published_at)}` : ""}
                  {v.status === "PENDING_APPROVAL" && param.data !== undefined && canPublish(param.data.classification) ? (
                    <button type="button" className="btn btn--secondary btn--small" onClick={() => { action.reset(); setPublish(v); }} data-testid="param-publish">انتشار</button>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </DataView>
      {!publish ? <ActionError error={action.error} /> : null}
      {publish ? (
        <ReasonDialog
          title="انتشار مقدار"
          label="یادداشت انتشار (در ممیزی ثبت می‌شود)"
          minLength={1}
          submitLabel="انتشار"
          action={action}
          onClose={() => { setPublish(null); }}
          onSubmit={async (note) =>
            (await action.run((key) => write(`/admin/parameters/${paramKey}/values/${publish.value_revision_id}/publish`, paramGuards.value, { note }, key, publish.row_version ?? null), [QK.parameters])) !== undefined
          }
        />
      ) : null}
      <div className="form__actions">
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>
    </Dialog>
  );
}

function ProposeForm({ param, onDone }: { param: Parameter; onDone: () => void }) {
  const action = useAction();
  const [value, setValue] = useState(param.datatype === "BOOLEAN" ? "true" : "");
  const [from, setFrom] = useState("");
  const [reason, setReason] = useState("");
  return (
    <form
      className="form"
      onSubmit={(e) => {
        e.preventDefault();
        const body = { value: { datatype: param.datatype, value }, effective_from: localInputToUtc(from) ?? nowUtc(), reason: reason.trim() };
        void action.run((key) => write(`/admin/parameters/${param.parameter_key}/values`, paramGuards.value, body, key), [QK.parameters]).then((r) => { if (r) onDone(); });
      }}
      data-testid="param-propose-form"
    >
      <Field label={`مقدار (${param.datatype})`}>
        {(id) =>
          param.datatype === "BOOLEAN" ? (
            <select id={id} className="input" value={value} onChange={(e) => { setValue(e.target.value); }} data-testid="param-value">
              <option value="true">بله</option>
              <option value="false">خیر</option>
            </select>
          ) : (
            <input id={id} className="input" dir="ltr" required value={value} onChange={(e) => { setValue(e.target.value); }} data-testid="param-value" />
          )
        }
      </Field>
      <Field label="تاریخ اثر (خالی = همین لحظه)">{(id) => <input id={id} className="input" type="datetime-local" value={from} onChange={(e) => { setFrom(e.target.value); }} />}</Field>
      <Field label="دلیل (در ممیزی ثبت می‌شود)">{(id) => <textarea id={id} className="input" rows={2} required minLength={3} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="param-reason" />}</Field>
      <ActionError error={action.error} />
      <div className="form__actions">
        <button type="submit" className="btn btn--primary" disabled={action.pending} data-testid="param-propose-submit">{action.pending ? "در حال ثبت…" : "ثبت"}</button>
        <button type="button" className="btn btn--secondary" onClick={onDone}>انصراف</button>
      </div>
    </form>
  );
}

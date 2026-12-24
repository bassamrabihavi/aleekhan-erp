// Page 47 «داده‌های پایه و موتور قوانین» (11.5): every rule of the system in one list. A rule of another module is shown
// read-only with its owner; only new rules get revisions here (DEC-133). Values come from the published revision; a family
// without an approved rule is empty and no sample value of the mockup appears. Master data lists its owning pages.
import { useState } from "react";

import { g11, PERM11, send11, type Rule, type RuleGroup, type RuleRevision } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Field } from "../components/Form";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { EmptyState } from "../components/States";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import type { ToneLabel } from "../lib/labels";
import { toneLabel } from "../lib/labels";
import { tehranIsoDate } from "../lib/labels05";
import { GROUP_ORDER, MODULE_FA, REVISION11, RULE_GROUP } from "../lib/labels11";
import { useRevisions, useRevisionsOf, useRules } from "../lib/queries11";
import { navigate } from "../lib/router";
import { expressionText } from "../lib/ruleExpression";
import { useAction } from "../lib/useAction";
import { Section, ToggleBar } from "./phase05Shared";
import { Action11, CutHint, P11Tabs, SCOPE_ORDER } from "./phase11Shared";
import { RuleDossier, SimulationResult } from "./RuleDossier";
import { NewRuleDialog, RevisionDialog } from "./RuleEditor";

const TITLE = "داده‌های پایه و موتور قوانین";
const OWNER = "داده‌های پایه و مدیریت قوانین · صفحه ۴۷";

/** Master data of the mockup: what it is based on, who owns it and its real page. */
const MASTERS: readonly { name: string; base: string; owner: string; href: string; perm: string }[] = [
  { name: "نوع و زیرگروه محصول", base: "Planning Sorce / Codding", owner: "برنامه‌ریزی", href: "#/products", perm: "identity.product.read" },
  { name: "متریال و یراق", base: "کد کالای راهکاران", owner: "تأمین / انبار", href: "#/engineering/materials", perm: "material.master.read" },
  { name: "Operation Master", base: "مسیر عملیات (OPC)", owner: "مهندسی", href: "#/engineering/opc", perm: "engineering.opc.read" },
  { name: "گرید مشتری", base: "پرونده مشتری", owner: "QA", href: "#/customers", perm: "identity.customer.read" },
  { name: "تیغه و مقر", base: "Tracking / DXF", owner: "مهندسی", href: "#/engineering/dies", perm: "engineering.die.read" },
];

export function RulesPage({ ruleId }: { ruleId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM11.ruleRead)) {
    return (
      <div className="page" data-testid="page-rules">
        <PageHead page={OWNER} title={TITLE} />
        <ForbiddenState />
        <p className="field__hint">دیدن این صفحه مجوز <bdi dir="ltr">{PERM11.ruleRead}</bdi> می‌خواهد. این که چه کسی آن را بگیرد منتظر تصمیم کارفرما (DEC-134) است.</p>
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p11fit p11fit--p47" data-testid="page-rules">
      <Workspace ruleId={ruleId} />
    </div>
  );
}

function statusOf(rule: Rule, revs: readonly RuleRevision[] | undefined): ToneLabel {
  if (rule.origin === "MODULE") return rule.current_revision_id ? { label: "فعال در ماژول", tone: "success" } : { label: "در ماژول مالک", tone: "neutral" };
  if (rule.in_review_count) return { label: "منتظر تأیید", tone: "warning" };
  if (rule.current_revision_id) return { label: "فعال", tone: "success" };
  const last = revs?.[0];
  return last ? toneLabel(REVISION11, last.status) : { label: "بدون نسخه", tone: "neutral" };
}

function Workspace({ ruleId }: { ruleId: string | null }) {
  const rules = useRules();
  const all = rules.data?.items ?? [];
  const opened = all.find((r) => r.rule_id === ruleId);
  const [chosen, setGroup] = useState<RuleGroup | null>(null);
  const group = chosen ?? opened?.group ?? "PLANNING";
  const [dialog, setDialog] = useState<"rule" | { ruleId: string } | null>(null);
  const shown = all.filter((r) => r.group === group);
  const revs = useRevisionsOf(shown);
  const known = rules.isSuccess;
  const waiting = all.reduce((n, r) => n + (r.in_review_count ?? 0), 0);
  const unread = shown.some((r, i) => r.origin === "REGISTRY" && !revs[i]?.isSuccess);
  const failing = revs.flatMap((q) => q.data?.items ?? []).filter((r) => (r.status === "DRAFT" || r.status === "IN_REVIEW" || r.status === "APPROVED") && r.golden_case_count > 0 && !r.golden_passed).length;
  return (
    <>
      <PageHead
        page={OWNER}
        title={TITLE}
        lead="همه قواعد سامانه با نسخه، دامنه و تاریخ اثر؛ هر داده پایه با صفحه مالک خودش."
        actions={
          <>
            <PageInfoButtons
              help={<p>این صفحه همه قواعد را نشان می‌دهد. قاعده هر ماژول فقط در صفحه همان ماژول تغییر می‌کند. قانون تازه این‌جا نسخه می‌گیرد: پیش‌نویس، نمونه آزمون، ارسال، تأیید و انتشار با نفر دوم یا مالک. نویسنده نسخه خودش را تأیید یا منتشر نمی‌کند (DEC-111).</p>}
              owner="داده‌های پایه و مدیریت قوانین"
              sources={[
                { label: "قانون‌های تازه", detail: "رجیستری قواعد سامانه، با نسخه و نمونه آزمون" },
                { label: "قاعده ماژول‌ها", detail: "هویت محصول، مهندسی و برنامه‌ریزی؛ فقط خواندنی در این صفحه" },
                { label: "داده پایه", detail: "صفحه ماژول مالک؛ این‌جا نسخه دومی نگهداری نمی‌شود" },
              ]}
            />
            <Action11 label="ایجاد نسخه قانون" perm={PERM11.ruleDraft} blocked={known ? null : "فهرست قوانین هنوز دریافت نشده است."} tone="primary" onClick={() => { setDialog({ ruleId: opened?.origin === "REGISTRY" ? opened.rule_id : "" }); }} testId="rule-new" />
          </>
        }
      />
      <P11Tabs current="rules" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های قوانین">
        <Kpi label="گروه‌های داده پایه" value={toFaDigits(MASTERS.length)} note="هرکدام با صفحه مالک" testId="kpi-masters" />
        <Kpi label="قواعد منتشرشده" value={known ? toFaDigits(all.filter((r) => r.current_revision_id !== null).length) : "—"} note={known ? `از ${toFaDigits(all.length)} قاعده فهرست` : "دریافت نشده"} testId="kpi-published" />
        <Kpi label="قانون در انتظار تأیید" value={known ? toFaDigits(waiting) : "—"} note="نسخه ارسال‌شده برای نفر دوم" tone={waiting > 0 ? "critical" : undefined} testId="kpi-waiting" />
        <Kpi label="تغییر ناسازگار" value={known && !unread ? toFaDigits(failing) : "—"} note={`آزمون ردشده در ${RULE_GROUP[group]}`} testId="kpi-failing" />
      </ul>
      <div className="grid-main">
        <Section fid="rules" title="فهرست قوانین نسخه‌دار" titleId="p47-rules" testId="rules-panel">
          <div className="toolbar11">
            <ToggleBar value={group} options={GROUP_ORDER.map((id) => ({ id, label: RULE_GROUP[id] }))} onChange={setGroup} label="خانواده قوانین" testId="rule-groups" />
            <span className="toolbar11__hint" title={SCOPE_ORDER} data-testid="scope-order-list">تقدم موقت: استایل، محصول، خط، واحد، کارخانه</span>
          </div>
          <DataView query={rules} loading="در حال دریافت قوانین…" errorTitle="فهرست قوانین دریافت نشد">
            {() => (
              <>
              <TableWrap>
                <table className="table table--plain" data-testid="rules-table">
                  <caption className="sr-only">قوانین خانواده {RULE_GROUP[group]}</caption>
                  <thead><tr><th scope="col">قاعده</th><th scope="col">مقدار/اثر</th><th scope="col">نسخه</th><th scope="col">وضعیت</th></tr></thead>
                  <tbody>
                    {shown.length === 0 ? <tr><td colSpan={4} className="table__empty">در این خانواده هنوز قاعده تصویب‌شده‌ای ثبت نشده است.</td></tr> : null}
                    {shown.map((r, i) => {
                      const items = revs[i]?.data?.items;
                      const current = items?.find((x) => x.revision_id === r.current_revision_id);
                      const st = statusOf(r, items);
                      const text = current ? expressionText(current.expression) : "";
                      return (
                        <tr key={r.rule_id} data-testid="rule-row" aria-selected={r.rule_id === ruleId}>
                          <td><a className="linkbtn" href={`#/rules/${r.rule_id}`} data-testid={`rule-open-${r.rule_key}`}>{r.label_fa}</a></td>
                          <td>{current ? <bdi dir="ltr" className="cell-clip" title={text}>{text}</bdi> : r.origin === "MODULE" ? `در ماژول ${MODULE_FA[r.owner_module] ?? r.owner_module}` : r.current_revision_id ? "در پرونده قانون" : "منتشر نشده"}</td>
                          <td>{current ? `نسخه ${toFaDigits(current.revision_no)}` : "—"}</td>
                          <td><StatusChip tone={st.tone} label={st.label} /></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </TableWrap>
              <CutHint what="قاعده" />
              </>
            )}
          </DataView>
          <QuickSimulation rules={all.filter((r) => r.origin === "REGISTRY")} />
        </Section>
        <MasterData />
      </div>
      <Section fid="config-gate" title="گیت تغییر پیکربندی" titleId="p47-gate" testId="config-gate">
        <ul className="bullets">
          <li className="bullet"><strong>Diff نسخه</strong><p>قبل و بعد فرمول، دامنه و تاریخ اثر در پرونده هر قانون.</p></li>
          <li className="bullet"><strong>شبیه‌سازی تأثیر</strong><p>تعداد سفارش و سریالی که نتیجه متفاوت می‌گیرد؛ بخشی که داده ندارد «محاسبه نشد» می‌ماند.</p></li>
          <li className="bullet"><strong>انتشار کنترل‌شده</strong><p>پیش‌نویس، آزمون، تأیید و انتشار با نفر دوم یا مالک (DEC-111)؛ بازگشت به نسخه قبل هم با نفر دوم است (DEC-135).</p></li>
          <li className="bullet"><strong>Formula Builder</strong><p>فقط ورودی‌های تعریف‌شده و عملگرهای بسته؛ واحد و وابستگی حلقه‌ای پیش از ارسال بررسی می‌شود.</p></li>
        </ul>
      </Section>
      {ruleId && known ? opened ? <RuleDossier key={ruleId} rule={opened} /> : <EmptyState title="این قانون پیدا نشد." hint="از فهرست بالا یک قانون را باز کنید." /> : null}
      {dialog === "rule" ? <NewRuleDialog onClose={() => { setDialog(null); }} onDone={(r) => { setDialog({ ruleId: r.rule_id }); }} /> : null}
      {dialog !== null && dialog !== "rule" ? (
        <RevisionDialog
          key={dialog.ruleId}
          rules={all}
          ruleId={dialog.ruleId}
          edit={null}
          onNewRule={() => { setDialog("rule"); }}
          onClose={() => { setDialog(null); }}
          onDone={(id) => { setDialog(null); navigate(`/rules/${id}`); }}
        />
      ) : null}
    </>
  );
}

function MasterData() {
  const { can } = useAuth();
  return (
    <Section fid="master-data" title="داده‌های پایه و صحت کدها" titleId="p47-masters" testId="masters-panel">
      <TableWrap>
        <table className="table table--plain">
          <caption className="sr-only">داده‌های پایه و مالک آن‌ها</caption>
          <thead><tr><th scope="col">Master</th><th scope="col">متن/کد مبنا</th><th scope="col">مالک</th></tr></thead>
          <tbody>
            {MASTERS.map((m) => (
              <tr key={m.name}>
                <td>{can(m.perm) ? <a className="linkbtn" href={m.href}>{m.name}</a> : m.name}</td>
                <td>{m.base}</td>
                <td>{m.owner}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <CutHint />
      <p className="alert6" role="note">کد ۱۴رقمی محصول و کد ۱۴رقمی تیغه مستقل‌اند و با دو قاعده جدا صادر می‌شوند؛ هیچ‌کدام از روی دیگری ساخته نمی‌شود.</p>
    </Section>
  );
}

/** «نسخه جدید قانون» of the mockup: choose a rule and one of its revisions by effective date, then ask for its effect. */
function QuickSimulation({ rules }: { rules: readonly Rule[] }) {
  const action = useAction();
  const [picked, setPicked] = useState({ rule: "", revision: "" });
  const [sim, setSim] = useState<string | null>(null);
  const rule = picked.rule || (rules[0]?.rule_id ?? "");
  const revisions = useRevisions(rule === "" ? null : rule);
  const rows = revisions.data?.items ?? [];
  const rev = rows.find((r) => r.revision_id === picked.revision) ?? rows[0];
  return (
    <div className="quick11">
      <h3 className="panel__sub">نسخه جدید قانون</h3>
      <div className="formgrid">
        <Field label="نام قانون">
          {(id) => (
            <select id={id} className="input" value={rule} disabled={rules.length === 0} onChange={(e) => { setPicked({ rule: e.target.value, revision: "" }); setSim(null); action.reset(); }} data-testid="sim-rule">
              {rules.length === 0 ? <option value="">قانون تازه‌ای ثبت نشده است</option> : null}
              {rules.map((r) => <option key={r.rule_id} value={r.rule_id}>{r.label_fa}</option>)}
            </select>
          )}
        </Field>
        <Field label="تاریخ اثر">
          {(id) => (
            <select id={id} className="input" value={rev?.revision_id ?? ""} disabled={!rev} onChange={(e) => { setPicked({ rule, revision: e.target.value }); setSim(null); action.reset(); }} data-testid="sim-revision">
              {rev ? null : <option value="">نسخه‌ای نیست</option>}
              {rows.map((r) => <option key={r.revision_id} value={r.revision_id}>{`${formatJalaliDate(tehranIsoDate(Date.parse(r.effective_from)))} · نسخه ${toFaDigits(r.revision_no)}`}</option>)}
            </select>
          )}
        </Field>
      </div>
      <Action11
        label="شبیه‌سازی اثر نسخه"
        perm={PERM11.ruleSimulate}
        blocked={rev ? (action.pending ? "در حال ارسال…" : null) : "نخست باید قانون نسخه داشته باشد."}
        tone="primary"
        onClick={() => {
          if (!rev) return;
          void action
            .run((key) => send11(`/admin/rules/${rule}/revisions/${rev.revision_id}/simulate`, g11.simulation, {}, key, rev.row_version))
            .then((r) => { if (r) setSim(r.data.simulation_id); });
        }}
        testId="simulate"
      />
      <ActionError error={action.error} />
      {sim ? <SimulationResult id={sim} /> : null}
    </div>
  );
}

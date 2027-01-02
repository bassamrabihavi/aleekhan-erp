// Page 45, administration (11.5): state and switch, cost ceiling, use, which role may use which tool, and who asked when.
// Switching on or off, the ceiling and taking a tool away belong to the OWNER alone; everybody else, IT included, sees
// the state and the reason with the button disabled. Amounts are the owner's own entries: nothing is suggested.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g11, get11, K11, PERM11, send11, type AiAuditRow, type AiBudget, type AiGateway, type AiToolPermission } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { AI_REFUSAL, AI_STATE, BUDGET_STATE, GATEWAY_STATE, TOOL_CLOSED, TOOL_STATUS } from "../lib/labels11";
import { fetchAllOptions } from "../lib/paging";
import { nowUtc, useRoleOptions } from "../lib/queries";
import { useAiUsage, useGateway } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";
import { Action11, OwnerAction, WaitingNote } from "./phase11Shared";
import { ReasonField, Submit } from "./RuleEditor";

const DAY = 86_400_000;
const USAGE_DAYS = 30;
const RETENTION = 90; // DEC-137, the only period the server accepts

export function AdminSections() {
  const { can } = useAuth();
  return (
    <>
      {can(PERM11.aiGateway) ? <GatewaySection /> : null}
      {can(PERM11.aiUsage) ? <CostSection /> : null}
      {can(PERM11.aiToolRead) ? <ToolSection /> : null}
      {can(PERM11.aiAudit) ? <AuditSection /> : null}
    </>
  );
}

// -------------------------------------------------------------------------------------------------- switch
function GatewaySection() {
  const q = useGateway();
  const action = useAction();
  const [dialog, setDialog] = useState<"enable" | "disable" | null>(null);
  return (
    <Section title="روشن و خاموش کردن دستیار" titleId="p45-gateway" testId="gateway-panel">
      <DataView query={q} loading="در حال دریافت وضعیت…" errorTitle="وضعیت دستیار دریافت نشد">
        {(g) => (
          <>
            <dl className="meta meta--rows">
              <div><dt>وضعیت</dt><dd><StatusChip {...toneLabel(GATEWAY_STATE, g.state)} testId="gateway-state" /></dd></div>
              <div><dt>تأمین‌کننده</dt><dd>{g.provider_key ? <bdi dir="ltr">{g.provider_key}</bdi> : "انتخاب نشده"}</dd></div>
              <div><dt>سقف هزینه</dt><dd><StatusChip {...toneLabel(BUDGET_STATE, g.budget_state)} /></dd></div>
              <div><dt>نگهداری متن‌ها</dt><dd>{toFaDigits(g.text_retention_days ?? RETENTION)} روز (DEC-137)</dd></div>
            </dl>
            <StopReason g={g} />
            {g.blockers.map((b) => <WaitingNote key={b} decision={b} testId="gateway-blocker">تا آن زمان دستیار روشن نمی‌شود.</WaitingNote>)}
            <div className="actions6">
              <OwnerAction label={g.state === "SUSPENDED" ? "روشن کردن دوباره" : "روشن کردن"} perm={PERM11.aiEnable} blocked={g.state === "ON" ? "دستیار روشن است." : null} tone="primary" onClick={() => { action.reset(); setDialog("enable"); }} testId="gateway-enable" />
              <OwnerAction label="توقف فوری" perm={PERM11.aiDisable} blocked={g.state === "ON" ? null : "دستیار روشن نیست."} tone="danger" onClick={() => { action.reset(); setDialog("disable"); }} testId="gateway-disable" />
            </div>
            <p className="field__hint">روشن کردن، توقف، سقف هزینه و قطع ابزارها فقط با مالک است؛ واحد IT وضعیت و دلیل را می‌بیند. توقف خودکار پیام جدا برای مالک نمی‌فرستد و همین‌جا دیده می‌شود.</p>
            {dialog === "enable" ? <EnableDialog g={g} onClose={() => { setDialog(null); }} /> : null}
          </>
        )}
      </DataView>
      {dialog === "disable" ? (
        <ReasonDialog
          title="توقف فوری دستیار"
          description="پرسش‌های در صف همین حالا رد می‌شود و پاسخ دیررسیده دور ریخته می‌شود. فقط مالک دوباره روشن می‌کند."
          submitLabel="توقف"
          danger
          action={action}
          onClose={() => { setDialog(null); }}
          onSubmit={async (reason) => (await action.run((key) => send11("/admin/ai/gateway/disable", g11.gateway, { reason }, key), [K11.ai])) !== undefined}
          testId="disable-dialog"
        />
      ) : null}
    </Section>
  );
}

function StopReason({ g }: { g: AiGateway }) {
  if (g.state !== "SUSPENDED") return null;
  return (
    <p className="ruleline ruleline--danger ruleline--tight" data-testid="stop-reason">
      {g.stopped_by === "COST_REPORT"
        ? "توقف خودکار: تأمین‌کننده هزینه‌ای بیش از حد ممکن گزارش داد. مالک گزارش مصرف پایین را بررسی می‌کند و فقط خود او دوباره روشن می‌کند."
        : "مالک دستیار را متوقف کرده است."}
    </p>
  );
}

function EnableDialog({ g, onClose }: { g: AiGateway; onClose: () => void }) {
  const action = useAction();
  const [provider, setProvider] = useState(g.provider_key ?? "");
  const [reason, setReason] = useState("");
  async function enable(): Promise<void> {
    const body = { provider_key: provider.trim(), text_retention_days: RETENTION, reason: reason.trim() };
    if (await action.run((key) => send11("/admin/ai/gateway/enable", g11.gateway, body, key, g.row_version), [K11.ai])) onClose();
  }
  return (
    <Dialog title="روشن کردن دستیار" onClose={onClose} testId="enable-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void enable(); }}>
        <p className="lead">با روشن شدن دستیار، داده‌های فهرست‌شده در همین صفحه با هر پرسش تأییدشده به تأمین‌کننده بیرونی فرستاده می‌شود. متن‌ها {toFaDigits(RETENTION)} روز نگهداری می‌شود.</p>
        <Field label="کلید تأمین‌کننده" hint="از فهرست بررسی‌شده سامانه؛ نشانی و رمز آن فقط در تنظیم سرور است">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required maxLength={64} value={provider} onChange={(e) => { setProvider(e.target.value); }} data-testid="enable-provider" />}</Field>
        <ReasonField value={reason} onChange={setReason} />
        <ActionError error={action.error} />
        <Submit label="روشن کردن" pending={action.pending} disabled={provider.trim() === "" || reason.trim().length < 3} onClose={onClose} testId="enable-submit" />
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------------------- cost
function CostSection() {
  const [editing, setEditing] = useState(false);
  const to = todayTehranIso();
  const from = new Date(Date.parse(to) - (USAGE_DAYS - 1) * DAY).toISOString().slice(0, 10);
  const usage = useAiUsage(from, to);
  const budget = useQuery({ queryKey: [...K11.ai, "budget"], queryFn: async ({ signal }) => (await get11("/admin/ai/budget", g11.budget, undefined, signal)).data });
  const money = (v: string | null, b: AiBudget) => (v === null ? "—" : <bdi dir="ltr">{v} {b.currency}</bdi>);
  return (
    <Section title="هزینه و مصرف" titleId="p45-cost" testId="cost-panel">
      <DataView query={budget} loading="در حال دریافت سقف هزینه…" errorTitle="سقف هزینه دریافت نشد">
        {(b) => (
          <>
            <dl className="meta meta--rows">
              <div><dt>سقف</dt><dd>{b.ceiling_amount ? <>{money(b.ceiling_amount, b)} در هر {b.period === "DAY" ? "روز" : b.month_calendar === "JALALI" ? "ماه شمسی" : "ماه میلادی"}</> : "تعیین نشده؛ بدون سقف هیچ پرسشی فرستاده نمی‌شود"}</dd></div>
              <div><dt>خرج‌شده / کنار گذاشته</dt><dd>{money(b.spent_amount, b)} / {money(b.reserved_amount, b)}</dd></div>
              <div><dt>وضعیت</dt><dd><StatusChip {...toneLabel(BUDGET_STATE, b.state)} testId="budget-state" /></dd></div>
            </dl>
            <OwnerAction label={b.ceiling_amount ? "تغییر سقف هزینه" : "تعیین سقف هزینه"} perm={PERM11.aiBudget} onClick={() => { setEditing(true); }} testId="budget-edit" />
            {editing ? <BudgetDialog b={b} onClose={() => { setEditing(false); }} /> : null}
          </>
        )}
      </DataView>
      <h3 className="panel__sub">مصرف {toFaDigits(USAGE_DAYS)} روز گذشته</h3>
      <DataView query={usage} loading="در حال دریافت مصرف…" errorTitle="مصرف دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مصرفی ثبت نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain" data-testid="usage-table">
              <caption className="sr-only">مصرف روزانه</caption>
              <thead><tr><th scope="col">روز</th><th scope="col">پرسش</th><th scope="col">رد / ناموفق</th><th scope="col">توکن ورودی / خروجی</th><th scope="col">هزینه</th><th scope="col">گزارش غیرعادی</th></tr></thead>
              <tbody>
                {d.items.map((u) => (
                  <tr key={`${u.day}${u.provider_key}${u.currency}`}>
                    <td>{formatJalaliDate(u.day)}</td>
                    <td>{toFaDigits(u.request_count)}</td>
                    <td>{toFaDigits(u.refused_count)} / {toFaDigits(u.failed_count)}</td>
                    <td>{toFaDigits(u.input_tokens)} / {toFaDigits(u.output_tokens)}</td>
                    <td><bdi dir="ltr">{u.spent_amount} {u.currency}</bdi></td>
                    <td>{u.excess_count > 0 ? <StatusChip tone="danger" label={`${toFaDigits(u.excess_count)} مورد`} /> : "ندارد"}{u.unreported_count > 0 ? ` · ${toFaDigits(u.unreported_count)} بدون گزارش` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
    </Section>
  );
}

const AMOUNT = /^[0-9]{1,18}(\.[0-9]{1,6})?$/;

function BudgetDialog({ b, onClose }: { b: AiBudget; onClose: () => void }) {
  const action = useAction();
  const [f, setF] = useState({ period: b.period ?? "MONTH", calendar: b.month_calendar ?? "JALALI", ceiling: b.ceiling_amount ?? "", currency: b.currency ?? "", input: b.input_price ?? "", output: b.output_price ?? "", unit: b.tariff_unit_tokens === null ? "" : String(b.tariff_unit_tokens), reason: "" });
  const ok = [f.ceiling, f.input, f.output].every((x) => AMOUNT.test(x)) && /^[A-Z]{3}$/.test(f.currency) && /^[1-9][0-9]{0,9}$/.test(f.unit) && f.reason.trim().length >= 3;
  const text = (key: "ceiling" | "currency" | "input" | "output" | "unit", label: string, hint?: string) => (
    <Field label={label} {...(hint ? { hint } : {})}>{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required value={f[key]} onChange={(e) => { setF({ ...f, [key]: e.target.value.trim() }); }} data-testid={`budget-${key}`} />}</Field>
  );
  async function save(): Promise<void> {
    const body = { period: f.period, month_calendar: f.period === "MONTH" ? f.calendar : null, ceiling_amount: f.ceiling, currency: f.currency, input_price: f.input, output_price: f.output, tariff_unit_tokens: Number(f.unit), reason: f.reason.trim() };
    if (await action.run((key) => send11("/admin/ai/budget", g11.budget, body, key, b.row_version, "PATCH"), [K11.ai])) onClose();
  }
  return (
    <Dialog title="سقف هزینه دستیار" onClose={onClose} testId="budget-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <p className="lead">سامانه هیچ عددی پیشنهاد نمی‌کند؛ مقدارها را از قرارداد تأمین‌کننده وارد کنید. با پر شدن سقف، پرسش‌ها تا دوره بعد رد می‌شود.</p>
        <div className="formgrid">
          <Field label="دوره">{(id) => <select id={id} className="input" value={f.period} onChange={(e) => { setF({ ...f, period: e.target.value as "DAY" | "MONTH" }); }}><option value="MONTH">ماه</option><option value="DAY">روز</option></select>}</Field>
          {f.period === "MONTH" ? <Field label="تقویم ماه">{(id) => <select id={id} className="input" value={f.calendar} onChange={(e) => { setF({ ...f, calendar: e.target.value as "JALALI" | "GREGORIAN" }); }}><option value="JALALI">شمسی</option><option value="GREGORIAN">میلادی</option></select>}</Field> : null}
          {text("ceiling", "سقف هر دوره", "رقم لاتین")}
          {text("currency", "کد ارز", "سه حرف بزرگ لاتین")}
          {text("input", "نرخ ورودی")}
          {text("output", "نرخ خروجی")}
          {text("unit", "نرخ برای چند توکن")}
        </div>
        <ReasonField value={f.reason} onChange={(reason) => { setF({ ...f, reason }); }} />
        <ActionError error={action.error} />
        <Submit label="ثبت سقف" pending={action.pending} disabled={!ok} onClose={onClose} testId="budget-submit" />
      </form>
    </Dialog>
  );
}

// --------------------------------------------------------------------------------------------------- tools
type ToolMove = "approve" | "reject" | "revoke";
const TOOL_MOVE: Record<ToolMove, { title: string; text: string; button: string }> = {
  approve: { title: "تأیید ابزار برای نقش", text: "دارندگان این نقش از این پس می‌توانند با مجوز خودشان این داده را از دستیار بپرسند.", button: "تأیید" },
  reject: { title: "رد پیشنهاد ابزار", text: "این نقش به ابزار دسترسی نمی‌گیرد.", button: "رد" },
  revoke: { title: "قطع ابزار از نقش", text: "از فراخوانی بعدی، دستیار این داده را برای این نقش نمی‌خواند.", button: "قطع دسترسی" },
};

function ToolSection() {
  const { me } = useAuth();
  const action = useAction();
  const [move, setMove] = useState<{ kind: ToolMove; row: AiToolPermission } | null>(null);
  const [proposing, setProposing] = useState(false);
  const tools = useQuery({ queryKey: [...K11.ai, "tools"], queryFn: async ({ signal }) => (await get11("/admin/ai/tools", g11.tools, undefined, signal)).data });
  const rights = useQuery({ queryKey: [...K11.ai, "tool-permissions"], queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get11("/admin/ai/tool-permissions", g11.toolPermissionPage, p, signal)).data, 10) });
  const name = (key: string) => tools.data?.items.find((t) => t.tool_key === key)?.label_fa ?? key;
  const start = (kind: ToolMove, row: AiToolPermission) => () => { action.reset(); setMove({ kind, row }); };
  return (
    <Section title="کدام نقش از کدام ابزار استفاده می‌کند" titleId="p45-rights" testId="tool-panel" extra={<Action11 label="پیشنهاد ابزار برای نقش" perm={PERM11.aiToolPropose} blocked={tools.isSuccess ? null : "فهرست ابزارها هنوز دریافت نشده است."} onClick={() => { setProposing(true); }} testId="tool-propose" />}>
      <DataView query={tools} loading="در حال دریافت ابزارها…" errorTitle="ابزارها دریافت نشد">
        {(d) => (
          <ul className="toollist11" aria-label="ابزارهای دستیار؛ همه فقط خواندنی">
            {d.items.map((t) => <li key={t.tool_key} data-testid={`tool-${t.tool_key}`}>{t.label_fa} <StatusChip tone={t.available ? "success" : "neutral"} label={t.available ? "قابل واگذاری" : (TOOL_CLOSED[t.unavailable_reason ?? ""] ?? t.unavailable_reason ?? "بسته")} /></li>)}
          </ul>
        )}
      </DataView>
      <DataView query={rights} loading="در حال دریافت دسترسی‌ها…" errorTitle="دسترسی ابزارها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هیچ نقشی به ابزاری دسترسی ندارد." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain" data-testid="tool-rights">
              <caption className="sr-only">دسترسی نقش‌ها به ابزارها</caption>
              <thead><tr><th scope="col">ابزار</th><th scope="col">نقش</th><th scope="col">وضعیت</th><th scope="col">اقدام</th></tr></thead>
              <tbody>
                {d.items.map((r) => {
                  const own = r.proposed_by === me?.user.user_id ? "پیشنهاددهنده خودش تصمیم نمی‌گیرد؛ نفر دوم لازم است." : null;
                  return (
                    <tr key={r.tool_permission_id} data-testid="tool-right">
                      <td>{name(r.tool_key)}</td>
                      <td><bdi dir="ltr">{r.role_code}</bdi></td>
                      <td><StatusChip {...toneLabel(TOOL_STATUS, r.status)} /></td>
                      <td>
                        <span className="rowactions11">
                          {r.status === "PROPOSED" ? (
                            <>
                              <Action11 label="تأیید" perm={PERM11.aiToolApprove} blocked={own} onClick={start("approve", r)} testId="tool-approve" />
                              <Action11 label="رد" perm={PERM11.aiToolApprove} blocked={own} tone="danger" onClick={start("reject", r)} testId="tool-reject" />
                            </>
                          ) : null}
                          {r.status === "ACTIVE" ? <OwnerAction label="قطع دسترسی" perm={PERM11.aiToolRevoke} tone="danger" onClick={start("revoke", r)} testId="tool-revoke" /> : null}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      {proposing ? <ProposeDialog tools={(tools.data?.items ?? []).filter((t) => t.available)} onClose={() => { setProposing(false); }} /> : null}
      {move ? (
        <ReasonDialog
          title={TOOL_MOVE[move.kind].title}
          description={`${name(move.row.tool_key)} — ${move.row.role_code}. ${TOOL_MOVE[move.kind].text}`}
          submitLabel={TOOL_MOVE[move.kind].button}
          danger={move.kind !== "approve"}
          action={action}
          onClose={() => { setMove(null); }}
          onSubmit={async (reason) => (await action.run((key) => send11(`/admin/ai/tool-permissions/${move.row.tool_permission_id}/${move.kind}`, g11.toolPermission, { reason }, key, move.row.row_version), [K11.ai])) !== undefined}
          testId="tool-dialog"
        />
      ) : null}
    </Section>
  );
}

function ProposeDialog({ tools, onClose }: { tools: { tool_key: string; label_fa: string }[]; onClose: () => void }) {
  const { can } = useAuth();
  const action = useAction();
  const roles = useRoleOptions(can("platform.identity.role.read"));
  const [f, setF] = useState({ tool: tools[0]?.tool_key ?? "", role: "", reason: "" });
  async function propose(): Promise<void> {
    // every tool gives data of class S1; the server keeps the class with the permission
    const body = { tool_key: f.tool, role_code: f.role, max_security_class: "S1", reason: f.reason.trim() };
    if (await action.run((key) => send11("/admin/ai/tool-permissions", g11.toolPermission, body, key), [K11.ai])) onClose();
  }
  return (
    <Dialog title="پیشنهاد ابزار برای نقش" onClose={onClose} testId="propose-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void propose(); }}>
        <Field label="ابزار">{(id) => <select id={id} className="input" value={f.tool} onChange={(e) => { setF({ ...f, tool: e.target.value }); }} data-testid="propose-tool">{tools.map((t) => <option key={t.tool_key} value={t.tool_key}>{t.label_fa}</option>)}</select>}</Field>
        <Field label="نقش">
          {(id) =>
            roles.data ? (
              <select id={id} className="input" value={f.role} onChange={(e) => { setF({ ...f, role: e.target.value }); }} data-testid="propose-role"><option value="">— انتخاب —</option>{roles.data.items.map((r) => <option key={r.role_id} value={r.code}>{r.name_fa}</option>)}</select>
            ) : (
              <input id={id} className="input" dir="ltr" value={f.role} placeholder="role_code" onChange={(e) => { setF({ ...f, role: e.target.value.trim() }); }} data-testid="propose-role" />
            )
          }
        </Field>
        <ReasonField value={f.reason} onChange={(reason) => { setF({ ...f, reason }); }} />
        <ActionError error={action.error} />
        <Submit label="ثبت پیشنهاد" pending={action.pending} disabled={f.tool === "" || f.role === "" || f.reason.trim().length < 3} onClose={onClose} testId="propose-submit" />
      </form>
    </Dialog>
  );
}

// --------------------------------------------------------------------------------------------------- audit
function AuditSection() {
  const action = useAction();
  const [rows, setRows] = useState<{ items: AiAuditRow[]; more: boolean } | null>(null);
  const load = () => {
    const from = new Date(Date.now() - 7 * DAY).toISOString().replace(/\.\d{3}Z$/, "Z");
    // the read needs a fresh second factor, so it starts with a click
    void action.run(() => get11("/admin/ai/requests", g11.aiAuditPage, { from, to: nowUtc(), page_size: 100 })).then((r) => { if (r) setRows({ items: r.data.items, more: r.data.page.next_cursor !== null }); });
  };
  return (
    <Section title="چه کسی و چه زمانی پرسیده است" titleId="p45-audit" testId="audit-panel">
      <p className="field__hint">فقط زمان، پرسنده و نتیجه؛ متن پرسش و پاسخ برای هیچ مدیری نمایش داده نمی‌شود (DEC-137).</p>
      <button type="button" className="btn btn--outline btn--compact" disabled={action.pending} onClick={load} data-testid="audit-load">{action.pending ? "در حال دریافت…" : "نمایش هفت روز گذشته (با تأیید دومرحله‌ای)"}</button>
      <ActionError error={action.error} />
      {rows ? (
        rows.items.length === 0 ? (
          <p className="field__hint" data-testid="audit-empty">در این هفت روز پرسشی ثبت نشده است.</p>
        ) : (
          <TableWrap>
            <table className="table table--plain" data-testid="audit-table">
              <caption className="sr-only">پرسش‌های هفت روز گذشته بدون متن</caption>
              <thead><tr><th scope="col">زمان</th><th scope="col">پرسنده</th><th scope="col">نتیجه</th><th scope="col">فراخوانی / ردشده</th></tr></thead>
              <tbody>
                {rows.items.map((r) => (
                  <tr key={r.request_id}>
                    <td>{formatJalaliDateTime(r.created_at)}</td>
                    <td><ShortId id={r.user_id} /></td>
                    <td><StatusChip {...AI_STATE[r.state]} />{r.refusal_reason ? <small className="cell-sub">{AI_REFUSAL[r.refusal_reason] ?? r.refusal_reason}</small> : null}</td>
                    <td>{toFaDigits(r.tool_call_count)} / {toFaDigits(r.denied_call_count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )
      ) : null}
      {rows?.more ? <p className="field__hint">فقط ۱۰۰ پرسش تازه‌تر نشان داده شده است.</p> : null}
    </Section>
  );
}

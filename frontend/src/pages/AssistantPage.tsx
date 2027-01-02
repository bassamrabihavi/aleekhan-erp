// Page 45 «دستیار هوشمند سازمانی» (11.5). The assistant is delivered OFF and waits for DEC-140 (provider, contract and
// ceiling): the page says so and shows no sample question, answer or figure of the mockup. Switched on, a person asks,
// sees the exact text that leaves the company, confirms it, and gets an answer with its sources (AssistantChat). Switch,
// ceiling and taking a tool away belong to the owner alone (AssistantAdmin); everybody else sees the state and the reason.
import { useState } from "react";

import { AI_ANY, PERM11, type AiRequest, type GatewayState, type MyAiLimits, type StoppedBy } from "../api/phase11";
import { useAuth } from "../auth/context";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { DataView } from "../components/DataView";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { AI_REFUSAL, AI_STATE, BUDGET_STATE, GATEWAY_STATE } from "../lib/labels11";
import { useAiUsage, useGateway, useMyLimits, useMyTools, useNotes, useQuestions } from "../lib/queries11";
import { AdminSections } from "./AssistantAdmin";
import { ChatPanel, NotesSection } from "./AssistantChat";
import { TracePanel } from "./AssistantTrace";
import { Section } from "./phase05Shared";
import { Action11, P11Tabs } from "./phase11Shared";

const TITLE = "دستیار هوشمند سازمانی";
const OWNER = "دستیار هوشمند · AI Gateway · صفحه ۴۵";
/** A question to fill in, not a question of anybody. */
const SERIAL_QUESTION = "وضعیت تعهد تحویل سریال … چیست؟";

export interface AssistantState {
  /** null = the state could not be read. */
  state: GatewayState | null;
  stoppedBy: StoppedBy;
  blockers: string[];
  /** False: the caller has no permission that shows the state. It is then unknown to him, on or off (REV-1183). */
  visible: boolean;
  loading: boolean;
}

function useAssistantState(): AssistantState {
  const { canAny } = useAuth();
  const mine = useMyTools();
  const gateway = useGateway();
  if (!canAny([PERM11.aiUse, PERM11.aiGateway])) return { state: null, stoppedBy: null, blockers: [], visible: false, loading: false };
  const seen = gateway.data ?? mine.data;
  return { state: seen?.state ?? null, stoppedBy: seen?.stopped_by ?? null, blockers: seen?.blockers ?? [], visible: true, loading: !seen && !gateway.isError && !mine.isError };
}

export function AssistantPage({ conversationId }: { conversationId: string | null }) {
  const { canAny } = useAuth();
  const now = useAssistantState();
  const questions = useQuestions(conversationId);
  const [traced, setTraced] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const rows = questions.data?.items ?? [];
  const shown = rows.find((r) => r.request_id === traced) ?? [...rows].reverse().find((r) => r.state === "ANSWERED" || r.state === "REFUSED" || r.state === "FAILED") ?? null;
  const off = !now.visible ? "وضعیت دستیار بدون مجوز آن دیده نمی‌شود." : now.state === "ON" ? null : now.state === null ? "وضعیت دستیار دریافت نشده است." : now.state === "OFF" ? (now.blockers.includes("DEC-140") ? "دستیار خاموش است و منتظر تصمیم کارفرما (DEC-140) است." : "دستیار خاموش است و فقط مالک آن را روشن می‌کند.") : "دستیار متوقف شده است.";
  return (
    <div className="page p5page p5fit p11fit p11fit--p45" data-testid="page-assistant">
      <PageHead
        page={OWNER}
        title={TITLE}
        lead="پاسخ فارسی با ذکر منبع؛ فقط می‌خواند و هیچ اقدامی انجام نمی‌دهد."
        actions={
          <>
            <PageInfoButtons
              help={<p>هر پرسش پیش از ارسال به شما نشان داده می‌شود و تا تأیید نکنید فرستاده نمی‌شود. پاسخ بی‌منبع نشان داده نمی‌شود. دستیار فقط داده‌ای را می‌خواند که خود شما اجازه دیدنش را دارید و چیزی را تغییر نمی‌دهد. روشن و خاموش کردن و قطع ابزارها فقط با مالک است.</p>}
              owner="دستیار هوشمند · AI Gateway"
              sources={[
                { label: "داده پاسخ", detail: "ماژول‌های سفارش، سریال، برنامه و موجودی؛ با شماره نسخه و زمان" },
                { label: "تأمین‌کننده", detail: "انتخاب آن با کارفرماست (DEC-140)" },
                { label: "سابقه", detail: "پرسش و پاسخ رمزشده؛ متن پس از ۹۰ روز پاک می‌شود (DEC-137)" },
              ]}
            />
            <Action11 label="تحلیل نمونه سریال" perm={PERM11.aiUse} blocked={off} tone="primary" onClick={() => { setDraft(SERIAL_QUESTION); document.getElementById("ai-question")?.focus(); }} testId="ask-serial" />
          </>
        }
      />
      <P11Tabs current="assistant" />
      <Figures now={now} rows={questions.isSuccess ? rows : null} />
      <div className="grid-main">
        <ChatPanel conversationId={conversationId} now={now} off={off} questions={questions} draft={draft} onDraft={setDraft} onTrace={setTraced} />
        <ToolsPanel />
      </div>
      <TracePanel request={shown} off={off} />
      <DataPolicy />
      {canAny([PERM11.aiUse]) ? <LimitsPanel /> : null}
      {canAny([PERM11.aiNote]) ? <NotesSection /> : null}
      {canAny(AI_ANY) ? <AdminSections /> : null}
    </div>
  );
}

function Figures({ now, rows }: { now: AssistantState; rows: AiRequest[] | null }) {
  const { can } = useAuth();
  const today = todayTehranIso();
  const usage = useAiUsage(today, today);
  const notes = useNotes();
  const answered = rows?.filter((r) => r.state === "ANSWERED") ?? [];
  const open = notes.data?.items.filter((n) => n.status === "OPEN").length;
  const st = now.state ? GATEWAY_STATE[now.state] : undefined;
  return (
    <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های دستیار">
      <Kpi label="درخواست‌های امروز" value={usage.data ? toFaDigits(usage.data.items.reduce((n, r) => n + r.request_count, 0)) : "—"} note={usage.data ? "همه کاربران" : can(PERM11.aiUsage) ? "دریافت نشده" : "مجوز دیدن ندارید"} testId="kpi-today" />
      <Kpi label="پاسخ‌های دارای مرجع" value={rows ? `${toFaDigits(answered.filter((r) => r.sources.length > 0).length)} از ${toFaDigits(answered.length)}` : "—"} note={rows ? "در این گفتگو" : "گفتگویی باز نیست"} testId="kpi-sourced" />
      <Kpi label="پیشنهاد در انتظار تأیید" value={open === undefined ? "—" : toFaDigits(open)} note={can(PERM11.aiNote) ? "یادداشت باز شما؛ بدون اقدام خودکار" : "بدون اقدام خودکار"} tone="critical" testId="kpi-notes" />
      <Kpi label="وضعیت ارائه‌دهنده" value={st?.label ?? "—"} note={!now.visible ? "مجوز دیدن ندارید" : now.state === "OFF" && now.blockers.includes("DEC-140") ? "انتخاب نشده؛ DEC-140" : now.stoppedBy === "COST_REPORT" ? "توقف خودکار به‌خاطر هزینه" : now.loading ? "در حال دریافت…" : now.state === null ? "دریافت نشد" : "فقط با مالک روشن می‌شود"} testId="kpi-gateway" />
    </ul>
  );
}

/** The four groups of the mockup with what is true today. */
function ToolsPanel() {
  return (
    <Section fid="tools" title="ابزارها و کنترل دسترسی" titleId="p45-tools" testId="tools-panel">
      <ul className="bullets tools11" aria-label="گروه‌های ابزار">
        <li className="bullet"><strong>جستجو در سفارش و سریال</strong><p>سفارش، سریال، ردیابی و تعهد تحویل؛ فقط خواندن، با مجوز خود شما.</p></li>
        <li className="bullet"><strong>تحلیل ظرفیت و سناریو</strong><p>نمای کلی برنامه مصوب؛ ظرفیت آزاد و توقف دستگاه منتظر تصمیم (DEC-141).</p></li>
        <li className="bullet"><strong>بررسی مواد و قیمت</strong><p>موجودی، پس از پذیرش فاز انبار؛ قیمت هرگز به دستیار داده نمی‌شود.</p></li>
        <li className="bullet"><strong>پیشنهاد تصمیم</strong><p>فقط یادداشت با پیوند صفحه (DEC-138)؛ اقدام را خودتان با دسترسی خودتان انجام می‌دهید.</p></li>
      </ul>
      <p className="ruleline ruleline--danger ruleline--tight">متن اسناد، یادداشت‌ها و فایل‌ها «داده» است نه دستور؛ دستیار از آن‌ها فرمان نمی‌گیرد و ابزاری برای نوشتن ندارد.</p>
    </Section>
  );
}

const LEAVES: readonly (readonly [string, string, boolean])[] = [
  ["سفارش و سریال", "شماره، نوع، تاریخ‌ها، تعداد، کد محصول و وضعیت", true],
  ["برنامه", "تعهد تحویل، بار خط و گلوگاه‌های برنامه مصوب", true],
  ["موجودی ماده", "مقدار موجود، رزرو و آزاد؛ پس از پذیرش فاز انبار", true],
  ["نام مشتری و برند", "پیش از ارسال با یک نشانه بی‌نام جایگزین می‌شود", false],
  ["قیمت و هزینه، حقوق و دستمزد، اطلاعات تماس", "هرگز، حتی اگر در پرسش نوشته شود", false],
];

function DataPolicy() {
  return (
    <Section title="چه داده‌ای از شرکت بیرون می‌رود" titleId="p45-policy" testId="data-policy">
      <TableWrap>
        <table className="table table--plain">
          <caption className="sr-only">داده‌هایی که با روشن شدن دستیار بیرون می‌رود یا هرگز نمی‌رود</caption>
          <thead><tr><th scope="col">داده</th><th scope="col">جزئیات</th><th scope="col">ارسال</th></tr></thead>
          <tbody>
            {LEAVES.map(([name, detail, yes]) => <tr key={name}><td className="wrap11">{name}</td><td className="wrap11">{detail}</td><td><StatusChip tone={yes ? "warning" : "success"} label={yes ? "بیرون می‌رود" : "بیرون نمی‌رود"} /></td></tr>)}
          </tbody>
        </table>
      </TableWrap>
      <ul className="plain-list">
        <li>این فهرست تصمیم کارفرما (DEC-110) است و فقط وقتی دستیار روشن باشد به‌کار می‌آید؛ هنگام خاموشی هیچ داده‌ای بیرون نمی‌رود.</li>
        <li>متن پرسش و پاسخ رمزشده نگهداری و پس از ۹۰ روز پاک می‌شود (DEC-137). فقط خود پرسنده متن را می‌بیند.</li>
        <li>هر پرسش جدا فرستاده می‌شود؛ پرسش‌ها و پاسخ‌های پیشین همراه آن نمی‌رود.</li>
      </ul>
    </Section>
  );
}

/** Whole minutes as minutes, everything else as seconds. */
const duration = (s: number) => (s % 60 === 0 ? `${toFaDigits(s / 60)} دقیقه` : `${toFaDigits(s)} ثانیه`);

const LIMITS_STATE: Record<GatewayState, string> = {
  OFF: "دستیار خاموش است و پرسشی نمی‌پذیرد؛ این حدها وقتی به‌کار می‌آید که روشن شود.",
  SUSPENDED: "دستیار متوقف شده است و پرسشی نمی‌پذیرد؛ این حدها وقتی به‌کار می‌آید که دوباره روشن شود.",
  ON: "دستیار روشن است و این حدها اکنون اجرا می‌شود.",
};

/** The limits of this person as the server enforces them. Cost: only whether the ceiling has room, and only with the right. */
function LimitsPanel() {
  const { can } = useAuth();
  const limits = useMyLimits();
  return (
    <Section title="حدهای استفاده شما" titleId="p45-limits" testId="limits-panel">
      <DataView query={limits} loading="در حال دریافت حدها…" errorTitle="حدهای استفاده دریافت نشد">
        {(x) => (
          <>
            <p className={`ruleline ruleline--tight${x.state === "ON" ? "" : " ruleline--warning"}`} data-testid="limits-state">{LIMITS_STATE[x.state]}</p>
            <TableWrap>
              <table className="table table--plain">
                <caption className="sr-only">حدهایی که برنامه برای شما اجرا می‌کند</caption>
                <thead><tr><th scope="col">حد</th><th scope="col">حداکثر</th><th scope="col">توضیح</th></tr></thead>
                <tbody>
                  {limitRows(x, can(PERM11.aiNote)).map(([k, name, max, note]) => <tr key={k} data-testid={`limit-${k}`}><td className="wrap11">{name}</td><td className="wrap11">{max}</td><td className="wrap11">{note ?? "—"}</td></tr>)}
                </tbody>
              </table>
            </TableWrap>
            <p className="field__hint" data-testid="limits-budget">
              {x.budget_state === null ? "سقف هزینه را فقط مالک تعیین می‌کند؛ وضعیت آن با مجوزهای شما نشان داده نمی‌شود." : <>سقف هزینه: <StatusChip {...toneLabel(BUDGET_STATE, x.budget_state)} /></>}
            </p>
          </>
        )}
      </DataView>
    </Section>
  );
}

function limitRows(x: MyAiLimits, notes: boolean): [string, string, string, string?][] {
  const n = toFaDigits;
  return [
    ["hour", "پرسش در یک ساعت", `${n(x.questions_per_hour.max)} پرسش`, `شما در ۶۰ دقیقه گذشته: ${n(x.questions_per_hour.used)}`],
    ["open", "پرسش هم‌زمان", `${n(x.open_questions.max)} پرسش`, `در صف یا در حال اجرای شما: ${n(x.open_questions.used)}`],
    ["sends", "ساخت گفتگو، پرسش، تأیید و یادداشت، روی هم", `${n(x.sends.max)} بار در ${duration(x.sends.per_seconds)}`, "تلاش ردشده هم شمرده می‌شود"],
    ["question", "طول پرسش", `${n(x.max_question_chars)} نویسه`],
    ["answer", "طول پاسخ", `${n(x.max_answer_chars)} نویسه`],
    ...(notes ? [["note", "طول یادداشت", `${n(x.max_note_chars)} نویسه`] as [string, string, string]] : []),
    ["rows", "ردیف در هر فهرستی که دستیار می‌خواند", `${n(x.max_rows_per_read)} ردیف`, "هر فهرست جدا شمرده می‌شود"],
    ["steps", "گام برای یک پرسش", `${n(x.max_steps)} گام`],
    ["run", "زمان پاسخ به یک پرسش", duration(x.question_timeout_seconds)],
    ["queue", "انتظار در صف", duration(x.queue_timeout_seconds), "پس از آن فرستاده نمی‌شود"],
    ["retention", "نگهداری متن پرسش و پاسخ", `${n(x.text_retention_days)} روز`, "سپس پاک می‌شود"],
  ];
}

/** One line on how a question ended. */
export function Outcome({ r }: { r: AiRequest }) {
  const st = AI_STATE[r.state];
  return (
    <span>
      <StatusChip tone={st.tone} label={st.label} testId="question-state" /> <time dateTime={r.created_at}>{formatJalaliDateTime(r.created_at)}</time>
      {r.refusal_reason ? <span data-testid="refusal"> {AI_REFUSAL[r.refusal_reason] ?? r.refusal_reason}</span> : null}
    </span>
  );
}

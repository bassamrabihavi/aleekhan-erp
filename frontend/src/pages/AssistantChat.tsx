// Page 45, conversation (11.5): choose or start a conversation, write a question, see the exact text that would leave the
// company, confirm it (always, for every question), and read the answer with its sources. Nothing is asked while the
// assistant is off or stopped; earlier texts of the person stay readable. A note is text for himself: nothing runs it.
import type { UseQueryResult } from "@tanstack/react-query";
import { useState } from "react";

import { g11, K11, PERM11, send11, type AiNote, type AiRequest, type Page } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { isoToJalaliInput, todayTehranIso } from "../lib/jalali";
import { AI_ERROR, TOOL_CLOSED, WAITS } from "../lib/labels11";
import { useConversations, useMyTools, useNotes } from "../lib/queries11";
import { NOTE_PAGES } from "../lib/nav";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Outcome, type AssistantState } from "./AssistantPage";
import { Section } from "./phase05Shared";
import { Action11 } from "./phase11Shared";
import { Submit } from "./RuleEditor";

const MAX_QUESTION = 4000;
const GONE = "متن در دسترس نیست: نگهداری نشده، پس از ۹۰ روز پاک شده یا کلید آن باز نمی‌شود.";
const REPLACED = "[نامشخص]"; // the mark of the server for a word it does not know
const KIND_FA: Readonly<Record<string, string>> = { ORDER: "سفارش", SERIAL: "سریال", MATERIAL: "ماده" };

/** A date, never the text of the question. Words and digits that the text filter of the server keeps as they are. */
const newTitle = () => `پرسش روز ${isoToJalaliInput(todayTehranIso())} ساعت ${new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Tehran", hour: "2-digit", minute: "2-digit" })}`;

interface Props {
  conversationId: string | null;
  now: AssistantState;
  off: string | null;
  questions: UseQueryResult<Page<AiRequest>>;
  draft: string;
  onDraft: (text: string) => void;
  onTrace: (id: string) => void;
}

export function ChatPanel({ conversationId, now, off, questions, draft, onDraft, onTrace }: Props) {
  const { can } = useAuth();
  const conversations = useConversations();
  const archive = useAction();
  const list = conversations.data?.items ?? [];
  const open = list.find((c) => c.conversation_id === conversationId);
  return (
    <Section
      fid="chat"
      title="گفتگوی هوشمند درباره سفارش‌ها و کارخانه"
      titleId="p45-chat"
      testId="chat-panel"
      extra={
        list.length > 0 || now.state === "ON" ? (
          <span className="rowactions11">
            <select className="input input--narrow" aria-label="گفتگو" value={conversationId ?? ""} onChange={(e) => { navigate(e.target.value ? `/assistant/${e.target.value}` : "/assistant"); }} data-testid="conversation">
              <option value="">گفتگوی تازه</option>
              {list.map((c) => <option key={c.conversation_id} value={c.conversation_id}>{toFaDigits(c.title)}{c.status === "ARCHIVED" ? " (بایگانی)" : ""}</option>)}
            </select>
            {open?.status === "ACTIVE" ? <button type="button" className="btn btn--outline btn--small" disabled={archive.pending} onClick={() => { void archive.run((key) => send11(`/ai/conversations/${open.conversation_id}/archive`, g11.conversationRef, {}, key, open.row_version), [K11.ai]); }} data-testid="conversation-archive">بایگانی</button> : null}
          </span>
        ) : null
      }
    >
      <ActionError error={archive.error} />
      {now.state === "OFF" || !now.visible ? null : <StateNote now={now} />}
      {conversationId && can(PERM11.aiUse) ? (
        <DataView query={questions} loading="در حال دریافت گفتگو…" errorTitle="گفتگو دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "در این گفتگو هنوز پرسشی نیست." }}>
          {(d) => (
            <ol className="chat11" aria-label="پرسش‌ها و پاسخ‌ها" aria-live="polite">
              {d.items.map((r) => <Question key={r.request_id} r={r} off={off} onTrace={() => { onTrace(r.request_id); }} />)}
            </ol>
          )}
        </DataView>
      ) : null}
      <AskBox now={now} conversationId={conversationId} archived={open?.status === "ARCHIVED"} off={off} draft={draft} onDraft={onDraft} />
    </Section>
  );
}

/** Off or stopped is a state with a reason, in plain words. */
function StateNote({ now }: { now: AssistantState }) {
  if (now.state === "ON") return null;
  if (!now.visible) {
    return (
      <div data-testid="assistant-state">
        <strong>وضعیت دستیار برای شما دیده نمی‌شود.</strong>
        <p>دیدن وضعیت (روشن یا خاموش) و پرسیدن، مجوز دستیار می‌خواهد که شما ندارید. تقسیم این مجوزها منتظر تصمیم کارفرما (<bdi dir="ltr">DEC-134</bdi>) است.</p>
      </div>
    );
  }
  if (now.state === null) return <p className="notice notice--warning" role="status" data-testid="assistant-state">{now.loading ? "در حال دریافت وضعیت دستیار…" : "وضعیت دستیار دریافت نشد؛ تا دریافت آن پرسشی فرستاده نمی‌شود."}</p>;
  if (now.state === "OFF") {
    return (
      <div data-testid="assistant-state">
        <strong>دستیار هوشمند خاموش است.</strong>
        {now.blockers.includes("DEC-140") ? (
          <p>منتظر تصمیم کارفرما درباره تأمین‌کننده، قرارداد و سقف هزینه است (<bdi dir="ltr">DEC-140</bdi>). تا آن زمان پرسشی گرفته نمی‌شود، داده‌ای از شرکت بیرون نمی‌رود و پاسخی برای نمایش نیست.</p>
        ) : (
          <p>فقط مالک آن را روشن می‌کند. تا آن زمان پرسشی گرفته نمی‌شود و داده‌ای از شرکت بیرون نمی‌رود.</p>
        )}
        {now.blockers.filter((b) => b !== "DEC-140").length > 0 ? <p>تصمیم‌های باز دیگر: <bdi dir="ltr">{now.blockers.filter((b) => b !== "DEC-140").join("، ")}</bdi></p> : null}
      </div>
    );
  }
  return (
    <div className="notice notice--error" role="status" data-testid="assistant-state">
      <strong>دستیار متوقف شده است.</strong>{" "}
      {now.stoppedBy === "COST_REPORT"
        ? "سامانه خودش آن را متوقف کرد، چون هزینه‌ای که تأمین‌کننده گزارش داد از بیشترین هزینه ممکن آن پرسش بیشتر بود. فقط مالک می‌تواند آن را دوباره روشن کند."
        : "مالک آن را متوقف کرده است و فقط خود او می‌تواند دوباره روشنش کند."}
    </div>
  );
}

function AskBox({ now, conversationId, archived, off, draft, onDraft }: { now: AssistantState; conversationId: string | null; archived: boolean; off: string | null; draft: string; onDraft: (t: string) => void }) {
  const { can } = useAuth();
  const tools = useMyTools();
  const action = useAction();
  const [topic, setTopic] = useState("");
  const list = tools.data?.items ?? [];
  const chosen = list.find((t) => t.tool_key === topic);
  const blocked = off ?? (archived ? "این گفتگو بایگانی شده است؛ گفتگوی تازه بسازید." : null);
  const useIt = can(PERM11.aiUse) && blocked === null;
  async function ask(): Promise<void> {
    let id = conversationId;
    id ??= (await action.run((key) => send11("/ai/conversations", g11.conversationRef, { title: newTitle() }, key), [[...K11.ai, "conversations"]]))?.data.conversation_id ?? null;
    if (id === null) return;
    const to = id;
    const done = await action.run((key) => send11(`/ai/conversations/${to}/requests`, g11.questionRef, { question: draft.trim() }, key), [[...K11.ai, "questions", to]]);
    if (to !== conversationId) navigate(`/assistant/${to}`);
    if (done) onDraft("");
  }
  return (
    <form className="callout11" onSubmit={(e) => { e.preventDefault(); if (useIt) void ask(); }} data-testid="ask-form">
      {now.state === "OFF" || !now.visible ? <StateNote now={now} /> : null}
      {useIt ? (
        <>
          <label className="field__label" htmlFor="ai-question">پرسش شما</label>
          <textarea id="ai-question" className="input" rows={2} maxLength={MAX_QUESTION} value={draft} onChange={(e) => { onDraft(e.target.value); }} aria-describedby="ai-question-hint" data-testid="ai-question" />
          <p className="field__hint" id="ai-question-hint">شماره دقیق سفارش یا سریال را بنویسید. پیش از ارسال، متنی که بیرون می‌رود به شما نشان داده می‌شود.</p>
        </>
      ) : null}
      <div className="formgrid">
        <Field label="نوع تحلیل">
          {(id) => (
            <select id={id} className="input" value={topic} disabled={!useIt} onChange={(e) => { setTopic(e.target.value); }} data-testid="ai-topic">
              <option value="">{useIt ? "همه داده‌های مجاز" : "دستیار در دسترس نیست"}</option>
              {useIt ? list.map((t) => <option key={t.tool_key} value={t.tool_key}>{t.label_fa}{t.available ? "" : " (بسته)"}</option>) : null}
            </select>
          )}
        </Field>
        <Field label="دامنه دسترسی">
          {(id) => <select id={id} className="input" disabled title="دستیار همیشه با مجوزهای خود شما می‌خواند."><option>فقط داده‌های مجاز نقش فعلی</option></select>}
        </Field>
      </div>
      {chosen ? <p className="field__hint" data-testid="topic-hint">{chosen.available ? `دستیار می‌تواند «${chosen.label_fa}» را برای شما بخواند. این انتخاب فقط راهنماست و چیزی به پرسش اضافه نمی‌کند.` : `«${chosen.label_fa}» بسته است: ${TOOL_CLOSED[chosen.unavailable_reason ?? ""] ?? chosen.unavailable_reason ?? "نامعلوم"}.`}</p> : null}
      <ActionError error={action.error} />
      <Action11 label={action.pending ? "در حال بررسی…" : "تحلیل و نمایش مستندات"} perm={PERM11.aiUse} blocked={blocked ?? (action.pending ? "در حال ارسال…" : draft.trim() === "" || draft.includes("…") ? "پرسش را کامل بنویسید." : null)} tone="primary" onClick={() => { void ask(); }} testId="ask" />
    </form>
  );
}

function Question({ r, off, onTrace }: { r: AiRequest; off: string | null; onTrace: () => void }) {
  const action = useAction();
  const [noting, setNoting] = useState(false);
  const move = (what: "confirm-send" | "cancel") => () => { void action.run((key) => send11(`/ai/requests/${r.request_id}/${what}`, g11.questionRef, {}, key, r.row_version), [K11.ai]); };
  const missing = r.references.filter((x) => x.outcome === "NOT_FOUND");
  const alive = r.state === "QUEUED" || r.state === "RUNNING";
  return (
    <li className="chat11__item" data-testid="question">
      <p className="chat11__text" data-testid="question-text">{r.question ?? <em>{GONE}</em>}</p>
      <p className="panel__meta"><Outcome r={r} /></p>
      {r.state === "NEEDS_CONFIRMATION" ? (
        <div className="confirm11" data-testid="confirm-box">
          <strong>این متن از شرکت بیرون می‌رود:</strong>
          <blockquote dir="auto" data-testid="outbound-text">{r.outbound_question ?? GONE}</blockquote>
          {r.outbound_question?.includes(REPLACED) ? <p className="field__hint" data-testid="replaced-note">به‌جای هر واژه‌ای که سامانه نشناخت «{REPLACED}» گذاشته شده است؛ خود آن واژه نه فرستاده و نه نگهداری می‌شود.</p> : null}
          {missing.length > 0 ? <p className="ruleline ruleline--warning ruleline--tight">پیدا نشد یا مجوز دیدنش را ندارید: {missing.map((x) => `${KIND_FA[x.kind] ?? x.kind} ${x.typed}`).join("، ")}</p> : null}
          {r.flagged_items.length > 0 ? (
            <div className="ruleline ruleline--warning ruleline--tight" data-testid="flagged">
              پیش از ارسال این {toFaDigits(r.flagged_items.length)} مورد را ببینید. اگر یکی از آن‌ها نام کسی یا داده محرمانه است، پرسش را لغو و بدون آن بنویسید:
              <ul className="flags11">{r.flagged_items.map((x, i) => <li key={i}><bdi>{x.text}</bdi></li>)}</ul>
            </div>
          ) : null}
          <div className="actions6">
            <Action11 label="تأیید و ارسال" perm={PERM11.aiUse} blocked={off ?? (action.pending ? "در حال ارسال…" : null)} tone="primary" onClick={move("confirm-send")} testId="question-confirm" />
            <button type="button" className="btn btn--outline btn--compact" disabled={action.pending} onClick={move("cancel")} data-testid="question-cancel">لغو پرسش</button>
          </div>
        </div>
      ) : null}
      {alive && r.error_code ? <p className="ruleline ruleline--warning ruleline--tight" role="status" data-testid="question-waits">هنوز فرستاده نشده است. {WAITS[r.error_code] ?? <>کد <code dir="ltr">{r.error_code}</code></>}</p> : null}
      {alive ? <div className="actions6"><span role="status">پاسخ را اجراکننده سرور می‌گیرد؛ این صفحه خودش تازه می‌شود.</span><button type="button" className="btn btn--outline btn--compact" disabled={action.pending} onClick={move("cancel")} data-testid="question-cancel">لغو</button></div> : null}
      {r.state === "FAILED" ? <p className="notice notice--error" role="status">پاسخی گرفته نشد. {AI_ERROR[r.error_code ?? ""] ?? <>کد خطا <code dir="ltr">{r.error_code ?? "—"}</code></>} پرسش خودبه‌خود دوباره فرستاده نمی‌شود.</p> : null}
      {r.state === "ANSWERED" ? (
        <div className="answer11" data-testid="answer">
          {r.answer_withheld ? <p>مجوز دیدن داده این پاسخ را دیگر ندارید؛ متن آن نشان داده نمی‌شود.</p> : <p className="chat11__text" dir="auto" data-testid="answer-text">{r.answer_text ?? <em>{GONE}</em>}</p>}
          <div className="actions6">
            <button type="button" className="btn btn--outline btn--compact" onClick={onTrace} data-testid="answer-sources">{toFaDigits(r.sources.length)} منبع و ردیابی</button>
            <Action11 label="یادداشت پیشنهاد" perm={PERM11.aiNote} onClick={() => { setNoting(true); }} testId="note-new" />
          </div>
        </div>
      ) : null}
      <ActionError error={action.error} />
      {noting ? <NoteDialog requestId={r.request_id} onClose={() => { setNoting(false); }} /> : null}
    </li>
  );
}

function NoteDialog({ requestId, onClose }: { requestId: string; onClose: () => void }) {
  const action = useAction();
  const [text, setText] = useState("");
  const [page, setPage] = useState("");
  const { can } = useAuth();
  const choices = NOTE_PAGES.filter((n) => n.anyOf.some(can));
  const no = page === "" ? null : Number(page);
  async function save(): Promise<void> {
    if (await action.run((key) => send11(`/ai/requests/${requestId}/action-proposals`, g11.noteRef, { text: text.trim(), target_page: no }, key), [[...K11.ai, "notes"]])) onClose();
  }
  return (
    <Dialog title="یادداشت پیشنهاد" onClose={onClose} testId="note-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <p className="lead">یادداشت فقط برای خود شماست و فقط نوشته است؛ اقدام را خودتان با دسترسی خودتان در صفحه انجام می‌دهید (DEC-138). متن آن مثل پاسخ‌ها ۹۰ روز پس از پرسش پاک می‌شود. همان‌طور که می‌نویسید نگه داشته می‌شود و از شرکت بیرون نمی‌رود.</p>
        <Field label="متن یادداشت">{(id) => <textarea id={id} className="input" rows={4} required maxLength={MAX_QUESTION} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="note-text" />}</Field>
        <Field label="پیوند به صفحه (اختیاری)">
          {(id) => (
            <select id={id} className="input" value={page} onChange={(e) => { setPage(e.target.value); }} data-testid="note-page">
              <option value="">بدون پیوند</option>
              {choices.map((n) => <option key={n.page} value={n.page}>{n.label} (صفحه {toFaDigits(n.page)})</option>)}
            </select>
          )}
        </Field>
        <ActionError error={action.error} />
        <Submit label="ثبت یادداشت" pending={action.pending} disabled={text.trim() === ""} onClose={onClose} testId="note-submit" />
      </form>
    </Dialog>
  );
}

/** The address is the one of our own menu for that page, never a text of the note or of the answer. */
function NoteLink({ n }: { n: AiNote }) {
  const to = NOTE_PAGES.find((x) => x.page === n.target_link?.page);
  if (to) return <a href={`#${to.path}`} data-testid="note-link">{to.label} (صفحه {toFaDigits(to.page)})</a>;
  return <span data-testid="note-no-link">صفحه {toFaDigits(n.target_page ?? 0)} برای شما باز نیست</span>;
}

export function NotesSection() {
  const q = useNotes();
  const action = useAction();
  const [gone, setGone] = useState<AiNote | null>(null);
  return (
    <Section title="یادداشت‌های پیشنهاد من" titleId="p45-notes" testId="notes-panel">
      <p className="field__hint">پیشنهاد فقط نوشته است و چیزی را اجرا نمی‌کند؛ خودتان با دسترسی خودتان در صفحه اقدام می‌کنید (<bdi dir="ltr">DEC-138</bdi>).</p>
      <DataView query={q} loading="در حال دریافت یادداشت‌ها…" errorTitle="یادداشت‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "یادداشتی ندارید." }}>
        {(d) => (
          <ul className="bullets">
            {d.items.map((n) => (
              <li key={n.proposal_id} className="bullet" data-testid="note">
                <p className="chat11__text">{n.text}</p>
                <span className="rowactions11">
                  <StatusChip tone={n.status === "OPEN" ? "warning" : "neutral"} label={n.status === "OPEN" ? "باز" : "کنار گذاشته"} /> {formatJalaliDateTime(n.created_at)}{n.target_page ? <NoteLink n={n} /> : null}
                  {n.status === "OPEN" ? <button type="button" className="btn btn--outline btn--small" onClick={() => { action.reset(); setGone(n); }} data-testid="note-dismiss">کنار گذاشتن</button> : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </DataView>
      {gone ? (
        <ReasonDialog
          title="کنار گذاشتن یادداشت"
          submitLabel="کنار گذاشتن"
          action={action}
          onClose={() => { setGone(null); }}
          onSubmit={async (reason) => (await action.run((key) => send11(`/ai/action-proposals/${gone.proposal_id}/dismiss`, g11.noteRef, { reason }, key, gone.row_version), [[...K11.ai, "notes"]])) !== undefined}
        />
      ) : null}
    </Section>
  );
}

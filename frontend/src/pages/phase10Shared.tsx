// Shared PHASE_10 presentation (PHASE_10_DISCOVERY §9): page strips, money with its unit and its two honest gaps
// (unknown / not visible), a reference field that asks another module only when the caller may read it, the refusal
// box with the next step, and the approve / reject and reason dialogs with a key that survives a retry.
import { useState, type ReactNode } from "react";

import { ApiError } from "../api/client";
import type { ApiResponse } from "../api/http";
import type { QueryKey } from "@tanstack/react-query";
import { PERM10 } from "../api/phase10";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { StatusChip } from "../components/StatusChip";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { SearchPicker, type FetchPick, type PickOption } from "../components/SearchPicker";
import { useAction10, useOnConflict, type Action10 } from "../lib/action10";
import { shortId } from "../lib/labels06";
import type { HiddenAmounts } from "../lib/review10";
import { NEXT10, nextStep, problemName, RESTRICTED, timeKind, UUID, type RequestKind } from "../lib/labels10";
import { CURRENCY_FA, moneyParts, setCurrency, useCurrency } from "../lib/currency10";
import type { PickSource } from "../lib/pickers10";


/** «دسترسی محدود»: the figure exists or may exist, the reader may not see it. Nothing else is said about it. */
export function Restricted({ testId = "restricted" }: { testId?: string }) {
  return <span className="p10restricted" data-testid={testId}>{RESTRICTED}</span>;
}

/** Money in the chosen unit, always labelled; `fixed` = rial whatever is chosen (an issued offer). `undefined` = absent
 * from the answer (not visible), null = could not be calculated. */
export function Money({ value, problem, testId, fixed = false }: { value: string | null | undefined; problem?: string | null; testId?: string; fixed?: boolean }) {
  const { currency } = useCurrency();
  if (value === undefined) return <Restricted {...(testId ? { testId } : {})} />;
  if (value === null) return <span className="p10missing" data-testid={testId}>{problem ? problemName(problem) : "ناقص — محاسبه نشد"}</span>;
  const [figure, unit] = moneyParts(value, fixed ? "IRR" : currency);
  return <span className="p10money" data-testid={testId}><bdi>{figure}</bdi> {unit}</span>;
}

/** «واحد پول»: how money is shown, for everybody who reads the page; entry stays in rial. */
export function CurrencyField({ testId }: { testId: string }) {
  const { currency } = useCurrency();
  return (
    <Field label="واحد پول">
      {(id) => (
        <select id={id} className="input" value={currency} title="فقط برای نمایش؛ مبلغ به ریال ثبت و وارد می‌شود." onChange={(e) => { setCurrency(e.target.value === "IRT" ? "IRT" : "IRR"); }} data-testid={testId}>
          <option value="IRR">{CURRENCY_FA.IRR}</option>
          <option value="IRT">{CURRENCY_FA.IRT}</option>
        </select>
      )}
    </Field>
  );
}

/** The refusal of an action and what to do next (409 / 412 / 422 / 429 / no answer). `next` replaces the general advice
 * for a reason or status that means something particular on this page. */
export function ActionError10({ error, kind = "write", next = {} }: { error: unknown; kind?: RequestKind; next?: Readonly<Record<string, string>> }) {
  if (!error) return null;
  const e = error instanceof ApiError ? error : null;
  const known = { ...NEXT10, ...next };
  const own = [...(e?.fieldErrors ?? []).map((f) => f.code), String(e?.status ?? "")].find((k) => k in known);
  const hint = own !== undefined ? known[own] : nextStep(e?.status ?? null, e?.code ?? null, kind);
  return (
    <div className="p10error">
      <ActionError error={error} />
      {hint ? <p className="p10error__next" data-testid="action-next">{hint}</p> : null}
    </div>
  );
}

/** Amounts that this person may see are not on the page: read again, with the code when it is needed. */
export function ShowAmounts({ amounts }: { amounts: HiddenAmounts }) {
  return <button type="button" className="btn btn--outline btn--compact" disabled={amounts.pending} onClick={amounts.show} data-testid="amounts-show">{amounts.pending ? "در حال دریافت…" : "دیدن مبلغ‌ها (با MFA)"}</button>;
}

const PRICING_TABS: readonly (readonly [string, string, string, readonly string[]])[] = [
  ["pricing", "#/pricing", "برآورد و پیشنهاد قیمت (۳۴)", [PERM10.estimateRead, PERM10.quoteRead]],
  ["rates", "#/pricing/rates", "نرخ‌ها", [PERM10.rateRead]],
  ["prices", "#/pricing/material-prices", "قیمت مواد", [PERM10.priceRead]],
];
const HR_TABS: readonly (readonly [string, string, string, readonly string[]])[] = [
  ["performance", "#/hr/performance", "عملکرد کارکنان و خطوط (۳۷)", [PERM10.performanceRead, PERM10.skillRead]],
  ["skills", "#/hr/skills", "مهارت، آموزش و حقوق (۳۸)", [PERM10.skillRead, PERM10.payRead, PERM10.payRequestRead, PERM10.labourRun]],
];

export function P10Tabs({ group, current }: { group: "pricing" | "hr"; current: string }) {
  const { canAny } = useAuth();
  const tabs = group === "pricing" ? PRICING_TABS : HR_TABS;
  return (
    <nav className="pagetabs" aria-label={group === "pricing" ? "صفحه‌های بهای تمام‌شده و قیمت" : "صفحه‌های منابع انسانی"} data-testid="p10-tabs">
      {tabs.filter(([key, , , perms]) => key === current || canAny(perms)).map(([key, href, label]) =>
        key === current ? <span key={key} className="pagetabs__item" aria-current="page">{label}</span> : <a key={key} href={href} className="pagetabs__item">{label}</a>,
      )}
    </nav>
  );
}

export interface RefFieldProps {
  label: string;
  /** What is being named, for the text of the fallback («مشتری», «فرد», …). */
  noun: string;
  testId: string;
  value: string;
  onChange: (id: string) => void;
  /** Read permission of the list's own module. */
  permission: string;
  queryKey: readonly unknown[];
  fetchPage: FetchPick;
  searchable?: boolean;
  /** Further lists of the same records for callers without `permission` (P10-D14). */
  or?: readonly PickSource[];
  /** Records the lists of `or` do not name («گروه ماشین»): their id can be typed beside such a list. */
  unnamed?: string;
  /** Rows the PHASE_10 answers already name; offered when the list is not readable. */
  known?: readonly PickOption[];
  /** The typed form the API takes (default: the record's id). */
  pattern?: RegExp;
  patternHint?: string;
}

/** A reference to a record of another module. With the permission: the normal picker; else the next open list. With no
 * open list, or when it answers 403: a clear text with the permission's name, the records already known here, and the id typed by hand. */
export function RefField({ label, noun, testId, value, onChange, permission, queryKey, fetchPage, searchable = true, or = [], unnamed, known = [], pattern = UUID, patternHint }: RefFieldProps) {
  const { can } = useAuth();
  const [refused, setRefused] = useState<readonly string[]>([]);
  const [typing, setTyping] = useState(false);
  const source = [{ permission, queryKey, fetchPage }, ...or].find((x) => can(x.permission) && !refused.includes(x.permission));
  const partial = source !== undefined && source.permission !== permission ? unnamed : undefined;
  const swap = partial ? <button type="button" className="btn btn--link btn--small" onClick={() => { setTyping(!typing); onChange(""); }} data-testid={`${testId}-swap`}>{typing ? "انتخاب از فهرست نام‌ها" : `${partial} (با شناسه)`}</button> : null;
  if (source && !(partial && typing)) {
    const guarded: FetchPick = async (q, cursor, signal) => {
      try {
        return await source.fetchPage(q, cursor, signal);
      } catch (e) {
        if (e instanceof ApiError && e.status === 403) setRefused((r) => [...r, source.permission]);
        throw e;
      }
    };
    return (
      <>
        <SearchPicker key={source.permission} label={label} testId={testId} value={value} onChange={onChange} queryKey={source.queryKey} fetchPage={guarded} searchable={searchable} emptyLabel="— انتخاب —" noneHint={`${noun}ی ثبت نشده است.`} />
        {swap}
      </>
    );
  }
  const bad = value !== "" && !pattern.test(value);
  const listed = known.some((k) => k.id === value);
  return (
    <div className="p10ref" data-testid={`${testId}-fallback`}>
      {swap}
      {known.length > 0 ? (
        <Field label={`${label} — موارد شناخته‌شده در همین صفحه`}>
          {(id) => (
            <select id={id} className="input" value={listed ? value : ""} onChange={(e) => { onChange(e.target.value); }} data-testid={`${testId}-known`}>
              <option value="">— انتخاب یا وارد کردن شناسه —</option>
              {known.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
            </select>
          )}
        </Field>
      ) : null}
      <Field label={known.length > 0 ? `یا شناسه ${noun}` : label} hint={`فهرست ${partial ?? noun} برای نقش شما باز نیست (${permission}). ${patternHint ?? `شناسه ${partial ?? noun} را از دارنده آن بگیرید و اینجا وارد کنید.`}`}>
        {(id, hintId) => <input id={id} className="input" dir="ltr" autoComplete="off" value={value} aria-invalid={bad} aria-describedby={hintId} onChange={(e) => { onChange(e.target.value.trim()); }} data-testid={`${testId}-id`} />}
      </Field>
      {bad ? <p className="field__error" role="alert">قالب شناسه درست نیست.</p> : null}
    </div>
  );
}

export function FormButtons({ action, label, disabled = false, onClose, testId, primary = true }: { action: Action10; label: string; disabled?: boolean; onClose: () => void; testId: string; primary?: boolean }) {
  return (
    <div className="form__actions">
      <button type="submit" className={primary ? "btn btn--primary" : "btn btn--danger"} disabled={action.pending || disabled} data-testid={testId}>{action.pending ? "در حال ثبت…" : label}</button>
      <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
    </div>
  );
}

/** Approve / reject with a mandatory note (rates, material prices, skill levels, pay stages). The note stays with the
 * decision and is not copied into the audit (P10-C16). `noAmount`: it could give pay away. `blocked`: nothing to decide on. */
/** `choices`: the two answers in other words than «تأیید» and «رد», where those could be read two ways. `unset`: nothing is chosen at
 * the start and nothing can be sent until it is, where one answer cannot be undone (REV-1576). */
export function DecisionDialog({ title, summary, choices = ["تأیید", "رد"], send, invalidate, onClose, onDone, onConflict, next, unset = false, blocked = false, noAmount = false, testId = "decision-dialog" }: { title: string; summary?: ReactNode; choices?: readonly [string, string]; send: (body: { decision: "APPROVE" | "REJECT"; note: string }, key: string) => Promise<ApiResponse<unknown>>; invalidate: QueryKey[]; onClose: () => void; onDone?: () => void; onConflict?: () => void; next?: Readonly<Record<string, string>>; unset?: boolean; blocked?: boolean; noAmount?: boolean; testId?: string }) {
  const action = useAction10();
  useOnConflict(action.error, onConflict);
  const [decision, setDecision] = useState<"APPROVE" | "REJECT" | null>(unset ? null : "APPROVE");
  const [note, setNote] = useState("");
  const text = note.trim();
  return (
    <Dialog title={title} onClose={onClose} testId={testId}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (decision === null) return; const body = { decision, note: text }; void action.run((key) => send(body, key), invalidate, JSON.stringify(body)).then((r) => { if (r) { onDone?.(); onClose(); } }); }}>
        {summary ? <div className="lead">{summary}</div> : null}
        <fieldset className="pickset pickset--inline">
          <legend>{decision === null ? "تصمیم (یکی را انتخاب کنید)" : "تصمیم"}</legend>
          <label className="check"><input type="radio" name="decision" checked={decision === "APPROVE"} onChange={() => { setDecision("APPROVE"); }} data-testid="decision-approve" /> {choices[0]}</label>
          <label className="check"><input type="radio" name="decision" checked={decision === "REJECT"} onChange={() => { setDecision("REJECT"); }} data-testid="decision-reject" /> {choices[1]}</label>
        </fieldset>
        <Field label="یادداشت (در سابقه همین تصمیم می‌ماند)" {...(noAmount ? { hint: "در یادداشت مبلغ یا نام افراد ننویسید." } : {})}>{(id, h) => <textarea id={id} {...(noAmount ? { "aria-describedby": h } : {})} className="input" rows={3} maxLength={2000} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="decision-note" />}</Field>
        <ActionError10 error={action.error} {...(next ? { next } : {})} />
        <FormButtons action={action} label="ثبت تصمیم" disabled={blocked || decision === null || text.length < 3} onClose={onClose} testId="decision-submit" />
      </form>
    </Dialog>
  );
}

/** One mandatory text (reason or note) before an audited action. */
/** `blocked`: nothing may be sent now, the summary says why. */
export function TextDialog({ title, summary, label, submit, danger = false, blocked = false, send, invalidate, onClose, testId }: { title: string; summary?: ReactNode; label: string; submit: string; danger?: boolean; blocked?: boolean; send: (text: string, key: string) => Promise<ApiResponse<unknown>>; invalidate: QueryKey[]; onClose: () => void; testId: string }) {
  const action = useAction10();
  const [text, setText] = useState("");
  const t = text.trim();
  return (
    <Dialog title={title} onClose={onClose} testId={testId}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send(t, key), invalidate, t).then((r) => { if (r) onClose(); }); }}>
        {summary ? <div className="lead">{summary}</div> : null}
        <Field label={label}>{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid={`${testId}-text`} />}</Field>
        <ActionError10 error={action.error} />
        <FormButtons action={action} label={submit} disabled={blocked || t.length < 3} onClose={onClose} testId={`${testId}-submit`} primary={!danger} />
      </form>
    </Dialog>
  );
}

/** DEC-011, item 7: times of this estimate are estimated, or it is not recorded. The badge opens its explanation. */
export function TimeBadge({ value }: { value: boolean | null | undefined }) {
  const k = timeKind(value);
  return k ? (
    <details className="p10time" data-testid="estimated-time">
      <summary><StatusChip tone={k.tone} label={k.label} /></summary>
      <p>{k.why}</p>
    </details>
  ) : null;
}
/** The same in a row of a list; the estimate or the offer that the row opens explains it, and so does the help of the page. */
export function TimeChip({ value }: { value: boolean | null | undefined }) {
  const k = timeKind(value);
  return k ? <span title={k.why}><StatusChip tone={k.tone} label={k.label} testId="time-chip" /></span> : null;
}

/** A page the caller has no permission for (the route guard of the page itself; the server refuses as well). */
export function DeniedPage({ page, title, text, testId }: { page: string; title: string; text: string; testId: string }) {
  return (
    <div className="page" data-testid={testId}>
      <div className="page__head"><div className="page__intro"><p className="eyebrow">{page}</p><h1>{title}</h1></div></div>
      <p className="state" role="status" data-testid={`${testId}-denied`}>{text}</p>
    </div>
  );
}

/** «تصمیم» of a proposed row: the button, or the reason why it is not this person's. */
export function DecideCell({ open, may, own, who, by, onDecide, testId }: { open: boolean; may: boolean; own: boolean; who: string; by: string | null; onDecide: () => void; testId: string }) {
  if (!open) return by ? <span>تصمیم: <code dir="ltr">{shortId(by)}</code></span> : <span>—</span>;
  if (!may) return <span className="p10hint">منتظر {who}</span>;
  if (own) return <span className="p10hint">پیشنهاددهنده تأیید نمی‌کند</span>;
  return <button type="button" className="btn btn--outline btn--small" onClick={onDecide} data-testid={testId}>تصمیم (MFA)</button>;
}

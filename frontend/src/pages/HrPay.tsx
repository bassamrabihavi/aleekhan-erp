// Pay on page 38: the pay box of one person and the pay change requests. A value is asked for by a person who names a
// purpose; the server wants a fresh MFA and writes one access-log row per view. The value lives only in the state of
// the box (lib/payReveal.ts) and disappears by itself. Nothing here is prefetched: not even the request list, which
// has no value but is itself an audited read. Without the permission the box says «دسترسی محدود» and nothing else.
import { useEffect, useRef, useState } from "react";

import { PERM5 } from "../api/phase05";
import { g10, K10, PERM10, read10, send10, type MemberPay, type PayRequestDetail, type PayRequestItem, type PayStage } from "../api/phase10";
import { useAuth } from "../auth/context";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import type { PickOption } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { useAction10, useOnConflict } from "../lib/action10";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { offMark, PAY_MEANING, PAY_STAGE, RESTRICTED, STAGE_DECIDER, UUID } from "../lib/labels10";
import { moneyInput, rial } from "../lib/money10";
import { liveRow } from "../lib/queries10";
import { HR_MEMBERS, pickMember } from "../lib/pickers10";
import type { PayRequestsState } from "../lib/payRequests";
import { PAY_VISIBLE_MS, usePayReveal, type PayReveal } from "../lib/payReveal";
import { Section } from "./phase05Shared";
import { ActionError10, DecisionDialog, FormButtons, RefField } from "./phase10Shared";

const SECONDS = toFaDigits(PAY_VISIBLE_MS / 1000);
/** Refusals that mean something particular on the approval path (hr/pay.py). */
const OWN_NEXT = "این درخواست درباره خود شماست و شما درباره آن تصمیم نمی‌گیرید. تا شخص دیگری با همین نقش تصمیم بگیرد، در همین مرحله می‌ماند.";
const STAGE_NEXT: Readonly<Record<string, string>> = {
  OWN_RECORD: OWN_NEXT,
  "404": "این درخواست دیگر در مرحله شما نیست: شما یا شخص دیگری درباره آن تصمیم گرفته‌اید. فهرست را به‌روز کنید.",
};
const HIDDEN: Record<string, string> = {
  time: `مبلغ پس از ${SECONDS} ثانیه پنهان شد.`,
  left: "مبلغ با ترک یا قفل صفحه پنهان شد.",
  user: "مبلغ پنهان شد.",
};

function Boxed({ children }: { children: React.ReactNode }) {
  return (
    <div className="p10pay callout" data-testid="pay-box" role="group" aria-labelledby="pay-title">
      <p className="p10pay__head"><strong id="pay-title">حقوق فعلی و سابقه افزایش</strong><span className="chip chip--warning chip--inline">بسیار محرمانه</span></p>
      {children}
    </div>
  );
}

/** Purpose + button + the notice that every view is logged. */
function PurposeForm({ reveal, disabled, onShow, testId, next = {} }: { reveal: Omit<PayReveal<unknown>, "show">; disabled: boolean; onShow: (purpose: string) => void; testId: string; next?: Readonly<Record<string, string>> }) {
  const [purpose, setPurpose] = useState("");
  const p = purpose.trim();
  return (
    <form className="p10purpose" onSubmit={(e) => { e.preventDefault(); if (p.length >= 3 && !disabled) onShow(p); }}>
      <Field label="هدف مشاهده" hint={`این مشاهده با نام شما، هدف و زمان ثبت می‌شود و کد دومرحله‌ای تازه می‌خواهد. مبلغ ${SECONDS} ثانیه دیده می‌شود.`}>
        {(id, h) => <input id={id} aria-describedby={h} className="input" autoComplete="off" maxLength={2000} value={purpose} onChange={(e) => { setPurpose(e.target.value); }} data-testid={`${testId}-purpose`} />}
      </Field>
      <button type="submit" className="btn btn--outline btn--small" disabled={reveal.pending || reveal.away || disabled || p.length < 3} data-testid={`${testId}-show`}>{reveal.pending ? "در حال دریافت…" : "نمایش مبلغ (ثبت می‌شود)"}</button>
      {reveal.away ? <p className="p10hint" role="status" data-testid={`${testId}-away`}>مبلغ آماده است؛ با بازگشت به این پنجره دیده می‌شود.</p> : null}
      {reveal.hidden ? <p className="p10hint" role="status" data-testid={`${testId}-hidden`}>{HIDDEN[reveal.hidden]}</p> : null}
      <ActionError10 error={reveal.error} kind="logged-read" next={next} />
    </form>
  );
}

function Countdown({ left, onHide, testId }: { left: number; onHide: () => void; testId: string }) {
  return (
    <p className="p10pay__bar">
      <span aria-hidden="true" data-testid={`${testId}-left`}>{toFaDigits(left)} ثانیه تا پنهان‌شدن</span>
      <span className="sr-only" role="status">مبلغ نمایش داده شد و به‌زودی پنهان می‌شود.</span>
      <button type="button" className="btn btn--outline btn--small" onClick={onHide} data-testid={`${testId}-hide`}>پنهان کردن</button>
    </p>
  );
}

export function PayBox({ memberId, memberLabel }: { memberId: string | null; memberLabel: string | null }) {
  const { can } = useAuth();
  if (!can(PERM10.payRead)) return <Boxed><div className="p10pay__closed" data-testid="pay-restricted">{RESTRICTED}</div></Boxed>;
  return <Boxed><PayView key={memberId ?? "none"} memberId={memberId} memberLabel={memberLabel} /></Boxed>;
}

function PayView({ memberId, memberLabel }: { memberId: string | null; memberLabel: string | null }) {
  const reveal = usePayReveal<MemberPay>();
  const [typed, setTyped] = useState("");
  const [asking, setAsking] = useState(false);
  const form = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (asking) form.current?.querySelector("input")?.focus(); // the button that opened the form is gone
  }, [asking]);
  const id = memberId ?? (UUID.test(typed) ? typed : null);
  if (reveal.data) {
    const records = [...reveal.data.records].reverse();
    return (
      <div className="p10pay__values" data-testid="pay-values">
        <Countdown left={reveal.left} onHide={reveal.hide} testId="pay" />
        {records.length === 0 ? <p role="status">برای این فرد سابقه پرداختی ثبت نشده است.</p> : (
          <ul>{records.map((r) => <li key={r.id}><strong data-testid="pay-value">{rial(r.salary_value)}</strong> <span>از {formatJalaliDate(r.effective_from)}{r.effective_to ? ` تا ${formatJalaliDate(r.effective_to)}` : " — جاری"}</span></li>)}</ul>
        )}
        <p className="p10hint" data-testid="pay-meaning">{PAY_MEANING}.</p>
        <p className="p10hint">ثبت مشاهده: <code dir="ltr">{shortId(reveal.data.access_log_id)}</code></p>
      </div>
    );
  }
  if (!asking) {
    return (
      <div className="p10pay__closed" data-testid="pay-closed">
        <span>مبلغ بدون هدف مشاهده نشان داده نمی‌شود.</span>
        <button type="button" className="btn btn--outline btn--small" onClick={() => { setAsking(true); }} data-testid="pay-open">درخواست مشاهده</button>
      </div>
    );
  }
  return (
    <div ref={form} className="p10pay__closed p10pay__closed--ask" data-testid="pay-ask">
      {memberId ? <p>فرد: {memberLabel ?? <code dir="ltr">{shortId(memberId)}</code>}</p> : (
        <Field label="شناسه فرد">{(fid) => <input id={fid} className="input" dir="ltr" autoComplete="off" value={typed} aria-invalid={typed !== "" && !UUID.test(typed)} onChange={(e) => { setTyped(e.target.value.trim()); }} data-testid="pay-member-id" />}</Field>
      )}
      <PurposeForm reveal={reveal} disabled={!id} testId="pay" onShow={(purpose) => { if (id) void reveal.show((signal) => read10(`/hr/members/${id}/pay/view`, g10.memberPay, { purpose }, signal)); }} />
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ requests
const PATH: readonly PayStage[] = ["PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"];
const STAGE_PERM: Partial<Record<PayStage, string>> = { PERFORMANCE_REVIEW: PERM10.payPerformanceDecide, HR_REVIEW: PERM10.payHrDecide, MANAGEMENT_APPROVAL: PERM10.payManagementDecide };

function pathText(stage: PayStage): string {
  const at = PATH.indexOf(stage);
  return PATH.map((s) => STAGE_DECIDER[s] ?? "").map((n, i) => (i === at ? `[${n}]` : n)).join(" ← ");
}

type Dlg = { kind: "view" | "decide" | "submit" | "withdraw"; row: PayRequestItem } | null;

/** Whom a request is about: the name with the short id, because two people can have the same name. */
function Person({ row, name }: { row: PayRequestItem; name: string | null }) {
  const id = <code dir="ltr" title={row.member_id}>{shortId(row.member_id)}</code>;
  return name ? <span className="p10who"><strong data-testid="pay-person">{name}</strong> {id}</span> : <span className="p10who" data-testid="pay-no-name"><span className="p10missing">نام در دسترس نیست</span> {id}</span>;
}
const NO_NAME = "نام این فرد در دسترس نیست. با شناسه تنها نباید درباره حقوق کسی تصمیم گرفت؛ ثبت تصمیم بسته است. فهرست را به‌روز کنید و اگر نام نیامد، به واحد IT خبر دهید.";

export function PayRequests({ state, memberLabel, activity }: { state: PayRequestsState; memberLabel: (id: string) => string | null; activity: (id: string) => boolean | null }) {
  const { can } = useAuth();
  const [dlg, setDlg] = useState<Dlg>(null);
  const may = can(PERM10.payRequestRead);
  const create = can(PERM10.payRequestCreate);
  const rows = state.rows ?? [];
  const nameOf = (r: PayRequestItem): string | null => { const n = r.member_name?.trim(); return n ? n + offMark(activity(r.member_id) !== false) : memberLabel(r.member_id); }; // memberLabel has the mark
  const mayDecide = (r: PayRequestItem): boolean => {
    const p = STAGE_PERM[r.stage];
    return !!p && can(PERM10.payRequestDecide) && can(p);
  };
  const close = () => {
    setDlg(null);
  };
  return (
    <Section fid="requests" title="درخواست‌های تأیید و تغییرات نسخه‌دار" titleId="p38-requests" testId="pay-requests" extra={may ? <button type="button" className="btn btn--outline btn--compact" disabled={state.pending} onClick={() => void state.load()} data-testid="pay-list-load">{state.pending ? "در حال دریافت…" : state.rows ? "به‌روزرسانی فهرست" : "نمایش فهرست (با MFA)"}</button> : undefined}>
      <TableWrap>
        <table className="table table--plain" data-testid="pay-requests-table">
          <thead><tr><th scope="col">کد درخواست</th><th scope="col">کارمند</th><th scope="col">علت</th><th scope="col">وضعیت</th><th scope="col">مسیر تصمیم</th><th scope="col">اثر از</th><th scope="col">اقدام</th></tr></thead>
          <tbody>
            {!may ? <tr><td colSpan={7} className="table__empty" data-testid="pay-requests-restricted"><span className="p10vis">{RESTRICTED}</span></td></tr> : null}
            {may && state.rows === null ? <tr><td colSpan={7} className="table__empty" data-testid="pay-requests-idle"><span className="p10vis">خواندن فهرست ثبت می‌شود؛ مبلغ در آن نیست.</span></td></tr> : null}
            {may && state.rows?.length === 0 ? <tr><td colSpan={7} className="table__empty"><span className="p10vis">درخواستی که شما بتوانید ببینید ثبت نشده است.</span></td></tr> : null}
            {rows.map((r) => (
              <tr key={r.id} data-testid="pay-request-row" data-stage={r.stage}>
                <td><bdi dir="ltr">{r.request_no}</bdi></td>
                <td><Person row={r} name={nameOf(r)} /></td>
                <td>در نمایش ثبت‌شده</td>
                <td><StatusChip {...toneLabel(PAY_STAGE, r.stage)} testId="pay-stage" /></td>
                <td>{pathText(r.stage)}</td>
                <td>{formatJalaliDate(r.effective_from)}</td>
                <td className="cell-actions">
                  <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ kind: "view", row: r }); }} data-testid="pay-request-view">نمایش</button>
                  {r.stage === "DRAFT" && create ? <><button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ kind: "submit", row: r }); }} data-testid="pay-request-submit">ارسال</button><button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ kind: "withdraw", row: r }); }} data-testid="pay-request-withdraw">پس‌گرفتن</button></> : null}
                  {mayDecide(r) ? <button type="button" className="btn btn--primary btn--small" onClick={() => { setDlg({ kind: "decide", row: r }); }} data-testid="pay-request-decide">تصمیم</button> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      {may ? <ActionError10 error={state.error} kind="logged-read" /> : null}
      {may ? <p className="p10hint" data-testid="pay-approvers">{can(PERM10.payRead) ? "ترتیب تأیید: مدیر تولید، مدیر منابع انسانی، مالک." : "فقط درخواست‌های در مرحله شما دیده می‌شود."}</p> : null}
      {dlg?.kind === "view" ? <RequestView row={dlg.row} name={nameOf(dlg.row)} onClose={close} /> : null}
      {dlg?.kind === "submit" || dlg?.kind === "withdraw" ? <MoveDialog row={liveRow(state.rows, dlg.row)} name={nameOf(dlg.row)} inactive={activity(dlg.row.member_id) === false} move={dlg.kind} onClose={close} onDone={() => void state.load()} onConflict={() => void state.load()} /> : null}
      {dlg?.kind === "decide" ? <DecisionDialog title={`تصمیم درخواست ${dlg.row.request_no}`} noAmount blocked={nameOf(dlg.row) === null} summary={<>
        <p data-testid="decide-person">درخواست تغییر حقوق برای: <Person row={dlg.row} name={nameOf(dlg.row)} /></p>
        {nameOf(dlg.row) === null ? <p className="notice notice--error" role="alert" data-testid="decide-no-name">{NO_NAME}</p> : null}
        {activity(dlg.row.member_id) === false ? <p className="ruleline ruleline--warning ruleline--tight" data-testid="decide-inactive">این فرد غیرفعال است: تأیید پذیرفته نمی‌شود، رد درخواست ممکن است.</p> : null}
        {activity(dlg.row.member_id) === null ? <p className="p10hint" data-testid="decide-activity-unknown">فعال‌بودن این فرد از فهرست نیرو خوانده نشد.</p> : null}
        <p>مرحله: {PAY_STAGE[dlg.row.stage].label}. تصمیم با {STAGE_DECIDER[dlg.row.stage]} است. مبلغ اینجا نشان داده نمی‌شود؛ برای دیدن آن، پیش از تصمیم «نمایش» را با هدف مشاهده بزنید.</p>
      </>} next={STAGE_NEXT} send={(body, key) => send10(`/hr/pay-change-requests/${dlg.row.id}/decide`, g10.paySummary, body, key, liveRow(state.rows, dlg.row).row_version)} invalidate={[]} onConflict={() => void state.load()} onClose={close} onDone={() => void state.load()} testId="pay-decision-dialog" /> : null}
    </Section>
  );
}

function MoveDialog({ row, name, inactive, move, onClose, onDone, onConflict }: { row: PayRequestItem; name: string | null; inactive: boolean; move: "submit" | "withdraw"; onClose: () => void; onDone: () => void; onConflict: () => void }) {
  const action = useAction10();
  useOnConflict(action.error, onConflict);
  const submit = move === "submit";
  return (
    <Dialog title={submit ? `ارسال درخواست ${row.request_no}` : `پس‌گرفتن درخواست ${row.request_no}`} onClose={onClose} testId="pay-move-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send10(`/hr/pay-change-requests/${row.id}/${move}`, g10.paySummary, undefined, key, row.row_version), [], String(row.row_version)).then((r) => { if (r) { onDone(); onClose(); } }); }}>
        <p>فرد: <Person row={row} name={name} /></p>
        <p className="lead">{submit ? "پس از ارسال، درخواست نزد مدیر تولید می‌رود و دیگر ویرایش یا پس‌گرفته نمی‌شود." : "درخواست بسته می‌شود و سابقه آن می‌ماند."}</p>
        {submit && inactive ? <p className="ruleline ruleline--warning ruleline--tight" data-testid="submit-inactive">این فرد غیرفعال است: ارسال پذیرفته نمی‌شود، پس‌گرفتن پیش‌نویس ممکن است.</p> : null}
        <ActionError10 error={action.error} />
        <FormButtons action={action} label={submit ? "ارسال" : "پس‌گرفتن"} onClose={onClose} testId="pay-move-submit" primary={submit} />
      </form>
    </Dialog>
  );
}

function RequestView({ row, name, onClose }: { row: PayRequestItem; name: string | null; onClose: () => void }) {
  const reveal = usePayReveal<PayRequestDetail>();
  const d = reveal.data;
  return (
    <Dialog title={`درخواست ${row.request_no}`} onClose={onClose} testId="pay-request-dialog">
      <p className="lead">فرد: <Person row={row} name={name ?? (d?.member_name?.trim() ? d.member_name : null)} /></p>
      {d ? (
        <div className="p10pay__values" data-testid="pay-request-values">
          <Countdown left={reveal.left} onHide={reveal.hide} testId="pay-request" />
          <dl className="meta meta--rows">
            <div><dt>مبلغ پیشنهادی</dt><dd><strong data-testid="pay-request-value">{rial(d.proposed_salary_value)}</strong><small className="cell-sub">{PAY_MEANING}</small></dd></div>
            <div><dt>اثر از</dt><dd>{formatJalaliDate(d.effective_from)}</dd></div>
            <div><dt>مرحله</dt><dd>{PAY_STAGE[d.stage].label}</dd></div>
            <div><dt>علت</dt><dd>{d.reason}</dd></div>
            <div><dt>درخواست‌دهنده</dt><dd><code dir="ltr">{shortId(d.requested_by)}</code></dd></div>
          </dl>
          {d.decisions.length > 0 ? <ul className="plain-list">{d.decisions.map((x) => <li key={`${x.stage}-${x.decided_at}`}>{PAY_STAGE[x.stage].label}: {x.decision === "APPROVE" ? "تأیید" : "رد"} · {formatJalaliDateTime(x.decided_at)} · {x.note}</li>)}</ul> : <p>هنوز تصمیمی ثبت نشده است.</p>}
        </div>
      ) : (
        <PurposeForm reveal={reveal} disabled={false} testId="pay-request" next={STAGE_NEXT} onShow={(purpose) => void reveal.show((signal) => read10(`/hr/pay-change-requests/${row.id}/view`, g10.payDetail, { purpose }, signal))} />
      )}
      <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

const TYPED_MS = 120_000;

/** A new request. The typed value is held only by this form: blurred while the window is not in use, cleared when the
 * page is hidden and after two minutes, gone with the form. The retry key follows an edit counter, not the value. */
export function NewPayRequest({ memberId, known, onClose, onCreated }: { memberId: string | null; known: readonly PickOption[]; onClose: () => void; onCreated: () => void }) {
  const action = useAction10();
  const [member, setMember] = useState(memberId ?? "");
  const [value, setValue] = useState("");
  const [away, setAway] = useState(false);
  const [from, setFrom] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const edits = useRef(0);
  const edited = <T,>(set: (v: T) => void) => (v: T) => {
    edits.current += 1;
    set(v);
  };
  useEffect(() => {
    const out = () => { setAway(true); };
    const back = () => { setAway(false); };
    const hide = () => { if (document.visibilityState === "hidden") { edits.current += 1; setValue(""); } };
    window.addEventListener("blur", out);
    window.addEventListener("focus", back);
    document.addEventListener("visibilitychange", hide);
    return () => {
      window.removeEventListener("blur", out);
      window.removeEventListener("focus", back);
      document.removeEventListener("visibilitychange", hide);
    };
  }, []);
  useEffect(() => {
    if (value === "") return;
    const t = setTimeout(() => { edits.current += 1; setValue(""); }, TYPED_MS);
    return () => { clearTimeout(t); };
  }, [value]);
  const money = moneyInput(value);
  const ready = UUID.test(member) && !!money && !!from && reason.trim().length >= 3;
  return (
    <Dialog title="درخواست بازنگری حقوق" onClose={onClose} testId="pay-new-dialog">
      <form className="form" autoComplete="off" onSubmit={(e) => {
        e.preventDefault();
        if (!ready) return;
        void action.run((key) => send10("/hr/pay-change-requests", g10.paySummary, { member_id: member, proposed_salary_value: money, effective_from: from, reason: reason.trim() }, key), [], `edit-${String(edits.current)}`).then((r) => { if (r) { setValue(""); onCreated(); onClose(); } });
      }}>
        <p className="ruleline ruleline--tight">این فرم پیش‌نویس می‌سازد؛ سامانه هیچ تغییری را خودکار پیشنهاد یا اجرا نمی‌کند. درخواست درباره خودتان پذیرفته نمی‌شود.</p>
        <RefField label="کارمند" noun="فرد" testId="pay-new-member" value={member} onChange={edited(setMember)} permission={PERM5.workforceRead} queryKey={[...K10.ref, "member"]} fetchPage={pickMember} searchable={false} or={[HR_MEMBERS]} known={known} />
        <Field label="مبلغ پیشنهادی (ریال)" hint={`${PAY_MEANING}. ماهانه وارد نکنید. این مبلغ در مرورگر ذخیره نمی‌شود.`}>
          {(id, h) => <input id={id} aria-describedby={h} className={away ? "input p10typed--away" : "input"} dir="ltr" inputMode="decimal" autoComplete="off" spellCheck={false} name="p10-amount" value={value} aria-invalid={value !== "" && !money} onChange={(e) => { edited(setValue)(e.target.value); }} data-testid="pay-new-value" />}
        </Field>
        <JalaliDateField label="اثر از" required value={from} onChange={edited(setFrom)} testId="pay-new-from" />
        <Field label="علت (در سابقه درخواست می‌ماند؛ مبلغ ننویسید)">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={reason} onChange={(e) => { edited(setReason)(e.target.value); }} data-testid="pay-new-reason" />}</Field>
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ساخت پیش‌نویس" disabled={!ready} onClose={onClose} testId="pay-new-submit" />
      </form>
    </Dialog>
  );
}

export function NewPayRequestButton({ onOpen }: { onOpen: () => void }) {
  const { can } = useAuth();
  return can(PERM10.payRequestCreate) ? (
    <button type="button" className="btn btn--primary btn--compact" onClick={onOpen} data-testid="pay-new">ایجاد درخواست بازنگری حقوق</button>
  ) : (
    <DisabledAction primary label="ایجاد درخواست بازنگری حقوق" reason="ساخت درخواست نقش کارشناس منابع انسانی می‌خواهد (hr.payroll_request.create)." testId="pay-new-disabled" />
  );
}

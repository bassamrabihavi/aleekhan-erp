// The quotes of page 34: a new draft, and one quote with its revisions (review, issue, withdraw, new revision). An
// issued, expired, revised or withdrawn revision is text only: there is no field and no edit button for it.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { ApiResponse } from "../api/http";
import { g10, K10, PERM10, send10, type Estimate, type Quote, type QuoteRevision } from "../api/phase10";
import { PERM } from "../api/phase02";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { bothUnits, fixedOffer, RIAL_ENTRY } from "../lib/currency10";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { COMPLETENESS, ESTIMATE_STATUS, knownOld, outdatedNames, QUOTE_STATUS, TIME_KIND, UUID } from "../lib/labels10";
import { faNumber, moneyInput, rial } from "../lib/money10";
import { pickCustomer } from "../lib/pickers10";
import { useCustomerNames, useEstimate, useQuote } from "../lib/queries10";
import { useHiddenAmounts, useSeesHidden } from "../lib/review10";
import { ActionError10, FormButtons, Money, RefField, ShowAmounts, TimeBadge } from "./phase10Shared";

/** `mark`: say «قدیمی» where the list knows it; not for an offer that is fixed on its estimate. */
const estimateLabel = (e: Estimate, mark: boolean): string => `${e.estimate_no} · ${faNumber(e.quantity)} عدد · ${formatJalaliDate(e.as_of)} · ${toneLabel(ESTIMATE_STATUS, e.status).label}${e.completeness === "INCOMPLETE" ? ` (${toneLabel(COMPLETENESS, "INCOMPLETE").label})` : ""}${mark && knownOld(e) ? " (قدیمی)" : ""}${e.estimated_time === true ? ` (${TIME_KIND.estimated.label})` : ""}`;

/** Early warning where the role may read the estimate; the server decides again when the form is sent (P10-D13). */
function OutdatedNote({ estimateId, text }: { estimateId: string; text: string }) {
  const { can } = useAuth();
  const kinds = useEstimate(estimateId || null, can(PERM10.estimateRead)).data?.data.outdated_kinds ?? [];
  return kinds.length > 0 ? <p className="ruleline ruleline--warning" role="status" data-testid="offer-outdated"><strong>برآورد مبنا قدیمی است.</strong> عوض شده: {outdatedNames(kinds)}. {text}</p> : null;
}

interface OfferValues {
  estimate_id: string;
  unit_price_rial: string;
  margin_basis: string;
  valid_until: string | null;
}

/** The commercial fields of a draft: estimate, unit price in rial, the basis of the margin, last valid day. */
function OfferFields({ estimates, value, onChange }: { estimates: Estimate[]; value: OfferValues; onChange: (v: OfferValues) => void }) {
  const usable = estimates.filter((e) => e.status === "CALCULATED" || e.status === "REVIEWED");
  const chosen = usable.find((e) => e.id === value.estimate_id);
  const price = moneyInput(value.unit_price_rial);
  return (
    <>
      <Field label="برآورد مبنا" {...(usable.length === 0 ? { hint: "برآورد محاسبه‌شده‌ای نیست؛ اول در صفحه برآورد، «محاسبه» را بزنید." } : chosen?.completeness === "INCOMPLETE" ? { hint: "این برآورد ناقص است: پیش‌نویس ساخته می‌شود ولی بازبینی و صادر نمی‌شود." } : { hint: "نشان «قدیمی» فقط برای موارد قطعی است؛ برآورد پس از انتخاب دوباره بررسی می‌شود." })}>
        {(id, h) => (
          <select id={id} aria-describedby={h} className="input" value={value.estimate_id} onChange={(e) => { onChange({ ...value, estimate_id: e.target.value }); }} data-testid="offer-estimate">
            <option value="">— انتخاب —</option>
            {usable.map((e) => <option key={e.id} value={e.id}>{estimateLabel(e, true)}</option>)}
          </select>
        )}
      </Field>
      <TimeBadge value={chosen?.estimated_time} />
      <OutdatedNote estimateId={value.estimate_id} text="پیشنهاد روی آن ساخته نمی‌شود؛ برآورد تازه‌ای انتخاب کنید یا از کارشناس بهای تمام‌شده بخواهید." />
      <Field label="قیمت واحد پیشنهادی (ریال)" hint={price ? bothUnits(price) : RIAL_ENTRY}>
        {(id, h) => <input id={id} aria-describedby={h} className="input" inputMode="decimal" dir="ltr" autoComplete="off" value={value.unit_price_rial} aria-invalid={value.unit_price_rial !== "" && !price} onChange={(e) => { onChange({ ...value, unit_price_rial: e.target.value }); }} data-testid="offer-price" />}
      </Field>
      <Field label="مبنای حاشیه سود" hint="توضیح دهید این قیمت بر چه پایه‌ای است؛ سامانه درصدی پیشنهاد نمی‌دهد.">
        {(id, h) => <textarea id={id} aria-describedby={h} className="input" rows={2} maxLength={2000} value={value.margin_basis} onChange={(e) => { onChange({ ...value, margin_basis: e.target.value }); }} data-testid="offer-margin-basis" />}
      </Field>
      <JalaliDateField label="آخرین روز اعتبار (اختیاری تا زمان صدور)" value={value.valid_until} onChange={(v) => { onChange({ ...value, valid_until: v }); }} testId="offer-valid-until" />
    </>
  );
}

function offerBody(v: OfferValues): Record<string, string> | null {
  const price = moneyInput(v.unit_price_rial);
  if (!v.estimate_id || !price || v.margin_basis.trim().length < 3) return null;
  return { estimate_id: v.estimate_id, unit_price_rial: price, margin_basis: v.margin_basis.trim(), ...(v.valid_until ? { valid_until: v.valid_until } : {}) };
}

export function NewQuoteDialog({ estimates, selected, quotes, onClose, onCreated }: { estimates: Estimate[]; selected: Estimate | null; quotes: Quote[]; onClose: () => void; onCreated: (id: string) => void }) {
  const action = useAction10();
  const [customer, setCustomer] = useState("");
  const [offer, setOffer] = useState<OfferValues>({ estimate_id: selected?.id ?? "", unit_price_rial: "", margin_basis: "", valid_until: null });
  const names = useCustomerNames();
  const known = [...new Map(quotes.map((q) => [q.customer_id, { id: q.customer_id, label: names.get(q.customer_id) ?? `مشتری پیشنهاد ${q.quote_no}` }])).values()];
  const rest = offerBody(offer);
  const body = UUID.test(customer) && rest ? { customer_id: customer, ...rest } : null;
  return (
    <Dialog title="پیش‌نویس پیشنهاد قیمت" onClose={onClose} testId="quote-new-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10("/costing/quotes", g10.quote, body, key), [K10.quotes], JSON.stringify(body)).then((r) => { if (r) onCreated(r.data.id); }); }}>
        <RefField label="مشتری" noun="مشتری" testId="quote-customer" value={customer} onChange={setCustomer} permission={PERM.customerRead} queryKey={[...K10.ref, "customer"]} fetchPage={pickCustomer} known={known} />
        <OfferFields estimates={estimates} value={offer} onChange={setOffer} />
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ساخت پیش‌نویس" disabled={!body} onClose={onClose} testId="quote-create" />
      </form>
    </Dialog>
  );
}

type Mode = { kind: "review" | "issue" | "withdraw"; rev: QuoteRevision } | { kind: "revise" } | null;

/** The answer leaves the margin out in two cases. With its basis present the reader may see margins and this one is
 * unknown (incomplete estimate); without the basis he may not see margins at all. */
function marginOf(r: QuoteRevision): string | null | undefined {
  return r.margin_amount_rial ?? (r.margin_basis === undefined ? undefined : null);
}

export function QuoteDialog({ quoteId, estimates, onClose }: { quoteId: string; estimates: Estimate[]; onClose: () => void }) {
  const [mode, setMode] = useState<Mode>(null);
  const names = useCustomerNames();
  const qc = useQueryClient();
  const q = useQuote(quoteId);
  const quote = q.data?.data;
  // a reader of pay: the margin on such an estimate comes and goes with its amounts (amounts10.ts)
  const hidden = (r: QuoteRevision): boolean => r.margin_basis === undefined && estimates.find((e) => e.id === r.estimate_id)?.review_by === "OWNER";
  const amounts = useHiddenAmounts(useSeesHidden() && !!quote?.revisions.some(hidden), async () => {
    await q.refetch({ throwOnError: true });
    return !(qc.getQueryData<ApiResponse<Quote>>([...K10.quotes, "one", quoteId])?.data.revisions.some(hidden) ?? true);
  }, [K10.estimates, [...K10.quotes, "list"]]);
  return (
    <Dialog title={quote ? `پیشنهاد قیمت ${quote.quote_no}` : "پیشنهاد قیمت"} onClose={onClose} testId="quote-dialog">
      <DataView query={q} loading="در حال دریافت پیشنهاد…" errorTitle="پیشنهاد دریافت نشد">
        {({ data }) => (
          <>
            <p className="lead">مشتری: {names.get(data.customer_id) ?? <code dir="ltr" title={data.customer_id}>{shortId(data.customer_id)}</code>}</p>
            {amounts.locked ? <div className="ruleline ruleline--tight" data-testid="quote-hidden"><p>حاشیه برخی نسخه‌ها با کد تازه MFA نشان داده می‌شود؛ هر بار دیدن ثبت می‌شود.</p><ShowAmounts amounts={amounts} /></div> : null}
            <ActionError10 error={amounts.error} kind="read" />
            {mode === null ? <Revisions quote={data} estimates={estimates} onMode={setMode} /> : null}
            {mode !== null && mode.kind !== "revise" ? <RevisionAction mode={mode.kind} rev={data.revisions.find((r) => r.id === mode.rev.id) ?? mode.rev} onBack={() => { setMode(null); }} /> : null}
            {mode?.kind === "revise" ? <Revise quote={data} estimates={estimates} onBack={() => { setMode(null); }} /> : null}
          </>
        )}
      </DataView>
      {mode === null ? <div className="form__actions"><button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button></div> : null}
    </Dialog>
  );
}

function Revisions({ quote, estimates, onMode }: { quote: Quote; estimates: Estimate[]; onMode: (m: Mode) => void }) {
  const { can, me } = useAuth();
  const mine = (r: QuoteRevision) => r.created_by === me?.user.user_id;
  const revs = [...quote.revisions].sort((a, b) => b.revision_no - a.revision_no);
  const manage = can(PERM10.quoteManage);
  const issue = can(PERM10.quoteIssue);
  return (
    <>
      <ul className="p10revs">
        {revs.map((r) => {
          const e = estimates.find((x) => x.id === r.estimate_id);
          const open = !fixedOffer(r);
          return (
            <li key={r.id} className="p10rev" data-testid="quote-revision" data-status={r.status}>
              <p className="p10rev__head"><strong>نسخه {toFaDigits(r.revision_no)}</strong> <StatusChip {...toneLabel(QUOTE_STATUS, r.status)} testId="quote-status" /></p>
              <TimeBadge value={r.estimated_time} />
              <dl className="meta meta--rows">
                <div><dt>قیمت واحد</dt><dd><Money value={r.unit_price_rial} fixed={!open} testId="quote-price" /></dd></div>
                <div><dt>برآورد مبنا</dt><dd>{e ? estimateLabel(e, open) : <code dir="ltr">{shortId(r.estimate_id)}</code>}</dd></div>
                <div><dt>حاشیه نسبت به بها</dt><dd><Money value={marginOf(r)} fixed={!open} testId="quote-margin" /></dd></div>
                {r.margin_basis !== undefined ? <div><dt>مبنای حاشیه</dt><dd>{r.margin_basis}</dd></div> : null}
                <div><dt>آخرین روز اعتبار</dt><dd>{r.valid_until ? formatJalaliDate(r.valid_until) : "ثبت نشده"}</dd></div>
                {r.issued_at ? <div><dt>صدور</dt><dd>{formatJalaliDateTime(r.issued_at)} · <code dir="ltr">{shortId(r.issued_by)}</code></dd></div> : null}
              </dl>
              {!open ? <p className="p10hint" data-testid="quote-readonly">این نسخه ثابت است و ویرایش نمی‌شود؛ مبلغ‌های آن همیشه به ریال است.</p> : null}
              <div className="actions6">
                {r.status === "DRAFT" && manage && mine(r) ? <DisabledAction label="بازبینی" reason="سازنده پیش‌نویس آن را بازبینی نمی‌کند؛ شخص دیگری با همین نقش لازم است." testId="quote-review-disabled" /> : null}
                {r.status === "DRAFT" && manage && !mine(r) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { onMode({ kind: "review", rev: r }); }} data-testid="quote-review">بازبینی</button> : null}
                {r.status === "REVIEWED" ? (issue && !mine(r) ? <button type="button" className="btn btn--primary btn--small" onClick={() => { onMode({ kind: "issue", rev: r }); }} data-testid="quote-issue">صدور (با MFA)</button> : <DisabledAction label="صدور" reason={issue ? "سازنده پیش‌نویس آن را صادر نمی‌کند؛ شخص دیگری لازم است." : "صدور پیشنهاد نقش مدیر بازرگانی می‌خواهد (costing.quote.issue)."} testId="quote-issue-disabled" />) : null}
                {r.status === "ISSUED" && issue ? <button type="button" className="btn btn--outline btn--small" onClick={() => { onMode({ kind: "withdraw", rev: r }); }} data-testid="quote-withdraw">پس‌گرفتن</button> : null}
              </div>
            </li>
          );
        })}
      </ul>
      {manage ? <button type="button" className="btn btn--outline btn--small" onClick={() => { onMode({ kind: "revise" }); }} data-testid="quote-revise">نسخه تازه</button> : null}
    </>
  );
}

const TEXT = {
  review: { title: "بازبینی نسخه", submit: "ثبت بازبینی", label: "یادداشت بازبینی" },
  issue: { title: "صدور پیشنهاد", submit: "صدور پیشنهاد", label: "یادداشت صدور" },
  withdraw: { title: "پس‌گرفتن پیشنهاد", submit: "پس‌گرفتن", label: "دلیل پس‌گرفتن" },
} as const;

function RevisionAction({ mode, rev, onBack }: { mode: "review" | "issue" | "withdraw"; rev: QuoteRevision; onBack: () => void }) {
  const action = useAction10();
  const [text, setText] = useState("");
  const [until, setUntil] = useState<string | null>(rev.valid_until);
  const t = text.trim();
  const body = mode === "issue" ? { valid_until: until, note: t } : mode === "review" ? { note: t } : { reason: t };
  const ready = t.length >= 3 && (mode !== "issue" || until !== null);
  return (
    <form className="form" data-testid={`quote-${mode}-form`} onSubmit={(e) => { e.preventDefault(); void action.run((key) => send10(`/costing/quote-revisions/${rev.id}/${mode}`, g10.quoteRevision, body, key, rev.row_version), [K10.quotes], `${mode}:${rev.id}:${String(rev.row_version)}:${JSON.stringify(body)}`).then((r) => { if (r) onBack(); }); }}>
      <h3 className="p10part">{TEXT[mode].title} — نسخه {toFaDigits(rev.revision_no)} · {fixedOffer(rev) ? rial(rev.unit_price_rial) : bothUnits(rev.unit_price_rial)}</h3>
      {mode !== "withdraw" ? <OutdatedNote estimateId={rev.estimate_id} text="این نسخه بازبینی یا صادر نمی‌شود؛ نسخه تازه‌ای روی برآورد تازه بسازید." /> : null}
      {mode === "issue" ? <p className="ruleline ruleline--warning">پس از صدور، قیمت و مبنای این نسخه تغییر نمی‌کند و نسخه صادرشده قبلی «نسخه تازه دارد» می‌شود.</p> : null}
      {mode === "issue" ? <JalaliDateField label="آخرین روز اعتبار" required value={until} onChange={setUntil} testId="issue-valid-until" /> : null}
      <Field label={`${TEXT[mode].label} (در سابقه پیشنهاد می‌ماند)`}>{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="quote-action-text" />}</Field>
      <ActionError10 error={action.error} />
      <FormButtons action={action} label={TEXT[mode].submit} disabled={!ready} onClose={onBack} testId="quote-action-submit" primary={mode !== "withdraw"} />
    </form>
  );
}

function Revise({ quote, estimates, onBack }: { quote: Quote; estimates: Estimate[]; onBack: () => void }) {
  const action = useAction10();
  const last = [...quote.revisions].sort((a, b) => b.revision_no - a.revision_no)[0];
  const [offer, setOffer] = useState<OfferValues>({ estimate_id: last?.estimate_id ?? "", unit_price_rial: "", margin_basis: "", valid_until: null });
  const body = offerBody(offer);
  return (
    <form className="form" data-testid="quote-revise-form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10(`/costing/quotes/${quote.id}/revisions`, g10.quoteRevision, body, key, quote.row_version), [K10.quotes], `${String(quote.row_version)}:${JSON.stringify(body)}`).then((r) => { if (r) onBack(); }); }}>
      <h3 className="p10part">نسخه تازه پیشنهاد</h3>
      <p className="lead">نسخه‌های قبلی بدون تغییر می‌مانند.</p>
      <OfferFields estimates={estimates} value={offer} onChange={setOffer} />
      <ActionError10 error={action.error} />
      <FormButtons action={action} label="ساخت نسخه تازه" disabled={!body} onClose={onBack} testId="quote-revise-submit" />
    </form>
  );
}

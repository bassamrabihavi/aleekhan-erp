// Page 34 «بهای تمام‌شده و پیشنهاد قیمت» (PHASE_10_DISCOVERY §9): one estimate with one row per cost component, the
// comparison only at quantities somebody asked for, and the versions of estimates and quotes. Every figure comes from
// the server; a missing input is a named text (never zero, never a partial sum), a figure the reader may not see is
// «دسترسی محدود». Not built because rejected: «تخمین بدون OPC», a copied similar sample, a drawn curve between
// quantities. Money is stored in rial; «واحد پول» only changes how it is shown (P10-D2, lib/currency10.ts).
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useState } from "react";

import { g10, K10, PERM10, send10, type Estimate, type Quote, type QuoteRevision } from "../api/phase10";
import { PERM4 } from "../api/phase04";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { fixedOffer, useCurrency } from "../lib/currency10";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { COMPLETENESS, COMPONENT_FA, ESTIMATE_STATUS, IN_OVERHEAD, needsNewBasis, outdatedNames, problemName, problemWhy, QUOTE_STATUS, RESTRICTED, UUID } from "../lib/labels10";
import { barShare, basisKey, comparison, componentRows, faNumber, newestFirst, problemCounts, quantityInput, type ComponentRow } from "../lib/money10";
import { pickBom, pickOpc } from "../lib/pickers10";
import { useCustomerNames, useEstimate, useEstimates, useQuotes } from "../lib/queries10";
import { navigate } from "../lib/router";
import { shortId } from "../lib/labels06";
import { Section, ToggleBar } from "./phase05Shared";
import { ActionError10, CurrencyField, DeniedPage, Money, P10Tabs, RefField, TextDialog } from "./phase10Shared";
import { NewQuoteDialog, QuoteDialog } from "./PricingQuotes";

const PAGE = "بازرگانی و مالی · صفحه ۳۴";
const TITLE = "بهای تمام‌شده و پیشنهاد قیمت";
const ROWS = 15;

export function PricingPage({ estimateId }: { estimateId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM10.estimateRead) && !can(PERM10.quoteRead)) {
    return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به برآورد بها و پیشنهاد قیمت برای نقش شما تعریف نشده است." testId="page-pricing" />;
  }
  return (
    <div className="page p5page p5fit p10fit p10fit--p34" data-testid="page-pricing">
      <Pricing estimateId={estimateId} />
    </div>
  );
}

type Dlg = { kind: "quote" } | { kind: "quote-detail"; id: string } | { kind: "review" } | null;
interface Basis { style_revision_id: string; bom_revision_id: string; opc_revision_id: string }

function Pricing({ estimateId }: { estimateId: string | null }) {
  const { can } = useAuth();
  const money = useCurrency();
  const mayRead = can(PERM10.estimateRead);
  const mayQuotes = can(PERM10.quoteRead);
  const list = useEstimates(mayRead);
  const quotes = useQuotes(mayQuotes);
  const [dlg, setDlg] = useState<Dlg>(null);
  const sorted = newestFirst(list.data?.items ?? []);
  const selId = estimateId ?? sorted[0]?.id ?? null;
  const one = useEstimate(selId, mayRead);
  const e = one.data?.data ?? null;
  const loading = list.isLoading || one.isLoading;
  const mayQuote = can(PERM10.quoteManage);
  // «معتبر» only when every material line has an amount: with an incomplete BOM no price was even looked up
  const material = (e?.lines ?? []).filter((l) => l.component === "MATERIAL");
  const unpriced = material.filter((l) => l.amount_rial === null).length;
  const oldPrice = changed(e).includes("MATERIAL_PRICE");
  const stateText = !e ? (loading ? "…" : "—") : e.lines ? (oldPrice ? "قدیمی" : unpriced > 0 ? "نیازمند تکمیل" : material.length > 0 ? "معتبر" : "—") : RESTRICTED;
  const figure = (v: string | null | undefined): string => (!e ? (loading ? "…" : "—") : v === undefined ? RESTRICTED : v === null ? "ناقص" : money.text(v));
  // no figure although the role may see the breakdown: a labour rate in it is hidden (REV-1263)
  const linesNote = can(PERM10.breakdownRead) ? "نرخ دستمزد پنهان است" : "برای نقش شما بسته است";
  // totals without the breakdown (commercial manager): the role is not closed; the reason is not his to know (REV-1372)
  const totalsNote = !can(PERM10.breakdownRead) && can(PERM10.marginRead) ? "در این برآورد نشان داده نمی‌شود" : linesNote;
  const versionsNote = e ? `قیمت و نرخ ${formatJalaliDate(e.as_of)}` : "برآوردی انتخاب نشده است";

  return (
    <>
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="بهای هر بخش از BOM، OPC و نرخ مصوب؛ ورودی ناموجود نام برده می‌شود."
        actions={
          <>
            <PageInfoButtons
              help={<p>تعداد و مبنای فنی را بدهید و «محاسبه» را بزنید. بهای هر بخش از قیمت مصوب مواد، زمان استاندارد و نرخ مصوب می‌آید. راه‌اندازی هر عملیات یک بار برای کل سفارش حساب و بر تعداد پخش می‌شود؛ پس سفارش کوچک برای هر واحد گران‌تر است. هزینه ابزار، بسته‌بندی، انتظار و هزینه ثابت سفارش «در نرخ سربار» است و ردیف جدا ندارد. اگر ورودی‌ای نباشد، همان بخش با نام علت نشان داده می‌شود و برآورد «ناقص» می‌ماند؛ عدد صفر یا حدسی نوشته نمی‌شود. مقایسه فقط در تیراژهایی است که محاسبه شده‌اند. پیشنهاد صادرشده تغییر نمی‌کند؛ برای تغییر، نسخه تازه بسازید.</p>}
              owner="مالی (بها) و بازرگانی (پیشنهاد قیمت)"
              sources={[
                { label: "مقدار مواد", detail: "نسخه تأییدشده BOM" },
                { label: "زمان", detail: "نسخه تأییدشده OPC و زمان استاندارد منتشرشده" },
                { label: "قیمت و نرخ", detail: "نسخه‌های تأییدشده قیمت مواد و کارت نرخ، با تاریخ اثر" },
                { label: "پول", detail: "ثبت و ورود به ریال؛ «واحد پول» فقط نمایش را عوض می‌کند (تومان = ریال ÷ ۱۰). پیشنهاد صادرشده همیشه به ریال است" },
              ]}
            />
            {mayQuote ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setDlg({ kind: "quote" }); }} data-testid="quote-new">ایجاد پیش‌نویس پیشنهاد قیمت</button>
            ) : (
              <DisabledAction primary label="ایجاد پیش‌نویس پیشنهاد قیمت" reason="ساخت پیشنهاد قیمت نقش بازرگانی می‌خواهد (costing.quote.manage)." testId="quote-new-disabled" />
            )}
          </>
        }
      />
      <P10Tabs group="pricing" current="pricing" />
      <ul className="kpis" data-fid="kpis" aria-label="خلاصه برآورد انتخاب‌شده">
        <Kpi label="تعداد مبنای محاسبه" value={e ? faNumber(e.quantity) : loading ? "…" : "—"} note={versionsNote} testId="kpi-quantity" />
        <Kpi label="بهای واحد تخمینی" value={figure(e?.unit_cost_rial)} note={e && e.unit_cost_rial === undefined ? totalsNote : e?.completeness === "INCOMPLETE" ? "تا تکمیل ورودی‌ها عددی نیست" : "برای یک واحد"} testId="kpi-unit" />
        <Kpi label="بهای کل تخمینی" value={figure(e?.total_amount_rial)} note={e && e.total_amount_rial === undefined ? totalsNote : e?.completeness === "INCOMPLETE" ? "جمع ناقص نوشته نمی‌شود" : "برای کل تعداد"} testId="kpi-total" />
        <Kpi label="وضعیت قیمت منابع" value={stateText} note={!e ? "قیمت مواد این برآورد" : e.lines ? (oldPrice ? "عوض شده یا منقضی" : unpriced > 0 ? `${toFaDigits(unpriced)} ردیف ماده بدون بها` : "قیمت مواد این برآورد") : linesNote} {...(oldPrice || unpriced > 0 ? { tone: "critical" as const } : {})} testId="kpi-prices" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Calculator key={selId ?? "none"} list={sorted} selected={e} query={one} listQuery={list} mayRead={mayRead} onReview={() => { setDlg({ kind: "review" }); }} />
        <Curve list={sorted} selected={e} loading={loading} />
      </div>
      <Versions estimates={sorted} quotes={quotes.data?.items ?? []} selectedId={selId} old={changed(e).length > 0} listQuery={mayRead ? list : quotes} quotesFailed={mayQuotes && quotes.isError} onQuote={(id) => { setDlg({ kind: "quote-detail", id }); }} />
      {dlg?.kind === "quote" ? <NewQuoteDialog estimates={sorted} selected={e} quotes={quotes.data?.items ?? []} onClose={() => { setDlg(null); }} onCreated={(id) => { setDlg({ kind: "quote-detail", id }); }} /> : null}
      {dlg?.kind === "quote-detail" ? <QuoteDialog quoteId={dlg.id} estimates={sorted} onClose={() => { setDlg(null); }} /> : null}
      {dlg?.kind === "review" && e ? (
        <TextDialog
          title={`بازبینی مالی برآورد ${e.estimate_no}`}
          summary={<>
            <p>با بازبینی، این برآورد برای صدور پیشنهاد قیمت قابل استفاده می‌شود. سازنده برآورد نمی‌تواند آن را بازبینی کند.</p>
            {e.total_amount_rial === undefined ? <p className="ruleline ruleline--warning ruleline--tight" data-testid="review-unseen">{can(PERM10.breakdownRead) ? "برای محرمانگی حقوق، همه مبلغ‌های این برآورد پنهان‌اند" : can(PERM10.marginRead) ? "مبلغ‌های این برآورد نشان داده نمی‌شوند" : "مبلغ‌های این برآورد برای نقش شما بسته است"}؛ پس آن را بدون دیدن هیچ مبلغی بازبینی می‌کنید.</p> : null}
          </>}
          label="یادداشت بازبینی (در سابقه برآورد می‌ماند)"
          submit="ثبت بازبینی"
          send={(note, key) => send10(`/costing/estimates/${e.id}/review`, g10.estimate, { note }, key, e.row_version)}
          invalidate={[K10.estimates]}
          onClose={() => { setDlg(null); }}
          testId="estimate-review-dialog"
        />
      ) : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------------ calculator
/** What has changed since the calculation, for an estimate that is still in use. */
const changed = (e: Estimate | null): readonly string[] => (e?.status === "CALCULATED" || e?.status === "REVIEWED" ? (e.outdated_kinds ?? []) : []);

interface CalcProps {
  list: Estimate[];
  selected: Estimate | null;
  query: ReturnType<typeof useQuery<{ data: Estimate }>>;
  listQuery: ReturnType<typeof useEstimates>;
  mayRead: boolean;
  onReview: () => void;
}

/** Short enough for the field on a phone; the longer ids only when two bases would look the same. */
function basisLabels(all: Iterable<[string, Basis]>): [string, string][] {
  const list = [...all];
  const text = (b: Basis, n: number) => `BOM ${b.bom_revision_id.slice(0, n)} + OPC ${b.opc_revision_id.slice(0, n)}`;
  const seen = list.map(([, b]) => text(b, 4));
  return list.map(([k, b], i) => [k, seen.indexOf(seen[i] ?? "") === seen.lastIndexOf(seen[i] ?? "") ? (seen[i] ?? "") : text(b, 8)]);
}

function Calculator({ list, selected, query, listQuery, mayRead, onReview }: CalcProps) {
  const { can } = useAuth();
  const action = useAction10();
  const may = can(PERM10.estimateManage);
  const [qty, setQty] = useState<string | null>(null);
  const [day, setDay] = useState<string | null | undefined>(undefined);
  const [other, setOther] = useState<Basis | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const bases = new Map<string, Basis>();
  if (other) bases.set(basisKey(other), other);
  for (const x of list) if (!bases.has(basisKey(x))) bases.set(basisKey(x), x);
  const key = picked ?? (selected ? basisKey(selected) : [...bases.keys()][0]) ?? "";
  const basis = bases.get(key) ?? null;
  const today = todayTehranIso();
  const firstDay = selected && selected.as_of > today ? selected.as_of : today; // an estimate of a future day keeps its day
  const asOf = day === undefined ? firstDay : day;
  const qtyText = qty ?? selected?.quantity ?? "";
  const quantity = quantityInput(qtyText);
  const body = basis && quantity && asOf ? { style_revision_id: basis.style_revision_id, bom_revision_id: basis.bom_revision_id, opc_revision_id: basis.opc_revision_id, quantity, as_of: asOf } : null;
  // P10-D13: with nothing edited, the button of this form is «calculate again»: the same basis and quantity, the inputs of today
  const kinds = changed(selected);
  const sameBasis = !!selected && key === basisKey(selected);
  const again = kinds.length > 0 && sameBasis && day === undefined && (qty === null || quantity === quantityInput(selected.quantity));
  const why = !may ? "محاسبه با کارشناس بهای تمام‌شده است." : !quantity ? "تعداد باید عدد صحیح بین ۱ و ۱۰٬۰۰۰٬۰۰۰ باشد." : !basis ? "مبنای فنی را انتخاب کنید." : sameBasis && needsNewBasis(kinds) ? "این مبنا دیگر نسخه جاری نیست؛ در «مبنای فنی»، «مبنای دیگر» را انتخاب کنید." : !asOf ? "تاریخ مبنا را وارد کنید." : null;
  return (
    <Section fid="calculator" title="محاسبه و منحنی مقدار سفارش" titleId="p34-calc" testId="calculator" extra={selected ? <EstimateChips e={selected} /> : undefined}>
      <form className="form" onSubmit={(ev) => { ev.preventDefault(); if (body) void action.run((k) => send10("/costing/estimates", g10.estimate, body, k), [K10.estimates], JSON.stringify(body)).then((r) => { if (r) navigate(`/pricing/estimates/${r.data.id}`); }); }}>
        <div className="formgrid p10calc">
          <Field label="تعداد سفارش">
            {(id) => <input id={id} className="input" inputMode="numeric" dir="ltr" autoComplete="off" value={qtyText} disabled={!may} aria-invalid={qtyText !== "" && !quantity} onChange={(ev) => { setQty(ev.target.value); }} data-testid="calc-quantity" />}
          </Field>
          <Field label="مبنای فنی">
            {(id) => (
              <select id={id} className="input" value={key} disabled={!may} onChange={(ev) => { if (ev.target.value === "other") setAsking(true); else setPicked(ev.target.value); }} data-testid="calc-basis">
                {bases.size === 0 ? <option value="">— انتخاب نشده —</option> : null}
                {basisLabels(bases).map(([k, text]) => <option key={k} value={k}>{text}</option>)}
                <option value="other">مبنای دیگر…</option>
              </select>
            )}
          </Field>
          <CurrencyField testId="calc-currency" />
          <JalaliDateField key={firstDay} label="تاریخ مبنای قیمت و نرخ" value={asOf} onChange={setDay} testId="calc-asof" />
        </div>
        {selected ? <OutdatedWarning kinds={kinds} /> : null}
        <h3 className="p10part">جزئیات هزینه بر واحد</h3>
        {!mayRead ? <p className="state" role="status">برآوردها برای نقش شما قابل مشاهده نیست (costing.estimate.read).</p> : selected || query.isError ? (
          <DataView query={query} loading="در حال دریافت برآورد…" errorTitle="برآورد دریافت نشد">{(d) => <Breakdown e={d.data} />}</DataView>
        ) : (
          <DataView query={listQuery} loading="در حال دریافت برآوردها…" errorTitle="برآوردها دریافت نشد">
            {(d) => (d.items.length > 0 ? <p className="state state--loading" role="status">در حال دریافت برآورد…</p> : <EmptyBreakdown />)}
          </DataView>
        )}
        <ActionError10 error={action.error} />
        <div className="rowbuttons">
          {why ? <span className="p10hint" data-testid="calc-why">{why}</span> : <span className="p10hint p10wide">{again ? "برای بازبینی و پیشنهاد قیمت، برآورد تازه لازم است؛ برآورد قبلی می‌ماند." : "برای محاسبه دوباره، تعداد یا مبنا را تغییر دهید؛ برآورد قبلی می‌ماند."}</span>}
          <span className="actions6">
            {selected ? <ReviewButton e={selected} onReview={onReview} /> : null}
            <button type="submit" className="btn btn--outline btn--compact" disabled={why !== null || action.pending} data-testid="calc-submit">{action.pending ? "در حال محاسبه…" : again && may ? "محاسبه دوباره با همین مبنا و تعداد" : "محاسبه"}</button>
          </span>
        </div>
      </form>
      {asking ? <BasisDialog onClose={() => { setAsking(false); }} onPick={(b) => { setOther(b); setPicked(basisKey(b)); setAsking(false); }} /> : null}
    </Section>
  );
}

/** P10-D13: the estimate is not reviewed and no offer is made on it any more. */
function OutdatedWarning({ kinds }: { kinds: readonly string[] }) {
  if (kinds.length === 0) return null;
  return <p className="p10why p10old" role="status" data-testid="outdated"><strong>این برآورد قدیمی است؛</strong> عوض شده: <span data-testid="outdated-kinds">{outdatedNames(kinds)}</span>.</p>;
}

function EstimateChips({ e }: { e: Estimate }) {
  return (
    <span className="chips-inline" data-testid="estimate-chips">
      <StatusChip {...toneLabel(ESTIMATE_STATUS, e.status)} testId="estimate-status" />
      <StatusChip {...toneLabel(COMPLETENESS, e.completeness)} testId="estimate-completeness" />
    </span>
  );
}

function ReviewButton({ e, onReview }: { e: Estimate; onReview: () => void }) {
  const { can } = useAuth();
  if (e.status === "REVIEWED") return null;
  const why = !can(PERM10.estimateReview) ? "بازبینی برآورد نقش مدیر مالی می‌خواهد (costing.estimate.review)." : changed(e).length > 0 ? `برآورد قدیمی بازبینی نمی‌شود؛ اول دوباره محاسبه شود. عوض شده: ${outdatedNames(changed(e))}.` : e.completeness === "INCOMPLETE" ? "برآورد ناقص بازبینی نمی‌شود؛ اول ورودی‌های نام‌برده را کامل کنید." : e.status !== "CALCULATED" ? "این برآورد در وضعیت بازبینی نیست." : null;
  return why ? <DisabledAction label="بازبینی مالی" reason={why} testId="estimate-review-disabled" /> : <button type="button" className="btn btn--outline btn--compact" onClick={onReview} data-testid="estimate-review">بازبینی مالی</button>;
}

function Head() {
  const { unit } = useCurrency();
  return <thead><tr><th scope="col">بخش هزینه</th><th scope="col">{unit} / واحد</th><th scope="col">مبنای محاسبه</th></tr></thead>;
}

function EmptyBreakdown() {
  return (
    <>
      <TableWrap><table className="table table--plain" data-testid="breakdown-table"><Head /><tbody><tr><td colSpan={3} className="table__empty">هنوز برآوردی ثبت نشده است. تعداد و مبنای فنی را بدهید و «محاسبه» را بزنید.</td></tr></tbody></table></TableWrap>
    </>
  );
}

function CostCell({ row, visible, inOverhead }: { row: ComponentRow; visible: boolean; inOverhead: boolean }) {
  if (inOverhead) return <span className="p10missing p10missing--none" data-testid="in-overhead">{IN_OVERHEAD}</span>;
  if (!visible) return <Money value={undefined} />;
  if (row.lines.length === 0) return <span className="p10missing p10missing--none">در این برآورد ردیفی ندارد</span>;
  if (row.unit) return <>{row.unit.exact ? null : <span title="گردشده به ریال">≈ </span>}<Money value={row.unit.text} /></>;
  return <span className="p10missing" data-testid="missing-input">{row.problems.map((p) => problemName(p, row.component)).join("، ")}</span>;
}

function Breakdown({ e }: { e: Estimate }) {
  const { can } = useAuth();
  const visible = e.lines !== undefined;
  const rows = componentRows(e);
  const inOverhead = (r: ComponentRow): boolean => r.lines.length === 0 && e.in_overhead_rate.includes(r.component);
  const problems = problemCounts(e.lines);
  return (
    <>
      <TableWrap>
        <table className="table table--plain" data-testid="breakdown-table">
          <Head />
          <tbody>
            {rows.map((r) => (
              <tr key={r.component} data-testid={`component-${r.component}`}>
                <td>{COMPONENT_FA[r.component].label}</td>
                <td><CostCell row={r} visible={visible} inOverhead={inOverhead(r)} /></td>
                <td>{inOverhead(r) ? "بخشی از نرخ سربار" : COMPONENT_FA[r.component].basis}{r.lines.length > 0 ? <small className="p10lines"> · {toFaDigits(r.lines.length)} ردیف{r.missing > 0 ? `، ${toFaDigits(r.missing)} بدون بها` : ""}</small> : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      {!visible ? <p className="p10hint" data-testid="breakdown-restricted">{can(PERM10.breakdownRead) ? "برای محرمانگی حقوق، نرخ دستمزد و همه مبلغ‌ها پنهان‌اند." : "ریز بها برای نقش شما بسته است؛ وضعیت و کامل‌بودن برآورد را می‌بینید."}</p> : null}
      {e.completeness === "INCOMPLETE" ? (
        // one closed line, so that the page keeps its form for any number of reasons; the names stay in the rows above
        <details className="p10why" data-testid="why-incomplete">
          <summary data-testid="why-summary"><strong>ناقص است و عدد کل ندارد.</strong> <span className="p10why__open">{problems.length > 0 ? `${toFaDigits(problems.length)} علت` : "علت"}</span></summary>
          {problems.length > 0 ? (
            <ul>{problems.map(([code, n]) => <li key={code} data-testid={`why-${code}`}><b>{problemName(code)}</b> ({toFaDigits(n)} ردیف): {problemWhy(code, e.in_overhead_rate.length === 0)}</li>)}</ul>
          ) : <p>{can(PERM10.breakdownRead) ? "نرخ دستمزد این برآورد پنهان است؛ برای همین علت‌ها هم نشان داده نمی‌شوند. نرخ‌ها، قیمت مواد و زمان‌های این مبنا را بررسی کنید." : "ریز علت‌ها برای نقش شما باز نیست؛ از کارشناس بهای تمام‌شده بپرسید."}</p>}
        </details>
      ) : null}
      {visible && (e.lines ?? []).length > 0 ? <LineDetails e={e} /> : null}
    </>
  );
}

/** The lines behind the rows: input, unit and the amount for the WHOLE quantity (as the server stores it). */
function LineDetails({ e }: { e: Estimate }) {
  return (
    <details className="p6details" data-testid="line-details">
      <summary>ردیف‌های محاسبه (بها برای کل {faNumber(e.quantity)} عدد)</summary>
      <TableWrap>
        <table className="table table--plain">
          <thead><tr><th scope="col">بخش</th><th scope="col">ورودی</th><th scope="col">بهای کل ردیف</th><th scope="col">منبع</th></tr></thead>
          <tbody>
            {(e.lines ?? []).map((l, i) => (
              <tr key={`${l.component}-${l.source_id ?? ""}-${l.opc_operation_id ?? ""}-${String(i)}`}>
                <td>{COMPONENT_FA[l.component].label}</td>
                <td>{l.input_qty === null ? "نامعلوم" : faNumber(l.input_qty)} <bdi dir="ltr">{l.input_unit}</bdi></td>
                <td>{l.amount_rial === null ? <span className="p10missing">{problemName(l.problem, l.component)}</span> : <Money value={l.amount_rial} />}</td>
                <td>{l.source_id ? <code dir="ltr" title={l.source_id}>{shortId(l.source_id)}</code> : "—"}{l.source_revision_no ? ` · نسخه ${toFaDigits(l.source_revision_no)}` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    </details>
  );
}

function BasisDialog({ onClose, onPick }: { onClose: () => void; onPick: (b: Basis) => void }) {
  const [bom, setBom] = useState("");
  const [opc, setOpc] = useState("");
  const [style, setStyle] = useState("");
  const [seen] = useState(() => new Map<string, string>());
  const ready = [bom, opc, style].every((x) => UUID.test(x));
  const fromBom = style !== "" && seen.get(bom) === style; // known from the chosen BOM: nothing to type
  const styleId = UUID.test(style) ? style : ""; // a half-typed id opens no OPC list
  return (
    <Dialog title="مبنای فنی دیگر" onClose={onClose} testId="basis-dialog">
      <form className="form" onSubmit={(ev) => { ev.preventDefault(); if (ready) onPick({ style_revision_id: style, bom_revision_id: bom, opc_revision_id: opc }); }}>
        <p className="lead">نسخه تأییدشده BOM و OPC باید از یک نسخه استایل باشند.</p>
        <RefField label="نسخه BOM" noun="نسخه BOM" testId="basis-bom" value={bom} onChange={(v) => { setBom(v); const s = seen.get(v); if (s) { setStyle(s); setOpc(""); } }} permission={PERM4.bomRead} queryKey={[...K10.ref, "bom"]} fetchPage={pickBom(seen)} searchable={false} />
        {fromBom ? <p className="p10hint">نسخه استایل این BOM: <code dir="ltr">{shortId(style)}</code></p> : (
          <Field label="شناسه نسخه استایل" hint="همان نسخه استایل BOM و OPC.">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" autoComplete="off" value={style} aria-invalid={style !== "" && !UUID.test(style)} onChange={(ev) => { setStyle(ev.target.value.trim()); }} data-testid="basis-style-id" />}</Field>
        )}
        <RefField key={styleId} label="نسخه OPC" noun="نسخه OPC" testId="basis-opc" value={opc} onChange={setOpc} permission={PERM4.opcRead} queryKey={[...K10.ref, "opc", styleId]} fetchPage={pickOpc(styleId)} searchable={false} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ready} data-testid="basis-use">استفاده از این مبنا</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------------ comparison
function Curve({ list, selected, loading }: { list: Estimate[]; selected: Estimate | null; loading: boolean }) {
  const items = selected ? comparison(list, selected).slice(-8) : [];
  const money = useCurrency();
  const values = items.map((e) => e.unit_cost_rial);
  const none = values.every((v) => !v);
  return (
    <Section fid="curve" title="مقایسه هزینه واحد بر اساس تیراژ" titleId="p34-curve" testId="curve">
      <ul className="p10chart" data-testid="curve-chart" aria-label="بهای واحد در تیراژهای محاسبه‌شده">
        {items.length === 0 ? <li className="p10chart__empty">{loading ? "در حال دریافت…" : "تیراژی محاسبه نشده است."}</li> : null}
        {items.map((e) => {
          const share = barShare(e.unit_cost_rial, values);
          const text = e.unit_cost_rial === undefined ? RESTRICTED : e.unit_cost_rial === null ? "ناقص" : money.text(e.unit_cost_rial);
          return (
            <li key={e.id} className="p10chart__group" title={`${faNumber(e.quantity)} عدد: ${text}`} data-testid="curve-bar" data-known={share !== null}>
              <span className={share === null ? "p10chart__bar p10chart__bar--none" : "p10chart__bar"} style={share === null ? undefined : { height: `${String(Math.max(2, share))}%` }} aria-hidden="true" />
              <span className="sr-only">{faNumber(e.quantity)} عدد: {text}</span>
              <span className="p10chart__label" aria-hidden="true">{faNumber(e.quantity)}</span>
            </li>
          );
        })}
      </ul>
      <p className="p10hint" data-testid="curve-note">{items.length > 0 && none ? "بهای واحد این تیراژها کامل یا قابل دیدن نیست؛ ستون خط‌چین یعنی بدون عدد." : "فقط تیراژهای محاسبه‌شده؛ میان آن‌ها عددی حدس زده نمی‌شود."}</p>
      <h3 className="p10part">اعتبار و Snapshot قیمت</h3>
      <ul className="bullets bullets--tight">
        <li className="bullet"><strong>اعتبار قیمت</strong><p>قیمت و نرخ روز {selected ? formatJalaliDate(selected.as_of) : "مبنا"}؛ پس از پایان اعتبار، برآورد تازه لازم است.</p></li>
        <li className="bullet"><strong>ثبت تغییرناپذیر</strong><p>پیشنهاد صادرشده با نسخه BOM، OPC، قیمت و نرخ خود ثابت می‌ماند.</p></li>
        <li className="bullet"><strong>اطمینان برآورد</strong><p>{selected ? (changed(selected).length > 0 ? "این برآورد قدیمی است؛ برآورد تازه لازم است." : selected.completeness === "COMPLETE" ? "همه ورودی‌های این برآورد کامل است." : "این برآورد ناقص است؛ علت‌ها در کنار جدول آمده است.") : "برآورد با ورودی ناقص یا منقضی، بازبینی و صادر نمی‌شود."}</p></li>
      </ul>
    </Section>
  );
}

// ------------------------------------------------------------------------------------------------ versions
type View = "all" | "estimates" | "quotes";

function Versions({ estimates, quotes, selectedId, old, listQuery, quotesFailed, onQuote }: { estimates: Estimate[]; quotes: Quote[]; selectedId: string | null; old: boolean; listQuery: UseQueryResult; quotesFailed: boolean; onQuote: (id: string) => void }) {
  const [view, setView] = useState<View>("all");
  const [limit, setLimit] = useState(ROWS);
  const names = useCustomerNames();
  const byId = new Map(estimates.map((e) => [e.id, e]));
  const quoteRows: { q: Quote; r: QuoteRevision; date: string }[] = quotes.flatMap((q) => q.revisions.map((r) => ({ q, r, date: r.issued_at ?? byId.get(r.estimate_id)?.as_of ?? "" })));
  quoteRows.sort((a, b) => b.q.quote_no.localeCompare(a.q.quote_no) || b.r.revision_no - a.r.revision_no);
  const rows = [
    ...(view === "estimates" ? [] : quoteRows.map((x) => ({ kind: "quote" as const, ...x }))),
    ...(view === "quotes" ? [] : [...estimates.filter((e) => e.id === selectedId), ...estimates.filter((e) => e.id !== selectedId)].map((e) => ({ kind: "estimate" as const, e }))), // the shown one first: the answers have no creation time to sort by
  ];
  return (
    <Section
      fid="versions"
      title="مقایسه نسخه هزینه و قیمت پیشنهادی"
      titleId="p34-versions"
      testId="versions"
      extra={<ToggleBar value={view} options={[{ id: "all", label: "همه" }, { id: "quotes", label: "پیشنهادهای قیمت" }, { id: "estimates", label: "برآوردها" }]} onChange={(v) => { setView(v); setLimit(ROWS); }} label="نوع نسخه" testId="versions-filter" />}
    >
      {quotesFailed ? <p className="notice notice--warning" role="alert">پیشنهادهای قیمت دریافت نشد؛ فهرست زیر فقط برآوردها را دارد.</p> : null}
      <DataView query={listQuery} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌ها دریافت نشد">
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="versions-table">
              <thead><tr><th scope="col">نسخه</th><th scope="col">تعداد</th><th scope="col">هزینه واحد</th><th scope="col">وضعیت</th><th scope="col">تاریخ</th><th scope="col">اقدام</th></tr></thead>
              <tbody>
                {rows.length === 0 ? <tr><td colSpan={6} className="table__empty">هنوز نسخه‌ای ثبت نشده است.</td></tr> : null}
                {rows.slice(0, limit).map((row) =>
                  row.kind === "estimate" ? (
                    <tr key={row.e.id} aria-selected={row.e.id === selectedId} data-testid="estimate-row">
                      <td>برآورد <bdi dir="ltr">{row.e.estimate_no}</bdi></td>
                      <td>{faNumber(row.e.quantity)}</td>
                      <td><Money value={row.e.unit_cost_rial} /></td>
                      <td><StatusChip {...toneLabel(ESTIMATE_STATUS, row.e.status)} /> {old && row.e.id === selectedId ? <StatusChip tone="warning" label="قدیمی" testId="estimate-old" /> : null}{row.e.completeness === "INCOMPLETE" ? <StatusChip {...toneLabel(COMPLETENESS, "INCOMPLETE")} /> : null}</td>
                      <td>{formatJalaliDate(row.e.as_of)}</td>
                      <td>{row.e.id === selectedId ? "نمایش داده شده" : <a href={`#/pricing/estimates/${row.e.id}`} data-testid="estimate-open">نمایش</a>}</td>
                    </tr>
                  ) : (
                    <tr key={row.r.id} data-testid="quote-row" data-status={row.r.status}>
                      <td>پیشنهاد <bdi dir="ltr">{row.q.quote_no}</bdi> · نسخه {toFaDigits(row.r.revision_no)} · {names.get(row.q.customer_id) ?? <>مشتری <code dir="ltr" title={row.q.customer_id}>{shortId(row.q.customer_id)}</code></>}</td>
                      <td>{byId.has(row.r.estimate_id) ? faNumber(byId.get(row.r.estimate_id)?.quantity ?? "") : "—"}</td>
                      <td>{byId.has(row.r.estimate_id) ? <Money value={byId.get(row.r.estimate_id)?.unit_cost_rial} fixed={fixedOffer(row.r)} /> : "—"} <span className="p10price">قیمت: <Money value={row.r.unit_price_rial} fixed={fixedOffer(row.r)} /></span></td>
                      <td><StatusChip {...toneLabel(QUOTE_STATUS, row.r.status)} testId="quote-row-status" /></td>
                      <td>{row.r.issued_at ? formatJalaliDateTime(row.r.issued_at) : row.r.valid_until ? `اعتبار تا ${formatJalaliDate(row.r.valid_until)}` : "—"}</td>
                      <td><button type="button" className="linkbtn" onClick={() => { onQuote(row.q.id); }} data-testid="quote-open">{row.r.status === "ISSUED" || row.r.status === "WITHDRAWN" || row.r.status === "EXPIRED" || row.r.status === "REVISED" ? "جزئیات" : "جزئیات و اقدام"}</button></td>
                    </tr>
                  ),
                )}
                {rows.length > limit ? <tr><td colSpan={6}><button type="button" className="btn btn--link btn--small" onClick={() => { setLimit(limit + ROWS); }} data-testid="versions-more">نمایش {toFaDigits(Math.min(ROWS, rows.length - limit))} نسخه دیگر از {toFaDigits(rows.length)}</button></td></tr> : null}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      {estimates.length > 0 ? <p className="p10hint" data-testid="versions-old-note">وضعیت در این فهرست، قدیمی‌شدن برآورد را نشان نمی‌دهد؛ به‌روز بودن هر برآورد هنگام بازکردن آن بررسی می‌شود.</p> : null}
    </Section>
  );
}


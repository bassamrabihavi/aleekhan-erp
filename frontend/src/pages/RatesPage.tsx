// Rate cards and their versions (page 34 family, no mockup of its own: shared layout). A labour rate is never typed
// in: it is proposed from a run of HR over the real pay of the skill group (DEC-021 (c)), and when it would give
// somebody's pay away it is hidden, also from those who propose and approve it (P10-D8). Machine rates and the one
// overhead rate per labour minute are entered. A second person decides every rate with MFA.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PERM4 } from "../api/phase04";
import { g10, get10, K10, PERM10, send10, type LabourRunItem, type RateCard, type RateKind, type RateRevision } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { bothUnits, CURRENCY_FA, RIAL_ENTRY, useCurrency } from "../lib/currency10";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { hiddenWhy, MASKED, OVERHEAD_NOTICE, PERIOD_STATUS, RATE_KIND, rateUnit, UUID } from "../lib/labels10";
import { moneyInput } from "../lib/money10";
import { pickResourceClass, SKILL_GROUPS } from "../lib/pickers10";
import { fetchAllOptions } from "../lib/paging";
import { liveRow, useAll10, useClassNames } from "../lib/queries10";
import { navigate } from "../lib/router";
import { Section } from "./phase05Shared";
import { ActionError10, CurrencyField, DecideCell, DecisionDialog, DeniedPage, FormButtons, Money, P10Tabs, RefField } from "./phase10Shared";

const PAGE = "بازرگانی و مالی · صفحه ۳۴";
const TITLE = "نرخ دستمزد، ماشین و سربار";
const HOW: Record<RateKind, string> = {
  MACHINE: "نرخ ماشین را کارشناس بها وارد می‌کند و مدیر مالی تأیید می‌کند.",
  LABOUR: "نرخ دستمزد وارد نمی‌شود؛ سامانه آن را از پرداخت واقعی گروه مهارت حساب می‌کند. منابع انسانی محاسبه را در صفحه ۳۸ شروع می‌کند و پیشنهاد نرخ از همان محاسبه ساخته می‌شود.",
  OVERHEAD: "نرخ سربار به ازای هر دقیقه کار است و هزینه ابزار، بسته‌بندی، انتظار و هزینه ثابت سفارش را هم در خود دارد. کارشناس بها آن را وارد می‌کند و مدیر مالی تأیید می‌کند.",
};
const DRIVER = "LABOUR_MINUTE";

/** «پنهان» and the general reason: never who, how many or how much. */
function Hidden({ r }: { r: RateRevision }) {
  return <span data-testid="rate-hidden"><strong className="p10restricted">پنهان</strong>{r.hidden_reason ? <small className="cell-sub">{hiddenWhy(r.hidden_reason)}</small> : null}</span>;
}

/** The amount of a hidden rate is pay data: a reader of pay gets it from the server, but a list is no logged view, so it
 * is dropped before it reaches the query cache. */
const withoutPay = (r: RateRevision): RateRevision => {
  if (r.hidden_reason === null) return r;
  const kept: RateRevision = { ...r, reason: MASKED };
  delete kept.amount_rial;
  return kept;
};

export function RatesPage({ cardId }: { cardId: string | null }) {
  const { can } = useAuth();
  const may = can(PERM10.rateRead);
  const cards = useAll10([...K10.rates, "cards"], "/costing/rate-cards", g10.rateCardPage, {}, may);
  const [creating, setCreating] = useState(false);
  const money = useCurrency();
  if (!may) return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به نرخ‌ها برای نقش شما تعریف نشده است (costing.rate.read)." testId="page-rates" />;
  const items = [...(cards.data?.items ?? [])].sort((a, b) => a.code.localeCompare(b.code));
  const sel = items.find((c) => c.id === cardId) ?? (cardId === null ? items[0] : undefined) ?? null;
  return (
    <div className="page p5page" data-testid="page-rates">
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="هر نرخ نسخه‌دار و دارای تاریخ اثر است و نفر دوم آن را تأیید می‌کند."
        actions={
          <>
            <PageInfoButtons
              help={<p>برای هر گروه نفر یا ماشین یک کارت نرخ هست و هر تغییر، نسخه تازه‌ای با تاریخ شروع است. نرخ تأییدشده ویرایش نمی‌شود. نرخ دستمزد وارد نمی‌شود و از پرداخت واقعی گروه مهارت حساب می‌شود. اگر نرخی حقوق کسی را نشان دهد، مبلغ آن پنهان است و بدون دیدن مبلغ پیشنهاد و تأیید می‌شود.</p>}
              owner="مالی"
              sources={[{ label: "نرخ ماشین", detail: "ورود کارشناس بها و تأیید مدیر مالی (MFA)" }, { label: "نرخ دستمزد", detail: "محاسبه منابع انسانی از پرداخت واقعی گروه مهارت در یک سال شمسی" }, { label: "نرخ سربار", detail: "ورود کارشناس بها، به ازای هر دقیقه کار، و تأیید مدیر مالی (MFA)" }]}
            />
            {can(PERM10.ratePropose) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setCreating(true); }} data-testid="card-new">کارت نرخ جدید</button> : <DisabledAction primary label="کارت نرخ جدید" reason="ساخت کارت نقش کارشناس بهای تمام‌شده می‌خواهد (costing.rate.propose)." />}
          </>
        }
      />
      <P10Tabs group="pricing" current="rates" />
      <div className="grid-main">
        {sel ? <Revisions key={sel.id} card={sel} /> : (
          <Section title="نسخه‌های نرخ" titleId="rates-none"><p className="state" role="status">{cardId && cards.isSuccess ? "این کارت نرخ پیدا نشد." : "کارتی انتخاب نشده است."}</p></Section>
        )}
        <Section title="کارت‌های نرخ" titleId="rates-cards" testId="rate-cards">
          <DataView query={cards} loading="در حال دریافت کارت‌ها…" errorTitle="کارت‌های نرخ دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز کارت نرخی ثبت نشده است.", hint: "بدون نرخ، بخش‌های دستمزد، ماشین و سربار در برآورد «نرخ ثبت نشده» می‌مانند." }}>
            {() => (
              <ul className="ftlist">
                {items.map((c) => (
                  <li key={c.id} data-testid="rate-card">
                    <a href={`#/pricing/rates/${c.id}`} aria-current={c.id === sel?.id ? "page" : undefined}>{c.name_fa}</a>
                    <span className="chip chip--neutral chip--inline">{RATE_KIND[c.kind]}</span>
                    <span className="cell-sub"><bdi dir="ltr">{c.code}</bdi> · {rateUnit(c.rate_unit, money.unit)}</span>
                  </li>
                ))}
              </ul>
            )}
          </DataView>
        </Section>
      </div>
      {creating ? <CardDialog onClose={() => { setCreating(false); }} /> : null}
    </div>
  );
}

function Revisions({ card }: { card: RateCard }) {
  const { can, me } = useAuth();
  const q = useQuery({
    queryKey: [...K10.rates, "revisions", card.id],
    queryFn: async ({ signal }) => {
      const d = await fetchAllOptions(async (p) => (await get10(`/costing/rate-cards/${card.id}/revisions`, g10.rateRevisionPage, p, signal)).data, 50);
      return { ...d, items: d.items.map(withoutPay) };
    },
  });
  const [dlg, setDlg] = useState<{ kind: "propose" } | { kind: "decide"; rev: RateRevision } | null>(null);
  const why = (can(PERM10.ratePropose) ? null : "پیشنهاد نرخ نقش کارشناس بهای تمام‌شده می‌خواهد (costing.rate.propose).");
  const rows = [...(q.data?.items ?? [])].sort((a, b) => b.revision_no - a.revision_no);
  return (
    <Section title={`نسخه‌های نرخ ${card.name_fa}`} titleId="rates-revs" testId="rate-revisions" extra={why ? <DisabledAction label="پیشنهاد نرخ تازه" reason={why} testId="rate-propose-disabled" /> : <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDlg({ kind: "propose" }); }} data-testid="rate-propose">پیشنهاد نرخ تازه</button>}>
      <p className="p10hint" data-testid="rate-how">{HOW[card.kind]}</p>
      <div className="formgrid formgrid--two"><CurrencyField testId="rates-currency" /></div>
      <DataView query={q} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌های نرخ دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این کارت هنوز نرخی ندارد." }}>
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="rate-table">
              <thead><tr><th scope="col">نسخه</th><th scope="col">نرخ</th><th scope="col">اثر از / تا</th><th scope="col">وضعیت</th><th scope="col">دلیل</th><th scope="col">اقدام</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} data-testid="rate-row">
                    <td>{toFaDigits(r.revision_no)}</td>
                    <td>{r.hidden_reason === null ? <Money value={r.amount_rial} /> : <Hidden r={r} />}</td>
                    <td>{formatJalaliDate(r.effective_from)} — {r.effective_to ? formatJalaliDate(r.effective_to) : "ادامه دارد"}</td>
                    <td><StatusChip {...toneLabel(PERIOD_STATUS, r.status)} testId="rate-status" /></td>
                    <td>{r.reason === MASKED ? "پنهان" : r.reason}</td>
                    <td><DecideCell open={r.status === "PROPOSED"} may={can(PERM10.rateApprove)} own={r.proposed_by === me?.user.user_id} who="مدیر مالی" by={r.decided_by} onDecide={() => { setDlg({ kind: "decide", rev: r }); }} testId="rate-decide" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      {dlg?.kind === "propose" ? <ProposeDialog card={card} onClose={() => { setDlg(null); }} /> : null}
      {dlg?.kind === "decide" ? (
        <DecisionDialog title={`تصمیم نرخ نسخه ${toFaDigits(dlg.rev.revision_no)}`} summary={<DecideSummary card={card} rev={dlg.rev} />} noAmount={card.kind === "LABOUR"} send={(body, key) => send10(`/costing/rate-revisions/${dlg.rev.id}/decide`, g10.rateRevision, body, key, liveRow(rows, dlg.rev).row_version)} invalidate={[K10.rates, K10.estimates]} onClose={() => { setDlg(null); }} />
      ) : null}
    </Section>
  );
}

function DecideSummary({ card, rev }: { card: RateCard; rev: RateRevision }) {
  const from = formatJalaliDate(rev.effective_from);
  return (
    <>
      <p>{card.name_fa} · {rev.hidden_reason ? "مبلغ پنهان" : rev.amount_rial ? bothUnits(rev.amount_rial) : "دسترسی محدود"} از {from}</p>
      {card.kind === "LABOUR" ? <p className="ruleline ruleline--tight" data-testid="decide-computed">این مبلغ را سامانه از پرداخت واقعی گروه حساب کرده است و کسی آن را وارد نکرده است.{rev.hidden_reason ? ` ${hiddenWhy(rev.hidden_reason)}؛ پس بدون دیدن مبلغ تصمیم می‌گیرید.` : ""}</p> : null}
      {card.kind === "OVERHEAD" ? <OverheadNotice /> : null}
    </>
  );
}

/** REV-1302: said to the one who proposes and to the one who approves; the server cannot check it. */
function OverheadNotice() {
  return <p className="ruleline ruleline--warning ruleline--tight" data-testid="overhead-notice">{OVERHEAD_NOTICE}</p>;
}

const runLabel = (r: LabourRunItem): string => `${formatJalaliDate(r.as_of)} · ${shortId(r.id)}${r.hidden ? " · مبلغ پنهان" : ""}`;

/** The runs of the card's skill group; the newest day first (the server lists them in the order of the ids). */
function RunField({ card, value, onChange }: { card: RateCard; value: string; onChange: (id: string) => void }) {
  const cls = card.resource_class_id ?? "";
  const runs = useAll10([...K10.rates, "runs", cls], "/costing/labour-rate-runs", g10.labourRunPage, { resource_class_id: cls }, cls !== "");
  const group = useClassNames().get(cls);
  const list = [...(runs.data?.items ?? [])].sort((a, b) => b.as_of.localeCompare(a.as_of));
  const run = list.find((r) => r.id === value);
  if (runs.isPending) return <p className="state state--loading" role="status">در حال دریافت محاسبه‌ها…</p>;
  if (runs.isError) return <ActionError10 error={runs.error} kind="read" />;
  if (list.length === 0) return <p className="gatenote" role="status" data-testid="rate-no-run">برای این گروه مهارت هنوز محاسبه‌ای نیست. منابع انسانی باید در صفحه ۳۸ «محاسبه نرخ گروه مهارت» را انجام دهد. {group ? <>گروه: <strong>{group}</strong></> : <>شناسه گروه: <code dir="ltr">{cls}</code></>}</p>;
  return (
    <>
      <Field label="محاسبه منابع انسانی" hint="هر محاسبه برای یک روز و یک گروه مهارت است؛ تعداد افراد و مبلغ آن در این فهرست نیست.">
        {(id, h) => (
          <select id={id} aria-describedby={h} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="rate-run">
            <option value="">— انتخاب —</option>
            {list.map((r) => <option key={r.id} value={r.id}>{runLabel(r)}</option>)}
          </select>
        )}
      </Field>
      <p className="ruleline ruleline--tight" data-testid="rate-computed">مبلغ را سامانه از این محاسبه حساب می‌کند؛ کسی آن را وارد نمی‌کند.{run?.hidden_reason ? ` ${hiddenWhy(run.hidden_reason)}؛ پس شما و مدیر مالی بدون دیدن مبلغ پیشنهاد و تأیید می‌کنید.` : ""}</p>
    </>
  );
}

function ProposeDialog({ card, onClose }: { card: RateCard; onClose: () => void }) {
  const action = useAction10();
  const labour = card.kind === "LABOUR";
  const [amount, setAmount] = useState("");
  const [run, setRun] = useState("");
  const [from, setFrom] = useState<string | null>(() => todayTehranIso());
  const [reason, setReason] = useState("");
  const rate = moneyInput(amount);
  const what = labour ? (UUID.test(run) ? { labour_rate_run_id: run } : null) : rate ? { amount_rial: rate } : null;
  const body = what && from && reason.trim().length >= 3 ? { ...what, effective_from: from, reason: reason.trim() } : null;
  return (
    <Dialog title={`پیشنهاد نرخ تازه — ${card.name_fa}`} onClose={onClose} testId="rate-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10(`/costing/rate-cards/${card.id}/revisions`, g10.rateRevision, body, key), [K10.rates], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        {labour ? <RunField card={card} value={run} onChange={setRun} /> : <Field label={`نرخ (${rateUnit(card.rate_unit, CURRENCY_FA.IRR)})`} hint={rate ? bothUnits(rate) : RIAL_ENTRY}>{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" inputMode="decimal" autoComplete="off" value={amount} aria-invalid={amount !== "" && !rate} onChange={(e) => { setAmount(e.target.value); }} data-testid="rate-amount" />}</Field>}
        {card.kind === "OVERHEAD" ? <OverheadNotice /> : null}
        <JalaliDateField label="اثر از" required value={from} onChange={setFrom} testId="rate-from" />
        <Field label="دلیل و مستند نرخ">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="rate-reason" />}</Field>
        {labour ? <p className="p10hint">در دلیل مبلغ یا نام افراد ننویسید.</p> : null}
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت پیشنهاد" disabled={!body} onClose={onClose} testId="rate-submit" />
      </form>
    </Dialog>
  );
}

function CardDialog({ onClose }: { onClose: () => void }) {
  const action = useAction10();
  const [kind, setKind] = useState<RateKind>("MACHINE");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [cls, setCls] = useState("");
  const okCode = /^[A-Z][A-Z0-9_-]{1,31}$/.test(code);
  const ready = okCode && name.trim() !== "" && (kind === "OVERHEAD" || UUID.test(cls));
  const body = { code, name_fa: name.trim(), kind, ...(kind === "OVERHEAD" ? { overhead_driver: DRIVER } : { resource_class_id: cls }) };
  return (
    <Dialog title="کارت نرخ جدید" onClose={onClose} testId="card-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (ready) void action.run((key) => send10("/costing/rate-cards", g10.rateCard, body, key), [K10.rates], JSON.stringify(body)).then((r) => { if (r) { onClose(); navigate(`/pricing/rates/${r.data.id}`); } }); }}>
        <Field label="نوع نرخ" hint={HOW[kind]}>
          {(id, h) => <select id={id} aria-describedby={h} className="input" value={kind} onChange={(e) => { setKind(e.target.value as RateKind); setCls(""); }} data-testid="card-kind">{(["MACHINE", "LABOUR", "OVERHEAD"] as const).map((k) => <option key={k} value={k}>{RATE_KIND[k]}</option>)}</select>}
        </Field>
        <Field label="کد کارت" hint="حروف بزرگ لاتین، رقم، خط تیره؛ مانند MACHINE-CUT">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" autoComplete="off" value={code} aria-invalid={code !== "" && !okCode} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} data-testid="card-code" />}</Field>
        <Field label="نام">{(id) => <input id={id} className="input" maxLength={128} value={name} onChange={(e) => { setName(e.target.value); }} data-testid="card-name" />}</Field>
        {kind === "OVERHEAD" ? <p className="p10fixed" data-testid="card-driver">مبنای سربار: <strong>دقیقه کار</strong><small className="cell-sub">تصمیم کارفرما؛ مبنای دیگری پذیرفته نمی‌شود و فقط یک کارت سربار هست.</small></p> : (
          <RefField key={kind} label={kind === "MACHINE" ? "گروه ماشین" : "گروه مهارت"} noun="گروه منبع" testId="card-class" value={cls} onChange={setCls} permission={PERM4.opcRead} queryKey={[...K10.ref, "classes", kind]} fetchPage={pickResourceClass(kind === "MACHINE" ? "MACHINE_CLASS" : "SKILL")} searchable={false} or={kind === "LABOUR" ? SKILL_GROUPS : []} />
        )}
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ساخت کارت" disabled={!ready} onClose={onClose} testId="card-submit" />
      </form>
    </Dialog>
  );
}

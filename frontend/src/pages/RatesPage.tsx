// Rate cards and their versions (page 34 family, no mockup of its own: shared layout). A labour rate is never typed
// in (DEC-021 (c): it comes from the real pay of the skill group, and that calculation is closed); an overhead rate
// waits for an approved driver. A machine rate is entered and decided by a second person with MFA.
import { useState } from "react";

import { PERM4 } from "../api/phase04";
import { g10, K10, PERM10, send10, type RateCard, type RateKind, type RateRevision } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { OPEN10, PERIOD_STATUS, RATE_KIND, RATE_UNIT, UUID } from "../lib/labels10";
import { moneyInput, rial } from "../lib/money10";
import { pickResourceClass } from "../lib/pickers10";
import { liveRow, useAll10 } from "../lib/queries10";
import { navigate } from "../lib/router";
import { Section } from "./phase05Shared";
import { ActionError10, DecideCell, DecisionDialog, DeniedPage, FormButtons, Money, P10Tabs, RefField } from "./phase10Shared";

const PAGE = "بازرگانی و مالی · صفحه ۳۴";
const TITLE = "نرخ دستمزد، ماشین و سربار";
const CLOSED_KIND: Record<RateKind, string | null> = {
  MACHINE: null,
  LABOUR: `نرخ دستمزد دستی وارد نمی‌شود؛ از پرداخت واقعی گروه مهارت محاسبه می‌شود و این محاسبه تا تکمیل ${OPEN10.costing.id} بسته است.`,
  OVERHEAD: `هنوز محرک سربار مصوبی نیست (${OPEN10.costing.id})؛ نسخه نرخ پذیرفته نمی‌شود.`,
};

export function RatesPage({ cardId }: { cardId: string | null }) {
  const { can } = useAuth();
  const may = can(PERM10.rateRead);
  const cards = useAll10([...K10.rates, "cards"], "/costing/rate-cards", g10.rateCardPage, {}, may);
  const [creating, setCreating] = useState(false);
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
              help={<p>برای هر گروه نفر یا ماشین یک کارت نرخ هست و هر تغییر، نسخه تازه‌ای با تاریخ شروع است. نرخ تأییدشده ویرایش نمی‌شود. نرخ دستمزد دستی وارد نمی‌شود.</p>}
              owner="مالی"
              sources={[{ label: "نرخ ماشین", detail: "ورود کارشناس بها و تأیید مدیر مالی (MFA)" }, { label: "نرخ دستمزد", detail: "پرداخت واقعی گروه مهارت؛ محاسبه بسته است (DEC-021)" }]}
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
          <DataView query={cards} loading="در حال دریافت کارت‌ها…" errorTitle="کارت‌های نرخ دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز کارت نرخی ثبت نشده است.", hint: "بدون نرخ، بخش‌های دستمزد و ماشین در برآورد «نرخ ثبت نشده» می‌مانند." }}>
            {() => (
              <ul className="ftlist">
                {items.map((c) => (
                  <li key={c.id} data-testid="rate-card">
                    <a href={`#/pricing/rates/${c.id}`} aria-current={c.id === sel?.id ? "page" : undefined}>{c.name_fa}</a>
                    <span className="chip chip--neutral chip--inline">{RATE_KIND[c.kind]}</span>
                    <span className="cell-sub"><bdi dir="ltr">{c.code}</bdi> · {RATE_UNIT[c.rate_unit]}{c.overhead_driver ? ` · ${c.overhead_driver}` : ""}</span>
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
  const q = useAll10([...K10.rates, "revisions", card.id], `/costing/rate-cards/${card.id}/revisions`, g10.rateRevisionPage);
  const [dlg, setDlg] = useState<{ kind: "propose" } | { kind: "decide"; rev: RateRevision } | null>(null);
  const closed = CLOSED_KIND[card.kind];
  const why = closed ?? (can(PERM10.ratePropose) ? null : "پیشنهاد نرخ نقش کارشناس بهای تمام‌شده می‌خواهد (costing.rate.propose).");
  const rows = [...(q.data?.items ?? [])].sort((a, b) => b.revision_no - a.revision_no);
  return (
    <Section title={`نسخه‌های نرخ ${card.name_fa}`} titleId="rates-revs" testId="rate-revisions" extra={why ? <DisabledAction label="پیشنهاد نرخ تازه" reason={why} testId="rate-propose-disabled" /> : <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDlg({ kind: "propose" }); }} data-testid="rate-propose">پیشنهاد نرخ تازه</button>}>
      {closed ? <p className="gatenote" data-testid="rate-closed">{closed}</p> : null}
      <DataView query={q} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌های نرخ دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این کارت هنوز نرخی ندارد." }}>
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="rate-table">
              <thead><tr><th scope="col">نسخه</th><th scope="col">نرخ</th><th scope="col">اثر از / تا</th><th scope="col">وضعیت</th><th scope="col">دلیل</th><th scope="col">اقدام</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} data-testid="rate-row">
                    <td>{toFaDigits(r.revision_no)}</td>
                    <td><Money value={r.amount_rial} />{r.small_group ? <small className="cell-sub">گروه کم‌نفر</small> : null}</td>
                    <td>{formatJalaliDate(r.effective_from)} — {r.effective_to ? formatJalaliDate(r.effective_to) : "ادامه دارد"}</td>
                    <td><StatusChip {...toneLabel(PERIOD_STATUS, r.status)} testId="rate-status" /></td>
                    <td>{r.reason}</td>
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
        <DecisionDialog title={`تصمیم نرخ نسخه ${toFaDigits(dlg.rev.revision_no)}`} summary={<p>{card.name_fa} · {dlg.rev.amount_rial ? rial(dlg.rev.amount_rial) : "دسترسی محدود"} از {formatJalaliDate(dlg.rev.effective_from)}</p>} send={(body, key) => send10(`/costing/rate-revisions/${dlg.rev.id}/decide`, g10.rateRevision, body, key, liveRow(rows, dlg.rev).row_version)} invalidate={[K10.rates]} onClose={() => { setDlg(null); }} />
      ) : null}
    </Section>
  );
}

function ProposeDialog({ card, onClose }: { card: RateCard; onClose: () => void }) {
  const action = useAction10();
  const [amount, setAmount] = useState("");
  const [from, setFrom] = useState<string | null>(() => todayTehranIso());
  const [reason, setReason] = useState("");
  const rate = moneyInput(amount);
  const body = rate && from && reason.trim().length >= 3 ? { amount_rial: rate, effective_from: from, reason: reason.trim() } : null;
  return (
    <Dialog title={`پیشنهاد نرخ تازه — ${card.name_fa}`} onClose={onClose} testId="rate-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10(`/costing/rate-cards/${card.id}/revisions`, g10.rateRevision, body, key), [K10.rates], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <Field label={`نرخ (${RATE_UNIT[card.rate_unit] ?? "ریال"})`} hint={rate ? rial(rate) : "عدد به ریال؛ تومان وارد نکنید."}>{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" inputMode="decimal" autoComplete="off" value={amount} aria-invalid={amount !== "" && !rate} onChange={(e) => { setAmount(e.target.value); }} data-testid="rate-amount" />}</Field>
        <JalaliDateField label="اثر از" required value={from} onChange={setFrom} testId="rate-from" />
        <Field label="دلیل و مستند نرخ">{(id) => <textarea id={id} className="input" rows={3} maxLength={2000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="rate-reason" />}</Field>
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
  const [driver, setDriver] = useState("");
  const okCode = /^[A-Z][A-Z0-9_-]{1,31}$/.test(code);
  const ready = okCode && name.trim() !== "" && (kind === "OVERHEAD" ? driver.trim() !== "" : UUID.test(cls));
  const body = { code, name_fa: name.trim(), kind, ...(kind === "OVERHEAD" ? { overhead_driver: driver.trim() } : { resource_class_id: cls }) };
  return (
    <Dialog title="کارت نرخ جدید" onClose={onClose} testId="card-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (ready) void action.run((key) => send10("/costing/rate-cards", g10.rateCard, body, key), [K10.rates], JSON.stringify(body)).then((r) => { if (r) { onClose(); navigate(`/pricing/rates/${r.data.id}`); } }); }}>
        <Field label="نوع نرخ" {...(CLOSED_KIND[kind] ? { hint: CLOSED_KIND[kind] } : {})}>
          {(id, h) => <select id={id} aria-describedby={h} className="input" value={kind} onChange={(e) => { setKind(e.target.value as RateKind); setCls(""); }} data-testid="card-kind">{(["MACHINE", "LABOUR", "OVERHEAD"] as const).map((k) => <option key={k} value={k}>{RATE_KIND[k]}</option>)}</select>}
        </Field>
        <Field label="کد کارت" hint="حروف بزرگ لاتین، رقم، خط تیره؛ مانند MACHINE-CUT">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" autoComplete="off" value={code} aria-invalid={code !== "" && !okCode} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} data-testid="card-code" />}</Field>
        <Field label="نام">{(id) => <input id={id} className="input" maxLength={128} value={name} onChange={(e) => { setName(e.target.value); }} data-testid="card-name" />}</Field>
        {kind === "OVERHEAD" ? <Field label="محرک سربار">{(id) => <input id={id} className="input" maxLength={128} value={driver} onChange={(e) => { setDriver(e.target.value); }} data-testid="card-driver" />}</Field> : (
          <RefField key={kind} label={kind === "MACHINE" ? "گروه ماشین" : "گروه مهارت"} noun="گروه منبع" testId="card-class" value={cls} onChange={setCls} permission={PERM4.opcRead} queryKey={[...K10.ref, "classes", kind]} fetchPage={pickResourceClass(kind === "MACHINE" ? "MACHINE_CLASS" : "SKILL")} searchable={false} />
        )}
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ساخت کارت" disabled={!ready} onClose={onClose} testId="card-submit" />
      </form>
    </Dialog>
  );
}

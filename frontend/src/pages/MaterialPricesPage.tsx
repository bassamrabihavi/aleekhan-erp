// Material prices (page 34 family, no mockup of its own: shared layout): what supply enters with its basis and dates
// and a second person approves. Only an approved price that is valid on the day of the estimate is used.
import { useState } from "react";

import { PERM4 } from "../api/phase04";
import { g10, K10, PERM10, send10, type MaterialPrice, type PriceBasis } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, JalaliDateField, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { bothUnits, RIAL_ENTRY } from "../lib/currency10";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { PERIOD_STATUS, PRICE_BASIS, UUID } from "../lib/labels10";
import { moneyInput } from "../lib/money10";
import { pickMaterial, pickUom } from "../lib/pickers10";
import { liveRow, useAll10, useMaterialNames } from "../lib/queries10";
import { Section, ToggleBar } from "./phase05Shared";
import { ActionError10, CurrencyField, DecideCell, DecisionDialog, DeniedPage, FormButtons, Money, P10Tabs, RefField } from "./phase10Shared";

const PAGE = "بازرگانی و مالی · صفحه ۳۴";
const TITLE = "قیمت مواد";
type Filter = "all" | "open" | "valid";

export function MaterialPricesPage() {
  const { can, me } = useAuth();
  const may = can(PERM10.priceRead);
  const q = useAll10([...K10.prices, "list"], "/costing/material-prices", g10.materialPricePage, {}, may);
  const names = useMaterialNames();
  const [filter, setFilter] = useState<Filter>("all");
  const [material, setMaterial] = useState("");
  const [dlg, setDlg] = useState<{ kind: "propose" } | { kind: "decide"; price: MaterialPrice } | null>(null);
  if (!may) return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به قیمت مواد برای نقش شما تعریف نشده است (costing.material_price.read)." testId="page-prices" />;
  const today = todayTehranIso();
  const label = (id: string) => names.get(id);
  const all = q.data?.items ?? [];
  const known = [...new Set(all.map((p) => p.material_id))].map((id) => ({ id, label: label(id) ?? `ماده ${shortId(id)}` }));
  const usable = (p: MaterialPrice) => p.status === "APPROVED" && p.effective_from <= today && (p.effective_to === null || p.effective_to >= today) && (p.valid_until === null || p.valid_until >= today);
  const rows = all
    .filter((p) => (filter === "open" ? p.status === "PROPOSED" : filter === "valid" ? usable(p) : true) && (material === "" || p.material_id === material))
    .sort((a, b) => b.effective_from.localeCompare(a.effective_from) || a.material_id.localeCompare(b.material_id));
  return (
    <div className="page p5page" data-testid="page-prices">
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="قیمت هر ماده با مبنا، واحد و تاریخ؛ برآورد فقط قیمت تأییدشده و معتبر را به کار می‌برد."
        actions={
          <>
            <PageInfoButtons help={<p>تأمین قیمت را با مبنای آن ثبت می‌کند و مدیر تأمین تأیید می‌کند. قیمت منقضی در برآورد «قیمت ماده منقضی» نشان داده می‌شود و جایگزین حدسی ندارد.</p>} owner="تأمین" sources={[{ label: "قیمت", detail: "ورود کارشناس تأمین؛ تأیید مدیر تأمین (MFA)" }, { label: "ماده و واحد", detail: "بانک مواد مهندسی" }]} />
            {can(PERM10.pricePropose) ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setDlg({ kind: "propose" }); }} data-testid="price-new">ثبت قیمت تازه</button> : <DisabledAction primary label="ثبت قیمت تازه" reason="ثبت قیمت نقش کارشناس تأمین می‌خواهد (costing.material_price.propose)." />}
          </>
        }
      />
      <P10Tabs group="pricing" current="prices" />
      <Section title="نسخه‌های قیمت" titleId="prices-title" testId="prices" extra={<ToggleBar value={filter} options={[{ id: "all", label: "همه" }, { id: "open", label: "منتظر تأیید" }, { id: "valid", label: "قابل استفاده امروز" }]} onChange={setFilter} label="فیلتر قیمت" />}>
        <div className="formgrid formgrid--two">
          <Field label="ماده">{(id) => <select id={id} className="input" value={material} onChange={(e) => { setMaterial(e.target.value); }} data-testid="price-material-filter"><option value="">همه مواد این فهرست</option>{known.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}</select>}</Field>
          <CurrencyField testId="prices-currency" />
        </div>
        <DataView query={q} loading="در حال دریافت قیمت‌ها…" errorTitle="قیمت‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز قیمتی ثبت نشده است.", hint: "بدون قیمت، بخش مواد اولیه در برآورد «قیمت ماده ثبت نشده» می‌ماند." }}>
          {() => (
            <TableWrap>
              <table className="table table--plain" data-testid="price-table">
                <thead><tr><th scope="col">ماده</th><th scope="col">قیمت</th><th scope="col">واحد</th><th scope="col">مبنا</th><th scope="col">اثر از / تا</th><th scope="col">اعتبار تا</th><th scope="col">وضعیت</th><th scope="col">اقدام</th></tr></thead>
                <tbody>
                  {rows.length === 0 ? <tr><td colSpan={8} className="table__empty">قیمتی با این فیلتر نیست.</td></tr> : null}
                  {rows.map((p) => (
                    <tr key={p.id} data-testid="price-row">
                      <td>{label(p.material_id) ?? <code dir="ltr" title={p.material_id}>{shortId(p.material_id)}</code>}</td>
                      <td><Money value={p.amount_rial} /></td>
                      <td><bdi dir="ltr">{p.uom_id}</bdi></td>
                      <td>{PRICE_BASIS[p.basis]}<small className="cell-sub">{p.reason}</small></td>
                      <td>{formatJalaliDate(p.effective_from)} — {p.effective_to ? formatJalaliDate(p.effective_to) : "ادامه دارد"}</td>
                      <td>{p.valid_until ? <>{formatJalaliDate(p.valid_until)}{p.valid_until < today ? <span className="chip chip--danger chip--inline">منقضی</span> : null}</> : "بدون پایان"}</td>
                      <td><StatusChip {...toneLabel(PERIOD_STATUS, p.status)} testId="price-status" /></td>
                      <td><DecideCell open={p.status === "PROPOSED"} may={can(PERM10.priceApprove)} own={p.proposed_by === me?.user.user_id} who="مدیر تأمین" by={p.decided_by} onDecide={() => { setDlg({ kind: "decide", price: p }); }} testId="price-decide" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </DataView>
        {rows.length > 0 ? <p className="p10hint">{toFaDigits(rows.length)} نسخه</p> : null}
      </Section>
      {dlg?.kind === "propose" ? <PriceDialog known={known} units={[...new Set(all.map((p) => p.uom_id))]} onClose={() => { setDlg(null); }} /> : null}
      {dlg?.kind === "decide" ? (
        <DecisionDialog title="تصمیم قیمت ماده" summary={<p>{label(dlg.price.material_id) ?? shortId(dlg.price.material_id)} · {bothUnits(dlg.price.amount_rial)} برای هر <bdi dir="ltr">{dlg.price.uom_id}</bdi> · {PRICE_BASIS[dlg.price.basis]} · از {formatJalaliDate(dlg.price.effective_from)}<br />دلیل: {dlg.price.reason}</p>} send={(body, key) => send10(`/costing/material-prices/${dlg.price.id}/decide`, g10.materialPrice, body, key, liveRow(all, dlg.price).row_version)} invalidate={[K10.prices, K10.estimates]} onClose={() => { setDlg(null); }} />
      ) : null}
    </div>
  );
}

function PriceDialog({ known, units, onClose }: { known: { id: string; label: string }[]; units: string[]; onClose: () => void }) {
  const action = useAction10();
  const [material, setMaterial] = useState("");
  const [uom, setUom] = useState("");
  const [basis, setBasis] = useState<PriceBasis>("SUPPLIER_QUOTATION");
  const [amount, setAmount] = useState("");
  const [from, setFrom] = useState<string | null>(() => todayTehranIso());
  const [until, setUntil] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const price = moneyInput(amount);
  const uomCode = /^[A-Z][A-Z0-9_]{0,15}$/;
  const body = UUID.test(material) && uomCode.test(uom) && price && from && reason.trim().length >= 3 ? { material_id: material, uom_id: uom, basis, amount_rial: price, effective_from: from, reason: reason.trim(), ...(until ? { valid_until: until } : {}) } : null;
  return (
    <Dialog title="ثبت قیمت تازه ماده" onClose={onClose} testId="price-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10("/costing/material-prices", g10.materialPrice, body, key), [K10.prices], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <RefField label="ماده" noun="ماده" testId="price-material" value={material} onChange={setMaterial} permission={PERM4.materialRead} queryKey={[...K10.ref, "material"]} fetchPage={pickMaterial} known={known} />
        <RefField label="واحد" noun="واحد" testId="price-uom" value={uom} onChange={setUom} permission={PERM4.materialRead} queryKey={[...K10.ref, "uom"]} fetchPage={pickUom} searchable={false} known={units.map((u) => ({ id: u, label: u }))} pattern={uomCode} patternHint="کد واحد را وارد کنید؛ مانند PIECE." />
        <Field label="مبنای قیمت">{(id) => <select id={id} className="input" value={basis} onChange={(e) => { setBasis(e.target.value as PriceBasis); }} data-testid="price-basis">{(Object.keys(PRICE_BASIS) as PriceBasis[]).map((b) => <option key={b} value={b}>{PRICE_BASIS[b]}</option>)}</select>}</Field>
        <Field label="قیمت هر واحد (ریال)" hint={price ? bothUnits(price) : RIAL_ENTRY}>{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" inputMode="decimal" autoComplete="off" value={amount} aria-invalid={amount !== "" && !price} onChange={(e) => { setAmount(e.target.value); }} data-testid="price-amount" />}</Field>
        <JalaliDateField label="اثر از" required value={from} onChange={setFrom} testId="price-from" />
        <JalaliDateField label="آخرین روز اعتبار (اختیاری)" value={until} onChange={setUntil} testId="price-until" />
        <Field label="دلیل و مستند قیمت">{(id) => <textarea id={id} className="input" rows={2} maxLength={2000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="price-reason" />}</Field>
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت پیشنهاد قیمت" disabled={!body} onClose={onClose} testId="price-submit" />
      </form>
    </Dialog>
  );
}

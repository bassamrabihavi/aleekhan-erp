// Page 49 «موجودی، شمارش دوره‌ای و مرجوعی مواد» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.7): the operational lots
// with their place, quality and grade beside the Rahkaran snapshot banner (WH-01; Rahkaran stays the official stock,
// read only), the cycle counts (start, count lines, submit, approve / reject by another person with MFA) and the
// remnant lots. Returns and receipts sit behind permissions that matrix v6.0 grants to nobody (WITHHELD): shown
// disabled with the reason. Free stock is the DEC-015 (a) figure (PROVISIONAL, DEC-068 default); a quarantined or held
// lot is never free.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, get6, K6, PERM6, send6, type CycleCount, type MaterialLot } from "../api/phase06";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { COUNT_KIND, countOf, COUNT_STATUS, FRESHNESS, LEDGER_KIND, LOCATION_KIND, LOT_KIND, LOT_STATUS, qty } from "../lib/labels06";
import { fetchAllOptions } from "../lib/paging";
import { locationCode, materialOf, useAllPages, useLocations, useMaterials, usePaging, useSnapshotBanner } from "../lib/queries06";
import { useAction } from "../lib/useAction";
import { Section, ToggleBar } from "./phase05Shared";
import { MaterialRef, P6Pager, P6Tabs, SnapshotFreshness, WithheldAction } from "./phase06Shared";

type Filter = "all" | "released" | "hold" | "expiry";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "همه" },
  { id: "released", label: "مجاز" },
  { id: "hold", label: "Hold" },
  { id: "expiry", label: "نزدیک انقضا" },
];

export function StockPage() {
  const { can } = useAuth();
  if (!can(PERM6.stockRead)) {
    return (
      <div className="page" data-testid="page-stock">
        <PageHead page="مواد و انبار · صفحه ۴۹" title="موجودی، شمارش دوره‌ای و مرجوعی مواد" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p6fit p6fit--p49" data-testid="page-stock">
      <StockWorkspace />
    </div>
  );
}

function useCount(path: string, query: Record<string, string>, enabled: boolean) {
  return useQuery({
    queryKey: [...K6.stock, "count", path, query],
    enabled,
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get6(path, (v: unknown): v is { items: unknown[]; page: { page_size: number; next_cursor: string | null } } => typeof v === "object" && v !== null && Array.isArray((v as { items?: unknown }).items), { ...query, ...p }, signal)).data, 20)).items.length,
  });
}

function StockWorkspace() {
  const { can } = useAuth();
  const [filter, setFilter] = useState<Filter>("all");
  const [lotOpen, setLotOpen] = useState<MaterialLot | null>(null);
  const [countOpen, setCountOpen] = useState<string | null>(null);
  const [newCount, setNewCount] = useState(false);
  const banner = useSnapshotBanner();
  const reserved = useCount("/warehouse/reservations", { state: "RESERVED" }, can(PERM6.reservationRead));
  const quarantine = useCount("/warehouse/lots", { quality_status: "QUARANTINE" }, true);
  const openCounts = useCount("/warehouse/cycle-counts", { status: "OPEN" }, true);
  const status = filter === "released" ? "RELEASED" : filter === "hold" ? "ON_HOLD" : undefined;
  // REV-0651: every table is cursor-paged (P6Pager); the KPIs count whole lists (useCount: all pages)
  const lotPaging = usePaging({ filter });
  const countPaging = usePaging("counts");
  const remPaging = usePaging("remnants");
  const lots = useQuery({
    queryKey: [...K6.stock, "lots", filter, lotPaging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/lots", g6.lotPage, { quality_status: status, cursor: lotPaging.cursor, page_size: 50 }, signal)).data,
  });
  const counts = useQuery({
    queryKey: [...K6.stock, "counts", countPaging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/cycle-counts", g6.countPage, { cursor: countPaging.cursor, page_size: 20 }, signal)).data,
  });
  const remnants = useQuery({
    queryKey: [...K6.stock, "remnants", remPaging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/lots", g6.lotPage, { lot_kind: "REMNANT", cursor: remPaging.cursor, page_size: 20 }, signal)).data,
  });
  const locs = useLocations();
  const mats = useMaterials();
  const b = banner.data?.banner;
  const shownLots = (lots.data?.items ?? [])
    .filter((l) => (filter === "hold" ? l.quality_status === "ON_HOLD" || l.quality_status === "QUARANTINE" : true))
    .filter((l) => (filter === "expiry" ? l.expiry_date !== null : true))
    .sort((a, c) => (filter === "expiry" ? (a.expiry_date ?? "").localeCompare(c.expiry_date ?? "") : 0));
  const mayCount = can(PERM6.countManage);
  return (
    <>
      <PageHead
        page="مواد و انبار · صفحه ۴۹"
        title="موجودی، شمارش دوره‌ای و مرجوعی مواد"
        lead="مکان، Lot، رزرو، قرنطینه و شمارش؛ موجودی رسمی همان Snapshot راهکاران است."
        actions={
          <>
            <PageInfoButtons
              help={<p>این صفحه موجودی عملیاتی هر Lot را با مکان، کیفیت و گرید نشان می‌دهد. موجودی رسمی راهکاران فقط خوانده می‌شود و تاریخ و تازگی آن بالای جدول است. موجودی آزاد فقط از Lot مجاز منهای رزرو است (DEC-015، موقت). اختلاف شمارش فقط پس از تأیید نفر دوم به اصلاح تبدیل می‌شود.</p>}
              owner="مواد و انبار · انبار عملیاتی"
              sources={[
                { label: "موجودی رسمی", detail: "Snapshot راهکاران (فقط خواندنی، با تاریخ و تازگی)" },
                { label: "موجودی عملیاتی", detail: "دفتر موجودی (Ledger)، Lot، مکان، رزرو و توقف کیفی همین سامانه" },
                { label: "شمارش", detail: "CycleCount با تأیید نفر دوم (MFA)" },
              ]}
            />
            {mayCount ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setNewCount(true); }} data-testid="count-new">ایجاد دستور شمارش</button>
            ) : (
              <DisabledAction primary label="ایجاد دستور شمارش" reason="شروع شمارش نقش کارشناس یا مدیر انبار مواد می‌خواهد." testId="count-new-disabled" />
            )}
          </>
        }
      />
      <P6Tabs current="stock" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های موجودی">
        <Kpi
          label="موجودی راهکاران"
          value={b ? toneLabel(FRESHNESS, b.freshness).label : can(PERM6.snapshotRead) ? (banner.isPending ? "…" : "—") : "—"}
          note={b?.as_of ? `Snapshot ${formatJalaliDateTime(b.as_of)}` : "Snapshot ثبت‌شده‌ای نیست"}
          tone={b?.freshness === "STALE" ? "critical" : undefined}
          testId="kpi-snapshot"
        />
        <Kpi label="رزروهای باز" value={can(PERM6.reservationRead) ? countOf(reserved.data, reserved.isPending) : "—"} note="موجودی آزاد جدا از رزرو" testId="kpi-reserved" />
        <Kpi label="مواد در قرنطینه" value={quarantine.data !== undefined ? `${toFaDigits(quarantine.data)} Lot` : countOf(null, quarantine.isPending)} note="خارج از موجودی آزاد" tone={quarantine.data ? "critical" : undefined} testId="kpi-quarantine" />
        <Kpi label="دستور شمارش باز" value={countOf(openCounts.data, openCounts.isPending)} note="در دست اقدام" testId="kpi-counts" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Section
          fid="stock"
          title="موجودی فیزیکی با مکان و کیفیت"
          titleId="p49-stock"
          testId="stock-panel"
          extra={<ToggleBar value={filter} options={FILTERS} onChange={setFilter} label="فیلتر وضعیت" testId="stock-filter" />}
        >
          <SnapshotFreshness compact />
          <DataView query={lots} loading="در حال دریافت موجودی…" errorTitle="موجودی دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "Lotی با این فیلتر ثبت نشده است." }}>
            {() => (
              <TableWrap>
                <table className="table table--plain" data-testid="stock-table">
                  <thead><tr><th scope="col">کد ماده</th><th scope="col">شرح استاندارد</th><th scope="col">Roll / Lot</th><th scope="col">مقدار</th><th scope="col">گرید</th><th scope="col">مکان</th><th scope="col">وضعیت</th></tr></thead>
                  <tbody>
                    {shownLots.length === 0 ? <tr><td colSpan={7} className="table__empty">Lotی با این فیلتر نیست.</td></tr> : null}
                    {shownLots.map((l) => (
                      <tr key={l.material_lot_id} data-testid="lot-row">
                        <td><MaterialRef id={l.material_id} /></td>
                        <td>{materialOf(mats.data?.items, l.material_id)?.canonical_name_fa ?? "—"}</td>
                        <td>
                          <button type="button" className="linkbtn" onClick={() => { setLotOpen(l); }} data-testid="lot-open">
                            {LOT_KIND[l.lot_kind] ?? l.lot_kind} <bdi dir="ltr">{l.lot_no}</bdi>
                          </button>
                        </td>
                        <td>{qty(l.on_hand_qty, l.uom)}</td>
                        <td>{l.grade_text ?? "بدون گرید"}</td>
                        <td>{l.balances.length === 0 ? "—" : l.balances.map((x) => locationCode(locs.data?.items, x.location_id)).join("، ")}</td>
                        <td><StatusChip {...toneLabel(LOT_STATUS, l.quality_status)} />{l.expiry_date ? <small className="cell-sub">انقضا {formatJalaliDate(l.expiry_date)}</small> : null}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          <P6Pager paging={lotPaging} next={lots.data?.page.next_cursor} />
          <p className="alert6" role="note">موجودی آزاد فقط از Lot «مجاز» منهای رزرو است (DEC-015، موقت)؛ Lot قرنطینه یا Hold هرگز آزاد نیست و موجودی A برای سفارش A+ تخصیص نمی‌یابد (DEC-096 تصویب نشده).</p>
        </Section>
        <Section fid="counts" title="شمارش، بازگشت و Remnant چرم" titleId="p49-counts" testId="counts-panel">
          <DataView query={counts} loading="در حال دریافت شمارش‌ها…" errorTitle="شمارش‌ها دریافت نشد">
            {(d) => (
              <TableWrap>
                <table className="table table--plain" data-testid="counts-table">
                  <thead><tr><th scope="col">کد عملیات</th><th scope="col">نوع</th><th scope="col">ماده</th><th scope="col">وضعیت</th></tr></thead>
                  <tbody>
                    {d.items.length === 0 && (remnants.data?.items.length ?? 0) === 0 ? <tr><td colSpan={4} className="table__empty">شمارش یا Remnant ثبت نشده است.</td></tr> : null}
                    {d.items.map((c) => (
                      <tr key={c.cycle_count_id} data-testid="count-row">
                        <td><button type="button" className="linkbtn" onClick={() => { setCountOpen(c.cycle_count_id); }} data-testid="count-open"><bdi dir="ltr">{c.count_no}</bdi></button></td>
                        <td>{COUNT_KIND[c.kind] ?? c.kind}</td>
                        <td>{c.scope_material_ids.length > 0 ? `${toFaDigits(c.scope_material_ids.length)} ماده` : c.scope_location_id ? `مکان ${locationCode(locs.data?.items, c.scope_location_id)}` : "همه"}</td>
                        <td><StatusChip {...toneLabel(COUNT_STATUS, c.status)} /></td>
                      </tr>
                    ))}
                    {(remnants.data?.items ?? []).map((l) => (
                      <tr key={l.material_lot_id} data-testid="remnant-row">
                        <td><bdi dir="ltr">{l.lot_no}</bdi></td>
                        <td>باقی‌مانده طاقه</td>
                        <td><MaterialRef id={l.material_id} /></td>
                        <td>{l.usable_qty === null ? <span className="chip chip--warning chip--inline">نیاز به تعیین سطح مفید</span> : `مفید ${qty(l.usable_qty, l.uom)}`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          <P6Pager paging={countPaging} next={counts.data?.page.next_cursor} label="شمارش‌ها" />
          <P6Pager paging={remPaging} next={remnants.data?.page.next_cursor} label="Remnantها" />
          <div className="actions6">
            <WithheldAction label="ثبت بازگشت مواد" perm={PERM6.issuePost} testId="return-withheld" />
          </div>
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>محاسبه مانده چرم</strong><p>Nominal و سطح مفید هر Remnant جدا ثبت می‌شوند (DEC-105 پرسیده نشده).</p></li>
            <li className="bullet"><strong>انقضا و FEFO</strong><p>فقط ترتیب پیشنهادی: نزدیک‌ترین انقضا اول؛ آستانه «نزدیک» تصویب نشده است.</p></li>
            <li className="bullet"><strong>Cycle Count</strong><p>اختلاف فقط پس از تأیید نفر دوم (نه شمارنده) به اصلاح تبدیل می‌شود.</p></li>
          </ul>
        </Section>
      </div>
      <Section fid="flow" title="گردش رزرو و مکان انبار" titleId="p49-flow" testId="stock-flow">
        <ol className="steps5 steps5--flow" aria-label="گردش رزرو و مکان انبار">
          {["موجود آزاد", "رزرو", "جداسازی", "تحویل", "مصرف/برگشت"].map((s) => (
            <li key={s} className="step5 step5--on" data-fid-item>{s}</li>
          ))}
        </ol>
        <p className="ruleline ruleline--tight">Warehouse → Zone → Rack → Bin جدا از وضعیت کیفی نگهداری می‌شود؛ «مکان فیزیکی» وضعیت موجودی نیست.</p>
      </Section>
      {lotOpen ? <LotDialog lot={lotOpen} onClose={() => { setLotOpen(null); }} /> : null}
      {countOpen ? <CountDialog id={countOpen} onClose={() => { setCountOpen(null); }} /> : null}
      {newCount ? <NewCountDialog onClose={() => { setNewCount(false); }} onDone={(id) => { setNewCount(false); setCountOpen(id); }} /> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------------ lot detail
function LotDialog({ lot, onClose }: { lot: MaterialLot; onClose: () => void }) {
  const { can } = useAuth();
  const locs = useLocations();
  const [move, setMove] = useState(false);
  const ledgerPaging = usePaging(lot.material_lot_id);
  const ledger = useQuery({
    queryKey: [...K6.stock, "ledger", lot.material_lot_id, ledgerPaging.cursor],
    queryFn: async ({ signal }) => (await get6(`/warehouse/lots/${lot.material_lot_id}/ledger`, g6.entryPage, { cursor: ledgerPaging.cursor, page_size: 20 }, signal)).data,
  });
  const avail = useQuery({
    queryKey: [...K6.stock, "availability", lot.material_id],
    queryFn: async ({ signal }) => (await get6("/warehouse/availability", g6.availability, { material_id: lot.material_id }, signal)).data,
  });
  return (
    <Dialog title={`Lot ${lot.lot_no}`} onClose={onClose} testId="lot-dialog">
      <dl className="meta meta--rows">
        <div><dt>ماده</dt><dd><MaterialRef id={lot.material_id} withName /></dd></div>
        <div><dt>نوع</dt><dd>{LOT_KIND[lot.lot_kind] ?? lot.lot_kind}</dd></div>
        <div><dt>کیفیت</dt><dd><StatusChip {...toneLabel(LOT_STATUS, lot.quality_status)} /></dd></div>
        <div><dt>موجود / رزرو</dt><dd>{qty(lot.on_hand_qty, lot.uom)} / {qty(lot.reserved_qty, lot.uom)}</dd></div>
        <div><dt>آزاد (DEC-015 موقت)</dt><dd data-testid="lot-available">{lot.available_qty === null ? "نامشخص — قاعده DEC-015 بسته است" : qty(lot.available_qty, lot.uom)}</dd></div>
        <div><dt>Nominal / مفید</dt><dd>{qty(lot.nominal_qty, lot.uom)} / {qty(lot.usable_qty, lot.uom)}</dd></div>
      </dl>
      <h3 className="dialog__sub">موجودی در دسترس هر مکان</h3>
      <DataView query={avail} loading="در حال دریافت…" errorTitle="موجودی در دسترس دریافت نشد">
        {(a) => (
          <ul className="plain-list" data-testid="lot-availability">
            {a.balances.filter((x) => x.lot_id === lot.material_lot_id).map((x) => (
              <li key={x.location_id}>{locationCode(locs.data?.items, x.location_id)}: موجود {qty(x.on_hand_qty, x.uom)} · رزرو {qty(x.reserved_qty, x.uom)} · آزاد {qty(x.free_qty, x.uom)}</li>
            ))}
          </ul>
        )}
      </DataView>
      <h3 className="dialog__sub">دفتر موجودی (آخرین ردیف‌ها)</h3>
      <DataView query={ledger} loading="در حال دریافت دفتر…" errorTitle="دفتر موجودی دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "ردیفی در دفتر نیست." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain" data-testid="lot-ledger">
              <thead><tr><th scope="col">نوع</th><th scope="col">مقدار</th><th scope="col">از / به</th><th scope="col">زمان</th></tr></thead>
              <tbody>
                {d.items.map((e) => (
                  <tr key={e.entry_id}>
                    <td>{LEDGER_KIND[e.kind] ?? e.kind}</td>
                    <td>{qty(e.qty, e.uom)}</td>
                    <td>{locationCode(locs.data?.items, e.from_location_id)} → {locationCode(locs.data?.items, e.to_location_id)}</td>
                    <td>{formatJalaliDateTime(e.occurred_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <P6Pager paging={ledgerPaging} next={ledger.data?.page.next_cursor} label="دفتر موجودی" />
      <div className="form__actions">
        {can(PERM6.stockMove) && lot.balances.length > 0 ? <button type="button" className="btn btn--outline" onClick={() => { setMove(true); }} data-testid="lot-move">جابه‌جایی</button> : null}
        <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
      </div>
      {move ? <MoveDialog lot={lot} onClose={() => { setMove(false); }} /> : null}
    </Dialog>
  );
}

function MoveDialog({ lot, onClose }: { lot: MaterialLot; onClose: () => void }) {
  const act = useAction();
  const locs = useLocations();
  const [from, setFrom] = useState(lot.balances[0]?.location_id ?? "");
  const [to, setTo] = useState("");
  const [q, setQ] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Dialog title="جابه‌جایی موجودی" onClose={onClose} testId="move-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6("/warehouse/moves", g6.posting, { material_lot_id: lot.material_lot_id, qty: q.trim(), uom: lot.uom, from_location_id: from, to_location_id: to, reason: reason.trim() }, key), [K6.stock]).then((r) => { if (r) onClose(); });
        }}
      >
        <Field label="از مکان">{(id) => <select id={id} className="input" value={from} onChange={(e) => { setFrom(e.target.value); }}>{lot.balances.map((x) => <option key={x.location_id} value={x.location_id}>{locationCode(locs.data?.items, x.location_id)}</option>)}</select>}</Field>
        <Field label="به مکان">{(id) => <select id={id} className="input" value={to} onChange={(e) => { setTo(e.target.value); }} data-testid="move-to"><option value="">— انتخاب —</option>{(locs.data?.items ?? []).filter((l) => l.status === "ACTIVE" && l.warehouse_location_id !== from).map((l) => <option key={l.warehouse_location_id} value={l.warehouse_location_id}>{l.code} · {LOCATION_KIND[l.kind] ?? l.kind}</option>)}</select>}</Field>
        <Field label={`مقدار (${lot.uom})`}>{(id) => <input id={id} className="input" inputMode="decimal" value={q} onChange={(e) => { setQ(e.target.value); }} data-testid="move-qty" />}</Field>
        <Field label="دلیل (در ممیزی ثبت می‌شود)">{(id) => <input id={id} className="input" value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="move-reason" />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || !to || !q.trim() || reason.trim().length < 3} data-testid="move-submit">ثبت جابه‌جایی</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------------ counts
function NewCountDialog({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const act = useAction();
  const locs = useLocations();
  const [kind, setKind] = useState<"CYCLE" | "AD_HOC" | "OPENING">("CYCLE");
  const [loc, setLoc] = useState("");
  const [blind, setBlind] = useState(true);
  const [note, setNote] = useState("");
  return (
    <Dialog title="ایجاد دستور شمارش" onClose={onClose} testId="count-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6("/warehouse/cycle-counts", g6.count, { kind, scope_location_id: loc || null, scope_material_ids: [], blind, note: note.trim() }, key), [K6.stock]).then((r) => { if (r) onDone(r.data.cycle_count_id); });
        }}
      >
        <Field label="نوع شمارش">{(id) => <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value as typeof kind); }} data-testid="count-kind"><option value="CYCLE">Cycle Count</option><option value="AD_HOC">شمارش موردی</option><option value="OPENING">شمارش افتتاحیه</option></select>}</Field>
        <Field label="محدوده مکان (اختیاری)">{(id) => <select id={id} className="input" value={loc} onChange={(e) => { setLoc(e.target.value); }} data-testid="count-location"><option value="">همه مکان‌ها</option>{(locs.data?.items ?? []).filter((l) => l.status === "ACTIVE").map((l) => <option key={l.warehouse_location_id} value={l.warehouse_location_id}>{l.code} · {LOCATION_KIND[l.kind] ?? l.kind}</option>)}</select>}</Field>
        <label className="check"><input type="checkbox" checked={blind} onChange={(e) => { setBlind(e.target.checked); }} /> شمارش کور (مقدار مورد انتظار برای شمارنده پنهان است)</label>
        <Field label="یادداشت">{(id) => <input id={id} className="input" value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending} data-testid="count-create">ایجاد</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function CountDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const { can, me } = useAuth();
  const act = useAction();
  const [reject, setReject] = useState(false);
  const one = useQuery({
    queryKey: [...K6.stock, "count", id],
    queryFn: ({ signal }) => get6(`/warehouse/cycle-counts/${id}`, g6.count, undefined, signal),
  });
  const c: CycleCount | undefined = one.data?.data;
  const version = one.data?.version ?? c?.row_version ?? null;
  const base = `/warehouse/cycle-counts/${id}`;
  const counted = c?.lines.some((l) => l.counted_by === me?.user.user_id) ?? false;
  const approveWhy = !can(PERM6.countApprove)
    ? "تأیید شمارش نقش مدیر انبار مواد یا مالک می‌خواهد."
    : counted
      ? "شما در این شمارش ردیف ثبت کرده‌اید؛ تأیید با نفر دوم است (نه شمارنده)."
      : null;
  return (
    <Dialog title={c ? `شمارش ${c.count_no}` : "شمارش"} onClose={onClose} testId="count-dialog">
      <DataView query={one} loading="در حال دریافت شمارش…" errorTitle="شمارش دریافت نشد">
        {() =>
          c ? (
            <>
              <p className="lead">
                {COUNT_KIND[c.kind] ?? c.kind} · <StatusChip {...toneLabel(COUNT_STATUS, c.status)} testId="count-status" /> {c.blind ? "· کور" : ""}
              </p>
              <TableWrap>
                <table className="table table--plain" data-testid="count-lines">
                  <thead><tr><th scope="col">ماده</th><th scope="col">مکان</th><th scope="col">شمرده</th><th scope="col">مورد انتظار</th><th scope="col">اختلاف</th><th scope="col">شمارنده</th></tr></thead>
                  <tbody>
                    {c.lines.length === 0 ? <tr><td colSpan={6} className="table__empty">هنوز ردیفی شمرده نشده است.</td></tr> : null}
                    {c.lines.map((l) => (
                      <tr key={l.count_line_id} data-testid="count-line">
                        <td><MaterialRef id={l.material_id} /></td>
                        <td><LocationCode id={l.location_id} /></td>
                        <td>{qty(l.counted_qty, l.uom)}</td>
                        <td>{l.expected_qty === null ? "پنهان (شمارش کور)" : qty(l.expected_qty, l.uom)}</td>
                        <td>{l.variance_qty === null ? "—" : qty(l.variance_qty, l.uom)}</td>
                        <td><ShortId id={l.counted_by} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              {c.status === "OPEN" && can(PERM6.countManage) ? <CountLineForm c={c} version={version} /> : null}
              <ActionError error={act.error} />
              <div className="form__actions">
                {c.status === "OPEN" && can(PERM6.countManage) ? (
                  <button type="button" className="btn btn--primary" disabled={act.pending || version === null || c.lines.length === 0} onClick={() => void act.run((key) => send6(`${base}/submit`, g6.count, undefined, key, version), [K6.stock])} data-testid="count-submit">ارسال برای تأیید</button>
                ) : null}
                {c.status === "SUBMITTED" ? (
                  approveWhy ? (
                    <DisabledAction label="تأیید شمارش" reason={approveWhy} testId="count-approve-disabled" />
                  ) : (
                    <>
                      <button type="button" className="btn btn--primary" disabled={act.pending || version === null} onClick={() => void act.run((key) => send6(`${base}/approve`, g6.count, {}, key, version), [K6.stock])} data-testid="count-approve">تأیید و اصلاح موجودی</button>
                      <button type="button" className="btn btn--danger-outline" onClick={() => { setReject(true); }} data-testid="count-reject">رد</button>
                    </>
                  )
                ) : null}
                <button type="button" className="btn btn--secondary" onClick={onClose}>بستن</button>
              </div>
              {reject ? <ReasonDialog title="رد شمارش" submitLabel="رد" danger action={act} onClose={() => { setReject(false); }} onSubmit={async (reason) => !!(await act.run((key) => send6(`${base}/reject`, g6.count, { reason }, key, version), [K6.stock]))} /> : null}
            </>
          ) : null
        }
      </DataView>
    </Dialog>
  );
}

function LocationCode({ id }: { id: string }) {
  const locs = useLocations();
  return <bdi dir="ltr">{locationCode(locs.data?.items, id)}</bdi>;
}

function CountLineForm({ c, version }: { c: CycleCount; version: number | null }) {
  const act = useAction();
  const locs = useLocations();
  // the Lot picker reads every page of the scope (REV-0651: a Lot past the first page must be countable)
  const lots = useAllPages([...K6.stock, "count-lots"], "/warehouse/lots", g6.lotPage, { location_id: c.scope_location_id ?? undefined });
  const [lotId, setLotId] = useState("");
  const [loc, setLoc] = useState(c.scope_location_id ?? "");
  const [q, setQ] = useState("");
  const lot = lots.data?.items.find((l) => l.material_lot_id === lotId);
  return (
    <form
      className="form form--inline"
      aria-label="ثبت ردیف شمارش"
      onSubmit={(e) => {
        e.preventDefault();
        if (!lot) return;
        void act.run((key) => send6(`/warehouse/cycle-counts/${c.cycle_count_id}/lines`, g6.any, { material_id: lot.material_id, material_lot_id: lot.material_lot_id, location_id: loc, counted_qty: q.trim(), uom: lot.uom }, key, version), [K6.stock]).then((r) => { if (r) setQ(""); });
      }}
    >
      <Field label="Lot">{(id) => <select id={id} className="input" value={lotId} onChange={(e) => { setLotId(e.target.value); const l = lots.data?.items.find((x) => x.material_lot_id === e.target.value); if (!c.scope_location_id && l?.balances[0]) setLoc(l.balances[0].location_id); }} data-testid="count-lot"><option value="">— انتخاب —</option>{(lots.data?.items ?? []).map((l) => <option key={l.material_lot_id} value={l.material_lot_id}>{l.lot_no}</option>)}</select>}</Field>
      <Field label="مکان">{(id) => <select id={id} className="input" value={loc} onChange={(e) => { setLoc(e.target.value); }} data-testid="count-line-location"><option value="">— انتخاب —</option>{(locs.data?.items ?? []).map((l) => <option key={l.warehouse_location_id} value={l.warehouse_location_id}>{l.code}</option>)}</select>}</Field>
      <Field label={`مقدار شمرده${lot ? ` (${lot.uom})` : ""}`}>{(id) => <input id={id} className="input" inputMode="decimal" value={q} onChange={(e) => { setQ(e.target.value); }} data-testid="count-qty" />}</Field>
      <button type="submit" className="btn btn--outline" disabled={act.pending || !lot || !loc || !q.trim() || version === null} data-testid="count-line-add">ثبت ردیف</button>
      <ActionError error={act.error} />
    </form>
  );
}

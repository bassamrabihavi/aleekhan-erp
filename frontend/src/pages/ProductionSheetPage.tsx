// Pages 5 «برگه تولید پویا PRD.Form» and 6 «فهرست قطعات برش listGH» (PHASE_04 / 04.5, MOCK_UI_BINDING §9.1 / §9.2).
// DEC-079 (a): a sheet is GENERATED from the serial snapshot and the RELEASED technical package of its style revision
// (the pinned BOM / OPC); it is read-only (edits happen on page 15, C-106). Preview is side-effect free and says why a
// serial cannot get a sheet (warnings, e.g. PACKAGE_NOT_RELEASED); Planning issues an immutable snapshot with a
// content hash (re-issuing the same content returns the current sheet). No PDF renderer is wired: «چاپ برگه» says so,
// never a fake print. The production line is Planning (PHASE_05) - shown «نامشخص». No operator name (DEC-080).
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { g, get, PERM } from "../api/phase02";
import { g4, get4, K4, PERM4, read4, send4, type ProductionSheet, type SheetCutRow, type SheetHeader, type SheetMaterialRow, type SheetPreview } from "../api/phase04";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Field, Tabs, TabPanel } from "../components/Form";
import { Code14, DisabledAction } from "../components/Phase02";
import { Panel, TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { MIRROR, OUTPUT_UOM, SHEET_STATUS, WASTE_SOURCE } from "../lib/labels04";
import { PICK_PAGE } from "../lib/p3pickers";
import { navigate } from "../lib/router";
import { useRoles } from "../lib/queries04";
import { useAction } from "../lib/useAction";
import { P3Head } from "./phase03Shared";
import { P4Tabs, ProblemList, Qty, Rate, Sid, UNKNOWN_FA } from "./phase04Shared";
import { LIVE_LABEL, LIVE_NOTE, NOT_RECORDED, useSheetContext, versionCaption, type SheetContext } from "./sheetContext";

const READ_ONLY = "برگه از بسته فنی آزادشده و تصویر سریال ساخته می‌شود و فقط‌خواندنی است؛ تغییر محتوا در BOM (صفحه ۱۵) انجام می‌شود.";
const NO_PDF = "خروجی PDF هنوز ساخته نمی‌شود: سازنده PDF سمت سرور وصل نشده است؛ محتوای برگه همین صفحه است.";

export function ProductionSheetPage({ sheetId }: { sheetId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM4.sheetRead)) {
    return (
      <div className="page p3page" data-testid="sheet-page">
        <P3Head page="صفحه ۵ و ۶ · فاز ۴" title="برگه تولید و فهرست قطعات برش" />
        <ForbiddenState />
      </div>
    );
  }
  return <SheetView sheetId={sheetId} />;
}

function SheetView({ sheetId }: { sheetId: string | null }) {
  const { can } = useAuth();
  const issue = useAction();
  const preview = useAction();
  const [serial, setSerial] = useState("");
  const [formCode, setFormCode] = useState("");
  const [pv, setPv] = useState<SheetPreview | null>(null);
  const [tab, setTab] = useState("prd");
  const sheets = useQuery({
    queryKey: [...K4.sheets, "list", serial],
    queryFn: async ({ signal }) => (await get4("/engineering/production-sheets", g4.sheetPage, { serial_id: serial || undefined, page_size: 50 }, signal)).data,
  });
  const sheet = useQuery({
    queryKey: [...K4.sheets, "one", sheetId],
    enabled: !!sheetId,
    queryFn: async ({ signal }) => (await get4(`/engineering/production-sheets/${sheetId ?? ""}`, g4.sheet, undefined, signal)).data,
  });
  const runPreview = () => {
    setPv(null);
    void preview.run(() => read4("/engineering/production-sheets/preview", g4.preview, { serial_id: serial, form_code: formCode.trim() })).then((r) => { if (r) setPv(r.data); });
  };
  const runIssue = () => {
    void issue.run((key) => send4("/engineering/production-sheets", g4.sheet, { serial_id: serial, form_code: formCode.trim() }, key), [K4.sheets]).then((r) => {
      if (r) {
        setPv(null);
        navigate(`/engineering/production-sheets/${r.data.production_sheet_id}`);
      }
    });
  };
  const shown: ProductionSheet | SheetPreview | null = sheetId ? (sheet.data ?? null) : pv;
  const h = shown?.header ?? null;
  // DEC-061 (04.8, REV-0452): the approved 05_06 layout - the sheet's header card (title, codes, actions), its view
  // tabs, then the active view; preview / issue, the issued list and the module tabs follow below the sheet
  const issuePanels = (
    <div className="p3grid p4split">
      <Panel title="پیش‌نمایش و صدور" titleId="sheet-issue-title" fid="issue" testId="sheet-issue">
        <form className="form" onSubmit={(e) => { e.preventDefault(); runPreview(); }}>
          <SerialField value={serial} onChange={(v) => { setSerial(v); setPv(null); }} canList={can(PERM.serialRead)} />
          <Field label="کد فرم (Form Code)" hint="کد فرم را برنامه‌ریز وارد می‌کند (منبع پارامتری آن تصویب نشده)">{(id, hint) => <input id={id} className="input" dir="ltr" maxLength={32} aria-describedby={hint} value={formCode} onChange={(e) => { setFormCode(e.target.value); setPv(null); }} data-testid="sheet-form-code" />}</Field>
          <div className="actions">
            <button type="submit" className="btn btn--outline btn--compact" disabled={!serial || !formCode.trim() || preview.pending} data-testid="sheet-preview">پیش‌نمایش</button>
            {can(PERM4.sheetIssue) ? (
              <button type="button" className="btn btn--primary btn--compact" disabled={!pv?.issuable || issue.pending} onClick={runIssue} data-testid="sheet-issue-btn">صدور برگه</button>
            ) : (
              <DisabledAction label="صدور برگه" reason="صدور برگه با برنامه‌ریزی است." testId="sheet-issue-btn" />
            )}
          </div>
        </form>
        <ActionError error={preview.error} />
        <ActionError error={issue.error} />
        {pv ? (
          <div data-testid="sheet-preview-result">
            <p>
              {pv.issuable ? <StatusChip tone="success" label="قابل صدور" testId="sheet-issuable" /> : <StatusChip tone="danger" label="قابل صدور نیست" testId="sheet-issuable" />}
              {pv.content_sha256 ? <> · هش محتوا <code dir="ltr" className="code-id">{pv.content_sha256.slice(0, 12)}</code></> : null}
            </p>
            <ProblemList problems={pv.warnings} testId="sheet-warnings" empty="هشداری نیست." />
          </div>
        ) : null}
      </Panel>
      <Panel title="برگه‌های صادرشده" titleId="sheet-list-title" fid="issued" testId="sheet-list">
        <DataView query={sheets} loading="در حال دریافت برگه‌ها…" errorTitle="برگه‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: serial ? "برای این سریال برگه‌ای صادر نشده است." : "هنوز برگه‌ای صادر نشده است." }}>
          {(d) => (
            <ul className="p4list" data-testid="sheet-rows">
              {d.items.map((x) => (
                <li key={x.production_sheet_id}>
                  <a href={`#/engineering/production-sheets/${x.production_sheet_id}`} className="p4list__item" aria-current={x.production_sheet_id === sheetId ? "true" : undefined} data-testid="sheet-row">
                    <bdi dir="ltr">{x.sheet_no}</bdi> · سریال <bdi dir="ltr">{x.header.serial_number}</bdi> · نسخه {toFaDigits(x.sheet_revision)} · <StatusChip {...toneLabel(SHEET_STATUS, x.status)} /> · {formatJalaliDateTime(x.issued_at)}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </DataView>
      </Panel>
    </div>
  );
  return (
    <div className="page p3page p4page p4sheet" data-testid="sheet-page">
      <div className="p4sheet__head">
        <P3Head
          page="صفحه ۵ و ۶ · فاز ۴"
          title={h ? `برگه تولید سریال ${h.serial_number}` : "برگه تولید و فهرست قطعات برش"}
          lead={
            h ? (
              <>
                بسته فنی <bdi dir="ltr">{h.package_no}</bdi> | BOM <bdi dir="ltr">{h.bom_no}</bdi> | خط تولید: {UNKNOWN_FA}
                <span className="p4codes" data-testid="sheet-codes">
                  <span className="p4code">Form Code: <bdi dir="ltr">{h.form_code}</bdi></span>
                  <span className="p4code">کد محصول: {h.product_code ? <bdi dir="ltr">{h.product_code}</bdi> : UNKNOWN_FA}</span>
                  <span className="p4code">تعداد سفارش: {h.quantity === null ? UNKNOWN_FA : toFaDigits(h.quantity)}</span>
                  {sheetId && sheet.data ? <span className="p4code">شماره برگه: <bdi dir="ltr">{sheet.data.sheet_no}</bdi></span> : null}
                </span>
              </>
            ) : (
              READ_ONLY
            )
          }
          actions={
            <>
              {shown ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setTab("cut"); }} disabled={tab === "cut"} data-testid="sheet-toggle">مشاهده لیست قطعات</button> : null}
              <DisabledAction label="چاپ برگه" reason={NO_PDF} testId="sheet-print" />
              {h ? <a className="btn btn--outline btn--compact" href={`#/engineering/bom/${h.bom_revision_id}`} data-testid="sheet-bom-edit">تغییر محتوا در BOM (صفحه ۱۵)</a> : null}
            </>
          }
        />
      </div>
      {shown?.header ? <SheetTabs tab={tab} onTab={setTab} /> : null}
      <p className="notice notice--info p4smallnote" role="note" data-testid="sheet-no-pdf">{h ? <>{READ_ONLY} </> : null}{NO_PDF}</p>
      {sheetId && sheet.isPending ? <p className="state state--loading" data-testid="state-loading">در حال دریافت برگه…</p> : null}
      {sheetId && sheet.isError ? <ActionError error={sheet.error} /> : null}
      {shown?.header ? (
        <>
          <SheetBody s={shown} tab={tab} />
          {issuePanels}
        </>
      ) : (
        <>
          {issuePanels}
          {!sheetId && !pv ? <p className="field__hint" data-testid="sheet-hint">یک سریال و کد فرم انتخاب کنید و «پیش‌نمایش» بزنید، یا یک برگه صادرشده را باز کنید.</p> : null}
        </>
      )}
      <P4Tabs active="sheet" />
    </div>
  );
}

function SerialField({ value, onChange, canList }: { value: string; onChange: (v: string) => void; canList: boolean }) {
  if (!canList) {
    return <Field label="شناسه سریال (UUID)">{(id) => <input id={id} className="input" dir="ltr" value={value} onChange={(e) => { onChange(e.target.value.trim()); }} data-testid="sheet-serial" />}</Field>;
  }
  return (
    <SearchPicker
      label="سریال"
      testId="sheet-serial"
      value={value}
      onChange={onChange}
      queryKey={["p2", "serials", "for-p4"]}
      emptyLabel="— انتخاب سریال —"
      placeholder="شماره سریال…"
      fetchPage={async (q, cursor, signal) => {
        const d = (await get("/identity/serials", g.serialPage, { q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
        return { options: d.items.map((s) => ({ id: s.serial_id, label: s.serial_number })), next: d.page.next_cursor };
      }}
    />
  );
}

function isIssued(s: ProductionSheet | SheetPreview): s is ProductionSheet {
  return "production_sheet_id" in s;
}

const SHEET_TABS = [
  { id: "prd", label: "برگه تولید (Prd.Form)" },
  { id: "cut", label: "لیست قطعات برش (listGH)" },
  { id: "wh", label: "انبار و جداسازی (WH)" },
  { id: "die", label: "تیغه‌ها و کد راهکاران" },
];

function SheetTabs({ tab, onTab }: { tab: string; onTab: (t: string) => void }) {
  return <Tabs label="نماهای برگه تولید" active={tab} onChange={onTab} tabs={SHEET_TABS} fid="sheet-tabs" />;
}

/** The printed head of the sheet (05_06 «printhead»): form code, title, serial and the eight header facts of the
 * mockup in its order. Quantity / code come from the immutable snapshot; brand ID and order date from the order at the
 * snapshot's order version (the brand NAME is its current name, marked «مقدار فعلی», REV-0813); representative, Rahkaran project code and product type are current data (REV-0805),
 * each marked «مقدار فعلی» (not part of the snapshot or its content hash; sheetContext.tsx). */
function PrintHead({ h, title, issued, ctx, cut = false }: { h: SheetHeader; title: string; issued: ProductionSheet | null; ctx: SheetContext; cut?: boolean }) {
  const cells: [string, ReactNode, string][] = [
    ["برند", ctx.brandNameLive ? <Live key="b">{ctx.brand}</Live> : ctx.brand, "brand"],
    ["تاریخ سفارش", ctx.orderDate, "order-date"],
    ["تعداد سفارش", h.quantity === null ? UNKNOWN_FA : `${toFaDigits(h.quantity)} ${h.uom ? (OUTPUT_UOM[h.uom] ?? h.uom) : ""}`, "qty"],
    ["کد محصول / استایل", <Code14 key="c" code={h.product_code} />, "code"],
    ["نماینده مشتری", <Live key="r">{ctx.representative}</Live>, "rep"],
    ["کد پروژه راهکاران", <Live key="p">{ctx.rahkaranProject}</Live>, "project"],
    ["نوع محصول", <Live key="t">{ctx.productType}</Live>, "type"],
    ["خط تولید", <span key="l" className="muted">{UNKNOWN_FA} (تخصیص با برنامه‌ریزی، فاز ۵)</span>, "line"],
  ];
  return (
    <section className={cut ? "p4print p4print--cut" : "p4print"} aria-label={title} data-fid="print-header" data-testid="sheet-header">
      <div className="p4print__top">
        <span>
          Form Code: <bdi dir="ltr">{h.form_code}</bdi>
          <small>{issued ? <>شماره برگه <bdi dir="ltr">{issued.sheet_no}</bdi></> : "پیش‌نمایش (صادر نشده)"}</small>
        </span>
        <span>
          <strong>{title}</strong>
          <small className="p4print__src" data-testid="sheet-head-source" title={`«${LIVE_LABEL}» = ${LIVE_NOTE}`}>تاریخ و شناسه برند {versionCaption(ctx.orderVersion)}؛ (فعلی) = {LIVE_LABEL}، داده جاری</small>
        </span>
        <span>
          سریال: <bdi dir="ltr" data-testid="sheet-serial-no">{h.serial_number}</bdi>
          <small>سراجی سنتی عالیخان</small>
        </span>
      </div>
      <dl className="p4print__meta">
        {cells.map(([label, value, key]) => (
          <div key={key} data-testid={`sheet-head-${key}`}>
            <dt>{label}:</dt>
            <Val as="dd" label={label}>{value}</Val>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** REV-0805: a current (live) value - not part of the serial snapshot or its content hash - always carries the
 * visible «فعلی» marker (= «مقدار فعلی», full note in its title), FIRST so that a one-line value never hides it. */
function Live({ children }: { children: ReactNode }) {
  return (
    <span className="p4live">
      <small className="p4live__chip" title={`${LIVE_LABEL}: ${LIVE_NOTE}`} data-testid="sheet-live">
        (فعلی)
      </small>{" "}
      {children}
    </span>
  );
}

/** REV-0807: the full text of every value is reachable at every width. A value is one line like the 05_06 cells; a
 * value that does not fit carries its full text as the title (pointer) and gets a «نمایش کامل» button (touch,
 * keyboard, screen reader) that opens it in place (wraps) and closes it again. */
function Val({ as, label, children }: { as: "dd" | "span"; label: string; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  const [cut, setCut] = useState(false);
  const [open, setOpen] = useState(false);
  // REV-0811: one ResizeObserver (box size) + one MutationObserver (late-loading content) per value, created once;
  // `open` is read through a ref so toggling it does not re-create them
  const openRef = useRef(false);
  const syncRef = useRef<() => void>(() => undefined);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const sync = () => {
      if (openRef.current) return;
      const over = el.scrollWidth > el.clientWidth + 1;
      setCut(over);
      if (over) el.title = el.textContent.replace(/\s+/g, " ").trim();
      else el.removeAttribute("title");
    };
    syncRef.current = sync;
    sync();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(sync);
    ro?.observe(el);
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(sync);
    mo?.observe(el, { childList: true, characterData: true, subtree: true });
    return () => {
      ro?.disconnect();
      mo?.disconnect();
    };
  }, []);
  // closing a value re-measures it (it may no longer be cut after a resize while it was open)
  useEffect(() => {
    openRef.current = open;
    if (!open) syncRef.current();
  }, [open]);
  const cls = `${as === "span" ? "p4field__val " : ""}p4val${cut ? " p4val--cut" : ""}${open ? " p4val--open" : ""}`;
  const more =
    cut || open ? (
      <button type="button" className="p4more" aria-expanded={open} aria-label={open ? `بستن مقدار کامل «${label}»` : `نمایش کامل «${label}»`} onClick={() => { setOpen(!open); }} data-testid="sheet-val-more">
        {open ? "−" : "…"}
      </button>
    ) : null;
  // in a <dl> the button stays inside the <dd> (a dl group holds only dt / dd)
  if (as === "dd") {
    return (
      <dd>
        <span ref={ref} className={cls}>{children}</span>
        {more}
      </dd>
    );
  }
  return (
    <>
      <span ref={ref} className={cls}>{children}</span>
      {more}
    </>
  );
}

function Field4({ label, live = false, children }: { label: string; live?: boolean; children: ReactNode }) {
  // a current value is marked on its label line (never cut, whatever the width of the value)
  return (
    <div className={live ? "p4field p4field--live" : "p4field"}>
      <span className="p4field__lab">
        {label}
        {live ? <small className="p4live__chip" title={`${LIVE_LABEL}: ${LIVE_NOTE}`} data-testid="sheet-live">(فعلی)</small> : null}
      </span>
      <Val as="span" label={label}>{children}</Val>
    </div>
  );
}

function SheetBody({ s, tab }: { s: ProductionSheet | SheetPreview; tab: string }) {
  const h = s.header as SheetHeader;
  const roles = useRoles();
  const issued = isIssued(s) ? s : null;
  const roleLabel = (c: string) => roles.data?.find((x) => x.code === c)?.label_fa ?? c;
  const ctx = useSheetContext(h.serial_id, h.order_id, h.line_id, h.order_version);
  const perRole = s.material_rows.reduce<Record<string, number>>((m, r) => ({ ...m, [r.role]: (m[r.role] ?? 0) + 1 }), {});
  return (
    <>
      {tab === "prd" ? (
        <TabPanel id="prd">
          <PrintHead h={h} title="برگه تولید" issued={issued} ctx={ctx} />
          <div className="p4sheet__grid">
            <section className="panel p3panel" aria-labelledby="sheet-order-title" data-fid="order-card" data-testid="sheet-order">
              <div className="p3panel__head">
                <h2 id="sheet-order-title">مشخصات سفارش و شناسنامه تولید</h2>
                {/* REV-0805: «از تصویر سریال» covers the first group only; the second group is current data, every value
                    marked «مقدار فعلی» (dashed cells), outside the snapshot and its content hash */}
                <span className="p4legend" data-testid="sheet-order-legend">
                  <span className="p3pill" data-testid="sheet-order-snapshot-head">از تصویر سریال</span>
                  <span className="p4legend__live" title={LIVE_NOTE} data-testid="sheet-order-live-head">(فعلی) = {LIVE_LABEL}، خارج از تصویر سریال و هش</span>
                </span>
              </div>
              <div className="p4fieldgroups">
                <div className="p4fields p4fields--snap" data-testid="sheet-order-snapshot">
                  <Field4 label="شماره سفارش">
                    {h.order_no ? <bdi dir="ltr">{h.order_no}</bdi> : NOT_RECORDED}
                    <small className="muted">{h.line_no ? ` · ردیف ${toFaDigits(h.line_no)}` : ""}{h.order_version === null ? "" : ` · نسخه ${toFaDigits(h.order_version)}`}</small>
                  </Field4>
                  <Field4 label="تاریخ تحویل درخواستی">{formatJalaliDate(h.requested_due_date)}</Field4>
                  <Field4 label="بسته فنی / BOM / OPC">
                    <a href={`#/engineering/packages/${h.technical_package_id}`}><bdi dir="ltr">{h.package_no}</bdi></a>
                    {" · "}
                    <a href={`#/engineering/bom/${h.bom_revision_id}`} data-testid="sheet-bom-link"><bdi dir="ltr">{h.bom_no} R{h.bom_revision_no}</bdi></a>
                    {" · "}
                    <a href={`#/engineering/opc/${h.opc_revision_id}`}><bdi dir="ltr">{h.opc_no} R{h.opc_revision_no}</bdi></a>
                  </Field4>
                </div>
                <div className="p4fields p4fields--live" data-testid="sheet-order-live">
                  <Field4 label="کد استایل مشتری" live>{ctx.customerStyleCode}</Field4>
                  <Field4 label="شماره قرارداد" live>{ctx.contractNo}</Field4>
                  <Field4 label="دسته‌بندی" live>{ctx.category}</Field4>
                  <Field4 label="نام محصول" live>{ctx.productName}</Field4>
                  {/* REV-0812: no source in either group (cutting is recorded from PHASE_05): an honest placeholder, no «(فعلی)» */}
                  <Field4 label="تعداد برش‌خورده"><span className="muted" data-testid="sheet-cut-qty">{UNKNOWN_FA} (ثبت برش، فاز ۵)</span></Field4>
                </div>
              </div>
            </section>
            <section className="panel p3panel" aria-labelledby="sheet-review-title" data-fid="review-card" data-testid="sheet-review">
              <div className="p3panel__head">
                <h2 id="sheet-review-title">وضعیت بازبینی و چاپ</h2>
                {issued ? <StatusChip {...toneLabel(SHEET_STATUS, issued.status)} testId="sheet-status" /> : <span className="p3tag">پیش‌نمایش (صادر نشده)</span>}
              </div>
              <div className="p4fields p4fields--3">
                <Field4 label="نسخه برگه">
                  {issued ? <span title={`صدور ${formatJalaliDateTime(issued.issued_at)}`}>{toFaDigits(issued.sheet_revision)}</span> : "—"}
                  <small className="muted" title="نسخه تصویر سریال (Snapshot) که برگه از آن ساخته شد"> · تصویر سریال {toFaDigits(h.serial_snapshot_version)}</small>
                </Field4>
                <Field4 label="ردیف‌های متریال">{toFaDigits(s.material_rows.length)}</Field4>
                <Field4 label="وضعیت داده">{issued ? (issued.content_verified ? <span data-testid="sheet-verified" title={`SHA-256 ${s.content_sha256 ?? ""}`}>هش محتوا معتبر است</span> : <span className="p3bad" data-testid="sheet-verified" title={`SHA-256 ${s.content_sha256 ?? ""}`}>هش محتوا نمی‌خواند</span>) : "—"}</Field4>
              </div>
              <p className="p4callout">هر متریال واحد مصرف، ضریب، پرت، جنس، رنگ، چاپ و فینیش مستقل دارد. برگه فقط‌خواندنی است؛ تغییر از مسیر نسخه جدید BOM و صدور دوباره برگه انجام می‌شود.</p>
            </section>
          </div>
          <div className="p4sectionbar" data-fid="materials-head">
            <h2>مشخصات پویای متریال‌ها</h2>
          </div>
          <ul className="p4chips" data-fid="materials-summary" data-testid="sheet-role-counts" aria-label="تعداد ردیف‌ها به تفکیک نقش">
            {Object.entries(perRole).map(([r, n]) => (
              <li key={r} className="p4chip" data-fid-item>{roleLabel(r)}: <b>{toFaDigits(n)}</b></li>
            ))}
            <li className="p4chip" data-fid-item>بدون محدودیت تعداد</li>
            <li className="p4chip" data-fid-item>واحد و پرت مستقل</li>
          </ul>
          <div className="p4sheet__table" data-fid="materials" data-testid="sheet-materials">
            <MaterialRows rows={s.material_rows} roleLabel={roleLabel} />
          </div>
          {s.aggregate ? (
            <Panel title={`جمع مواد برای ${toFaDigits(s.aggregate.quantity)} واحد`} titleId="sheet-agg-title" testId="sheet-aggregate">
              <TableWrap>
                <table className="p3table">
                  <caption className="sr-only">جمع مواد سفارش</caption>
                  <thead>
                    <tr>
                      <th scope="col">ماده</th>
                      <th scope="col">خالص</th>
                      <th scope="col">با پرت</th>
                      <th scope="col">ردیف‌ها</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.aggregate.rows.map((x, i) => (
                      <tr key={`${x.material_id ?? "none"}-${String(i)}`}>
                        <td><AggMaterial id={x.material_id} rows={s.material_rows} /></td>
                        <td><Qty value={x.net_total} unit={x.unit} /></td>
                        <td><Qty value={x.gross_total} unit={x.unit} /></td>
                        <td>{toFaDigits(x.line_count)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            </Panel>
          ) : null}
        </TabPanel>
      ) : tab === "cut" ? (
        <TabPanel id="cut">
          <PrintHead h={h} title="لیست قطعات برش — listGH" issued={issued} ctx={ctx} cut />
          <div className="p4sectionbar" data-fid="cut-head">
            <h2>ردیف‌های قطعات و عملیات برش</h2>
          </div>
          <p className="notice notice--info" role="note">ترتیب ستون‌ها از listGH است؛ عنوان دقیق هر ستون تا تأیید روی سامانه کار موقت است. تعداد ردیف‌های قطعات محدود نیست؛ هر ردیف به قطعه، الگو و تیغه تأییدشده همان BOM وصل است.</p>
          <div className="p4sheet__table" data-fid="cut-list" data-testid="sheet-cut">
            <CutRows rows={s.cut_rows} />
          </div>
        </TabPanel>
      ) : tab === "wh" ? (
        <TabPanel id="wh">
          <section className="panel p3panel" aria-labelledby="sheet-wh-title" data-testid="sheet-wh">
            <div className="p3panel__head">
              <h2 id="sheet-wh-title">انبار و جداسازی (WH)</h2>
            </div>
            <p className="p3later">در دست ساخت — جداسازی و رزرو مواد این برگه در فاز ۶ (صفحه ۱۸) ساخته می‌شود؛ اینجا هیچ موجودی یا رزروی نمایش داده نمی‌شود.</p>
          </section>
        </TabPanel>
      ) : (
        <TabPanel id="die">
          <section className="panel p3panel" aria-labelledby="sheet-die-title" data-testid="sheet-dies">
            <div className="p3panel__head">
              <h2 id="sheet-die-title">تیغه‌ها و کد راهکاران</h2>
            </div>
            <DieRows rows={s.cut_rows} />
          </section>
        </TabPanel>
      )}
    </>
  );
}

/** The die revision of every cut part of the sheet (the approved PHASE_03 die pinned through the BOM). */
function DieRows({ rows }: { rows: SheetCutRow[] }) {
  const withDie = rows.filter((r) => r.die_revision_id);
  if (withDie.length === 0) return <p className="muted">هیچ قطعه برشی این برگه تیغه تأییدشده ندارد.</p>;
  return (
    <TableWrap>
      <table className="p3table" data-testid="sheet-die-table">
        <caption className="sr-only">تیغه قطعات برش</caption>
        <thead>
          <tr>
            <th scope="col">قطعه</th>
            <th scope="col">نسخه تیغه</th>
            <th scope="col">تعداد برش</th>
          </tr>
        </thead>
        <tbody>
          {withDie.map((r) => (
            <tr key={r.node_id}>
              <td>{r.name}</td>
              <td><Sid id={r.die_revision_id} /></td>
              <td>{r.cut_qty_per_unit === null ? UNKNOWN_FA : toFaDigits(r.cut_qty_per_unit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function MaterialRows({ rows, roleLabel }: { rows: SheetMaterialRow[]; roleLabel: (c: string) => string }) {
  if (rows.length === 0) return <p className="muted">ردیف متریالی نیست.</p>;
  return (
    <TableWrap>
      <table className="p3table p3table--cards" data-testid="sheet-mat-table">
        <caption className="sr-only">متریال‌های برگه تولید</caption>
        <thead>
          <tr>
            <th scope="col">ردیف</th>
            <th scope="col">نقش متریال</th>
            <th scope="col">کد</th>
            <th scope="col">جنس / نام متریال</th>
            <th scope="col">رنگ</th>
            <th scope="col">چاپ</th>
            <th scope="col">فینیش</th>
            <th scope="col">قطعه</th>
            <th scope="col">مصرف واحد</th>
            <th scope="col">پرت استاندارد</th>
            <th scope="col">محل مصرف</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.line_id} data-testid="sheet-mat-row">
              <td data-label="ردیف"><Lab t="ردیف" />{r.label}</td>
              <td data-label="نقش متریال"><Lab t="نقش متریال" />{roleLabel(r.role)}</td>
              <td data-label="کد"><Lab t="کد" />{r.material_code ? <bdi dir="ltr" className="code14">{r.material_code}</bdi> : <span className="muted">بدون کد</span>}</td>
              <td data-label="جنس / نام متریال"><Lab t="جنس / نام متریال" />{r.material_name || "—"}</td>
              <td data-label="رنگ"><Lab t="رنگ" /><Sid id={r.colour_id} /></td>
              <td data-label="چاپ"><Lab t="چاپ" /><Sid id={r.print_type_id} /></td>
              <td data-label="فینیش"><Lab t="فینیش" /><Sid id={r.finish_id} /></td>
              <td data-label="قطعه"><Lab t="قطعه" />{r.node_name}</td>
              <td data-label="مصرف واحد"><Lab t="مصرف واحد" /><Qty value={r.net_qty} unit={r.qty_uom} /></td>
              <td data-label="پرت استاندارد"><Lab t="پرت استاندارد" /><Rate value={r.waste_rate} /> <small className="muted">{WASTE_SOURCE[r.waste_source]?.label ?? r.waste_source}</small></td>
              <td data-label="محل مصرف"><Lab t="محل مصرف" />{r.usage_location || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

/** The column name inside a cell, shown only when the table becomes cards on phones (the header row is hidden there). */
function Lab({ t }: { t: string }) {
  return <span className="p4lab" aria-hidden="true">{t}</span>;
}

function CutRows({ rows }: { rows: SheetCutRow[] }) {
  if (rows.length === 0) return <p className="muted">قطعه برشی نیست.</p>;
  return (
    <TableWrap>
      <table className="p3table p3table--cards" data-testid="sheet-cut-table">
        <caption className="sr-only">فهرست قطعات برش</caption>
        <thead>
          <tr>
            <th scope="col">ردیف</th>
            <th scope="col">چک</th>
            <th scope="col">قطعات برش چرم</th>
            <th scope="col">تعداد برش</th>
            <th scope="col">کروپن</th>
            <th scope="col">چاپ</th>
            <th scope="col">ترکیب برش</th>
            <th scope="col">تیغه</th>
            <th scope="col">قرینه</th>
            <th scope="col">الگو</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.node_id} data-testid="sheet-cut-row">
              <td data-label="ردیف"><Lab t="ردیف" />{toFaDigits(i + 1)}</td>
              <td data-label="چک"><Lab t="چک" /><span className="p4tick" aria-label="برای علامت‌زدن روی کاغذ چاپی" role="img" /></td>
              <td data-label="قطعات برش چرم"><Lab t="قطعات برش چرم" />{r.name}</td>
              <td data-label="تعداد برش"><Lab t="تعداد برش" />{r.cut_qty_per_unit === null ? UNKNOWN_FA : toFaDigits(r.cut_qty_per_unit)}</td>
              <td data-label="کروپن"><Lab t="کروپن" />{r.crop_direction || "—"}</td>
              <td data-label="چاپ"><Lab t="چاپ" /><Sid id={r.print_type_id} /></td>
              <td data-label="ترکیب برش"><Lab t="ترکیب برش" />{r.cut_mix_label || "—"}</td>
              <td data-label="تیغه"><Lab t="تیغه" /><Sid id={r.die_revision_id} /></td>
              <td data-label="قرینه"><Lab t="قرینه" />{MIRROR[r.mirror] ?? r.mirror}</td>
              <td data-label="الگو"><Lab t="الگو" /><Sid id={r.pattern_dxf_artifact_id} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

/** An aggregate row names its material by the code / name of the same sheet's material rows (the aggregate itself
 * carries only the id); a material that is not among them keeps the short id. */
function AggMaterial({ id, rows }: { id: string | null; rows: SheetMaterialRow[] }) {
  const m = id ? rows.find((r) => r.material_id === id) : undefined;
  if (!m) return <Sid id={id} />;
  return (
    <>
      {m.material_code ? <bdi dir="ltr" className="code14">{m.material_code}</bdi> : <Sid id={id} />}
      <br />
      <small className="muted">{m.material_name}</small>
    </>
  );
}

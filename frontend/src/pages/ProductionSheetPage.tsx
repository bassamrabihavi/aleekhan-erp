// Pages 5 «برگه تولید پویا PRD.Form» and 6 «فهرست قطعات برش listGH» (PHASE_04 / 04.5, MOCK_UI_BINDING §9.1 / §9.2).
// DEC-079 (a): a sheet is GENERATED from the serial snapshot and the RELEASED technical package of its style revision
// (the pinned BOM / OPC); it is read-only (edits happen on page 15, C-106). Preview is side-effect free and says why a
// serial cannot get a sheet (warnings, e.g. PACKAGE_NOT_RELEASED); Planning issues an immutable snapshot with a
// content hash (re-issuing the same content returns the current sheet). No PDF renderer is wired: «چاپ برگه» says so,
// never a fake print. The production line is Planning (PHASE_05) - shown «نامشخص». No operator name (DEC-080).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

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
import { toneLabel } from "../lib/labels";
import { MIRROR, OUTPUT_UOM, SHEET_STATUS, WASTE_SOURCE } from "../lib/labels04";
import { PICK_PAGE } from "../lib/p3pickers";
import { navigate } from "../lib/router";
import { useRoles } from "../lib/queries04";
import { useAction } from "../lib/useAction";
import { P3Head } from "./phase03Shared";
import { P4Tabs, ProblemList, Qty, Rate, Sid, UNKNOWN_FA } from "./phase04Shared";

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
  return (
    <div className="page p3page p4page" data-testid="sheet-page">
      <P3Head
        page="صفحه ۵ و ۶ · فاز ۴"
        title={shown?.header ? `برگه تولید سریال ${shown.header.serial_number}` : "برگه تولید و فهرست قطعات برش"}
        lead="برگه از بسته فنی آزادشده و تصویر سریال ساخته می‌شود و فقط‌خواندنی است؛ تغییر محتوا در BOM (صفحه ۱۵) انجام می‌شود."
        actions={
          <>
            <DisabledAction label="چاپ برگه" reason={NO_PDF} primary testId="sheet-print" />
            {shown ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setTab(tab === "prd" ? "cut" : "prd"); }} data-testid="sheet-toggle">{tab === "prd" ? "مشاهده لیست قطعات" : "مشاهده برگه تولید"}</button> : null}
          </>
        }
      />
      <P4Tabs active="sheet" />
      <p className="notice notice--warning" role="note" data-testid="sheet-no-pdf">{NO_PDF}</p>
      <div className="p3grid p4split">
        <Panel title="پیش‌نمایش و صدور" titleId="sheet-issue-title" fid="issue" testId="sheet-issue">
          <form className="form" onSubmit={(e) => { e.preventDefault(); runPreview(); }}>
            <SerialField value={serial} onChange={(v) => { setSerial(v); setPv(null); }} canList={can(PERM.serialRead)} />
            <Field label="کد فرم (Form Code)" hint="کد فرم را برنامه‌ریز وارد می‌کند (منبع پارامتری آن تصویب نشده)">{(id, h) => <input id={id} className="input" dir="ltr" maxLength={32} aria-describedby={h} value={formCode} onChange={(e) => { setFormCode(e.target.value); setPv(null); }} data-testid="sheet-form-code" />}</Field>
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
      {sheetId && sheet.isPending ? <p className="state state--loading" data-testid="state-loading">در حال دریافت برگه…</p> : null}
      {sheetId && sheet.isError ? <ActionError error={sheet.error} /> : null}
      {shown?.header ? (
        <SheetBody s={shown} tab={tab} onTab={setTab} />
      ) : !sheetId && !pv ? (
        <p className="field__hint" data-testid="sheet-hint">یک سریال و کد فرم انتخاب کنید و «پیش‌نمایش» بزنید، یا یک برگه صادرشده را باز کنید.</p>
      ) : null}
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

function SheetBody({ s, tab, onTab }: { s: ProductionSheet | SheetPreview; tab: string; onTab: (t: string) => void }) {
  const h = s.header as SheetHeader;
  const roles = useRoles();
  const issued = isIssued(s) ? s : null;
  const roleLabel = (c: string) => roles.data?.find((x) => x.code === c)?.label_fa ?? c;
  const perRole = s.material_rows.reduce<Record<string, number>>((m, r) => ({ ...m, [r.role]: (m[r.role] ?? 0) + 1 }), {});
  return (
    <>
      <Panel title="سفارش و شناسنامه تولید" titleId="sheet-head-title" fid="sheet-header" testId="sheet-header">
        <dl className="p3facts p3facts--3">
          <div className="p3facts__row"><dt>سریال</dt><dd><bdi dir="ltr" data-testid="sheet-serial-no">{h.serial_number}</bdi></dd></div>
          <div className="p3facts__row"><dt>Form Code</dt><dd><bdi dir="ltr">{h.form_code}</bdi></dd></div>
          <div className="p3facts__row"><dt>کد محصول</dt><dd><Code14 code={h.product_code} /></dd></div>
          <div className="p3facts__row"><dt>سفارش</dt><dd>{h.order_no ? <bdi dir="ltr">{h.order_no}</bdi> : "ثبت نشده"}{h.line_no ? ` · ردیف ${toFaDigits(h.line_no)}` : ""}</dd></div>
          <div className="p3facts__row"><dt>تعداد سفارش</dt><dd>{h.quantity === null ? UNKNOWN_FA : `${toFaDigits(h.quantity)} ${h.uom ? (OUTPUT_UOM[h.uom] ?? h.uom) : ""}`}</dd></div>
          <div className="p3facts__row"><dt>خط تولید</dt><dd><span className="muted">{UNKNOWN_FA} (تخصیص با برنامه‌ریزی، فاز ۵)</span></dd></div>
          <div className="p3facts__row"><dt>بسته فنی</dt><dd><a href={`#/engineering/packages/${h.technical_package_id}`}><bdi dir="ltr">{h.package_no}</bdi></a></dd></div>
          <div className="p3facts__row"><dt>BOM</dt><dd><a href={`#/engineering/bom/${h.bom_revision_id}`} data-testid="sheet-bom-link"><bdi dir="ltr">{h.bom_no}</bdi> · نسخه {toFaDigits(h.bom_revision_no)}</a></dd></div>
          <div className="p3facts__row"><dt>OPC</dt><dd><a href={`#/engineering/opc/${h.opc_revision_id}`}><bdi dir="ltr">{h.opc_no}</bdi> · نسخه {toFaDigits(h.opc_revision_no)}</a></dd></div>
          <div className="p3facts__row"><dt>وضعیت برگه</dt><dd>{issued ? <><StatusChip {...toneLabel(SHEET_STATUS, issued.status)} testId="sheet-status" /> · نسخه {toFaDigits(issued.sheet_revision)}</> : <span className="p3tag">پیش‌نمایش (صادر نشده)</span>}</dd></div>
          <div className="p3facts__row"><dt>یکپارچگی محتوا</dt><dd>{issued ? (issued.content_verified ? <span data-testid="sheet-verified">هش محتوا معتبر است</span> : <span className="p3bad" data-testid="sheet-verified">هش محتوا نمی‌خواند</span>) : "—"} {s.content_sha256 ? <code dir="ltr" className="code-id">{s.content_sha256.slice(0, 12)}</code> : null}</dd></div>
          <div className="p3facts__row"><dt>صدور</dt><dd>{issued ? formatJalaliDateTime(issued.issued_at) : "—"}</dd></div>
        </dl>
      </Panel>
      <Tabs
        label="برگه تولید و فهرست قطعات"
        active={tab}
        onChange={onTab}
        tabs={[
          { id: "prd", label: "برگه تولید (PRD.Form)" },
          { id: "cut", label: "فهرست قطعات برش (listGH)" },
        ]}
      />
      {tab === "prd" ? (
        <TabPanel id="prd">
          <Panel title="جدول متریال‌ها" titleId="sheet-mat-title" fid="materials" testId="sheet-materials">
            <p className="notice notice--warning" role="note">هر متریال واحد مصرف، ضریب، پرت، جنس، رنگ، چاپ و فینیش مستقل دارد؛ تعداد ردیف‌ها محدود نیست. این جدول از BOM تأییدشده ساخته شده و اینجا ویرایش نمی‌شود.</p>
            <p data-testid="sheet-role-counts">{Object.entries(perRole).map(([r, n]) => `${roleLabel(r)}: ${toFaDigits(n)}`).join(" · ") || "ردیفی نیست"}</p>
            <MaterialRows rows={s.material_rows} roleLabel={roleLabel} />
          </Panel>
        </TabPanel>
      ) : (
        <TabPanel id="cut">
          <Panel title="فهرست قطعات برش" titleId="sheet-cut-title" fid="cut-list" testId="sheet-cut">
            <p className="field__hint">عنوان ستون‌ها موقت است تا عنوان دقیق listGH روی سامانه کار تأیید شود. تعداد ردیف‌های قطعات محدود نیست.</p>
            <CutRows rows={s.cut_rows} />
          </Panel>
        </TabPanel>
      )}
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
    </>
  );
}

function MaterialRows({ rows, roleLabel }: { rows: SheetMaterialRow[]; roleLabel: (c: string) => string }) {
  if (rows.length === 0) return <p className="muted">ردیف متریالی نیست.</p>;
  return (
    <TableWrap wide phoneScroll>
      <table className="p3table" data-testid="sheet-mat-table">
        <caption className="sr-only">متریال‌های برگه تولید</caption>
        <thead>
          <tr>
            <th scope="col">ردیف</th>
            <th scope="col">نقش</th>
            <th scope="col">کد</th>
            <th scope="col">متریال</th>
            <th scope="col">قطعه</th>
            <th scope="col">مصرف واحد</th>
            <th scope="col">پرت</th>
            <th scope="col">محل مصرف</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.line_id} data-testid="sheet-mat-row">
              <td>{r.label}</td>
              <td>{roleLabel(r.role)}</td>
              <td>{r.material_code ? <bdi dir="ltr" className="code14">{r.material_code}</bdi> : <span className="muted">بدون کد</span>}</td>
              <td>{r.material_name || "—"}</td>
              <td>{r.node_name}</td>
              <td><Qty value={r.net_qty} unit={r.qty_uom} /></td>
              <td><Rate value={r.waste_rate} /> <small className="muted">{WASTE_SOURCE[r.waste_source]?.label ?? r.waste_source}</small></td>
              <td>{r.usage_location || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function CutRows({ rows }: { rows: SheetCutRow[] }) {
  if (rows.length === 0) return <p className="muted">قطعه برشی نیست.</p>;
  return (
    <TableWrap wide phoneScroll>
      <table className="p3table" data-testid="sheet-cut-table">
        <caption className="sr-only">فهرست قطعات برش</caption>
        <thead>
          <tr>
            <th scope="col">ردیف</th>
            <th scope="col">چک</th>
            <th scope="col">قطعات برش</th>
            <th scope="col">تعداد برش</th>
            <th scope="col">کروین</th>
            <th scope="col">قرینه</th>
            <th scope="col">ترکیب برش</th>
            <th scope="col">تیغه</th>
            <th scope="col">الگو</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.node_id} data-testid="sheet-cut-row">
              <td>{toFaDigits(i + 1)}</td>
              <td><span className="p4tick" aria-label="برای علامت‌زدن روی کاغذ چاپی" role="img" /></td>
              <td>{r.name}</td>
              <td>{r.cut_qty_per_unit === null ? UNKNOWN_FA : toFaDigits(r.cut_qty_per_unit)}</td>
              <td>{r.crop_direction || "—"}</td>
              <td>{MIRROR[r.mirror] ?? r.mirror}</td>
              <td>{r.cut_mix_label || "—"}</td>
              <td><Sid id={r.die_revision_id} /></td>
              <td><Sid id={r.pattern_dxf_artifact_id} /></td>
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

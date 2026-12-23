// Page 44 «مرکز مغایرت و تطبیق اطلاعات» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.6): an ERP reconciliation of a
// Rahkaran snapshot against the operational stock lists the differences only (it never adjusts either side). Each
// finding is decided with a resolution type and a note; the reconciliation is signed off by a person other than its
// creator with MFA. Creating a reconciliation is open (DEC-015 (a) and DEC-016 (c) APPROVED; the note comes from the
// one gating table, api/phase06 GATED6, and the server stays the authority); requesting an ERP
// adjustment document is PLANNED (no task route). Control totals are per unit and never money. No price / tax.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, gateOpen, get6, GATED6, K6, PERM6, PLANNED6, send6, type Finding, type Reconciliation } from "../api/phase06";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { countOf, FINDING_STATUS, positive, qty, RECON_STATUS, RESOLUTION, scalarText, shortId, SNAPSHOT_STATUS } from "../lib/labels06";
import { useAllPages } from "../lib/queries06";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Section, ToggleBar } from "./phase05Shared";
import { GateNote, MaterialRef, P6Tabs, SnapshotFreshness } from "./phase06Shared";

type Filter = "all" | "count" | "snapshot" | "open";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "همه" },
  { id: "count", label: "نیازمند شمارش" },
  { id: "snapshot", label: "در انتظار Snapshot جدید" },
  { id: "open", label: "باز — بدون تصمیم" },
];

export function ReconciliationPage({ reconId }: { reconId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM6.reconRead)) {
    return (
      <div className="page" data-testid="page-recon">
        <PageHead page="داده و یکپارچگی · صفحه ۴۴" title="مرکز مغایرت و تطبیق اطلاعات" />
        <p className="state" role="status" data-testid="recon-denied">دسترسی به مغایرت و تطبیق برای نقش شما تعریف نشده است.</p>
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p6fit p6fit--p44" data-testid="page-recon">
      <ReconWorkspace reconId={reconId} />
    </div>
  );
}

function ReconWorkspace({ reconId }: { reconId: string | null }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [filter, setFilter] = useState<Filter>("all");
  const [deciding, setDeciding] = useState<Finding | null>(null);
  const [creating, setCreating] = useState(false);
  // REV-0651: the reconciliation picker and the findings read every page (sign-off needs every finding decided; the
  // toggles filter the whole list), refused past the cap, never cut
  const list = useAllPages([...K6.recon, "list"], "/integration/reconciliations", g6.reconPage);
  const selId = reconId ?? list.data?.items[0]?.reconciliation_id ?? null;
  const one = useQuery({
    queryKey: [...K6.recon, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get6(`/integration/reconciliations/${selId ?? ""}`, g6.recon, undefined, signal),
  });
  const findings = useAllPages([...K6.recon, "findings", selId], `/integration/reconciliations/${selId ?? ""}/findings`, g6.findingPage, {}, !!selId);
  const r: Reconciliation | null = one.data?.data ?? null;
  const version = one.data?.version ?? r?.row_version ?? null;
  const all = findings.data?.items ?? [];
  const shown = all.filter((f) => (filter === "count" ? f.resolution_type === "COUNT_REQUESTED" : filter === "snapshot" ? f.resolution_type === "ERP_ADJUSTMENT_REQUESTED" : filter === "open" ? f.status === "OPEN" : true));
  const qtyDiff = all.filter((f) => positive(f.difference?.replace("-", "")) && f.status === "OPEN").length;
  const dup = all.filter((f) => f.resolution_type === "DUPLICATE_SOURCE_ROW").length;
  const open = all.filter((f) => f.status === "OPEN");
  const known = findings.isSuccess;
  const firstOpen = open[0] ?? null;
  const mayManage = can(PERM6.reconManage);
  const maySign = can(PERM6.reconSignoff);
  const creator = !!r && r.created_by === me?.user.user_id;
  const signWhy = !r ? null : r.status !== "OPEN" ? "این تطبیق باز نیست." : r.open_finding_count > 0 ? "تا همه یافته‌ها تصمیم نگیرند، امضا ممکن نیست." : creator ? "ایجادکننده تطبیق نمی‌تواند آن را امضا کند (چهارچشمی)." : !maySign ? "امضای تطبیق نقش مدیر انبار مواد یا مالک (با MFA) می‌خواهد." : null;
  return (
    <>
      <PageHead
        page="داده و یکپارچگی · صفحه ۴۴"
        title="مرکز مغایرت و تطبیق اطلاعات"
        lead="اختلاف Snapshot راهکاران با موجودی عملیاتی؛ هیچ طرف خودکار اصلاح نمی‌شود."
        actions={
          <>
            <PageInfoButtons
              help={<p>هر تطبیق یک Snapshot ثبت‌شده راهکاران را با موجودی عملیاتی همان لحظه مقایسه می‌کند. هر اختلاف با نوع تصمیم و یادداشت بسته می‌شود؛ اصلاح واقعی با سند اصلاحی در راهکاران و ورود دوباره، یا شمارش در صفحه ۴۹ انجام می‌شود. امضای نهایی با نفر دوم و MFA است.</p>}
              owner="داده و یکپارچگی · مالکیت تصمیم با انبار مواد"
              sources={[
                { label: "سمت ERP", detail: "Snapshot ثبت‌شده راهکاران (فقط خواندنی)" },
                { label: "سمت عملیاتی", detail: "دفتر موجودی و Lotهای همین سامانه" },
                { label: "تصمیم", detail: "نوع تصمیم، یادداشت، شخص و زمان (ممیزی)" },
              ]}
            />
            {mayManage && firstOpen ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { action.reset(); setDeciding(firstOpen); }} data-testid="decide-first">ثبت تصمیم مغایرت</button>
            ) : (
              <DisabledAction primary label="ثبت تصمیم مغایرت" reason={!mayManage ? "تصمیم مغایرت نقش انبار مواد یا کارشناس یکپارچگی داده می‌خواهد." : "یافته باز بدون تصمیمی نیست."} testId="decide-first-disabled" />
            )}
          </>
        }
      />
      <P6Tabs current="recon" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های تطبیق">
        <Kpi label="موارد بررسی باز" value={countOf(known ? open.length : null, findings.isLoading)} note="یافته بدون تصمیم" tone={open.length > 0 ? "critical" : undefined} testId="kpi-open" />
        <Kpi label="مغایرت مقدار" value={countOf(known ? qtyDiff : null, findings.isLoading)} note="اختلاف مقدار باز" tone={qtyDiff > 0 ? "critical" : undefined} testId="kpi-qty" />
        <Kpi label="مورد تکراری" value={countOf(known ? dup : null, findings.isLoading)} note="ردیف تکراری منبع" testId="kpi-dup" />
        <Kpi label="تأیید نهایی دسته" value={r ? toneLabel(RECON_STATUS, r.status).label : "—"} note={r?.signed_off_at ? formatJalaliDateTime(r.signed_off_at) : "امضا نشده"} testId="kpi-signoff" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Section fid="findings" title="فهرست مغایرت و منبع داده" titleId="p44-findings" testId="findings-panel" extra={<ToggleBar value={filter} options={FILTERS} onChange={setFilter} label="فیلتر یافته‌ها" testId="findings-filter" />}>
          {selId ? (
            <DataView query={findings} loading="در حال دریافت یافته‌ها…" errorTitle="یافته‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این تطبیق اختلافی ندارد." }}>
              {() => (
                <TableWrap>
                  <table className="table table--plain" data-testid="findings-table">
                    <thead><tr><th scope="col">مورد</th><th scope="col">شناسه</th><th scope="col">موضوع</th><th scope="col">منبع ERP</th><th scope="col">داده عملیاتی</th><th scope="col">اختلاف</th><th scope="col">وضعیت</th><th scope="col">مالک</th></tr></thead>
                    <tbody>
                      {shown.map((f) => (
                        <tr key={f.reconciliation_finding_id} data-testid="finding-row">
                          <td><bdi dir="ltr">{f.entity_reference}</bdi></td>
                          <td><MaterialRef id={f.material_id} /></td>
                          <td>{f.resolution_type ? RESOLUTION[f.resolution_type] ?? f.resolution_type : "اختلاف مقدار"}</td>
                          <td>{qty(f.erp_value, f.uom)}</td>
                          <td>{qty(f.operational_value, f.uom)}</td>
                          <td><strong>{qty(f.difference, f.uom)}</strong></td>
                          <td>
                            <StatusChip {...toneLabel(FINDING_STATUS, f.status)} />
                            {f.status === "OPEN" && mayManage && r?.status === "OPEN" ? <button type="button" className="btn btn--outline btn--small" onClick={() => { action.reset(); setDeciding(f); }} data-testid="finding-decide">تصمیم</button> : null}
                          </td>
                          <td>{f.decided_by ? <code dir="ltr">{shortId(f.decided_by)}</code> : "انبار مواد"}</td>
                        </tr>
                      ))}
                      {shown.length === 0 && all.length > 0 ? <tr><td colSpan={8} className="table__empty">یافته‌ای با این فیلتر نیست.</td></tr> : null}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          ) : (
            <DataView query={list} loading="در حال دریافت تطبیق‌ها…" errorTitle="تطبیق‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تطبیقی ثبت نشده است.", hint: gateOpen("createReconciliation") ? "برای یک Snapshot ثبت‌شده راهکاران با «تطبیق جدید» شروع کنید." : `ایجاد تطبیق به تصمیم ${(GATED6.createReconciliation ?? []).join("، ")} بسته است.` }}>
              {() => null}
            </DataView>
          )}
          <p className="ruleline ruleline--tight ruleline--danger">تطبیق هرگز ردیفی را حذف یا تاریخچه را بازنویسی نمی‌کند؛ هر تصمیم با یادداشت، شخص و زمان ثبت می‌شود.</p>
        </Section>
        <Section fid="control" title="کنترل مجموع و امضای ورود داده" titleId="p44-control" testId="control-panel">
          <Field label="تطبیق">
            {(id) => (
              <select id={id} className="input" value={selId ?? ""} onChange={(e) => { navigate(`/integration/reconciliation/${e.target.value}`); }} data-testid="recon-select">
                {(list.data?.items ?? []).length === 0 ? <option value="">— تطبیقی نیست —</option> : null}
                {(list.data?.items ?? []).map((x) => <option key={x.reconciliation_id} value={x.reconciliation_id}>{x.snapshot_as_of ? formatJalaliDateTime(x.snapshot_as_of) : shortId(x.reconciliation_id)} · {toneLabel(RECON_STATUS, x.status).label}</option>)}
              </select>
            )}
          </Field>
          <TableWrap>
            <table className="table table--plain" data-testid="control-table">
              <thead><tr><th scope="col">کنترل</th><th scope="col">نتیجه</th></tr></thead>
              <tbody>
                <tr><td>Snapshot راهکاران</td><td>{r?.snapshot_as_of ? formatJalaliDateTime(r.snapshot_as_of) : "—"}</td></tr>
                <tr><td>موجودی عملیاتی در</td><td>{r ? formatJalaliDateTime(r.operational_as_of) : "—"}</td></tr>
                {(r?.control_totals ?? []).map((ct, i) => (
                  <tr key={`${scalarText(ct.uom_label)}-${String(i)}`} data-testid="control-total">
                    <td>مجموع مانده ({scalarText(ct.uom_label ?? ct.uom)})</td>
                    <td>{ct.closing_total === null || ct.closing_total === undefined ? "نامشخص" : toFaDigits(scalarText(ct.closing_total))} · {toFaDigits(scalarText(ct.row_count))} ردیف</td>
                  </tr>
                ))}
                <tr><td>یافته باز / کل</td><td data-testid="control-open">{r ? `${toFaDigits(r.open_finding_count)} / ${toFaDigits(r.finding_count)}` : "—"}</td></tr>
                <tr><td>امضای نهایی</td><td>{r ? <StatusChip {...toneLabel(RECON_STATUS, r.status)} testId="recon-status" /> : "—"}</td></tr>
              </tbody>
            </table>
          </TableWrap>
          <div className="actions6">
            {r && !signWhy ? (
              <button type="button" className="btn btn--primary btn--small" disabled={action.pending || version === null} onClick={() => void action.run((key) => send6(`/integration/reconciliations/${r.reconciliation_id}/sign-off`, g6.recon, undefined, key, version), [K6.recon])} data-testid="recon-signoff">امضای ورود داده (MFA)</button>
            ) : (
              <DisabledAction label="امضای ورود داده" reason={signWhy ?? "تطبیقی انتخاب نشده است."} testId="recon-signoff-disabled" />
            )}
            <DisabledAction label="درخواست سند اصلاحی" reason={PLANNED6.requestErpAdjustment ?? ""} testId="erp-adjust-planned" />
            {mayManage ? <button type="button" className="btn btn--outline btn--small" onClick={() => { action.reset(); setCreating(true); }} data-testid="recon-new">تطبیق جدید</button> : null}
          </div>
          <SnapshotFreshness compact />
          <ActionError error={action.error} />
        </Section>
      </div>
      <Section fid="authority" title="مرجع رسمی و حدود اختیار" titleId="p44-authority" testId="authority-panel">
        <ul className="bullets bullets--tight bullets--grid">
          <li className="bullet"><strong>سند و موجودی رسمی</strong><p>راهکاران مرجع سند و موجودی رسمی در زمان Snapshot است.</p></li>
          <li className="bullet"><strong>گردش، رزرو، GAP و WIP</strong><p>این سامانه مرجع وضعیت عملیاتی است و به‌جای سند ERP معرفی نمی‌شود.</p></li>
          <li className="bullet"><strong>شرط بستن مغایرت</strong><p>تصمیم همه یافته‌ها و امضای نفر دوم (غیر از ایجادکننده) با MFA و ممیزی.</p></li>
          <li className="bullet"><strong>اصلاح اختلاف</strong><p>سند اصلاحی در راهکاران، سپس ورود دوباره و تطبیق تازه؛ یا شمارش در صفحه ۴۹.</p></li>
        </ul>
      </Section>
      {deciding ? <DecideDialog finding={deciding} onClose={() => { setDeciding(null); }} /> : null}
      {creating ? <CreateDialog onClose={() => { setCreating(false); }} /> : null}
    </>
  );
}

function DecideDialog({ finding, onClose }: { finding: Finding; onClose: () => void }) {
  const action = useAction();
  const [type, setType] = useState("EXPLAINED");
  const [note, setNote] = useState("");
  return (
    <Dialog title={`تصمیم مغایرت ${finding.entity_reference}`} onClose={onClose} testId="decide-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send6(`/integration/reconciliation-findings/${finding.reconciliation_finding_id}/decide`, g6.finding, { resolution_type: type, note: note.trim() }, key, finding.row_version), [K6.recon]).then((r) => { if (r) onClose(); }); }}>
        <p className="lead">ERP {qty(finding.erp_value, finding.uom)} · عملیاتی {qty(finding.operational_value, finding.uom)} · اختلاف {qty(finding.difference, finding.uom)}</p>
        <Field label="نوع تصمیم">
          {(id) => (
            <select id={id} className="input" value={type} onChange={(e) => { setType(e.target.value); }} data-testid="decide-type">
              {Object.entries(RESOLUTION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
        </Field>
        <Field label="یادداشت (در ممیزی ثبت می‌شود)">{(id) => <textarea id={id} className="input" rows={3} value={note} onChange={(e) => { setNote(e.target.value); }} data-testid="decide-note" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={action.pending || note.trim().length < 3} data-testid="decide-submit">ثبت تصمیم</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const snaps = useAllPages([...K6.snapshots, "list"], "/warehouse/source-snapshots", g6.snapshotPage);
  const [sid, setSid] = useState("");
  return (
    <Dialog title="تطبیق جدید" onClose={onClose} testId="recon-new-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send6("/integration/reconciliations", g6.recon, { source_snapshot_id: sid }, key), [K6.recon]).then((r) => { if (r) { onClose(); navigate(`/integration/reconciliation/${r.data.reconciliation_id}`); } }); }}>
        <GateNote decisions={GATED6.createReconciliation ?? []} testId="recon-gate-note" />
        <Field label="Snapshot راهکاران">
          {(id) => (
            <select id={id} className="input" value={sid} onChange={(e) => { setSid(e.target.value); }} data-testid="recon-snapshot">
              <option value="">— انتخاب —</option>
              {(snaps.data?.items ?? []).map((s) => <option key={s.source_snapshot_id} value={s.source_snapshot_id}>{s.as_of ? formatJalaliDateTime(s.as_of) : shortId(s.source_snapshot_id)} · {toneLabel(SNAPSHOT_STATUS, s.status).label}</option>)}
            </select>
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={action.pending || !sid} data-testid="recon-create">ایجاد تطبیق</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

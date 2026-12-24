// Page 18 «جداسازی و رزرو مواد» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.1; the 13_20 engineering template of
// pages 13-17): one serial's separation from its released BOM, its lines with the reserved / issued / short
// quantities, the lot lookup (keyboard scan), raising a GAP for an uncovered rest and the reserve / issue actions.
// The gating comes from the one table of api/phase06: reserving (DEC-015 (a), DEC-017 (b), DEC-096 (a) exact match,
// DEC-097 (a), all APPROVED) is a real call for warehouse.reservation.confirm; the issue (warehouse.issue.post, matrix
// v6.1: warehouse officer / manager; DEC-015 (a) APPROVED) is a real call against the serial's active reservations. The
// «انبار آزاد / انبار سبز / GAP» figures come from getWarehouseAvailability (DEC-015 (a)) and the GAP cases.
import { useQueries, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, get6, GATED6, K6, PERM6, send6, type Reservation, type Separation, type SeparationLine } from "../api/phase06";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { decSum } from "../lib/labels05";
import { LINE_STATE, LOT_STATUS, positive, qty, ROLE_FA, SEP_STATUS, shortId } from "../lib/labels06";
import { fetchAllOptions } from "../lib/paging";
import { materialOf, useAllPages, useMaterials } from "../lib/queries06";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Cards, Denied, Gate, InfoButtons, Kpis, Process, SearchField, Shell, StatusFilter, TablePanel, Tasks, Visual } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { GateNote, MaterialRef, SnapshotFreshness } from "./phase06Shared";

export function SeparationPage({ separationId }: { separationId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM6.reservationRead)) return <Denied testId="separation-page" page="صفحه ۱۸ · فاز ۶" title="جداسازی و رزرو مواد" />;
  return <SeparationView separationId={separationId} />;
}

const RULES = "انبار سبز رزرو فیزیکی است، نه موجودی آزاد. فقط Lot مجاز (آزادشده از QA) با گرید و مالک دقیقاً هم‌خوان رزرو می‌شود (DEC-096 مصوب). کسری پوشش‌نشده به پرونده GAP می‌رود. حواله فقط از رزرو و با ثبت در دفتر موجودی؛ تطبیق با راهکاران در صفحه ۴۴.";

function SeparationView({ separationId }: { separationId: string | null }) {
  const { can } = useAuth();
  const action = useAction();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  const [dialog, setDialog] = useState<"new" | "cancel" | "issue" | { gap: SeparationLine } | null>(null);
  // REV-0651: the separation picker, the GAPs / reservations of the serial and the hold count read every page
  const list = useAllPages([...K6.separations, "list"], "/warehouse/separations", g6.separationPage, { status: status || undefined });
  const selId = separationId ?? list.data?.items[0]?.separation_id ?? null;
  const one = useQuery({
    queryKey: [...K6.separations, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get6(`/warehouse/separations/${selId ?? ""}`, g6.separation, undefined, signal),
  });
  const s: Separation | null = one.data?.data ?? null;
  const version = one.data?.version ?? s?.row_version ?? null;
  const lines = s?.lines ?? [];
  const shown = lines.filter((l) => !term.trim() || l.material_id.startsWith(term.trim()) || (ROLE_FA[l.material_role] ?? l.material_role).includes(term.trim()));
  const full = lines.filter((l) => l.state === "RESERVED" || l.state === "ISSUED").length;
  const short = lines.filter((l) => positive(l.shortage_qty)).length;
  const holds = useQuery({
    queryKey: [...K6.separations, "holds", s?.separation_id],
    enabled: !!s && can(PERM6.stockRead),
    queryFn: async ({ signal }) => {
      const mats = new Set(lines.map((l) => l.material_id));
      const reads = [...mats].flatMap((m) => ["QUARANTINE", "ON_HOLD"].map(async (q) => (await fetchAllOptions(async (p) => (await get6("/warehouse/lots", g6.lotPage, { quality_status: q, material_id: m, ...p }, signal)).data, 20)).items.length));
      return (await Promise.all(reads)).reduce((a, b) => a + b, 0);
    },
  });
  // REV-0652: the visual panel shows the material the user picks (default: the first BOM line) and names it
  const [pickedLine, setPickedLine] = useState<string | null>(null);
  const first = lines.find((l) => l.separation_line_id === pickedLine) ?? lines[0] ?? null;
  const avail = useQuery({
    queryKey: [...K6.separations, "avail", first?.material_id],
    enabled: !!first && can(PERM6.stockRead),
    queryFn: async ({ signal }) => (await get6("/warehouse/availability", g6.availability, { material_id: first?.material_id }, signal)).data,
  });
  const gaps = useAllPages([...K6.separations, "gaps"], "/warehouse/gaps", g6.gapPage, { serial_id: s?.serial_id }, !!s && can(PERM6.gapRead));
  const resIds = lines.flatMap((l) => l.reservation_ids);
  const res = useAllPages([...K6.separations, "res", resIds.length], "/warehouse/reservations", g6.reservationPage, { serial_id: s?.serial_id }, !!s && resIds.length > 0);
  const lotIds = [...new Set((res.data?.items ?? []).map((r) => r.material_lot_id))];
  const lotQs = useQueries({ queries: lotIds.map((id) => ({ queryKey: [...K6.stock, "lot", id], queryFn: async ({ signal }: { signal: AbortSignal }) => (await get6(`/warehouse/lots/${id}`, g6.lot, undefined, signal)).data })) });
  const gradeOf = (l: SeparationLine) => {
    const ids = (res.data?.items ?? []).filter((r) => r.separation_line_id === l.separation_line_id).map((r) => r.material_lot_id);
    const g = lotQs.map((q) => q.data).filter((x) => x && ids.includes(x.material_lot_id)).map((x) => x?.grade_text ?? "بدون گرید");
    return g.length === 0 ? "—" : [...new Set(g)].join("، ");
  };
  const freeSum = first ? decSum((avail.data?.balances ?? []).map((b) => b.free_qty)) : null;
  const resSum = first ? decSum((avail.data?.balances ?? []).map((b) => b.reserved_qty)) : null;
  const gapOpen = first ? decSum((gaps.data?.items ?? []).filter((g) => g.material_id === first.material_id && ["OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED"].includes(g.state)).map((g) => g.qty_open)) : null;
  const base = s ? `/warehouse/separations/${s.separation_id}` : "";
  const inv = [K6.separations, K6.stock, K6.gaps];
  const mayConfirm = can(PERM6.reservationConfirm);
  // the issue posts only against this separation's active (not suspended) reservations
  const issuable = (res.data?.items ?? []).filter((r) => r.separation_id === s?.separation_id && (r.state === "RESERVED" || r.state === "PARTIALLY_ISSUED") && !r.suspended);
  const issueWhy = !can(PERM6.issuePost)
    ? "حواله به تولید نقش کارشناس یا مدیر انبار مواد می‌خواهد (warehouse.issue.post)."
    : !s || s.status !== "OPEN"
      ? "جداسازی باز انتخاب نشده است."
      : (GATED6.issueSeparation ?? []).length > 0
        ? `حواله تا تصمیم ${(GATED6.issueSeparation ?? []).join("، ")} بسته است.`
        : issuable.length === 0
          ? (GATED6.reserveSeparation ?? []).length > 0
            ? `رزرو فعالی برای حواله نیست (رزرو تا تصمیم ${(GATED6.reserveSeparation ?? []).join("، ")} بسته است).`
            : "رزرو فعالی برای حواله نیست؛ ابتدا «رزرو منتخب» را بزنید."
          : null;
  const reserve = () => {
    if (!s) return;
    void action.run((key) => send6(`${base}/reserve`, g6.separation, { separation_line_ids: lines.filter((l) => positive(l.shortage_qty)).map((l) => l.separation_line_id), note: "" }, key, version), inv);
  };
  const step = s ? (s.status === "CLOSED" ? 5 : lines.some((l) => l.state === "ISSUED" || l.state === "PARTIALLY_ISSUED") ? 4 : full > 0 ? 3 : 2) : null;
  return (
    <Shell
      testId="separation-page"
      page="صفحه ۱۸"
      chip="18"
      head={
        <P3Head
          page="صفحه ۱۸ · فاز ۶ · انبار و مواد"
          title="جداسازی و رزرو مواد"
          lead="رزرو مواد با گرید مشتری و تفکیک Lot؛ کسری به پرونده GAP."
          actions={
            <>
              <InfoButtons owner="مالک: انبار و مواد. منبع: BOM آزادشده بسته فنی سریال، دفتر موجودی و رزروهای همین سامانه؛ موجودی رسمی Snapshot راهکاران است." rules={RULES} />
              {mayConfirm ? (
                <button type="button" className="btn btn--primary btn--compact" disabled={!s || s.status !== "OPEN" || action.pending || version === null} onClick={reserve} data-testid="sep-reserve">رزرو منتخب</button>
              ) : (
                <DisabledAction primary label="رزرو منتخب" reason="رزرو نقش کارشناس یا مدیر انبار مواد می‌خواهد." testId="sep-reserve-disabled" />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه جداسازی">
          <IconKpi icon="clipboard" label="اقلام BOM" value={s ? toFaDigits(lines.length) : "—"} note="ردیف‌های BOM آزادشده" testId="kpi-sep-lines" />
          <IconKpi icon="check" label="رزرو کامل" value={s ? toFaDigits(full) : "—"} note="ردیف با رزرو یا تحویل کامل" tone="good" testId="kpi-sep-full" />
          <IconKpi icon="alert" label="کسری‌ها" value={s ? toFaDigits(short) : "—"} note="ردیف با مقدار پوشش‌نشده" tone={short > 0 ? "critical" : undefined} testId="kpi-sep-short" />
          <IconKpi icon="quality" label="Hold کیفی" value={!s ? "—" : !can(PERM6.stockRead) ? "—" : holds.isPending ? "…" : holds.isSuccess ? toFaDigits(holds.data) : "—"} note="Lot قرنطینه یا Hold همین مواد" tone="warn" testId="kpi-sep-hold" />
        </Kpis>
      }
      filters={
        <>
          <Field label="شناسه محصول / سریال (جداسازی)">
            {(id) => (
              <select id={id} className="input" value={selId ?? ""} onChange={(e) => { if (e.target.value) navigate(`/warehouse/separations/${e.target.value}`); }} data-testid="sep-select">
                {(list.data?.items ?? []).length === 0 ? <option value="">جداسازی ثبت نشده</option> : null}
                {(list.data?.items ?? []).map((x) => <option key={x.separation_id} value={x.separation_id}>{x.separation_no} · سریال {x.serial_id.slice(0, 8)}</option>)}
              </select>
            )}
          </Field>
          <StatusFilter value={status} onChange={setStatus} options={SEP_STATUS} />
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            { label: "انبار سبز رزرو فیزیکی است؛ موجودی آزاد نیست.", ok: true },
            { label: "Lot نامناسب برای گرید سفارش رزرو نمی‌شود (DEC-096 مصوب: فقط هم‌گرید).", ok: true },
            { label: "صدور مواد باید در Ledger ثبت و با ERP تطبیق شود.", ok: null },
          ]}
          note="رزرو و حواله فقط با نقش انبار و قاعده مصوب."
          extra={
            <>
              <GateNote compact decisions={GATED6.reserveSeparation ?? []} testId="sep-gate-note" />
              <div className="actions6">
                {issueWhy ? (
                  <DisabledAction label="تأیید تحویل (حواله)" reason={issueWhy} testId="sep-issue-disabled" />
                ) : (
                  <button type="button" className="btn btn--outline btn--compact" onClick={() => { action.reset(); setDialog("issue"); }} data-testid="sep-issue">تأیید تحویل (حواله)</button>
                )}
                {s && s.status === "OPEN" && mayConfirm ? <button type="button" className="btn btn--danger-outline btn--compact" onClick={() => { setDialog("cancel"); }} data-testid="sep-cancel">لغو جداسازی</button> : null}
              </div>
              <ActionError error={action.error} />
            </>
          }
        />
      }
      visual={
        <Visual title="نمای موجودی ماده منتخب" id="p18-vis" aside={<MaterialPicker lines={lines} value={first?.separation_line_id ?? null} onChange={setPickedLine} />}>
          <SnapshotFreshness compact />
          <ul className="p6flow" aria-label={first ? `انبار آزاد، انبار سبز و GAP ماده ${ROLE_FA[first.material_role] ?? first.material_role}` : "انبار آزاد، انبار سبز و GAP"} data-testid="sep-diagram">
            <li className="p6flow__box"><span>انبار آزاد</span><strong>{!first ? "—" : !can(PERM6.stockRead) ? "—" : avail.isError ? "نامشخص" : qty(freeSum ?? (avail.isPending ? null : "0"), first.uom)}</strong><small>قابل استفاده (DEC-015)</small></li>
            <li className="p6flow__box"><span>انبار سبز</span><strong>{!first ? "—" : qty(resSum ?? (avail.isPending ? null : "0"), first.uom)}</strong><small>رزرو شده</small></li>
            <li className="p6flow__box p6flow__box--gap"><span>GAP</span><strong>{!first ? "—" : qty(gapOpen ?? (gaps.isPending ? null : "0"), first.uom)}</strong><small>کسری باز</small></li>
          </ul>
          <Cards
            items={[
              { label: "سریال", value: s ? <a href={`#/serials/${s.serial_id}`} className="code-id" dir="ltr">{s.serial_id.slice(0, 8)}</a> : "—" },
              { label: "گرید سفارش", value: s ? (s.required_grade_text ?? "بدون گرید") : "—" },
              { label: "بسته فنی", value: s ? <code dir="ltr" className="code-id">{s.technical_package_id.slice(0, 8)}</code> : "—" },
              { label: "وضعیت جداسازی", value: s ? <StatusChip {...toneLabel(SEP_STATUS, s.status)} testId="sep-status" /> : "—" },
              { label: "شماره جداسازی", value: s ? <bdi dir="ltr" data-testid="sep-no">{s.separation_no}</bdi> : "—" },
              { label: "تاریخ نیاز", value: <span className="muted">از برنامه (صفحه ۳۱)</span> },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="اقلام جداسازی"
          id="p18-table"
          actions={
            <>
              <LotScan />
              {can(PERM6.reservationRequest) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("new"); }} data-testid="sep-new"><Icon name="plus" size={16} />جداسازی جدید</button> : null}
            </>
          }
        >
          <DataView query={list} loading="در حال دریافت جداسازی‌ها…" errorTitle="جداسازی‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "جداسازی‌ای ثبت نشده است.", hint: "برای سریال آزادشده با «جداسازی جدید» شروع کنید." }}>
            {() => (
              <TableWrap>
                <table className="p3table" data-testid="sep-table">
                  <thead><tr><th scope="col">ماده</th><th scope="col">کد</th><th scope="col">نیاز BOM</th><th scope="col">گرید Lot</th><th scope="col">رزرو قطعی</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                  <tbody>
                    {shown.map((l) => (
                      <tr key={l.separation_line_id} data-testid="sep-row">
                        <td>{ROLE_FA[l.material_role] ?? l.material_role}</td>
                        <td><MaterialRef id={l.material_id} /></td>
                        <td>{qty(l.required_qty, l.uom)}{l.bom_uom !== l.uom ? <small className="cell-sub">BOM: {qty(l.bom_qty, l.bom_uom)}</small> : null}</td>
                        <td>{gradeOf(l)}</td>
                        <td>{qty(l.reserved_qty, l.uom)}</td>
                        <td><StatusChip {...toneLabel(LINE_STATE, l.state)} />{positive(l.shortage_qty) ? <small className="cell-sub">کسری {qty(l.shortage_qty, l.uom)}</small> : null}</td>
                        <td>
                          {l.gap_case_id ? (
                            <a href={`#/warehouse/gaps/${l.gap_case_id}`} className="btn btn--outline btn--small" data-testid="sep-gap-link">پرونده GAP</a>
                          ) : positive(l.shortage_qty) && can(PERM6.gapManage) && s?.status === "OPEN" ? (
                            <button type="button" className="btn btn--outline btn--small" onClick={() => { setDialog({ gap: l }); }} data-testid="sep-raise-gap">ثبت GAP</button>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                    {s && shown.length === 0 ? <tr><td colSpan={7} className="table__empty">ردیفی با این جستجو نیست.</td></tr> : null}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        </TablePanel>
      }
      tasks={<Tasks items={[...lines.filter((l) => positive(l.shortage_qty) && !l.gap_case_id).map((l) => `کسری ${qty(l.shortage_qty, l.uom)} بدون پرونده GAP.`), "گرید Lot برای سفارش A+ باید قابل استفاده باشد (DEC-096).", "موجودی Snapshot راهکاران ممکن است تأخیر داشته باشد."]} />}
      process={<Process steps={["BOM", "رزرو Lot", "انبار سبز", "تحویل"]} current={step} />}
    >
      {dialog === "new" ? <NewSeparation onClose={() => { setDialog(null); }} /> : null}
      {dialog === "cancel" && s ? <ReasonDialog title="لغو جداسازی" submitLabel="لغو جداسازی" danger action={action} testId="sep-cancel-dialog" onClose={() => { setDialog(null); }} onSubmit={async (reason) => !!(await action.run((key) => send6(`${base}/cancel`, g6.separation, { reason }, key, version), inv))} /> : null}
      {dialog === "issue" && s ? <IssueDialog separation={s} version={version} reservations={issuable} onClose={() => { setDialog(null); }} /> : null}
      {dialog && typeof dialog === "object" && s ? <RaiseGap serialId={s.serial_id} line={dialog.gap} onClose={() => { setDialog(null); }} /> : null}
    </Shell>
  );
}

function NewSeparation({ onClose }: { onClose: () => void }) {
  const act = useAction();
  const [serial, setSerial] = useState("");
  const [note, setNote] = useState("");
  const ok = /^[0-9a-f-]{36}$/i.test(serial.trim());
  return (
    <Dialog title="جداسازی جدید" onClose={onClose} testId="sep-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6("/warehouse/separations", g6.separation, { serial_id: serial.trim(), note: note.trim() }, key), [K6.separations]).then((r) => { if (r) { onClose(); navigate(`/warehouse/separations/${r.data.separation_id}`); } });
        }}
      >
        <Field label="شناسه سریال" hint="شناسه سریال آزادشده برای برنامه (از مرکز کنترل سریال). ردیف‌ها از BOM آزادشده بسته فنی همان سریال ساخته می‌شوند.">
          {(id, hint) => <input id={id} aria-describedby={hint} className="input" dir="ltr" value={serial} onChange={(e) => { setSerial(e.target.value); }} data-testid="sep-serial" />}
        </Field>
        <Field label="یادداشت">{(id) => <input id={id} className="input" value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || !ok} data-testid="sep-create">ساخت جداسازی</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** The issue to production (issueSeparation, warehouse.issue.post; DEC-015 (a) APPROVED): a quantity per active
 * reservation, never more than its reserved rest (the server refuses ISSUE_EXCEEDS_RESERVATION). */
function IssueDialog({ separation, version, reservations, onClose }: { separation: Separation; version: number | null; reservations: readonly Reservation[]; onClose: () => void }) {
  const act = useAction();
  const [qtys, setQtys] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const items = reservations.map((r) => ({ reservation_id: r.reservation_id, qty: (qtys[r.reservation_id] ?? "").trim() })).filter((x) => x.qty !== "");
  return (
    <Dialog title={`حواله جداسازی ${separation.separation_no}`} onClose={onClose} testId="sep-issue-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6(`/warehouse/separations/${separation.separation_id}/issue`, g6.separation, { items, note: note.trim() }, key, version), [K6.separations, K6.stock]).then((r) => { if (r) onClose(); });
        }}
      >
        <TableWrap>
          <table className="table table--plain" data-testid="sep-issue-lines">
            <thead><tr><th scope="col">ماده</th><th scope="col">رزرو / تحویل‌شده</th><th scope="col">مقدار حواله</th></tr></thead>
            <tbody>
              {reservations.map((r) => (
                <tr key={r.reservation_id}>
                  <td><MaterialRef id={r.material_id} /></td>
                  <td>{qty(r.qty, r.uom)} / {qty(r.issued_qty, r.uom)}</td>
                  <td><input className="input input--narrow" inputMode="decimal" aria-label={`مقدار حواله (${r.uom})`} value={qtys[r.reservation_id] ?? ""} onChange={(e) => { setQtys({ ...qtys, [r.reservation_id]: e.target.value }); }} data-testid="sep-issue-qty" /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
        <Field label="یادداشت">{(id) => <input id={id} className="input" value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || items.length === 0 || version === null} data-testid="sep-issue-submit">ثبت حواله</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function RaiseGap({ serialId, line, onClose }: { serialId: string; line: SeparationLine; onClose: () => void }) {
  const act = useAction();
  const [q, setQ] = useState(line.shortage_qty);
  const [note, setNote] = useState("");
  return (
    <Dialog title="ثبت پرونده GAP" onClose={onClose} testId="gap-raise-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6("/warehouse/gaps", g6.gap, { separation_line_id: line.separation_line_id, serial_id: serialId, material_id: line.material_id, qty: q.trim(), uom: line.uom, note: note.trim() }, key), [K6.separations, K6.gaps]).then((r) => { if (r) onClose(); });
        }}
      >
        <p className="lead">کسری پوشش‌نشده این ردیف: {qty(line.shortage_qty, line.uom)}. مقدار GAP از کسری بیشتر نمی‌شود.</p>
        <Field label={`مقدار کسری (${line.uom})`}>{(id) => <input id={id} className="input" inputMode="decimal" value={q} onChange={(e) => { setQ(e.target.value); }} data-testid="gap-qty" />}</Field>
        <Field label="یادداشت">{(id) => <input id={id} className="input" value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || !q.trim()} data-testid="gap-submit">ثبت GAP</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** «اسکن رول/بارکد»: a keyboard / scanner input (C-242) that looks a lot up by its number (listMaterialLots?lot_no=). */
function LotScan() {
  const { can } = useAuth();
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");
  const q = useQuery({
    queryKey: [...K6.stock, "scan", term],
    enabled: term !== "" && can(PERM6.stockRead),
    queryFn: async ({ signal }) => (await get6("/warehouse/lots", g6.lotPage, { lot_no: term, page_size: 5 }, signal)).data,
  });
  if (!can(PERM6.stockRead)) return null;
  const hit = q.data?.items[0];
  return (
    <form className="scan6" role="search" aria-label="اسکن رول یا بارکد" onSubmit={(e) => { e.preventDefault(); setTerm(text.trim()); }}>
      <label className="sr-only" htmlFor="lot-scan">اسکن رول/بارکد (شماره Lot)</label>
      <input id="lot-scan" className="input input--narrow" dir="ltr" placeholder="اسکن رول/بارکد" value={text} onChange={(e) => { setText(e.target.value); }} data-testid="lot-scan" />
      <span className="scan6__out" role="status" data-testid="lot-scan-result">
        {term === "" ? null : q.isPending ? "…" : hit ? <>{hit.lot_no}: <StatusChip {...toneLabel(LOT_STATUS, hit.quality_status)} /> {hit.grade_text ?? "بدون گرید"}</> : "Lot پیدا نشد."}
      </span>
    </form>
  );
}

/** REV-0652: which BOM line the visual panel describes (its role and material), selectable when there are several. */
export function MaterialPicker({ lines, value, onChange }: { lines: readonly SeparationLine[]; value: string | null; onChange: (id: string) => void }) {
  const mats = useMaterials();
  const cur = lines.find((l) => l.separation_line_id === value) ?? null;
  if (!cur) return null;
  const name = (l: SeparationLine) => `${ROLE_FA[l.material_role] ?? l.material_role} · ${materialOf(mats.data?.items, l.material_id)?.code ?? shortId(l.material_id)}`;
  if (lines.length < 2) {
    return <p className="p6pick" data-testid="sep-material">ماده منتخب: <strong>{ROLE_FA[cur.material_role] ?? cur.material_role}</strong> <MaterialRef id={cur.material_id} /></p>;
  }
  return (
    <label className="p6pick" data-testid="sep-material">
      <span>ماده منتخب:</span>
      <select className="input input--narrow" value={cur.separation_line_id} onChange={(e) => { onChange(e.target.value); }} data-testid="sep-material-select">
        {lines.map((l) => <option key={l.separation_line_id} value={l.separation_line_id}>{name(l)}</option>)}
      </select>
    </label>
  );
}

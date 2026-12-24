// Page 19 «کسری‌ها و پرونده GAP» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.2; the 13_20 template): the GAP cases with
// their open quantity, state, ETA history (read only: an ETA never reduces the open quantity) and the warehouse
// receipt allocations (WH-04: only a confirmed warehouse receipt reduces a GAP). Raise and refer-to-supply are
// routed; close / cancel follow DEC-098 (a) APPROVED: a GAP closes only at qty_open = 0 (only warehouse receipts lower
// it; the close button is disabled with that reason before) and is cancelled with a reason. «بحرانی» / «اولویت» need a priority rule that
// does not exist (question C): shown as not decided, never guessed. Supply orders / ETA entry are PLANNED (DEC-104).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g6, get6, GATED6, K6, PERM6, PLANNED6, send6, type GapCase } from "../api/phase06";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { GAP_STATE, qty } from "../lib/labels06";
import { useAllPages, usePaging } from "../lib/queries06";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Cards, Denied, Gate, InfoButtons, Kpis, Process, SearchField, Shell, StatusFilter, TablePanel, Tasks, Visual } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { GateNote, MaterialRef, P6Pager } from "./phase06Shared";

export function GapPage({ gapId }: { gapId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM6.gapRead)) return <Denied testId="gap-page" page="صفحه ۱۹ · فاز ۶" title="کسری‌ها و پرونده GAP" />;
  return <GapView gapId={gapId} />;
}

const RULES = "GAP فقط با تخصیص رسید تأییدشده انبار کم می‌شود؛ وعده تأمین (ETA) هرگز مقدار باز را کم نمی‌کند. بستن فقط در مقدار باز صفر و لغو با دلیل (DEC-098 مصوب). اولویت و «بحرانی» قاعده مصوب ندارند.";
const OPEN_STATES = ["OPEN", "REFERRED_TO_SUPPLY", "SUPPLY_ANNOUNCED"];
const PRIORITY = "قاعده اولویت تصویب نشده";

function GapView({ gapId }: { gapId: string | null }) {
  const { can } = useAuth();
  const action = useAction();
  const [state, setState] = useState("");
  const [term, setTerm] = useState("");
  const [serial, setSerial] = useState("");
  const [dialog, setDialog] = useState<"raise" | "close" | "cancel" | null>(null);
  const serialId = /^[0-9a-f-]{36}$/i.test(serial.trim()) ? serial.trim() : undefined;
  // REV-0651: the table is cursor-paged; the KPIs read every GAP (all pages; refused past the cap: then «—»)
  const paging = usePaging({ state, serialId });
  const list = useQuery({
    queryKey: [...K6.gaps, "list", state, serialId, paging.cursor],
    queryFn: async ({ signal }) => (await get6("/warehouse/gaps", g6.gapPage, { state: state || undefined, serial_id: serialId, cursor: paging.cursor, page_size: 50 }, signal)).data,
  });
  const every = useAllPages([...K6.gaps, "kpi"], "/warehouse/gaps", g6.gapPage);
  const all = list.data?.items ?? [];
  const selId = gapId ?? all[0]?.gap_case_id ?? null;
  const one = useQuery({
    queryKey: [...K6.gaps, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get6(`/warehouse/gaps/${selId ?? ""}`, g6.gap, undefined, signal),
  });
  const g: GapCase | null = one.data?.data ?? null;
  const version = one.data?.version ?? g?.row_version ?? null;
  const base = g ? `/warehouse/gaps/${g.gap_case_id}` : "";
  const inv = [K6.gaps, K6.separations];
  const shown = all.filter((x) => !term.trim() || x.gap_no.includes(term.trim()) || x.serial_id.startsWith(term.trim()));
  const whole = every.data?.items ?? [];
  const open = whole.filter((x) => OPEN_STATES.includes(x.state));
  const changed = whole.filter((x) => x.eta_revision_count > 1).length;
  const awaiting = whole.filter((x) => x.state === "SUPPLY_ANNOUNCED").length;
  const fig = (n: number) => (every.isPending ? "…" : every.isSuccess ? toFaDigits(n) : "—");
  const mayManage = can(PERM6.gapManage);
  const mayClose = can(PERM6.gapClose);
  const mayCancel = can(PERM6.gapCancel); // DEC-098 (a): warehouse manager only (matrix v6.2)
  const step = g ? (g.state === "OPEN" ? 1 : g.state === "REFERRED_TO_SUPPLY" ? 2 : g.state === "SUPPLY_ANNOUNCED" ? 3 : 5) : null;
  return (
    <Shell
      testId="gap-page"
      page="صفحه ۱۹"
      chip="19"
      head={
        <P3Head
          page="صفحه ۱۹ · فاز ۶ · انبار و مواد"
          title="کسری‌ها و پرونده GAP"
          lead="کنترل چرخه کسری از کشف تا دریافت واقعی انبار."
          actions={
            <>
              <InfoButtons owner="مالک: انبار و مواد؛ پیگیری با تأمین. منبع: پرونده‌های GAP، رسیدهای انبار و تاریخچه وعده تأمین." rules={RULES} />
              {mayManage ? (
                <button type="button" className="btn btn--primary btn--compact" onClick={() => { action.reset(); setDialog("raise"); }} data-testid="gap-new">ایجاد GAP</button>
              ) : (
                <DisabledAction primary label="ایجاد GAP" reason="ثبت GAP نقش کارشناس یا مدیر انبار مواد می‌خواهد." testId="gap-new-disabled" />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه پرونده‌های GAP">
          <IconKpi icon="alert" label="GAP باز" value={fig(open.length)} note="باز، در تأمین یا اعلام تحویل" tone={open.length > 0 ? "critical" : undefined} testId="kpi-gap-open" />
          <IconKpi icon="priority" label="بحرانی" value="—" note={PRIORITY} tone="later" testId="kpi-gap-critical" />
          <IconKpi icon="clock" label="وعده تغییر یافته" value={fig(changed)} note="بیش از یک بازنگری ETA" tone="warn" testId="kpi-gap-eta" />
          <IconKpi icon="inbox" label="در انتظار تأیید انبار" value={fig(awaiting)} note="تحویل اعلام شده؛ رسید ثبت نشده" testId="kpi-gap-await" />
        </Kpis>
      }
      filters={
        <>
          <Field label="شناسه محصول / سریال">
            {(id) => <input id={id} className="input" dir="ltr" value={serial} placeholder="شناسه سریال" onChange={(e) => { setSerial(e.target.value); }} data-testid="gap-serial-filter" />}
          </Field>
          <StatusFilter value={state} onChange={setState} options={GAP_STATE} />
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            { label: "تأمین فقط وعده/رسید پیشنهادی ثبت می‌کند.", ok: true },
            { label: "فقط انبار رسید واقعی را تأیید می‌کند.", ok: true },
            { label: "GAP با وعده شفاهی بسته نمی‌شود.", ok: true },
          ]}
          note="بستن فقط وقتی رسید انبار کل کسری را پوشانده باشد (مقدار باز صفر)؛ لغو فقط مدیر انبار با دلیل (DEC-098 مصوب)."
          extra={
            <>
              <GateNote compact decisions={GATED6.closeGapCase ?? []} testId="gap-gate-note" />
              <ActionError error={action.error} />
            </>
          }
        />
      }
      visual={
        <Visual title="گردش پرونده کسری" id="p19-vis">
          <ol className="p6flow" aria-label="گردش پرونده کسری" data-testid="gap-flow">
            <li className={g?.state === "OPEN" ? "p6flow__box p6flow__box--on" : "p6flow__box"}><span>کسری</span><strong>{g ? qty(g.qty_open, g.uom) : "—"}</strong><small>مقدار باز</small></li>
            <li className={g?.state === "REFERRED_TO_SUPPLY" ? "p6flow__box p6flow__box--on" : "p6flow__box"}><span>تأمین</span><strong>{g?.latest_eta ? formatJalaliDate(g.latest_eta) : "بدون وعده"}</strong><small>آخرین وعده</small></li>
            <li className={g?.state === "SUPPLY_ANNOUNCED" ? "p6flow__box p6flow__box--on" : "p6flow__box"}><span>انبار</span><strong>{g ? toFaDigits(g.receipt_allocations.length) : "—"}</strong><small>رسید تأییدشده</small></li>
          </ol>
          <p className="p6warn" data-testid="gap-note">تا تأیید دریافت واقعی، پرونده کسری باز می‌ماند؛ وعده تأمین ≠ دریافت انبار.</p>
          <Cards
            items={[
              { label: "Serial", value: g ? <a href={`#/serials/${g.serial_id}`} className="code-id" dir="ltr">{g.serial_id.slice(0, 8)}</a> : "—" },
              { label: "مرجع کسری", value: g ? <bdi dir="ltr" data-testid="gap-no">{g.gap_no}</bdi> : "—" },
              { label: "ماده", value: g ? <MaterialRef id={g.material_id} /> : "—" },
              { label: "مقدار کسری", value: g ? `${qty(g.qty_open, g.uom)} از ${qty(g.qty_original, g.uom)}` : "—" },
              { label: "اولویت", value: <span className="muted">{PRIORITY}</span> },
              { label: "آخرین وعده", value: g ? (g.latest_eta ? formatJalaliDate(g.latest_eta) : "در انتظار تأمین") : "—" },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="GAPهای مرتبط"
          id="p19-table"
          actions={
            g && OPEN_STATES.includes(g.state) ? (
              <>
                {mayManage && g.state === "OPEN" ? <button type="button" className="btn btn--primary btn--compact" disabled={action.pending || version === null} onClick={() => void action.run((key) => send6(`${base}/refer`, g6.gap, {}, key, version), inv)} data-testid="gap-refer">ارجاع به تأمین</button> : null}
                {mayClose ? (
                  Number(g.qty_open) > 0 ? (
                    <DisabledAction label="بستن" reason="بستن فقط وقتی مقدار باز صفر است؛ فقط رسید انبار مقدار باز را کم می‌کند (DEC-098)." testId="gap-close-disabled" />
                  ) : (
                    <button type="button" className="btn btn--outline btn--compact" disabled={version === null} onClick={() => { action.reset(); setDialog("close"); }} data-testid="gap-close">بستن</button>
                  )
                ) : null}
                {mayCancel ? (
                  <button type="button" className="btn btn--danger-outline btn--compact" disabled={version === null} onClick={() => { action.reset(); setDialog("cancel"); }} data-testid="gap-cancel">لغو</button>
                ) : null}
              </>
            ) : null
          }
        >
          <DataView query={list} loading="در حال دریافت پرونده‌ها…" errorTitle="پرونده‌های GAP دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "پرونده GAP باز یا بسته‌ای ثبت نشده است." }}>
            {() => (
              <TableWrap>
                <table className="p3table" data-testid="gap-table">
                  <thead><tr><th scope="col">پرونده</th><th scope="col">سریال</th><th scope="col">ماده</th><th scope="col">کسری</th><th scope="col">مرحله</th><th scope="col">اولویت</th><th scope="col" className="p6stickyact">عملیات</th></tr></thead>
                  <tbody>
                    {shown.map((x) => (
                      <tr key={x.gap_case_id} data-testid="gap-row" aria-selected={x.gap_case_id === selId}>
                        <td><bdi dir="ltr">{x.gap_no}</bdi></td>
                        <td><code dir="ltr" className="code-id">{x.serial_id.slice(0, 8)}</code></td>
                        <td><MaterialRef id={x.material_id} /></td>
                        <td>{qty(x.qty_open, x.uom)}</td>
                        <td><StatusChip {...toneLabel(GAP_STATE, x.state)} /></td>
                        <td><span className="muted" title={PRIORITY}>—</span></td>
                        <td className="p6stickyact"><button type="button" className="btn btn--outline btn--small" onClick={() => { navigate(`/warehouse/gaps/${x.gap_case_id}`); }} aria-pressed={x.gap_case_id === selId} data-testid="gap-pick">بررسی</button></td>
                      </tr>
                    ))}
                    {list.isSuccess && shown.length === 0 && all.length > 0 ? <tr><td colSpan={7} className="table__empty">پرونده‌ای با این جستجو نیست.</td></tr> : null}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          <P6Pager paging={paging} next={list.data?.page.next_cursor} />
          {g ? <EtaHistory g={g} /> : null}
        </TablePanel>
      }
      tasks={<Tasks items={["بستن GAP منوط به تأیید انبار است.", "وعده تأمین تاریخچه تغییر دارد؛ ثبت وعده با موتور تأمین (DEC-104) ساخته نشده است."]} />}
      process={<Process steps={["GAP", "تأمین", "دریافت انبار", "بستن"]} current={step} />}
    >
      {dialog === "raise" ? <RaiseFree onClose={() => { setDialog(null); }} /> : null}
      {dialog === "close" && g ? <ReasonDialog title="بستن پرونده GAP" description={<GateNote decisions={GATED6.closeGapCase ?? []} />} submitLabel="بستن" action={action} testId="gap-close-dialog" onClose={() => { setDialog(null); }} onSubmit={async (reason) => !!(await action.run((key) => send6(`${base}/close`, g6.gap, { note: reason }, key, version), inv))} /> : null}
      {dialog === "cancel" && g && mayCancel ? <ReasonDialog title="لغو پرونده GAP" description={<GateNote decisions={GATED6.cancelGapCase ?? []} />} submitLabel="لغو" danger action={action} testId="gap-cancel-dialog" onClose={() => { setDialog(null); }} onSubmit={async (reason) => !!(await action.run((key) => send6(`${base}/cancel`, g6.gap, { reason }, key, version), inv))} /> : null}
    </Shell>
  );
}

function EtaHistory({ g }: { g: GapCase }) {
  return (
    <details className="p6details" data-testid="gap-eta">
      <summary>تاریخچه وعده و رسیدهای {g.gap_no} ({toFaDigits(g.eta_history.length)} وعده، {toFaDigits(g.receipt_allocations.length)} رسید)</summary>
      {g.eta_history.length === 0 ? <p className="field__hint">{PLANNED6.listSupplyOrders}</p> : (
        <ul className="plain-list">
          {g.eta_history.map((e) => <li key={e.eta_revision_id}>{formatJalaliDate(e.eta)} · {e.reason} · ثبت {formatJalaliDateTime(e.recorded_at)}</li>)}
        </ul>
      )}
      <ul className="plain-list">
        {g.receipt_allocations.map((a) => <li key={a.receipt_id}>رسید <code dir="ltr">{a.receipt_id.slice(0, 8)}</code>: {qty(a.qty, g.uom)}</li>)}
      </ul>
    </details>
  );
}

/** A GAP not tied to a separation line (serial + material + quantity). Usually raised from page 18 on a short line. */
function RaiseFree({ onClose }: { onClose: () => void }) {
  const act = useAction();
  const [serial, setSerial] = useState("");
  const [material, setMaterial] = useState("");
  const [q, setQ] = useState("");
  const [uom, setUom] = useState("");
  const uuid = (v: string) => /^[0-9a-f-]{36}$/i.test(v.trim());
  return (
    <Dialog title="ایجاد GAP" onClose={onClose} testId="gap-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send6("/warehouse/gaps", g6.gap, { separation_line_id: null, serial_id: serial.trim(), material_id: material.trim(), qty: q.trim(), uom: uom.trim(), note: "" }, key), [K6.gaps]).then((r) => { if (r) { onClose(); navigate(`/warehouse/gaps/${r.data.gap_case_id}`); } });
        }}
      >
        <p className="lead">کسری یک ردیف جداسازی را از صفحه ۱۸ (دکمه «ثبت GAP» روی ردیف) ثبت کنید؛ این فرم برای کسری بدون ردیف جداسازی است.</p>
        <Field label="شناسه سریال">{(id) => <input id={id} className="input" dir="ltr" value={serial} onChange={(e) => { setSerial(e.target.value); }} />}</Field>
        <Field label="شناسه ماده">{(id) => <input id={id} className="input" dir="ltr" value={material} onChange={(e) => { setMaterial(e.target.value); }} />}</Field>
        <Field label="مقدار">{(id) => <input id={id} className="input" inputMode="decimal" value={q} onChange={(e) => { setQ(e.target.value); }} />}</Field>
        <Field label="کد واحد (مثل M2)">{(id) => <input id={id} className="input" dir="ltr" value={uom} onChange={(e) => { setUom(e.target.value.toUpperCase()); }} />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || !uuid(serial) || !uuid(material) || !q.trim() || !uom.trim()}>ثبت GAP</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

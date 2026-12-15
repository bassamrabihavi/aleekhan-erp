// Pages 11 «بانک کلیشه‌ها و کنترل مشخصات» and 12 «پرونده کلیشه» (PHASE_03, MOCK_UI_BINDING §8, ENG-04). A cliche
// code that appears with different data in the source is DISPUTED: the conflict centre shows it and the server
// blocks its use (no approval, no fabrication, no package) until a person resolves it - where the resolution rule
// is not decided the server answers RULE_NOT_APPROVED and the page shows that. Dimensions are stored in mm and
// shown in cm as in the source workbook. Artwork: engineering approves the revision, then Commercial decides the
// artwork (never the engineering approver of that revision, C-88). The schematic drawing of the mockup is not
// reproduced (sign-off row 12): the artwork file itself is the picture.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g3, get3, K3, PERM3, send3, type Cliche, type ClicheConflict, type ClicheRevision } from "../api/phase03";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, LATER_TEXT } from "../components/Phase02";
import { Facts, GateList, Panel, StepRail, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { countText } from "../lib/p3format";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { CLICHE_STATUS, CUSTOMER_APPROVAL, REV_STATUS } from "../lib/labels03";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { mmToCm } from "../lib/p3format";
import { useCursor } from "../lib/queries";
import { NewFabrication } from "./DieDetailPage";
import { HelpButton, P3Head, PartialNote } from "./phase03Shared";
import { Pager } from "./SecurityPage";

// ================================================================================================ page 11
export function ClicheRegistryPage() {
  const { can } = useAuth();
  if (!can(PERM3.clicheRead)) {
    return (
      <div className="page p3page p3page--cliche" data-testid="cliche-registry">
        <P3Head page="صفحه ۱۱ · فاز ۳" title="بانک کلیشه‌ها و کنترل مشخصات" />
        <ForbiddenState />
      </div>
    );
  }
  return <ClicheRegistry />;
}

function ClicheRegistry() {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const [q, setQ] = useState("");
  const [disputed, setDisputed] = useState(false);
  const [creating, setCreating] = useState(false);
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K3.cliches, "list", term, disputed, cursor.cursor],
    queryFn: async ({ signal }) => (await get3("/engineering/cliches", g3.clichePage, { q: term || undefined, disputed: disputed ? true : undefined, cursor: cursor.cursor, page_size: 100 }, signal)).data,
  });
  const counts = useQuery({
    queryKey: [...K3.cliches, "counts"],
    queryFn: async ({ signal }) => (await get3("/engineering/cliches/counts", g3.clicheCounts, undefined, signal)).data,
  });
  const c = counts.data;
  return (
    <div className="page p3page p3page--cliche p3page--p11" data-testid="cliche-registry">
      <P3Head
        page="صفحه ۱۱ · فاز ۳"
        title="بانک کلیشه‌ها و کنترل مشخصات"
        lead="کد کلیشه یکتا است؛ کدی که در منبع با مشخصات متفاوت آمده «مغایرت» است و تا تصمیم مسئول قابل استفاده نیست."
        actions={
          <>
            <DisabledAction label="دریافت اطلاعات Excel" reason="ورود فایل اکسل کلیشه‌ها فقط روی سرور و توسط مسئول سیستم انجام می‌شود (فقط‌خواندنی، با پیش‌نمایش؛ کد تکراری با مشخصات متفاوت به «مغایرت» می‌رود)." icon="download" testId="cliche-import" />
            <button type="button" className="btn btn--outline btn--compact" aria-pressed={disputed} onClick={() => { cursor.reset(); setDisputed((d) => !d); }} data-testid="cliche-disputed">
              بررسی مغایرت‌ها
            </button>
            {can(PERM3.clicheManage) ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setCreating(true); }} data-testid="cliche-new">
                <Icon name="plus" size={16} />
                ثبت کلیشه جدید
              </button>
            ) : (
              <DisabledAction label="ثبت کلیشه جدید" reason="ثبت کلیشه با نقش مهندسی است." primary icon="plus" testId="cliche-new" />
            )}
          </>
        }
      />
      <ul className="p3kpis p3kpis--plain" data-fid="kpis" aria-label="شمارش بانک کلیشه">
        <PlainKpi label="ردیف‌های فایل مرجع" value={countText(c?.cliches.total, counts.isError)} note={c?.last_import?.applied_at ? `آخرین ورود فایل: ${formatJalaliDateTime(c.last_import.applied_at)}` : "کلیشه‌های ثبت‌شده"} testId="kpi-cliches" />
        <PlainKpi label="کدهای تکراری در منبع" value={countText(c?.duplicate_codes, counts.isError)} note="یک کد با بیش از یک ردیف" tone={c && c.duplicate_codes > 0 ? "critical" : undefined} testId="kpi-dup" />
        <PlainKpi label="مغایرت باز" value={countText(c?.open_conflicts, counts.isError)} note="منتظر تصمیم مسئول" tone={c && c.open_conflicts > 0 ? "critical" : undefined} testId="kpi-conflicts" />
        <PlainKpi label="بدون شمارش فیزیکی" value={countText(c?.without_physical_count, counts.isError)} note="نسخه فیزیکی ثبت نشده" testId="kpi-no-physical" />
      </ul>
      <div className="p3grid p3grid--p11">
        <Panel
          fid="cliche-list"
          title="فهرست کلیشه‌ها"
          titleId="p11-list"
          testId="cliche-list"
          actions={
            <form className="p3filters" role="search" onSubmit={(e) => { e.preventDefault(); cursor.reset(); setTerm(q.trim()); }}>
              <label className="sr-only" htmlFor="cliche-q">جستجوی کد، برند یا مدل</label>
              <input id="cliche-q" className="input" value={q} placeholder="کد، برند یا مدل…" onChange={(e) => { setQ(e.target.value); }} data-testid="cliche-search" />
              <button type="submit" className="btn btn--outline btn--compact">جستجو</button>
            </form>
          }
        >
          <DataView query={list} loading="در حال دریافت کلیشه‌ها…" errorTitle="فهرست کلیشه‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: term || disputed ? "کلیشه‌ای با این شرط پیدا نشد." : "بانک کلیشه هنوز خالی است." }}>
            {(d) => (
              <>
              <PhoneCards items={d.items} />
              <TableWrap wide>
                <table className="p3table" data-testid="cliche-table">
                  <thead>
                    <tr>
                      <th scope="col">کد کلیشه</th>
                      <th scope="col">برند / مشتری</th>
                      <th scope="col">علامت</th>
                      <th scope="col">ابعاد (سانتی‌متر)</th>
                      <th scope="col">سایز</th>
                      <th scope="col">مدل</th>
                      <th scope="col">تعداد ثبت‌شده</th>
                      <th scope="col">کنترل داده</th>
                      <th scope="col">پرونده</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((x) => (
                      <tr key={x.cliche_id} className={x.status === "DISPUTED" ? "p3row--bad" : undefined} data-testid="cliche-row">
                        <td data-label="کد کلیشه"><bdi dir="ltr" className="code14">{x.cliche_code}</bdi></td>
                        <td data-label="برند / مشتری">{x.brand_label}</td>
                        <td data-label="علامت">{x.abbreviation || "—"}</td>
                        <td data-label="ابعاد (سانتی‌متر)"><bdi dir="ltr">{mmToCm(x.length_mm) ?? "—"} × {mmToCm(x.width_mm) ?? "—"}</bdi></td>
                        <td data-label="سایز">{x.size_label || "—"}</td>
                        <td data-label="مدل">{x.model_label || "—"}</td>
                        <td data-label="تعداد ثبت‌شده">{x.source_row_count === null ? "—" : toFaDigits(x.source_row_count)}</td>
                        <td data-label="کنترل داده"><StatusChip {...toneLabel(CLICHE_STATUS, x.status)} testId="cliche-status" /></td>
                        <td data-label="پرونده">
                          <a className="btn btn--outline btn--small" href={`#/engineering/cliches/${x.cliche_id}`} data-testid="cliche-open">پرونده</a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
              </>
            )}
          </DataView>
        </Panel>
        <div className="p3stack p3stack--side">
          <ConflictCentre />
          <Panel fid="process-relations" as="aside" title="ارتباط با فرآیندها" titleId="p11-proc" className="p3side">
            <ul className="p3links">
              <li><Icon name="image" size={16} /> تأیید تصویر و اندازه <span className="muted">· بازرگانی، در پرونده کلیشه</span></li>
              <li><Icon name="documents" size={16} /> هویت، فایل و Revision <span className="muted">· مهندسی</span></li>
              <li><Icon name="truck" size={16} /> سفارش ساخت <a href="#/supply/fabrication">صفحه ۱۰</a></li>
              <li><Icon name="location" size={16} /> نسخه فیزیکی و محل <span className="muted">· انبارک</span></li>
            </ul>
            <a className="btn btn--outline btn--compact" href="#/engineering/packages">بسته فنی</a>
          </Panel>
        </div>
      </div>
      {creating ? <NewCliche onClose={() => { setCreating(false); }} /> : null}
    </div>
  );
}

const PHONE_STEP = 10;

/** Phones: the list as cards (the catalogue's phone view), ten at a time; the table is hidden there. */
function PhoneCards({ items }: { items: Cliche[] }) {
  const [shown, setShown] = useState(PHONE_STEP);
  return (
    <div className="p3cardlist">
      <ul className="p3cardlist__list" aria-label="کلیشه‌ها">
        {items.slice(0, shown).map((x) => (
          <li key={x.cliche_id} className={x.status === "DISPUTED" ? "p3cardlist__item p3row--bad" : "p3cardlist__item"} data-testid="cliche-card">
            <p className="p3cardlist__head">
              <bdi dir="ltr" className="code14">{x.cliche_code}</bdi>
              <StatusChip {...toneLabel(CLICHE_STATUS, x.status)} />
            </p>
            <dl className="p3cardlist__facts">
              <div><dt>برند / مشتری</dt><dd>{x.brand_label}</dd></div>
              <div><dt>علامت</dt><dd>{x.abbreviation || "—"}</dd></div>
              <div><dt>ابعاد (سانتی‌متر)</dt><dd><bdi dir="ltr">{mmToCm(x.length_mm) ?? "—"} × {mmToCm(x.width_mm) ?? "—"}</bdi></dd></div>
              <div><dt>سایز</dt><dd>{x.size_label || "—"}</dd></div>
              <div><dt>تعداد ثبت‌شده</dt><dd>{x.source_row_count === null ? "—" : toFaDigits(x.source_row_count)}</dd></div>
              <div><dt>کنترل داده</dt><dd>{CLICHE_STATUS[x.status]?.label ?? x.status}</dd></div>
            </dl>
            <a className="btn btn--outline btn--small" href={`#/engineering/cliches/${x.cliche_id}`}>پرونده</a>
          </li>
        ))}
      </ul>
      {items.length > shown ? (
        <button type="button" className="btn btn--outline btn--block" onClick={() => { setShown(shown + PHONE_STEP); }} data-testid="cliche-more">
          نمایش {toFaDigits(Math.min(PHONE_STEP, items.length - shown))} کلیشه دیگر (از {toFaDigits(items.length - shown)} باقی‌مانده)
        </button>
      ) : null}
    </div>
  );
}

function PlainKpi({ label, value, note, tone, testId }: { label: string; value: string; note: string; tone?: "critical" | undefined; testId: string }) {
  return (
    <li className={tone ? `p3kpi p3kpi--plain p3kpi--${tone}` : "p3kpi p3kpi--plain"} data-fid-item data-testid={testId}>
      <span className="p3kpi__label">{label}</span>
      {/* "…" = the count is still loading: marked busy (assistive tech; tests wait for it) */}
      <strong className={value === "…" ? "p3kpi__value state--loading" : "p3kpi__value"} aria-busy={value === "…" ? true : undefined}>{value}</strong>
      <small className="p3kpi__note">{note}</small>
    </li>
  );
}

const RESOLUTION: Record<string, string> = {
  KEEP_AS_SEPARATE: "کلیشه‌های جدا (کد تازه برای هر کدام)",
  ONE_IS_CORRECT: "یکی درست است",
  DATA_ERROR: "خطای داده",
};

function ConflictCentre() {
  const cursor = useCursor();
  const conflicts = useQuery({
    queryKey: [...K3.cliches, "conflicts", cursor.cursor],
    queryFn: async ({ signal }) => (await get3("/engineering/cliche-conflicts", g3.conflictPage, { status: "OPEN", cursor: cursor.cursor, page_size: 20 }, signal)).data,
  });
  return (
    <Panel fid="conflict-centre" as="aside" title="مرکز مغایرت داده" titleId="p11-conf" testId="conflict-centre" className="p3side" actions={<HelpButton label="قاعده" text="کدی که در منبع با مشخصات متفاوت آمده «مغایرت» است: همه ردیف‌های آن کد تا تصمیم مسئول تأیید کلیشه (engineering_approver یا مالک) مسدودند و در بسته فنی و ساخت قابل استفاده نیستند. تصمیم با دلیل ثبت و ممیزی می‌شود." />}>
      <DataView query={conflicts} loading="در حال دریافت مغایرت‌ها…" errorTitle="مغایرت‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مغایرت باز ندارد." }}>
        {(d) => (
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard
          <div className="p3conflicts__scroll" tabIndex={0} role="region" aria-label="فهرست مغایرت‌های باز">
            <ul className="p3conflicts">
              {d.items.map((x) => (
                <ConflictItem key={x.cliche_conflict_id} x={x} />
              ))}
            </ul>
            <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
          </div>
        )}
      </DataView>
    </Panel>
  );
}

function ConflictItem({ x }: { x: ClicheConflict }) {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <li className="p3conflicts__item" data-testid="conflict-item">
      <p className="p3conflicts__code">
        <Icon name="alert" size={16} /> کد <bdi dir="ltr" className="code14">{x.cliche_code}</bdi> · {toFaDigits(x.variants.length)} ردیف متفاوت
      </p>
      <p className="field__hint">تفاوت: {x.differences.length ? x.differences.join("، ") : "—"} · تا تصمیم، استفاده مسدود است.</p>
      {can(PERM3.clicheApprove) ? (
        <button type="button" className="btn btn--outline btn--small" onClick={() => { setOpen(true); }} data-testid="conflict-resolve">تصمیم مغایرت</button>
      ) : (
        <span className="field__hint">تصمیم با مهندسی ارشد است.</span>
      )}
      {open ? <ResolveDialog x={x} onClose={() => { setOpen(false); }} /> : null}
    </li>
  );
}

function ResolveDialog({ x, onClose }: { x: ClicheConflict; onClose: () => void }) {
  const action = useAction();
  const [resolution, setResolution] = useState("ONE_IS_CORRECT");
  const [note, setNote] = useState("");
  return (
    <Dialog title={`تصمیم مغایرت کد ${x.cliche_code}`} onClose={onClose} testId="conflict-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run((key) => send3(`/engineering/cliche-conflicts/${x.cliche_conflict_id}/resolve`, g3.conflict, { resolution, ...(note.trim() ? { note: note.trim() } : {}) }, key, x.row_version), [K3.cliches]).then((r) => {
            if (r) onClose();
          });
        }}
      >
        <ul className="p3conflicts__variants">
          {x.variants.map((v) => (
            <li key={v.cliche_id}>
              {v.brand_label} · <bdi dir="ltr">{mmToCm(v.length_mm) ?? "—"} × {mmToCm(v.width_mm) ?? "—"}</bdi> cm · {v.size_label || "—"}
            </li>
          ))}
        </ul>
        <fieldset className="p3radios">
          <legend>تصمیم</legend>
          {Object.entries(RESOLUTION).map(([k, v]) => (
            <label key={k} className="p3radios__item">
              <input type="radio" name="resolution" value={k} checked={resolution === k} onChange={() => { setResolution(k); }} />
              {v}
            </label>
          ))}
        </fieldset>
        <Field label="یادداشت">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={action.pending} data-testid="conflict-submit">ثبت تصمیم</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

const DIM = /^[0-9]{1,9}(\.[0-9]{1,3})?$/;

function NewCliche({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [f, setF] = useState({ cliche_code: "", brand_label: "", abbreviation: "", model_label: "", size_label: "", length_cm: "", width_cm: "" });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF({ ...f, [k]: e.target.value }); };
  const bad = [f.length_cm, f.width_cm].some((v) => v !== "" && !DIM.test(v)) || !/^[A-Za-z0-9][A-Za-z0-9-]{0,31}$/.test(f.cliche_code);
  return (
    <Dialog title="ثبت کلیشه جدید" onClose={onClose} testId="cliche-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = Object.fromEntries(Object.entries(f).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, v.trim()]));
          void action.run((key) => send3("/engineering/cliches", g3.cliche, body, key), [K3.cliches]).then((r) => {
            if (r) {
              onClose();
              navigate(`/engineering/cliches/${r.data.cliche_id}`);
            }
          });
        }}
      >
        <div className="formgrid formgrid--2">
          <Field label="کد کلیشه">{(id) => <input id={id} className="input" dir="ltr" value={f.cliche_code} onChange={set("cliche_code")} data-testid="cn-code" />}</Field>
          <Field label="برند / مشتری">{(id) => <input id={id} className="input" value={f.brand_label} onChange={set("brand_label")} data-testid="cn-brand" />}</Field>
          <Field label="علامت">{(id) => <input id={id} className="input" value={f.abbreviation} onChange={set("abbreviation")} />}</Field>
          <Field label="مدل">{(id) => <input id={id} className="input" value={f.model_label} onChange={set("model_label")} />}</Field>
          <Field label="سایز">{(id) => <input id={id} className="input" value={f.size_label} onChange={set("size_label")} />}</Field>
          <Field label="طول (cm)">{(id) => <input id={id} className="input" dir="ltr" value={f.length_cm} onChange={set("length_cm")} data-testid="cn-length" />}</Field>
          <Field label="عرض (cm)">{(id) => <input id={id} className="input" dir="ltr" value={f.width_cm} onChange={set("width_cm")} data-testid="cn-width" />}</Field>
        </div>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={bad || !f.brand_label.trim() || action.pending} data-testid="cn-submit">ثبت</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ================================================================================================ page 12
export function ClicheDetailPage({ clicheId }: { clicheId: string }) {
  const { can } = useAuth();
  if (!can(PERM3.clicheRead)) {
    return (
      <div className="page p3page p3page--cliche" data-testid="cliche-detail">
        <P3Head page="صفحه ۱۲ · فاز ۳" title="پرونده کلیشه" />
        <ForbiddenState />
      </div>
    );
  }
  return <ClicheDetail clicheId={clicheId} />;
}

function ClicheDetail({ clicheId }: { clicheId: string }) {
  const cliche = useQuery({
    queryKey: [...K3.cliches, "one", clicheId],
    queryFn: async ({ signal }) => (await get3(`/engineering/cliches/${clicheId}`, g3.cliche, undefined, signal)).data,
  });
  return (
    <div className="page p3page p3page--cliche p3page--p12" data-testid="cliche-detail">
      <DataView query={cliche} loading="در حال دریافت پرونده کلیشه…" errorTitle="پرونده کلیشه دریافت نشد">
        {(c) => <ClicheBody c={c} />}
      </DataView>
    </div>
  );
}

function clicheStep(c: Cliche, rev: ClicheRevision | null): number {
  if (!rev) return 1;
  if (rev.status !== "APPROVED") return 2;
  if (rev.customer_approval !== "APPROVED") return 3;
  if ((c.physical_summary?.copies_available ?? 0) > 0) return 6;
  if ((c.physical_summary?.copies_total ?? 0) > 0) return 5;
  return 4;
}

function ClicheBody({ c }: { c: Cliche }) {
  const { can } = useAuth();
  const action = useAction();
  const [dialog, setDialog] = useState<"revision" | "fabrication" | null>(null);
  const revs = useQuery({
    queryKey: [...K3.cliches, "revisions", c.cliche_id],
    queryFn: async ({ signal }) => (await get3(`/engineering/cliches/${c.cliche_id}/revisions`, g3.clicheRevisionPage, { page_size: 50 }, signal)).data,
  });
  const revisions = revs.data?.items ?? [];
  const latest = revisions[0] ?? null;
  const current = revisions.find((r) => r.cliche_revision_id === c.current_revision_id) ?? null;
  const disputed = c.status === "DISPUTED";
  const ps = c.physical_summary;
  const canFab = !!current && current.status === "APPROVED" && current.customer_approval === "APPROVED" && !disputed;
  return (
    <>
      <P3Head
        page="صفحه ۱۲ · فاز ۳"
        title={<>پرونده کلیشه <bdi dir="ltr" className="p3head__code">{c.cliche_code}</bdi></>}
        lead={
          <>
            <bdi dir="ltr" className="sr-only" data-testid="cliche-code">{c.cliche_code}</bdi>
            {c.brand_label} · <StatusChip {...toneLabel(CLICHE_STATUS, c.status)} testId="cliche-detail-status" />
          </>
        }
        actions={
          <>
            <a className="btn btn--outline btn--compact" href="#/engineering/cliches" data-testid="cliche-back">
              <Icon name="arrowLeft" size={16} />
              بازگشت به بانک
            </a>
            {can(PERM3.clicheManage) && !disputed ? (
              <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("revision"); }} data-testid="cliche-new-revision">نسخه فنی جدید</button>
            ) : (
              <DisabledAction label="نسخه فنی جدید" reason={disputed ? "کلیشه در مغایرت است؛ تا تصمیم مسئول تغییر نمی‌کند." : "ثبت نسخه با نقش مهندسی است."} testId="cliche-new-revision" />
            )}
            {latest && latest.status === "DRAFT" && can(PERM3.clicheManage) && !disputed ? (
              <button type="button" className="btn btn--outline btn--compact" disabled={action.pending} onClick={() => void action.run((key) => send3(`/engineering/cliche-revisions/${latest.cliche_revision_id}/submit`, g3.clicheRevision, {}, key, latest.row_version), [K3.cliches])} data-testid="cliche-submit">
                ارسال برای تأیید بازرگانی
              </button>
            ) : (
              <DisabledAction label="ارسال برای تأیید بازرگانی" reason={disputed ? "کلیشه در مغایرت است." : "نسخه پیش‌نویسی برای ارسال نیست."} testId="cliche-submit" />
            )}
            {can(PERM3.fabRequest) && canFab ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setDialog("fabrication"); }} data-testid="cliche-fabricate">درخواست ساخت</button>
            ) : (
              <DisabledAction label="درخواست ساخت" reason={disputed ? "کلیشه در مغایرت است؛ ساخت مسدود است." : "نیازمند نسخه تأییدشده مهندسی و تأیید بازرگانی طرح."} primary testId="cliche-fabricate" />
            )}
          </>
        }
      />
      <ActionError error={action.error} />
      {disputed ? (
        <p className="p3alert" role="alert" data-testid="cliche-blocked">
          این کد در منبع با مشخصات متفاوت آمده است (مغایرت باز)؛ تأیید، ساخت و افزودن به بسته فنی تا تصمیم مسئول مسدود است.
        </p>
      ) : null}
      <section className="panel p3panel p3flowpanel" aria-label="مراحل کلیشه" data-fid="approval-flow" data-testid="cliche-flow">
        <div className="p3flowpanel__meta">
          <span>وضعیت داده: {CLICHE_STATUS[c.status]?.label ?? c.status}</span>
          <span className="p3flowpanel__tags">
            {c.abbreviation ? <span className="p3tag">{c.abbreviation}</span> : null}
            <span className="p3tag">{c.brand_label}</span>
          </span>
        </div>
        <StepRail steps={["شناسایی نیاز", "بررسی مهندسی", "تأیید بازرگانی", "ساخت / تأمین", "دریافت انبارک", "آماده استفاده"]} current={clicheStep(c, current ?? latest)} label="مراحل کلیشه" />
      </section>
      <div className="p3grid p3grid--p12a">
        <Panel fid="preview" title="نمای کلیشه و فایل فنی" titleId="p12-prev" testId="cliche-preview" actions={<a className="btn btn--outline btn--small" href="#/documents">اسناد فنی</a>}>
          <div className="p3drawing p3drawing--empty" role="img" aria-label={current?.artwork_document_revision_id ? "فایل طرح کلیشه ثبت شده است" : "فایل طرح کلیشه ثبت نشده است"}>
            <Icon name="image" size={28} />
            <span>{current?.artwork_document_revision_id ? "طرح کلیشه در سند پیوست است (دانلود از اسناد)." : "تصویر مرجع هنوز پیوست نشده است."}</span>
          </div>
          <ul className="p3cards p3cards--2">
            <li className="p3card"><span>تصویر مرجع</span><strong>{current?.artwork_document_revision_id ? "پیوست‌شده" : "ندارد"}</strong></li>
            <li className="p3card"><span>فایل طراحی</span><strong>{current?.placement_dxf_artifact_id ? "DXF ثبت‌شده" : "ندارد"}</strong></li>
            <li className="p3card"><span>محل داغی در DXF</span><strong>{current?.placement_note ?? "—"}</strong></li>
            <li className="p3card"><span>Revision تأییدشده</span><strong>{current ? toFaDigits(current.revision_no) : "—"}</strong></li>
          </ul>
          <p className="field__hint">اتصال فایل و تصویر: هر دو به نسخه فنی کلیشه وصل می‌شوند.</p>
        </Panel>
        <Panel fid="specs" title="مشخصات اصلی و کد کلیشه" titleId="p12-specs" testId="cliche-specs">
          <Facts
            rows={[
              { label: "کد کلیشه", value: <bdi dir="ltr" className="code14">{c.cliche_code}</bdi> },
              { label: "برند / مشتری", value: c.brand_label },
              { label: "علامت اختصاری برند", value: c.abbreviation || "—" },
              { label: "مدل", value: c.model_label || "—" },
              { label: "طول", value: c.length_mm ? <><bdi dir="ltr">{mmToCm(c.length_mm)}</bdi> cm</> : "—" },
              { label: "عرض", value: c.width_mm ? <><bdi dir="ltr">{mmToCm(c.width_mm)}</bdi> cm</> : "—" },
              { label: "سایز", value: c.size_label || "—" },
              { label: "تعداد ثبت‌شده در Excel", value: c.source_row_count === null ? "—" : toFaDigits(c.source_row_count) },
              { label: "کد محصول‌های مصرف‌کننده", value: "از بسته‌های فنی (صفحه ۱۷)" },
              { label: "کد راهکاران (در صورت تعریف)", value: "—" },
            ]}
          />
        </Panel>
        <Panel fid="checklist" as="aside" title="الزامات فنی و کنترل تأیید" titleId="p12-check" className="p3side">
          <GateList
            items={[
              { label: "بررسی کد و شرح استاندارد", ok: !disputed && c.status !== "IMPORTED_UNVERIFIED" ? true : disputed ? false : null },
              { label: "تطبیق اندازه با تصویر برند", ok: current ? !!current.artwork_document_revision_id && !!current.length_mm : null },
              { label: "تأیید نهایی طرح توسط بازرگانی", ok: current ? current.customer_approval === "APPROVED" : null },
              { label: "تعیین محل داغی روی الگوی DXF", ok: current ? !!current.placement_dxf_artifact_id : null },
              { label: "بررسی موجودی فیزیکی", ok: ps ? ps.copies_available > 0 : null },
            ]}
          />
          <p className="p3qa__note">تا تأیید بازرگانی و مهندسی، کلیشه در بسته فنی و درخواست ساخت قابل استفاده نیست.</p>
        </Panel>
      </div>
      <div className="p3grid p3grid--p12b">
        <ClicheHistory revisions={revisions} />
        <PartialNote next={revs.data?.page.next_cursor} text="فقط ۵۰ نسخه جدیدتر کلیشه آمده است؛ نسخه‌های قدیمی‌تر در این فهرست نیامده‌اند." />
        <Panel fid="physical-copies" title="نسخه‌های فیزیکی در انبارک" titleId="p12-copies" testId="cliche-copies">
          <div className="p3hero">
            <span className="p3hero__icon" aria-hidden="true"><Icon name="location" size={20} /></span>
            <div>
              <p className="p3hero__name">{ps ? `${toFaDigits(ps.copies_total)} نسخه` : "نسخه فیزیکی ثبت نشده"}</p>
            </div>
          </div>
          <Facts
            rows={[
              { label: "تعداد تأییدشده", value: ps ? toFaDigits(ps.copies_available) : "—" },
              { label: "محل قفسه / باکس", value: ps?.locations.length ? ps.locations.map((l) => l.code).join("، ") : "—" },
              { label: "تعداد سالم / تعمیری / مفقود", value: ps ? `${toFaDigits(ps.copies_available)} / ${toFaDigits(ps.copies_under_repair)} / ${toFaDigits(ps.copies_missing)}` : "—" },
            ]}
          />
          <DisabledAction label="درخواست کنترل فیزیکی از انبارک" reason="درخواست شمارش انبارک با فاز انبار (فاز ۵) می‌آید." icon="download" />
        </Panel>
      </div>
      {dialog === "revision" ? <NewClicheRevision c={c} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "fabrication" && current ? <NewFabrication kind="CLICHE" revisionId={current.cliche_revision_id} onClose={() => { setDialog(null); }} /> : null}
    </>
  );
}

function ClicheHistory({ revisions }: { revisions: ClicheRevision[] }) {
  const [tab, setTab] = useState<"history" | "revisions" | "commercial" | "serials">("revisions");
  return (
    <section className="panel p3panel" aria-labelledby="p12-hist" data-fid="history" data-testid="cliche-history">
      <div className="p3panel__head">
        <h2 id="p12-hist">سوابق و تأییدهای کلیشه</h2>
      </div>
      <div className="p3seg" role="tablist" aria-label="نمای سوابق">
        {(
          [
            ["history", "تاریخچه"],
            ["revisions", "اسناد و Revision"],
            ["commercial", "تأیید بازرگانی"],
            ["serials", "مصرف در سریال‌ها"],
          ] as const
        ).map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} className="p3seg__item" onClick={() => { setTab(id); }} data-testid={`cliche-hist-${id}`}>
            {label}
          </button>
        ))}
      </div>
      {tab === "serials" ? (
        <p className="p3note">{LATER_TEXT} · فاز مالک: <bdi dir="ltr">PHASE_07</bdi></p>
      ) : tab === "history" ? (
        <ul className="p3timeline">
          {revisions.length === 0 ? <li className="muted">سابقه‌ای ثبت نشده است.</li> : null}
          {revisions.map((r) => (
            <li key={r.cliche_revision_id} className="p3timeline__item">
              <span className="p3timeline__dot" aria-hidden="true" />
              <span>Revision {toFaDigits(r.revision_no)} · {REV_STATUS[r.status]?.label ?? r.status}</span>
              <time className="p3timeline__at" dateTime={r.created_at}>{formatJalaliDateTime(r.created_at)}</time>
            </li>
          ))}
        </ul>
      ) : (
        <ul className="p3timeline">
          {revisions.length === 0 ? <li className="muted">نسخه فنی ثبت نشده است.</li> : null}
          {revisions.map((r) => (
            <ClicheRevisionRow key={r.cliche_revision_id} r={r} commercial={tab === "commercial"} />
          ))}
        </ul>
      )}
    </section>
  );
}

function ClicheRevisionRow({ r, commercial }: { r: ClicheRevision; commercial: boolean }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [rejecting, setRejecting] = useState<"eng" | "art" | null>(null);
  const base = `/engineering/cliche-revisions/${r.cliche_revision_id}`;
  const inv = [K3.cliches];
  return (
    <li className="p3timeline__item" data-testid="cliche-revision">
      <span className="p3timeline__dot" aria-hidden="true" />
      <span>Revision {toFaDigits(r.revision_no)}</span>
      <StatusChip {...toneLabel(REV_STATUS, r.status)} testId="cliche-revision-status" />
      <StatusChip {...toneLabel(CUSTOMER_APPROVAL, r.customer_approval)} testId="cliche-artwork-status" />
      {!commercial && r.status === "SUBMITTED" && can(PERM3.clicheApprove) && r.submitted_by !== me?.user.user_id ? (
        <>
          <button type="button" className="btn btn--primary btn--small" onClick={() => void action.run((key) => send3(`${base}/engineering-approve`, g3.clicheRevision, {}, key, r.row_version), inv)} data-testid="cliche-eng-approve">تأیید مهندسی</button>
          <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setRejecting("eng"); }}>رد</button>
        </>
      ) : null}
      {r.status === "APPROVED" && r.customer_approval !== "APPROVED" && can(PERM3.artwork) && r.decided_by !== me?.user.user_id ? (
        <>
          <button type="button" className="btn btn--primary btn--small" onClick={() => void action.run((key) => send3(`${base}/customer-approval`, g3.clicheRevision, { decision: "APPROVE" }, key, r.row_version), inv)} data-testid="cliche-art-approve">تأیید طرح (بازرگانی)</button>
          <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setRejecting("art"); }}>رد طرح</button>
        </>
      ) : null}
      <ActionError error={action.error} />
      {rejecting === "eng" ? <ReasonDialog title="رد نسخه کلیشه" submitLabel="رد" danger action={action} onClose={() => { setRejecting(null); }} onSubmit={async (reason) => !!(await action.run((key) => send3(`${base}/reject`, g3.clicheRevision, { reason }, key, r.row_version), inv))} /> : null}
      {rejecting === "art" ? <ReasonDialog title="رد طرح کلیشه (بازرگانی)" submitLabel="رد طرح" danger action={action} onClose={() => { setRejecting(null); }} onSubmit={async (note) => !!(await action.run((key) => send3(`${base}/customer-approval`, g3.clicheRevision, { decision: "REJECT", note }, key, r.row_version), inv))} /> : null}
    </li>
  );
}

function NewClicheRevision({ c, onClose }: { c: Cliche; onClose: () => void }) {
  const action = useAction();
  const [length, setLength] = useState(mmToCm(c.length_mm) ?? "");
  const [width, setWidth] = useState(mmToCm(c.width_mm) ?? "");
  const [colour, setColour] = useState("");
  const [note, setNote] = useState("");
  const [reason, setReason] = useState("");
  const bad = [length, width].some((v) => v !== "" && !DIM.test(v));
  return (
    <Dialog title="نسخه فنی جدید کلیشه" onClose={onClose} testId="cliche-revision-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = {
            ...(reason.trim() ? { change_reason: reason.trim() } : {}),
            ...(length ? { length_cm: length } : {}),
            ...(width ? { width_cm: width } : {}),
            ...(colour.trim() ? { print_colour_ref: colour.trim() } : {}),
            ...(note.trim() ? { placement_note: note.trim() } : {}),
          };
          void action.run((key) => send3(`/engineering/cliches/${c.cliche_id}/revisions`, g3.clicheRevision, body, key), [K3.cliches]).then((r) => {
            if (r) onClose();
          });
        }}
      >
        <div className="formgrid formgrid--2">
          <Field label="طول (cm)">{(id) => <input id={id} className="input" dir="ltr" value={length} onChange={(e) => { setLength(e.target.value.trim()); }} data-testid="crev-length" />}</Field>
          <Field label="عرض (cm)">{(id) => <input id={id} className="input" dir="ltr" value={width} onChange={(e) => { setWidth(e.target.value.trim()); }} data-testid="crev-width" />}</Field>
          <Field label="رنگ چاپ">{(id) => <input id={id} className="input" maxLength={100} value={colour} onChange={(e) => { setColour(e.target.value); }} />}</Field>
          <Field label="محل داغی (یادداشت)">{(id) => <input id={id} className="input" maxLength={2000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        </div>
        {bad ? <p className="field__error" role="alert">عدد اعشاری با حداکثر سه رقم اعشار.</p> : null}
        <Field label="دلیل تغییر">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={bad || action.pending} data-testid="crev-submit">ثبت پیش‌نویس</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

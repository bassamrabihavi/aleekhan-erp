// Page 50 «عدم انطباق، CAPA و مجوز انحراف» (PHASE_08 / 08.5d; mockup 45_52, G-1). The cases of nonconformity with the step that
// is open and who does it, and the permits to send a lower grade than ordered. Who may not read cases (the commercial manager)
// sees the permits only. Figures count whole lists; what cannot be read is «—». The list of permits is not in the mockup and
// stands below it.
import { useState, type ReactNode } from "react";

import { PERM6 } from "../api/phase06";
import { g8, K8, PERM8, type CapaAction, type DeviationPermit, type Ncr } from "../api/phase08";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Field } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { CASE_STEPS, nextStep } from "../lib/caseFlow";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { NCR_STATE, PERMIT_KIND, permitState, SEVERITY, whole } from "../lib/labels08qa";
import { pieces } from "../lib/qcSplit";
import { CASES, type CaseRoute } from "../lib/qaLinks";
import { materialOf, useAllPages, useMaterials } from "../lib/queries06";
import { useDefectNames, useGrades, useLots, useProductStandards, useSerialNames } from "../lib/queries08";
import { navigate } from "../lib/router";
import { dayOf } from "../lib/tehranDay";
import { CaseDialog } from "./caseForm";
import { Denied } from "./engTemplate";
import { CaseView } from "./ncrCase";
import { NotRead } from "./notRead";
import { PermitForm, PermitView } from "./permitParts";
import { Section, ToggleBar } from "./phase05Shared";

const SHOWN = 50;
/** Each number of a serial is a read of its own; the older ones of a long list stay in it with their short id. */
const NAMED = 200;
const HIDDEN_NAME = "شماره دریافت نشد یا برای نقش شما قابل مشاهده نیست؛ شناسه کوتاه نشان داده می‌شود.";
type Filter = "open" | "all";
type Open = { ncr: string } | { permit: string } | "case" | "request";

/** `at`: the case or the permit that the address names, and the decision to go back to. */
export function NonconformityPage({ at }: { at: CaseRoute }) {
  const { can } = useAuth();
  if (!can(PERM8.ncrRead) && !can(PERM8.deviationRead)) return <Denied testId="page-nonconformity" page="صفحه ۵۰ · تضمین کیفیت" title="عدم انطباق، CAPA و مجوز انحراف" />;
  return <View at={at} />;
}

function View({ at }: { at: CaseRoute }) {
  const { can, me } = useAuth();
  const self = me?.user.user_id ?? "";
  const seesCases = can(PERM8.ncrRead);
  const seesPermits = can(PERM8.deviationRead);
  const grades = useGrades();
  const codes = useDefectNames();
  const specs = useProductStandards();
  const [now] = useState(() => Date.now());
  const [filter, setFilter] = useState<Filter>("open");
  const [open, setOpen] = useState<Open | null>(at.ncr ? { ncr: at.ncr } : at.permit ? { permit: at.permit } : null);
  const [serial, setSerial] = useState("");
  const [amount, setAmount] = useState("");
  const close = () => { setOpen(null); if (at.ncr || at.permit) navigate(CASES); };

  const cases = useAllPages([...K8.ncrs, "page"], "/quality/ncrs", g8.ncrPage, {}, seesCases);
  const actions = useAllPages([...K8.capa, "page"], "/quality/capa-actions", g8.capaPage, {}, seesCases);
  const permits = useAllPages([...K8.permits, "page"], "/quality/deviation-permits", g8.permitPage, {}, seesPermits);
  const newest = <T extends { created_at: string }>(xs: readonly T[] | undefined): T[] => [...(xs ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const all = newest<Ncr>(cases.data?.items);
  const live = all.filter((n) => n.state !== "CLOSED");
  const rows = filter === "open" ? live : all;
  const shown = rows.slice(0, SHOWN);
  const allPermits = newest<DeviationPermit>(permits.data?.items);
  const shownPermits = allPermits.slice(0, SHOWN);
  const of = new Map<string, CapaAction[]>();
  for (const a of actions.data?.items ?? []) of.set(a.ncr_id, [...(of.get(a.ncr_id) ?? []), a]);
  const next = (n: Ncr) => nextStep(n, of.get(n.ncr_id) ?? [], self, can);
  const perStep = CASE_STEPS.map((_, k) => live.filter((n) => next(n).at === k).length);

  // goods that a case or a permit can name: what Production handed over, and the lots of the store
  const asks = can(PERM8.ncrCreate) || can(PERM8.deviationRequest);
  const subs = useAllPages([...K8.submissions, "all"], "/quality/qc-submissions", g8.submissionPage, {}, asks && can(PERM8.inspectionRead));
  const serials = [...new Set([...(subs.data?.items ?? [])].sort((a, b) => b.submitted_at.localeCompare(a.submitted_at)).map((s) => s.serial_id))];
  const materials = useMaterials();
  const serialNo = useSerialNames([...shown.flatMap((n) => (n.serial_id ? [n.serial_id] : [])), ...shownPermits.map((p) => p.serial_id), ...(open === "case" ? serials.slice(0, NAMED) : [])]);
  const lots = useLots(seesCases);
  const lotNo = (id: string): string | null => lots.data?.items.find((l) => l.material_lot_id === id)?.lot_no ?? null;
  const named = (what: string, id: string, no: string | null): ReactNode => <>{what} {no ? <bdi dir="ltr">{no}</bdi> : <bdi dir="ltr" className="muted" title={HIDDEN_NAME}>{shortId(id)}</bdi>}</>;
  const serialName = (id: string): ReactNode => named("سریال", id, serialNo(id));
  const goodsOf = (n: Ncr): ReactNode => (n.serial_id ? serialName(n.serial_id) : n.material_lot_id ? named("لات", n.material_lot_id, lotNo(n.material_lot_id)) : "نامعلوم");
  const choices = [
    ...serials.map((id) => ({ key: id, label: `سریال ${serialNo(id) ?? shortId(id)}`, goods: { pieces: true, title: `سریال ${serialNo(id) ?? shortId(id)}`, unit: "عدد", subject: { subject_kind: "SERIAL" as const, serial_id: id } } })),
    ...(can(PERM6.stockRead) ? (lots.data?.items ?? []) : []).map((l) => ({ key: l.material_lot_id, label: [`لات ${l.lot_no}`, materialOf(materials.data?.items, l.material_id)?.canonical_name_fa].filter(Boolean).join(" · "), goods: { pieces: false, title: `لات ${l.lot_no}`, unit: l.uom, subject: { subject_kind: "MATERIAL_LOT" as const, material_lot_id: l.material_lot_id } } })),
  ];

  const notInChoices = subs.isError || lots.isError ? <><NotRead of={[subs]} what="سریال‌های تحویل‌شده" /><NotRead of={[lots]} what="لات‌ها" /></> : undefined;

  const fig = (q: { isPending: boolean; isSuccess: boolean }, n: number, on: boolean) => (!on ? "—" : q.isPending ? "…" : q.isSuccess ? toFaDigits(n) : "—");
  const approved = (specs.data?.items ?? []).filter((s) => s.approved_revision_id).length;
  const critical = live.filter((n) => n.severity === "CRITICAL").length;
  const requests = can(PERM8.deviationRequest);
  return (
    <div className="page p5page p5fit p6fit p6fit--p50" data-testid="page-nonconformity">
      <PageHead
        page="تضمین کیفیت · صفحه ۵۰"
        title="عدم انطباق، CAPA و مجوز انحراف"
        lead="ثبت عدم انطباق، شدت عیب، علت ریشه‌ای، اقدام اصلاحی و بررسی اثربخشی"
        actions={
          <>
            <PageInfoButtons
              help={<p>هر پرونده هفت مرحله دارد: ثبت، مهار فوری، علت ریشه‌ای، اقدام اصلاحی، اجرا، بررسی اثر و بستن. بازرس‌ها ثبت و اجرا می‌کنند؛ مدیر کیفیت برنامه را تأیید، اثر را بررسی و پرونده را می‌بندد. کسی که روی پرونده یا اقدام آن کار کرده، درباره همان پرونده تصمیم نمی‌گیرد. پرونده با دست‌کم یک اقدام اصلاحیِ اثربخش و مدرک بسته می‌شود. ارسال گرید پایین‌تر از سفارش، رضایت کتبی مشتری و تأیید مدیر کیفیت و مدیر بازرگانی می‌خواهد.</p>}
              owner="تضمین کیفیت"
              sources={[
                { label: "پرونده‌ها و اقدام‌ها", detail: "ثبت بازرس‌ها و مدیر کیفیت در همین سامانه" },
                { label: "گرید سفارش", detail: "متن سفارش مشتری در زمان باز شدن پرونده" },
                { label: "مجوزها", detail: "درخواست بازرس محصول با تأیید مدیر کیفیت و مدیر بازرگانی" },
              ]}
            />
            {can(PERM8.ncrCreate) ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setOpen("case"); }} data-testid="ncr-new">ایجاد پرونده عدم انطباق</button>
            ) : (
              <DisabledAction primary label="ایجاد پرونده عدم انطباق" reason="باز کردن پرونده با بازرس کیفیت است." testId="ncr-new-disabled" />
            )}
          </>
        }
      />
      <nav className="pagetabs" aria-label="صفحه‌های کیفیت" data-testid="qa-tabs">
        {can(PERM6.holdRead) ? <a href="#/qa/materials" className="pagetabs__item">کیفیت مواد (۲۴)</a> : null}
        {can(PERM8.inspectionRead) ? <a href="#/qa/products" className="pagetabs__item">کنترل کیفیت محصول (۲۵)</a> : null}
        <span className="pagetabs__item" aria-current="page">عدم انطباق و مجوز انحراف (۵۰)</span>
      </nav>
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های عدم انطباق">
        <Kpi label="پرونده عدم انطباق باز" value={fig(cases, live.length, seesCases)} note="لات و سریال" testId="kpi-ncr-open" />
        <Kpi label="عیب بحرانی" value={fig(cases, critical, seesCases)} note="پرونده باز با شدت بحرانی" tone={critical > 0 ? "critical" : undefined} testId="kpi-ncr-critical" />
        <Kpi label="اقدام منتظر اثربخشی" value={fig(actions, (actions.data?.items ?? []).filter((a) => a.state === "DONE").length, seesCases)} note="اقدام انجام‌شده و بررسی‌نشده" testId="kpi-capa-check" />
        <Kpi label="مجوز انحراف معتبر (Deviation)" value={fig(permits, allPermits.filter((p) => p.state === "APPROVED" && Date.parse(p.valid_from) <= now && Date.parse(p.valid_to) > now).length, seesPermits)} note="تأییدشده و داخل مدت" testId="kpi-permits" />
      </ul>
      <div className="grid-main">
        <Section
          fid="cases"
          title="پرونده‌های عدم انطباق"
          titleId="p50-cases"
          testId="cases-panel"
          extra={seesCases ? <ToggleBar value={filter} options={[{ id: "open", label: "باز" }, { id: "all", label: "همه" }]} onChange={setFilter} label="پرونده‌های باز یا همه" testId="ncr-filter" /> : undefined}
        >
          {seesCases ? (
            <DataView query={cases} loading="در حال دریافت پرونده‌ها…" errorTitle="پرونده‌ها دریافت نشد" isEmpty={() => rows.length === 0} empty={{ title: filter === "open" ? "پرونده بازی وجود ندارد." : "هنوز پرونده‌ای ثبت نشده است." }}>
              {() => (
                <TableWrap>
                  <table className="table table--plain" data-testid="ncr-table">
                    <thead><tr><th scope="col">کد NCR</th><th scope="col">عیب</th><th scope="col">شدت</th><th scope="col">وضعیت</th><th scope="col">گرید سفارش</th></tr></thead>
                    <tbody>
                      {shown.map((n) => {
                        const s = actions.isSuccess ? next(n) : null;
                        return (
                          <tr key={n.ncr_id} data-testid="ncr-row">
                            <td><button type="button" className="linkbtn" onClick={() => { setOpen({ ncr: n.ncr_id }); }} data-testid="ncr-open"><bdi dir="ltr">{n.ncr_no}</bdi></button><small className="cell-sub">{goodsOf(n)}</small></td>
                            <td>{n.defect_ids.length === 0 ? n.title_fa : n.defect_ids.map((d) => codes.data?.items.find((c) => c.defect_id === d)?.name_fa ?? "عیب ثبت‌شده").join("، ")}</td>
                            <td><StatusChip {...toneLabel(SEVERITY, n.severity)} /></td>
                            <td><StatusChip {...toneLabel(NCR_STATE, n.state)} />{s?.work ? <small className="cell-sub" data-testid="ncr-next">{s.why ? `در انتظار ${s.who}` : "در انتظار شما"}</small> : null}</td>
                            <td>{n.required_grade_text ? <bdi dir="ltr">{n.required_grade_text}</bdi> : "—"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          ) : <p className="state" role="status" data-testid="cases-denied">نقش شما پرونده‌های عدم انطباق را نمی‌بیند؛ مجوزها پایین صفحه است.</p>}
          {rows.length > SHOWN ? <p className="field__hint">{toFaDigits(SHOWN)} پرونده آخر از {toFaDigits(rows.length)}.</p> : null}
          <h3 className="parttitle">طبقه‌بندی شدت و معیار مشتری</h3>
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>بحرانی (Critical)</strong><p>کالا ترخیص نمی‌شود و پرونده اجباری است.</p></li>
            <li className="bullet"><strong>عمده (Major)</strong><p>عیب اساسی؛ اثر آن روی بقیه کالا بررسی می‌شود.</p></li>
            <li className="bullet"><strong>جزئی (Minor)</strong><p>پذیرش یا اصلاح فقط طبق استاندارد همان مشتری.</p></li>
          </ul>
        </Section>
        <Section fid="case-flow" title="گردش کار اصلاح و بررسی اثربخشی" titleId="p50-flow" testId="case-flow">
          <ol className="steps5" aria-label="مرحله‌های پرونده و تعداد پرونده باز در هر مرحله">
            {CASE_STEPS.map((s, k) => {
              const n = cases.isSuccess && actions.isSuccess ? (perStep[k] ?? 0) : 0;
              return <li key={s} className={n > 0 ? "step5 step5--on" : "step5"} data-fid-item data-testid="flow-step">{s}{n > 0 ? ` · ${toFaDigits(n)}` : ""}</li>;
            })}
          </ol>
          {seesCases ? <NotRead of={[cases, actions]} what="تعداد پرونده در هر مرحله" /> : null}
          <div className="p50callout">
            <strong>استاندارد مشتری: {fig(specs, approved, can(PERM8.specRead))} استاندارد تأییدشده</strong>
            <p>بازرسی با استاندارد تأییدشده همان مشتری، فهرست عیب‌ها و حدهای مصوب انجام می‌شود.</p>
          </div>
          <TableWrap>
            <table className="table table--plain">
              <thead><tr><th scope="col">کنترل</th><th scope="col">الزام</th></tr></thead>
              <tbody>
                <tr><td>اندازه‌گیری</td><td>هدف، حد پایین، حد بالا، واحد</td></tr>
                <tr><td>تجهیز اندازه‌گیری</td><td>وضعیت کالیبراسیون ثبت می‌شود</td></tr>
                <tr><td>برگشت از بازکاری</td><td>بازرسی دوباره</td></tr>
                <tr><td>بستن اقدام اصلاحی</td><td>اثربخشی تأیید شود</td></tr>
              </tbody>
            </table>
          </TableWrap>
        </Section>
      </div>
      <Section fid="permit" title="مجوز انحراف (Deviation Permit)" titleId="p50-permit" testId="permit-panel">
        <form className="p50permit" onSubmit={(e) => { e.preventDefault(); setOpen("request"); }}>
          <div className="formgrid">
            <Field label="شناسه سریال">
              {(id) => (
                <select id={id} className="input" value={serial} disabled={!requests} onChange={(e) => { setSerial(e.target.value); }} data-testid="request-serial">
                  <option value="">{!requests ? "با بازرس محصول" : subs.isError ? "سریال‌ها دریافت نشد" : subs.isSuccess && serials.length === 0 ? "محصولی تحویل نشده است" : "انتخاب کنید"}</option>
                  {requests ? serials.map((s) => <option key={s} value={s}>{serialNo(s) ?? shortId(s)}</option>) : null}
                </select>
              )}
            </Field>
            <Field label="محدوده تعداد (عدد)">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={amount} disabled={!requests} onChange={(e) => { setAmount(e.target.value); }} data-testid="request-quantity" />}</Field>
            <Field label="نوع انحراف">
              {(id) => (
                <select id={id} className="input" defaultValue="GRADE_DIFFERENCE" disabled={!requests} data-testid="request-kind">
                  {Object.entries(PERMIT_KIND).map(([k, v]) => <option key={k} value={k} disabled={k !== "GRADE_DIFFERENCE"}>{v}{k === "GRADE_DIFFERENCE" ? "" : " (تصمیم گرفته نشده)"}</option>)}
                </select>
              )}
            </Field>
          </div>
          <p className="ruleline ruleline--warning" data-testid="permit-rule">مجوز فقط برای همان سریال، تعداد، گرید و مدت است و رضایت کتبی مشتری و تأیید مدیر کیفیت و مدیر بازرگانی می‌خواهد. مجوز جایگزینی ماده، تغییر ظاهری و تغییر فرایند هنوز قاعده ندارد و ثبت نمی‌شود.</p>
          {requests ? <NotRead of={[subs]} what="سریال‌های تحویل‌شده" /> : null}
          <div className="form__actions">
            {requests ? <button type="submit" className="btn btn--primary btn--compact" disabled={serial === "" || whole(amount) === null} data-testid="request-open">درخواست مجوز</button>
              : <DisabledAction primary label="درخواست مجوز" reason="درخواست مجوز با بازرس محصول است." testId="request-disabled" />}
          </div>
        </form>
      </Section>

      <Section title="درخواست‌ها و مجوزها" titleId="p50-permits" testId="permits-list">
        {seesPermits ? (
          <DataView query={permits} loading="در حال دریافت مجوزها…" errorTitle="مجوزها دریافت نشد" isEmpty={() => allPermits.length === 0} empty={{ title: "هنوز درخواستی ثبت نشده است." }}>
            {() => (
              <TableWrap phoneScroll>
                <table className="table table--plain" data-testid="permits-table">
                  <thead><tr><th scope="col">شماره</th><th scope="col">گرید سفارش</th><th scope="col">گرید مجاز</th><th scope="col">تعداد</th><th scope="col">استفاده‌شده</th><th scope="col">مانده</th><th scope="col">معتبر تا</th><th scope="col">وضعیت</th></tr></thead>
                  <tbody>
                    {shownPermits.map((p) => (
                      <tr key={p.deviation_permit_id} data-testid="permit-row">
                        <td><button type="button" className="linkbtn" onClick={() => { setOpen({ permit: p.deviation_permit_id }); }} data-testid="permit-open"><bdi dir="ltr">{p.permit_no}</bdi></button><small className="cell-sub">{serialName(p.serial_id)}</small></td>
                        <td>{p.required_grade_id ? <bdi dir="ltr">{grades.code(p.required_grade_id)}</bdi> : "—"}</td>
                        <td>{p.accepted_grade_id ? <bdi dir="ltr">{grades.code(p.accepted_grade_id)}</bdi> : "—"}</td>
                        <td>{pieces(p.quantity)}</td>
                        <td>{pieces(p.reserved_quantity)}</td>
                        <td>{pieces(p.remaining_quantity)}</td>
                        <td>{formatJalaliDate(dayOf(p.valid_to))}</td>
                        <td><StatusChip {...permitState(p, now)} testId="permit-row-state" /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        ) : <p className="state" role="status" data-testid="permits-denied">نقش شما مجوزهای انحراف را نمی‌بیند.</p>}
        {allPermits.length > SHOWN ? <p className="field__hint">{toFaDigits(SHOWN)} مجوز آخر از {toFaDigits(allPermits.length)}.</p> : null}
      </Section>

      {open === "case" ? <CaseDialog choices={choices} unread={notInChoices} onClose={() => { setOpen(null); }} onDone={(n) => { setOpen({ ncr: n.ncr_id }); }} /> : null}
      {open === "request" ? <PermitForm serialId={serial} serialName={serialName(serial)} quantity={amount} onClose={() => { setOpen(null); }} onDone={(p) => { setSerial(""); setAmount(""); setOpen({ permit: p.deviation_permit_id }); }} /> : null}
      {open && typeof open === "object" && "ncr" in open ? <CaseView id={open.ncr} nameOf={goodsOf} back={open.ncr === at.ncr ? at.back : null} onClose={close} /> : null}
      {open && typeof open === "object" && "permit" in open ? <PermitView id={open.permit} nameOf={serialName} now={now} onClose={close} /> : null}
    </div>
  );
}

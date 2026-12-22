// Page 30 «برنامه سفارش‌های فصلی، ماهانه و هفتگی» (MOCK_UI_BINDING §10.2): planning programs (season / month /
// week), their versions (draft -> submit -> approve by another person, MFA), forecast lines (customer / product /
// style / period / quantity in the product's own unit - never summed across units), the aggregate demand per
// forecast line (firm orders, forecast consumed / remaining, total; REV-0536) and the forecast consumption
// preview / apply (the rule version is shown; a null rule = preview only). The material requirement of a program
// is NOT built (getProgramMaterialRequirements stays PLANNED, DEC-015 / PHASE_06): its panel is an honest
// placeholder. Stock netting, grade and customer-owned material are later phases.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { CLOSED5, g5, get5, K5, PERM5, read5, send5, type AggregateDemandRow, type PlanningProgram, type ProgramKind, type ProgramVersion } from "../api/phase05";
import { g, get } from "../api/phase02";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction, JalaliDateField, Kpi, LATER_TEXT, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { EmptyState } from "../components/States";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { UOM } from "../lib/labels02";
import { decSum, faDec, PROGRAM_KIND, VERSION_STATUS } from "../lib/labels05";
import { useCustomerNames } from "../lib/queries02";
import { navigate, segments, useRoute } from "../lib/router";
import { useAction } from "../lib/useAction";
import { P5Tabs } from "./phase05Shared";

const PICK = 100;

export function ProgramsPage() {
  const { can } = useAuth();
  const route = useRoute();
  const [id] = segments(route, "/planning/programs");
  if (!can(PERM5.programRead)) {
    return (
      <div className="page" data-testid="page-programs">
        <PageHead page="برنامه‌ریزی و کنترل · صفحه ۳۰" title="برنامه سفارش‌های فصلی، ماهانه و هفتگی" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p5fit--p30" data-testid="page-programs">
      <ProgramWorkspace id={id ?? null} />
    </div>
  );
}

/** Sum per unit (never across units): «۱۲۰ عدد» or «۱۰ عدد + ۴ جفت»; "—" for no rows. */
function perUnit(rows: AggregateDemandRow[], key: keyof AggregateDemandRow): string {
  if (rows.length === 0) return "—";
  const units = Array.from(new Set(rows.map((r) => r.uom_code)));
  return units
    .map((u) => {
      const s = decSum(rows.filter((r) => r.uom_code === u).map((r) => r[key] as string));
      return `${faDec(s) ?? "نامشخص"} ${UOM[u] ?? u}`;
    })
    .join(" + ");
}

function ProgramWorkspace({ id }: { id: string | null }) {
  const { can } = useAuth();
  const [newProgram, setNewProgram] = useState(false);
  const [newVersion, setNewVersion] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const programs = useQuery({
    queryKey: [...K5.programs, "list"],
    queryFn: async ({ signal }) => (await get5("/planning/programs", g5.programPage, { page_size: 25 }, signal)).data,
  });
  const list = programs.data?.items ?? [];
  const program = list.find((p) => p.program_id === id) ?? (id ? null : (list[0] ?? null));
  const one = useQuery({
    queryKey: [...K5.programs, "one", id],
    enabled: id !== null && programs.isSuccess && !list.some((p) => p.program_id === id),
    queryFn: async ({ signal }) => (await get5(`/planning/programs/${id ?? ""}`, g5.program, undefined, signal)).data,
  });
  const current = program ?? one.data ?? null;
  const versions = useQuery({
    queryKey: [...K5.programs, "versions", current?.program_id],
    enabled: current !== null,
    queryFn: async ({ signal }) => (await get5(`/planning/programs/${current?.program_id ?? ""}/versions`, g5.versionPage, { page_size: 25 }, signal)).data,
  });
  const vlist = versions.data?.items ?? [];
  const version = vlist.find((v) => v.program_version_id === picked) ?? vlist.find((v) => v.program_version_id === current?.current_version_id) ?? vlist[0] ?? null;
  const demand = useQuery({
    queryKey: [...K5.programs, "demand", version?.program_version_id],
    enabled: version !== null,
    queryFn: async ({ signal }) => (await get5(`/planning/program-versions/${version?.program_version_id ?? ""}/aggregate-demand`, g5.demand, undefined, signal)).data,
  });
  const rows = demand.data?.rows ?? [];
  const mayManage = can(PERM5.programManage);
  const parents: PlanningProgram[] = [];
  for (let p = current; p?.parent_program_id; ) {
    const parent = list.find((x) => x.program_id === p?.parent_program_id) ?? null;
    if (!parent) break;
    parents.unshift(parent);
    p = parent;
  }
  return (
    <>
      <PageHead
        page="برنامه‌ریزی و کنترل · صفحه ۳۰"
        title="برنامه سفارش‌های فصلی، ماهانه و هفتگی"
        lead="تقاضای قطعی و پیش‌بینی مشتریان، مصرف Forecast و کنترل دوباره‌شماری."
        actions={
          <>
            <PageInfoButtons
              help={<p>هر برنامه چند نسخه دارد؛ خطوط پیش‌بینی روی نسخه پیش‌نویس ثبت می‌شوند و نسخه پس از ارسال، با تأیید فرد دیگری معتبر می‌شود. سفارش قطعی منطبق، پیش‌بینی را مصرف می‌کند تا تقاضا دوبار شمرده نشود.</p>}
              owner="برنامه‌ریزی و کنترل"
              sources={[
                { label: "برنامه و نسخه", detail: "PlanningProgram, ProgramVersion, ForecastLine" },
                { label: "تقاضای قطعی", detail: "سفارش‌های تأییدشده و آزادشده برای برنامه‌ریزی (فاز ۲)" },
                { label: "مصرف Forecast", detail: "ForecastConsumption با نسخه قاعده" },
                { label: "نیاز مواد", detail: "فاز ۶ (DEC-015) — هنوز ساخته نشده" },
              ]}
            />
            {!mayManage ? (
              <DisabledAction primary label="ایجاد نسخه برنامه" reason="ساخت نسخه برنامه نقش برنامه‌ریز می‌خواهد." testId="version-new" />
            ) : !current ? (
              <DisabledAction primary label="ایجاد نسخه برنامه" reason="ابتدا یک برنامه بسازید یا انتخاب کنید." testId="version-new" />
            ) : (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setNewVersion(true); }} data-testid="version-new">ایجاد نسخه برنامه</button>
            )}
          </>
        }
      />
      <P5Tabs current="programs" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های برنامه">
        <Kpi label="برنامه منتخب" value={current ? current.code : "—"} note={current ? `${current.title_fa} · ${PROGRAM_KIND[current.kind] ?? current.kind} · ${formatJalaliDate(current.period_start)} تا ${formatJalaliDate(current.period_end)}` : "برنامه‌ای انتخاب نشده"} testId="kpi-program" />
        <Kpi label="تقاضای پیش‌بینی‌شده" value={demand.isError ? "—" : perUnit(rows, "forecast_qty")} note="مجموع خطوط پیش‌بینی این نسخه" testId="kpi-forecast" />
        <Kpi label="سفارش قطعی" value={demand.isError ? "—" : perUnit(rows, "firm_qty")} note="سفارش‌های قطعی منطبق با خطوط" testId="kpi-firm" />
        <Kpi label="پیش‌بینی باقی‌مانده" value={demand.isError ? "—" : perUnit(rows, "forecast_remaining_qty")} note="بدون دوباره‌شماری" tone="good" testId="kpi-remaining" />
      </ul>
      <div className="grid-main grid-main--p30">
        <section className="panel" aria-labelledby="ps-title" data-fid="program-structure" data-testid="program-structure">
          <div className="panel__head panel__head--wrap">
            <h2 id="ps-title">ساختار برنامه مشتری</h2>
            {mayManage ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setNewProgram(true); }} data-testid="program-new">برنامه جدید</button> : null}
          </div>
          <div className="togglebar5" role="group" aria-label="برنامه‌ها" data-testid="program-tabs">
            {list.slice(0, 6).map((p) => (
              <button key={p.program_id} type="button" className={p.program_id === current?.program_id ? "btn btn--outline btn--small is-on" : "btn btn--outline btn--small"} aria-pressed={p.program_id === current?.program_id} onClick={() => { setPicked(null); navigate(`/planning/programs/${p.program_id}`); }} title={p.title_fa}>
                <bdi dir="ltr">{p.code}</bdi><span className="sr-only"> — {p.title_fa}</span>
              </button>
            ))}
            {programs.isSuccess && list.length === 0 ? <span className="field__hint">هنوز برنامه‌ای ثبت نشده است.</span> : null}
            {programs.isError ? <span className="field__hint">فهرست برنامه‌ها دریافت نشد.</span> : null}
          </div>
          <div className="parttitle">سلسله‌مراتب برنامه سفارش</div>
          <ol className="steps5" aria-label="سلسله‌مراتب برنامه">
            {[...parents, ...(current ? [current] : [])].map((p, i, all) => (
              <li key={p.program_id} className={i === all.length - 1 ? "step5 step5--on" : "step5 step5--done"}>{PROGRAM_KIND[p.kind] ?? p.kind}: {p.title_fa}</li>
            ))}
            {version ? <li className="step5" data-testid="version-chip">نسخه {toFaDigits(version.version_no)} · {VERSION_STATUS[version.status]?.label ?? version.status}</li> : <li className="step5">بدون نسخه</li>}
          </ol>
          {version ? (
            <DataView query={demand} loading="در حال محاسبه تقاضای تجمیعی…" errorTitle="تقاضای تجمیعی دریافت نشد">
              {(d) => (
                <TableWrap>
                  <table className="table table--plain" data-testid="demand-table">
                    <thead><tr><th scope="col">بازه</th><th scope="col">تعداد سریال (سفارش قطعی)</th><th scope="col">تقاضای قطعی</th><th scope="col">پیش‌بینی باقی</th><th scope="col">وضعیت</th></tr></thead>
                    <tbody>
                      {d.rows.length === 0 ? (
                        <tr><td colSpan={5} className="table__empty">این نسخه هنوز خط پیش‌بینی ندارد.</td></tr>
                      ) : (
                        d.rows.map((r) => (
                          <tr key={r.forecast_line_id} data-testid="demand-row">
                            <td>{formatJalaliDate(r.period_start)} تا {formatJalaliDate(r.period_end)}</td>
                            <td>{toFaDigits(r.firm_order_count)}</td>
                            <td>{faDec(r.firm_qty)} {UOM[r.uom_code] ?? r.uom_code}</td>
                            <td>{faDec(r.forecast_remaining_qty)}</td>
                            <td>{r.consumption_pending ? <StatusChip tone="warning" label="مصرف اعمال نشده" /> : Number(r.forecast_remaining_qty) > 0 ? <StatusChip tone="info" label="پیش‌بینی" /> : <StatusChip tone="success" label="پوشش با سفارش قطعی" />}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          ) : (
            <p className="field__hint">{current ? "این برنامه هنوز نسخه‌ای ندارد؛ «ایجاد نسخه برنامه» را بزنید." : "برنامه‌ای انتخاب نشده است."}</p>
          )}
        </section>
        <DoubleCount rows={rows} demandOk={demand.isSuccess} rule={demand.data?.consumption_rule_version ?? null} version={version} />
      </div>
      <div className="grid-half">
        <section className="panel later-panel" aria-labelledby="bom-title" data-fid="bom-aggregate" data-testid="bom-aggregate">
          <div className="panel__head"><h2 id="bom-title">BOM تجمیعی برنامه</h2></div>
          <TableWrap>
            <table className="table table--plain">
              <thead><tr><th scope="col">ماده</th><th scope="col">نیاز ناخالص</th><th scope="col">موجودی آزاد مجاز</th><th scope="col">رزرو همین برنامه</th><th scope="col">نیاز خالص</th></tr></thead>
              <tbody><tr><td colSpan={5} className="table__empty">{LATER_TEXT}</td></tr></tbody>
            </table>
          </TableWrap>
          <p className="later__meta" data-testid="bom-closed">فاز مالک: <bdi dir="ltr">PHASE_06</bdi> — {CLOSED5.materialRequirements.reason}</p>
        </section>
        <section className="panel" aria-labelledby="cov-title" data-fid="coverage" data-testid="coverage">
          <div className="panel__head"><h2 id="cov-title">کنترل پوشش داده و Grade</h2></div>
          <ul className="bullets bullets--tight">
            <li className="bullet bullet--later"><strong>پوشش BOM معتبر</strong><p>{LATER_TEXT} (فاز ۶): پوشش BOM تأییدشده خطوط برنامه.</p></li>
            <li className="bullet bullet--later"><strong>گرید مواد</strong><p>{LATER_TEXT} (فاز ۶ و ۸): تخصیص بر اساس گرید.</p></li>
            <li className="bullet bullet--later"><strong>مالکیت مشتری</strong><p>{LATER_TEXT} (فاز ۶): مواد امانی مشتری.</p></li>
          </ul>
        </section>
      </div>
      {current ? <VersionPanel program={current} versions={vlist} version={version} onPick={setPicked} versionsError={versions.isError} /> : null}
      {programs.isSuccess && list.length === 0 && !id ? <EmptyState title="هنوز برنامه‌ای ثبت نشده است." hint="با «برنامه جدید» یک برنامه فصلی، ماهانه یا هفتگی بسازید." /> : null}
      {newProgram ? <NewProgramDialog programs={list} onClose={() => { setNewProgram(false); }} /> : null}
      {newVersion && current ? <NewVersionDialog program={current} versions={vlist} onClose={() => { setNewVersion(false); }} onCreated={(v) => { setPicked(v.program_version_id); }} /> : null}
    </>
  );
}

function DoubleCount({ rows, demandOk, rule, version }: { rows: AggregateDemandRow[]; demandOk: boolean; rule: string | null; version: ProgramVersion | null }) {
  const { can } = useAuth();
  const act = useAction();
  const [preview, setPreview] = useState<{ hash: string; count: number; unmatched: number; rule: string | null; problems: string[] } | null>(null);
  const units = Array.from(new Set(rows.map((r) => r.uom_code)));
  const val = (k: keyof AggregateDemandRow) => (demandOk && rows.length ? perUnit(rows, k) : "—");
  const consumed = demandOk && rows.length ? units.map((u) => `${faDec(decSum(rows.filter((r) => r.uom_code === u).map((r) => r.forecast_consumed_qty))) ?? "نامشخص"}−`).join(" + ") : "—";
  return (
    <section className="panel" aria-labelledby="dc-title" data-fid="double-count" data-testid="double-count">
      <div className="panel__head"><h2 id="dc-title">جلوگیری از دوباره‌شماری</h2></div>
      <div className="analysis5">
        <h3>محاسبه تقاضای خالص</h3>
        <div className="list-row5"><span>پیش‌بینی اولیه</span><b data-testid="dc-forecast">{val("forecast_qty")}</b></div>
        <div className="list-row5"><span>سفارش قطعی مصرف‌کننده Forecast</span><b data-testid="dc-consumed">{consumed}</b></div>
        <div className="list-row5"><span>پیش‌بینی آزاد</span><b>{val("forecast_remaining_qty")}</b></div>
        <div className="list-row5"><span>تقاضای کل برنامه‌ریزی‌شده</span><b data-testid="dc-total">{val("total_demand_qty")}</b></div>
      </div>
      <p className="ruleline ruleline--warning" data-testid="dc-rule">
        {rule ? <>نسخه قاعده مصرف: <bdi dir="ltr">{rule}</bdi>. مصرف بر اساس بازه، مشتری، محصول و استایل انجام می‌شود.</> : "قاعده مصرف Forecast هنوز نسخه ثبت‌شده ندارد؛ فقط پیش‌نمایش ممکن است."}
      </p>
      {version && can(PERM5.programManage) && version.status !== "APPROVED" ? (
        <p className="field__hint" data-testid="consume-wait">مصرف پیش‌بینی فقط روی نسخه تأییدشده انجام می‌شود.</p>
      ) : null}
      {version && can(PERM5.programManage) && version.status === "APPROVED" ? (
        <div className="rowbuttons">
          <button
            type="button"
            className="btn btn--outline btn--small"
            disabled={act.pending}
            onClick={() => {
              void act.run(async () => (await read5("/planning/forecast-consumption/preview", g5.preview, { program_version_id: version.program_version_id })).data).then((p) => {
                if (p) setPreview({ hash: p.preview_hash, count: p.consumptions.length, unmatched: p.unmatched_order_line_ids.length, rule: p.rule_version, problems: p.problems.map((x) => x.message_fa) });
              });
            }}
            data-testid="consume-preview"
          >
            پیش‌نمایش مصرف
          </button>
          {preview ? (
            <button
              type="button"
              className="btn btn--outline btn--small"
              disabled={act.pending || preview.count === 0}
              onClick={() => { void act.run((key) => send5(`/planning/program-versions/${version.program_version_id}/consume`, g5.consumed, { preview_hash: preview.hash }, key, version.row_version), [K5.programs]).then((ok) => { if (ok) setPreview(null); }); }}
              data-testid="consume-apply"
            >
              اعمال مصرف ({toFaDigits(preview.count)} ردیف)
            </button>
          ) : null}
        </div>
      ) : null}
      {preview ? (
        <p className="field__hint" data-testid="consume-preview-result" role="status">
          پیش‌نمایش: {toFaDigits(preview.count)} مصرف، {toFaDigits(preview.unmatched)} سفارش بدون خط منطبق{preview.rule ? "" : " · قاعده بدون نسخه"}{preview.problems.length ? ` · ${preview.problems.join("؛ ")}` : ""}
        </p>
      ) : null}
      <ActionError error={act.error} />
    </section>
  );
}

// ------------------------------------------------------------------------------------------- versions
function VersionPanel({ program, versions, version, onPick, versionsError }: { program: PlanningProgram; versions: ProgramVersion[]; version: ProgramVersion | null; onPick: (id: string) => void; versionsError: boolean }) {
  const { can, me } = useAuth();
  const act = useAction();
  const [reject, setReject] = useState(false);
  const [addLine, setAddLine] = useState(false);
  const names = useCustomerNames();
  const lines = useQuery({
    queryKey: [...K5.programs, "forecast", version?.program_version_id],
    enabled: version !== null,
    queryFn: async ({ signal }) => (await get5(`/planning/program-versions/${version?.program_version_id ?? ""}/forecast-lines`, g5.forecastPage, { page_size: 100 }, signal)).data,
  });
  const draft = version?.status === "DRAFT";
  const self = version?.submitted_by === me?.user.user_id;
  const approveReason = !can(PERM5.programApprove) ? "تأیید نسخه نقش مدیر برنامه‌ریزی می‌خواهد." : version?.status !== "SUBMITTED" ? "فقط نسخه ارسال‌شده تأیید می‌شود." : self ? "این نسخه را خودتان ارسال کرده‌اید؛ تأیید با فرد دیگری است." : null;
  return (
    <section className="panel" aria-labelledby="vp-title" data-testid="version-panel">
      <div className="panel__head panel__head--wrap">
        <h2 id="vp-title">نسخه‌ها و خطوط پیش‌بینی — {program.title_fa}</h2>
        <span className="code14" dir="ltr">{program.code}</span>
      </div>
      {versionsError ? <p className="field__hint" role="status">نسخه‌ها دریافت نشد.</p> : null}
      <div className="togglebar5" role="group" aria-label="نسخه‌های برنامه">
        {versions.map((v) => (
          <button key={v.program_version_id} type="button" className={v.program_version_id === version?.program_version_id ? "btn btn--outline btn--small is-on" : "btn btn--outline btn--small"} aria-pressed={v.program_version_id === version?.program_version_id} onClick={() => { onPick(v.program_version_id); }}>
            نسخه {toFaDigits(v.version_no)} · {VERSION_STATUS[v.status]?.label ?? v.status}
          </button>
        ))}
      </div>
      {version ? (
        <>
          <dl className="meta meta--rows">
            <div><dt>وضعیت</dt><dd><StatusChip {...toneLabel(VERSION_STATUS, version.status)} testId="version-status" /></dd></div>
            <div><dt>خطوط پیش‌بینی</dt><dd>{toFaDigits(version.forecast_line_count)}</dd></div>
            <div><dt>ثبت</dt><dd>{formatJalaliDateTime(version.created_at)}</dd></div>
            {version.decision_reason ? <div><dt>دلیل تصمیم</dt><dd>{version.decision_reason}</dd></div> : null}
          </dl>
          <DataView query={lines} loading="در حال دریافت خطوط پیش‌بینی…" errorTitle="خطوط پیش‌بینی دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "خط پیش‌بینی ثبت نشده است." }}>
            {(d) => (
              <TableWrap>
                <table className="table table--plain" data-testid="forecast-table">
                  <thead><tr><th scope="col">مشتری</th><th scope="col">بازه</th><th scope="col">مقدار</th><th scope="col">یادداشت</th></tr></thead>
                  <tbody>
                    {d.items.map((l) => (
                      <tr key={l.forecast_line_id} data-testid="forecast-row">
                        <td>{l.customer_id ? (names.get(l.customer_id)?.display_name_fa ?? l.customer_id.slice(0, 8)) : "همه مشتریان"}</td>
                        <td>{formatJalaliDate(l.period_start)} تا {formatJalaliDate(l.period_end)}</td>
                        <td>{faDec(l.quantity)} {UOM[l.uom_code] ?? l.uom_code}</td>
                        <td>{l.note ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        </>
      ) : null}
      <ActionError error={act.error} />
      <div className="rowbuttons">
        <span className="field__hint">تأیید نسخه با فرد دیگری غیر از ارسال‌کننده و با تأیید هویت دومرحله‌ای انجام می‌شود.</span>
        <div className="actions">
          {draft && can(PERM5.programManage) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setAddLine(true); }} data-testid="forecast-add">افزودن خط پیش‌بینی</button> : null}
          {draft && can(PERM5.programManage) ? (
            <button type="button" className="btn btn--outline btn--small" disabled={act.pending || version.forecast_line_count === 0} onClick={() => { void act.run((key) => send5(`/planning/program-versions/${version.program_version_id}/submit`, g5.version, {}, key, version.row_version), [K5.programs]); }} data-testid="version-submit">ارسال برای تأیید</button>
          ) : null}
          {version?.status === "SUBMITTED" ? (
            approveReason ? (
              <DisabledAction label="تأیید نسخه" reason={approveReason} testId="version-approve" />
            ) : (
              <>
                <button type="button" className="btn btn--primary btn--small" disabled={act.pending} onClick={() => { void act.run((key) => send5(`/planning/program-versions/${version.program_version_id}/approve`, g5.version, { note: "" }, key, version.row_version), [K5.programs]); }} data-testid="version-approve">تأیید نسخه</button>
                <button type="button" className="btn btn--outline btn--small" onClick={() => { setReject(true); }} data-testid="version-reject">رد نسخه</button>
              </>
            )
          ) : null}
        </div>
      </div>
      {reject && version ? (
        <ReasonDialog title="رد نسخه برنامه" submitLabel="رد نسخه" danger action={act} onClose={() => { setReject(false); act.reset(); }} onSubmit={async (reason) => (await act.run((key) => send5(`/planning/program-versions/${version.program_version_id}/reject`, g5.version, { reason }, key, version.row_version), [K5.programs])) !== undefined} />
      ) : null}
      {addLine && version ? <ForecastDialog version={version} program={program} onClose={() => { setAddLine(false); }} /> : null}
    </section>
  );
}

function NewProgramDialog({ programs, onClose }: { programs: PlanningProgram[]; onClose: () => void }) {
  const act = useAction();
  const [kind, setKind] = useState<ProgramKind>("SEASON");
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [parent, setParent] = useState("");
  const [start, setStart] = useState<string | null>(null);
  const [end, setEnd] = useState<string | null>(null);
  const ok = /^PG-[0-9]{4}-[0-9]{1,4}$/.test(code) && title.trim() !== "" && start !== null && end !== null;
  return (
    <Dialog title="برنامه جدید" onClose={onClose} testId="program-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5("/planning/programs", g5.program, { kind, code, title_fa: title.trim(), parent_program_id: parent || null, period_start: start, period_end: end }, key), [K5.programs]).then((p) => { if (p) { onClose(); navigate(`/planning/programs/${p.data.program_id}`); } });
        }}
      >
        <Field label="نوع برنامه">
          {(id) => (
            <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value as ProgramKind); }} data-testid="pg-kind">
              {(["SEASON", "MONTH", "WEEK"] as const).map((k) => <option key={k} value={k}>{PROGRAM_KIND[k]}</option>)}
            </select>
          )}
        </Field>
        <Field label="کد برنامه (PG-سال شمسی-شماره)" hint="مثال: PG-1405-1 (متن، نه عدد)">
          {(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} required data-testid="pg-code" />}
        </Field>
        <Field label="عنوان">
          {(id) => <input id={id} className="input" value={title} maxLength={200} onChange={(e) => { setTitle(e.target.value); }} required data-testid="pg-title" />}
        </Field>
        <Field label="برنامه والد (اختیاری)">
          {(id) => (
            <select id={id} className="input" value={parent} onChange={(e) => { setParent(e.target.value); }}>
              <option value="">بدون والد</option>
              {programs.map((p) => <option key={p.program_id} value={p.program_id}>{p.title_fa}</option>)}
            </select>
          )}
        </Field>
        <div className="formgrid formgrid--two">
          <JalaliDateField label="شروع دوره" value={start} onChange={setStart} required testId="pg-start" />
          <JalaliDateField label="پایان دوره" value={end} onChange={setEnd} required testId="pg-end" />
        </div>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="pg-submit">ثبت برنامه</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function NewVersionDialog({ program, versions, onClose, onCreated }: { program: PlanningProgram; versions: ProgramVersion[]; onClose: () => void; onCreated: (v: ProgramVersion) => void }) {
  const act = useAction();
  const [based, setBased] = useState(versions[0]?.program_version_id ?? "");
  const [reason, setReason] = useState("");
  const first = versions.length === 0;
  return (
    <Dialog title="ایجاد نسخه برنامه" onClose={onClose} testId="version-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5(`/planning/programs/${program.program_id}/versions`, g5.version, { based_on_version_id: based || null, change_reason: reason.trim() }, key), [K5.programs]).then((v) => { if (v) { onCreated(v.data); onClose(); } });
        }}
      >
        {!first ? (
          <Field label="بر پایه نسخه">
            {(id) => (
              <select id={id} className="input" value={based} onChange={(e) => { setBased(e.target.value); }}>
                <option value="">نسخه خالی</option>
                {versions.map((v) => <option key={v.program_version_id} value={v.program_version_id}>نسخه {toFaDigits(v.version_no)}</option>)}
              </select>
            )}
          </Field>
        ) : null}
        <Field label={first ? "توضیح (اختیاری برای نسخه اول)" : "دلیل تغییر (الزامی)"}>
          {(id) => <input id={id} className="input" value={reason} maxLength={1000} onChange={(e) => { setReason(e.target.value); }} required={!first} data-testid="version-reason" />}
        </Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={act.pending || (!first && reason.trim().length < 3)} data-testid="version-submit-new">ایجاد نسخه</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function ForecastDialog({ version, program, onClose }: { version: ProgramVersion; program: PlanningProgram; onClose: () => void }) {
  const act = useAction();
  const [product, setProduct] = useState("");
  const [style, setStyle] = useState("");
  const [qty, setQty] = useState("");
  const [start, setStart] = useState<string | null>(program.period_start);
  const [end, setEnd] = useState<string | null>(program.period_end);
  const [note, setNote] = useState("");
  const ok = product !== "" && /^\d+(\.\d+)?$/.test(qty) && start !== null && end !== null;
  return (
    <Dialog title="افزودن خط پیش‌بینی" onClose={onClose} testId="forecast-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5(`/planning/program-versions/${version.program_version_id}/forecast-lines`, g5.forecast, { product_id: product, style_id: style || null, customer_id: null, quantity: qty, period_start: start, period_end: end, ...(note.trim() ? { note: note.trim() } : {}) }, key, version.row_version), [K5.programs]).then((l) => { if (l) onClose(); });
        }}
      >
        <SearchPicker
          label="محصول"
          testId="fl-product"
          value={product}
          onChange={(v) => { setProduct(v); setStyle(""); }}
          queryKey={["p2", "products", "for-p5"]}
          emptyLabel="— انتخاب محصول —"
          placeholder="شماره یا نام محصول…"
          fetchPage={async (q, cursor, signal) => {
            const d = (await get("/identity/products", g.productPage, { q: q || undefined, cursor, page_size: PICK }, signal)).data;
            return { options: d.items.map((p) => ({ id: p.product_id, label: `${p.product_no} · ${p.name_fa}` })), next: d.page.next_cursor };
          }}
        />
        <SearchPicker
          key={product}
          label="استایل (اختیاری)"
          testId="fl-style"
          value={style}
          onChange={setStyle}
          disabled={!product}
          searchable={false}
          queryKey={["p2", "styles", "for-p5", product]}
          emptyLabel="همه استایل‌ها"
          fetchPage={async (_q, cursor, signal) => {
            const d = (await get(`/identity/products/${product}/styles`, g.stylePage, { cursor, page_size: PICK }, signal)).data;
            return { options: d.items.map((s) => ({ id: s.style_id, label: `${s.style_no} · ${s.name_fa}` })), next: d.page.next_cursor };
          }}
        />
        <Field label="مقدار پیش‌بینی (به واحد محصول)">
          {(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={qty} onChange={(e) => { setQty(e.target.value.trim()); }} required data-testid="fl-qty" />}
        </Field>
        <div className="formgrid formgrid--two">
          <JalaliDateField label="شروع بازه" value={start} onChange={setStart} required testId="fl-start" />
          <JalaliDateField label="پایان بازه" value={end} onChange={setEnd} required testId="fl-end" />
        </div>
        <Field label="یادداشت (اختیاری)">
          {(id) => <input id={id} className="input" value={note} maxLength={500} onChange={(e) => { setNote(e.target.value); }} />}
        </Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="fl-submit">ثبت خط</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}


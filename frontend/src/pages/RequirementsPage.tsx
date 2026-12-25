// Page 20 «نیازسنجی و تأمین تجمیعی» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.3; the 13_20 template): a stored
// requirement run (getRequirementRun, routed) with its per-material netting: gross, eligible stock, reserved, open
// supply, net and BOM coverage. Listing and starting runs stay PLANNED in 0.20.0-draft (input assembly from the
// database is not built; the rule gates DEC-015 / DEC-017 / DEC-106 are APPROVED and open, 06.8 final wiring, and
// supply.requirement.run stays withheld until the run exists), so the page opens a run by its id and
// says so honestly; it never shows sample rows. Purchase requisitions / supply orders are PLANNED (DEC-104).
// No price, cost or tax anywhere (N6-10).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError } from "../api/client";
import { g6, get6, GATED6, K6, PERM6, PLANNED6, type RequirementRow } from "../api/phase06";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Field } from "../components/Form";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { COVERAGE, positive, qty, shortId } from "../lib/labels06";
import { navigate } from "../lib/router";
import { Cards, Denied, Gate, InfoButtons, Kpis, Process, SearchField, Shell, TablePanel, Tasks, Visual } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { GateNote, MaterialRef, PlannedState, SnapshotFreshness } from "./phase06Shared";

export function RequirementsPage({ runId }: { runId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM6.requirementRead)) return <Denied testId="requirements-page" page="صفحه ۲۰ · فاز ۶" title="نیازسنجی و تأمین تجمیعی" />;
  return <RequirementsView runId={runId} />;
}

const RULES = "نیاز خالص = تقاضای ناخالص − موجودی واجد شرایط (مجاز، هم‌گرید، آزاد از رزرو) − تأمین باز. Forecast فقط تا سقف تقاضای قطعی مصرف می‌شود و دو بار شمرده نمی‌شود (DEC-106 مصوب). تبدیل واحد فقط با ضریب تأییدشده (DEC-017 مصوب).";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function RequirementsView({ runId }: { runId: string | null }) {
  const [typed, setTyped] = useState(runId ?? "");
  const [term, setTerm] = useState("");
  const run = useQuery({
    queryKey: [...K6.requirements, "run", runId],
    enabled: !!runId,
    queryFn: async ({ signal }) => (await get6(`/supply/requirement-runs/${runId ?? ""}`, g6.run, undefined, signal)).data,
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 2,
  });
  const r = run.data ?? null;
  const rows = r?.rows ?? [];
  const shown = rows.filter((x) => !term.trim() || x.material_id.startsWith(term.trim()) || (x.required_grade_text ?? "").includes(term.trim()));
  const short = rows.filter((x) => positive(x.net_qty)).length;
  const covered = rows.filter((x) => x.coverage === "COMPLETE").length;
  const known = !!r;
  return (
    <Shell
      testId="requirements-page"
      page="صفحه ۲۰"
      chip="20"
      head={
        <P3Head
          page="صفحه ۲۰ · فاز ۶ · تأمین"
          title="نیازسنجی و تأمین تجمیعی"
          lead="خالص‌سازی نیاز مواد از تقاضا و موجودی."
          actions={
            <>
              <InfoButtons owner="مالک: تأمین؛ ورودی از برنامه‌ریزی (فاز ۵) و انبار. منبع: اجرای ذخیره‌شده نیاز با تاریخ تقاضا، موجودی و Snapshot." rules={RULES} />
              <DisabledAction primary label="بازمحاسبه نیاز" reason={PLANNED6.startRequirementRun ?? ""} testId="req-run-disabled" />
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه اجرای نیاز">
          <IconKpi icon="calendar" label="برنامه انتخاب‌شده" value={r ? (r.program_version_id ? <code dir="ltr">{shortId(r.program_version_id)}</code> : "بدون نسخه برنامه") : "—"} note={r ? `محاسبه ${formatJalaliDateTime(r.computed_at)}` : "اجرایی باز نشده"} testId="kpi-req-program" />
          <IconKpi icon="layers" label="BOM پوشش‌دهنده" value={known ? `${toFaDigits(covered)} از ${toFaDigits(rows.length)}` : "—"} note="ردیف با BOM کامل" testId="kpi-req-bom" />
          <IconKpi icon="alert" label="مواد با کسری" value={known ? toFaDigits(short) : "—"} note="نیاز خالص بزرگ‌تر از صفر" tone={short > 0 ? "critical" : undefined} testId="kpi-req-short" />
          <IconKpi icon="clock" label="وعده‌های در خطر" value="—" note="موتور تأمین (DEC-104) ساخته نشده" tone="later" testId="kpi-req-eta" />
        </Kpis>
      }
      filters={
        <>
          <form
            className="p6runform"
            onSubmit={(e) => {
              e.preventDefault();
              if (UUID.test(typed.trim())) navigate(`/supply/requirements/${typed.trim()}`);
            }}
          >
            <Field label="شناسه اجرای نیاز">
              {(id) => <input id={id} className="input" dir="ltr" value={typed} placeholder="UUID اجرای ذخیره‌شده" onChange={(e) => { setTyped(e.target.value); }} data-testid="req-run-id" />}
            </Field>
            <button type="submit" className="btn btn--outline btn--compact" disabled={!UUID.test(typed.trim())} data-testid="req-run-open">باز کردن</button>
          </form>
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            { label: "تاریخ تقاضا، موجودی و Snapshot روی اجرا ثبت است.", ok: known ? true : null },
            { label: "موجودی قرنطینه / Hold واجد شرایط نیست.", ok: true },
            { label: "تبدیل واحد بدون قاعده انجام نمی‌شود.", ok: true },
          ]}
          note="داده نمونه جای اجرای نیاز نمایش داده نمی‌شود."
          extra={
            <>
              <GateNote compact decisions={GATED6.startRequirementRun ?? []} testId="req-gate-note" />
              <PlannedState title="فهرست اجراهای نیاز" reason={PLANNED6.listRequirementRuns ?? ""} testId="req-list-planned" />
            </>
          }
        />
      }
      visual={
        <Visual title="تحلیل مواد تجمیعی" id="p20-vis">
          <SnapshotFreshness compact />
          <Cards
            items={[
              { label: "مشتری / برند", value: <span className="muted">در اجرای نیاز ثبت نمی‌شود</span> },
              { label: "برنامه", value: r?.program_version_id ? <code dir="ltr">{shortId(r.program_version_id)}</code> : "—" },
              { label: "دوره", value: r ? `تقاضا تا ${formatJalaliDateTime(r.demand_as_of)}` : "—" },
              { label: "نوع تقاضا", value: r ? `قطعی + Forecast (${toFaDigits(r.uncovered.length)} پوشش‌نیافته)` : "—" },
              { label: "گرید کیفی", value: r ? toFaDigits(new Set(rows.map((x) => x.required_grade_text ?? "—")).size) + " گرید متمایز" : "—" },
              { label: "اطلاعات موجودی", value: r ? (r.snapshot_as_of ? `Snapshot ${formatJalaliDateTime(r.snapshot_as_of)}` : "بدون Snapshot راهکاران") : "—" },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel title="خالص‌سازی نیاز مواد" id="p20-table" actions={<DisabledAction label="درخواست خرید" reason={PLANNED6.createPurchaseRequisition ?? ""} testId="req-pr-disabled" />}>
          {runId ? (
            <DataView query={run} loading="در حال دریافت اجرای نیاز…" errorTitle="اجرای نیاز دریافت نشد">
              {() => <RunTable rows={shown} empty={rows.length === 0 ? "این اجرا ردیف نیازی ندارد." : "ردیفی با این جستجو نیست."} />}
            </DataView>
          ) : (
            <RunTable rows={[]} empty={`اجرای نیازی باز نشده است. شناسه یک اجرای ذخیره‌شده را وارد کنید؛ ${PLANNED6.listRequirementRuns ?? ""}`} />
          )}
          {r && r.uncovered.length > 0 ? (
            <details className="p6details" data-testid="req-uncovered">
              <summary>تقاضای پوشش‌نیافته ({toFaDigits(r.uncovered.length)})</summary>
              <ul className="plain-list">{r.uncovered.map((u, i) => <li key={`${u.serial_id ?? u.forecast_line_id ?? ""}-${String(i)}`}>{u.serial_id ? `سریال ${shortId(u.serial_id)}` : `Forecast ${shortId(u.forecast_line_id)}`}: {u.reason}</li>)}</ul>
            </details>
          ) : null}
        </TablePanel>
      }
      tasks={<Tasks items={["کسری مواد پس از خالص‌سازی به GAP و تأمین می‌رود (صفحه ۱۹).", PLANNED6.listSupplyOrders ?? ""]} />}
      process={<Process steps={["Forecast", "MRP", "خرید", "دریافت"]} current={r ? 2 : null} />}
    />
  );
}

function RunTable({ rows, empty }: { rows: RequirementRow[]; empty: string }) {
  return (
    <TableWrap>
      <table className="p3table" data-testid="req-table">
        <thead>
          <tr><th scope="col">ماده</th><th scope="col">تقاضای ناخالص</th><th scope="col">موجودی واجد شرایط</th><th scope="col">رزروهای مرتبط</th><th scope="col">نیاز خالص</th><th scope="col">اقدام</th><th scope="col">عملیات</th></tr>
        </thead>
        <tbody>
          {rows.map((x) => (
            <tr key={`${x.material_id}-${x.uom}-${x.required_grade_text ?? ""}`} data-testid="req-row">
              <td><MaterialRef id={x.material_id} />{x.required_grade_text ? <small className="cell-sub">گرید {x.required_grade_text}</small> : null}</td>
              <td>{qty(x.gross_qty, x.uom)}{positive(x.forecast_consumed_qty) ? <small className="cell-sub">Forecast {qty(x.forecast_consumed_qty)}</small> : null}</td>
              <td>{qty(x.eligible_stock_qty, x.uom)}</td>
              <td>{qty(x.reserved_qty, x.uom)}<small className="cell-sub">تأمین باز {qty(x.open_supply_qty)}</small></td>
              <td><strong>{qty(x.net_qty, x.uom)}</strong></td>
              <td><StatusChip {...toneLabel(COVERAGE, x.coverage)} />{x.problems.length > 0 ? <small className="cell-sub">{x.problems.join("، ")}</small> : null}</td>
              <td>{positive(x.net_qty) ? <a className="btn btn--outline btn--small" href="#/warehouse/gaps" data-testid="req-gap-link">GAP</a> : <span className="muted">—</span>}</td>
            </tr>
          ))}
          {rows.length === 0 ? <tr><td colSpan={7} className="table__empty" data-testid="req-empty">{empty}</td></tr> : null}
        </tbody>
      </table>
    </TableWrap>
  );
}

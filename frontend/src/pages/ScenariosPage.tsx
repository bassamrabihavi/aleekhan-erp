// Page 32 «شبیه‌ساز ظرفیت و تخصیص منابع» (MOCK_UI_BINDING §10.4): capacity scenarios (kind badge: WHAT_IF never
// becomes a commitment), resource transfers that NAME their people / machines (the catalogue's staff slider is
// REJECTED, C-155), the asynchronous solver run (202 + worker; state, solver status with the gap, never «بهینه»
// after a time limit), the run impact (donor / receiver / net effect in person-minutes - no SWU, DEC-012 open;
// commitments before / after), bottlenecks and constraint violations, approval by a planning manager who is not
// the scenario creator (warnings acknowledged by code, fresh MFA) and apply (COMMIT_CANDIDATE / REPAIR only;
// commitments stay TENTATIVE until the firm-commit rules are approved, DEC-085 (a) / DEC-013).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g5, get5, K5, PERM5, send5, type CapacityScenario, type Demand, type ScenarioKind, type ScenarioRun } from "../api/phase05";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { EmptyState } from "../components/States";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { APPROVAL, decShare, decSum, faDelta, localInputToUtc, minutesText, pctText, RESOURCE_KIND, SCENARIO_KIND, SEVERITY, utcToLocalInput } from "../lib/labels05";
import { fetchAllOptions } from "../lib/paging";
import { navigate, segments, useRoute } from "../lib/router";
import { useAction } from "../lib/useAction";
import { lineName, n, useLines } from "../lib/queries05";
import { KindBadge, Minutes, RunLine, SerialRef, WhatIfBanner } from "./phase05Shared";

const ACTIVE = new Set(["QUEUED", "RUNNING", "CANCEL_REQUESTED"]);

export function ScenariosPage() {
  const { can } = useAuth();
  const route = useRoute();
  const [id] = segments(route, "/planning/scenarios");
  if (!can(PERM5.scenarioRead)) {
    return (
      <div className="page" data-testid="page-scenarios">
        <PageHead page="برنامه‌ریزی و کنترل · صفحه ۳۲" title="شبیه‌ساز ظرفیت و تخصیص منابع" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p5fit--p32" data-testid="page-scenarios">
      <ScenarioWorkspace id={id ?? null} />
    </div>
  );
}

function ScenarioWorkspace({ id }: { id: string | null }) {
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);
  const list = useQuery({
    queryKey: [...K5.scenarios, "list"],
    queryFn: async ({ signal }) => (await get5("/planning/capacity-scenarios", g5.scenarioPage, { page_size: 25, status: "DRAFT" }, signal)).data,
  });
  const chosen = id ?? list.data?.items[0]?.scenario_id ?? null;
  const sc = useQuery({
    queryKey: [...K5.scenarios, "one", chosen],
    enabled: chosen !== null,
    queryFn: async ({ signal }) => {
      const r = await get5(`/planning/capacity-scenarios/${chosen ?? ""}`, g5.scenario, undefined, signal);
      return { ...r.data, etag: r.version ?? r.data.row_version };
    },
  });
  const mayManage = can(PERM5.scenarioManage);
  return (
    <>
      <PageHead
        page="برنامه‌ریزی و کنترل · صفحه ۳۲"
        title="شبیه‌ساز ظرفیت و تخصیص منابع"
        lead="سناریوسازی بدون دستکاری برنامه متعهد؛ انتقال نفر و ماشین با نام."
        actions={
          <>
            <PageInfoButtons
              help={<p>سناریو برنامه متعهد را تغییر نمی‌دهد. اجرای حل‌کننده در صف انجام می‌شود؛ نتیجه سناریوی WHAT_IF هرگز تعهد نمی‌سازد. تأیید با مدیر برنامه‌ریزی (غیر از سازنده) و اعمال فقط برای نامزد تعهد و ترمیم ممکن است.</p>}
              owner="برنامه‌ریزی و کنترل"
              sources={[
                { label: "سناریو و اجرا", detail: "CapacityScenario, ScenarioRun (حل‌کننده CP-SAT، کار capacity_solve)" },
                { label: "منابع", detail: "تقویم تأییدشده، نفرات برنامه‌ریزی، ماشین‌ها (نام هر منبع در انتقال)" },
                { label: "واحد", detail: "نفر-دقیقه و ماشین-دقیقه جدا؛ SWU تا تصمیم DEC-012 نمایش داده نمی‌شود" },
              ]}
            />
            {mayManage ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setCreating(true); }} data-testid="scenario-new">
                ذخیره پیش‌نویس سناریو
              </button>
            ) : (
              <DisabledAction primary label="ذخیره پیش‌نویس سناریو" reason="ساخت سناریو نقش برنامه‌ریز یا سرپرست خط می‌خواهد." />
            )}
          </>
        }
      />
      <nav className="pagetabs" aria-label="سناریوهای پیش‌نویس" data-testid="scenario-tabs">
        {(list.data?.items ?? []).map((s) => (
          <a key={s.scenario_id} href={`#/planning/scenarios/${s.scenario_id}`} className="pagetabs__item" aria-current={s.scenario_id === chosen ? "page" : undefined}>
            <bdi dir="ltr">{s.code}</bdi> · {s.title_fa}
          </a>
        ))}
        <a href="#/planning/schedule" className="pagetabs__item">زمان‌بندی متعهد (صفحه ۳۱)</a>
      </nav>
      {list.isSuccess && list.data.items.length === 0 && chosen === null ? (
        <>
          <EmptyScenario />
        </>
      ) : null}
      {chosen !== null ? (
        <DataView query={sc} loading="در حال دریافت سناریو…" errorTitle="سناریو دریافت نشد">
          {(s) => <ScenarioBody sc={s} etag={s.etag} />}
        </DataView>
      ) : list.isPending ? null : list.isError ? (
        <DataView query={list} loading="" errorTitle="فهرست سناریوها دریافت نشد">{() => null}</DataView>
      ) : null}
      {creating ? <NewScenarioDialog onClose={() => { setCreating(false); }} /> : null}
    </>
  );
}

function EmptyScenario() {
  return (
    <>
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های سناریو">
        <Kpi label="نیروی قابل تخصیص" value="—" note="سناریویی انتخاب نشده" />
        <Kpi label="انتقال پیشنهادی" value="—" note="سناریویی انتخاب نشده" />
        <Kpi label="افزایش خط مقصد (نفر-دقیقه)" value="—" note="سناریویی انتخاب نشده" />
        <Kpi label="تغییر خالص کارخانه" value="—" note="سناریویی انتخاب نشده" tone="good" />
      </ul>
      <EmptyState title="هنوز سناریوی پیش‌نویسی ثبت نشده است." hint="با «ذخیره پیش‌نویس سناریو» یک سناریو بسازید." />
    </>
  );
}

// ------------------------------------------------------------------------------------------------ body
function ScenarioBody({ sc, etag }: { sc: CapacityScenario; etag: number }) {
  const runs = useQuery({
    queryKey: [...K5.scenarios, "runs", sc.scenario_id],
    queryFn: async ({ signal }) => (await get5(`/planning/capacity-scenarios/${sc.scenario_id}/runs`, g5.runPage, { page_size: 10 }, signal)).data,
    refetchInterval: (q) => (q.state.data?.items.some((r) => ACTIVE.has(r.state)) ? 2000 : false),
  });
  const transfers = useQuery({
    queryKey: [...K5.scenarios, "transfers", sc.scenario_id],
    queryFn: async ({ signal }) => (await get5(`/planning/capacity-scenarios/${sc.scenario_id}/transfers`, g5.transferPage, { page_size: 50 }, signal)).data,
  });
  const run = runs.data?.items[0] ?? null;
  const done = run?.state === "SUCCEEDED";
  const impact = useQuery({
    queryKey: [...K5.scenarios, "impact", run?.run_id],
    enabled: done,
    queryFn: async ({ signal }) => (await get5(`/planning/scenario-runs/${run?.run_id ?? ""}/impact`, g5.impact, undefined, signal)).data,
  });
  const firstDay = sc.horizon_from.slice(0, 10);
  const lastDay = new Date(Math.max(Date.parse(sc.horizon_from), Date.parse(sc.horizon_to) - 1)).toISOString().slice(0, 10);
  const cap = useQuery({
    queryKey: [...K5.scenarios, "capacity", firstDay, lastDay],
    queryFn: async ({ signal }) => (await get5("/planning/capacity/available", g5.capacity, { first_day: firstDay, last_day: lastDay }, signal)).data,
  });
  const live = (transfers.data?.items ?? []).filter((t) => t.status !== "REMOVED");
  const members = new Set(live.flatMap((t) => t.member_ids)).size;
  const machines = new Set(live.flatMap((t) => t.machine_ids)).size;
  const receiver = live.length ? decSum(live.map((t) => t.receiver_effect?.capacity_person_min_delta ?? null)) : null;
  const donor = live.length ? decSum(live.map((t) => t.donor_effect?.capacity_person_min_delta ?? null)) : null;
  const net = live.length ? decSum(live.map((t) => t.net_effect?.capacity_person_min_delta ?? null)) : null;
  // REV-0538 (05.7): without the roster read right the API leaves per-person capacity out and says so
  const personsHidden = (cap.data?.problems ?? []).some((p) => p.code === "PERSONS_NOT_VISIBLE");
  const persons = cap.data ? new Set(cap.data.persons.filter((p) => p.days.some((d) => d.minutes !== null && d.minutes !== "0")).map((p) => p.member_id)).size : null;
  const notComputed = live.length === 0 ? "انتقالی ثبت نشده" : "نامشخص — پس از اجرای حل‌کننده محاسبه می‌شود";
  return (
    <>
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های سناریو">
        <Kpi label="نیروی قابل تخصیص" value={cap.isError || personsHidden ? "—" : persons === null ? "…" : `${n(persons)} نفر`} note={personsHidden ? "نیاز به مجوز مشاهدهٔ نفرات" : "نفر با تقویم تأییدشده در افق سناریو"} testId="kpi-persons" />
        <Kpi label="انتقال پیشنهادی" value={transfers.data ? `${n(members)} نفر` : "…"} note={`${n(machines)} ماشین · منابع با نام (نه شمارنده)`} testId="kpi-transfer" />
        <Kpi label="افزایش خط مقصد (نفر-دقیقه)" value={faDelta(receiver) ?? "نامشخص"} note={receiver === null ? notComputed : "نفر-دقیقه ظرفیت خط مقصد (نه SWU)"} testId="kpi-receiver" />
        <Kpi label="تغییر خالص کارخانه" value={faDelta(net) ?? "نامشخص"} note={net === null ? notComputed : "نفر-دقیقه پس از کاهش ظرفیت مبدأ"} tone="good" testId="kpi-net" />
      </ul>
      <div className="grid-half grid-half--p32">
        <TransferForm sc={sc} etag={etag} run={run} />
        <section className="panel" aria-labelledby="net-title" data-fid="net-effect" data-testid="net-effect">
          <div className="panel__head panel__head--wrap">
            <h2 id="net-title">اثر خالص سناریو</h2>
            <KindBadge kind={sc.kind} />
          </div>
          <div className="tiles5">
            <div className="tile5"><h3>افزایش خط مقصد</h3><b data-testid="tile-receiver">{faDelta(receiver) ?? "نامشخص"}</b><p className="field__hint">نفر-دقیقه</p></div>
            <div className="tile5"><h3>کاهش خط مبدأ</h3><b data-testid="tile-donor">{faDelta(donor) ?? "نامشخص"}</b><p className="field__hint">نفر-دقیقه</p></div>
            <div className="tile5"><h3>خالص کارخانه</h3><b data-testid="tile-net">{faDelta(net) ?? "نامشخص"}</b><p className="field__hint">نفر-دقیقه</p></div>
          </div>
          <div className="parttitle">تغییر تعهدها پس از جابه‌جایی</div>
          <TableWrap>
            <table className="table table--plain" data-testid="impact-table">
              <thead><tr><th scope="col">تعهد</th><th scope="col">قبل</th><th scope="col">بعد</th></tr></thead>
              <tbody>
                {!done ? (
                  <tr><td colSpan={3} className="table__empty">{run ? "اجرای سناریو هنوز نتیجه ندارد." : "هنوز اجرایی ثبت نشده؛ «محاسبه مجدد» را بزنید."}</td></tr>
                ) : impact.isError ? (
                  <tr><td colSpan={3} className="table__empty">اثر اجرا دریافت نشد.</td></tr>
                ) : (impact.data?.commitments ?? []).length === 0 ? (
                  <tr><td colSpan={3} className="table__empty">{impact.isPending ? "در حال دریافت…" : "تعهدی تغییر نمی‌کند."}</td></tr>
                ) : (
                  (impact.data?.commitments ?? []).slice(0, 8).map((c) => (
                    <tr key={c.serial_id}>
                      <td>سریال <SerialRef id={c.serial_id} /></td>
                      <td>{c.current_date ? formatJalaliDate(c.current_date) : "بدون تعهد فعلی"}</td>
                      <td data-testid="impact-after">{c.scenario_date ? formatJalaliDate(c.scenario_date) : "زمان‌بندی نشد"}{c.delta_days ? ` (${toFaDigits(c.delta_days > 0 ? `+${String(c.delta_days)}` : String(c.delta_days))} روز)` : ""}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </TableWrap>
          <p className="ruleline ruleline--warning ruleline--tight">افزایش ظرفیت خط مقصد افزایش قطعی خروجی کارخانه نیست؛ اعداد فقط نفر-دقیقه‌اند.</p>
        </section>
      </div>
      <section className="panel" aria-labelledby="res-title" data-fid="resources" data-testid="resources-panel">
        <div className="panel__head panel__head--wrap">
          <h2 id="res-title">منابع و محدودیت‌های برنامه</h2>
          {impact.data ? <span className="field__hint">سن داده ورودی اجرا: {toFaDigits(Math.round(impact.data.input_age_seconds / 60))} دقیقه</span> : null}
        </div>
        <TableWrap>
          <table className="table table--plain" data-testid="bottleneck-table">
            <thead><tr><th scope="col">منبع</th><th scope="col">ظرفیت قابل‌استفاده</th><th scope="col">مصرف فعلی</th><th scope="col">سناریو</th><th scope="col">وضعیت</th></tr></thead>
            <tbody>
              {!done || (impact.data?.bottlenecks ?? []).length === 0 ? (
                <tr><td colSpan={5} className="table__empty">{done ? (impact.isPending ? "در حال دریافت…" : "این اجرا گلوگاهی گزارش نکرد.") : "پس از اجرای موفق حل‌کننده، بار هر نفر و ماشین اینجا می‌آید."}</td></tr>
              ) : (
                (impact.data?.bottlenecks ?? []).slice(0, 12).map((b) => {
                  const unit = b.resource_kind === "MACHINE" ? "machine" : "person";
                  const share = decShare(b.load_minutes, b.available_minutes);
                  return (
                    <tr key={`${b.resource_kind}-${b.resource_id}`}>
                      <td>{RESOURCE_KIND[b.resource_kind] ?? b.resource_kind} <ShortId id={b.resource_id} /></td>
                      <td><Minutes value={b.available_minutes} unit={unit} /></td>
                      <td><Minutes value={b.load_minutes} unit={unit} /></td>
                      <td>اجرای <ShortId id={run.run_id} /></td>
                      <td><StatusChip tone={share === null ? "neutral" : share > 1 ? "danger" : share > 0.85 ? "warning" : "info"} label={share === null ? "ظرفیت نامشخص" : `${pctText(share)} بار`} /></td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </TableWrap>
      </section>
      <RunPanel sc={sc} etag={etag} run={run} runsError={runs.isError} />
      <TransferList sc={sc} />
    </>
  );
}

// ------------------------------------------------------------------------------------------- transfer form
function TransferForm({ sc, etag, run }: { sc: CapacityScenario; etag: number; run: ScenarioRun | null }) {
  const { can } = useAuth();
  const lines = useLines();
  const [fromLine, setFromLine] = useState("");
  const [toLine, setToLine] = useState("");
  const [start, setStart] = useState(() => utcToLocalInput(sc.horizon_from));
  const [end, setEnd] = useState(() => utcToLocalInput(sc.horizon_to));
  const [picked, setPicked] = useState<string[]>([]);
  const [pickedM, setPickedM] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const propose = useAction();
  const start5 = useAction();
  const members = useQuery({
    queryKey: [...K5.resources, "members", fromLine],
    enabled: fromLine !== "" && can(PERM5.workforceRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/resources/workforce", g5.memberPage, { ...p, line_id: fromLine }, signal)).data, 5),
  });
  const machines = useQuery({
    queryKey: [...K5.machines, "of-line", fromLine],
    enabled: fromLine !== "" && can(PERM5.machineRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, { ...p, line_id: fromLine }, signal)).data, 5),
  });
  const mayManage = can(PERM5.scenarioManage);
  const active = run !== null && ACTIVE.has(run.state);
  const startAt = localInputToUtc(start);
  const endAt = localInputToUtc(end);
  const ready = fromLine !== "" && toLine !== "" && fromLine !== toLine && startAt !== null && endAt !== null && picked.length + pickedM.length > 0 && reason.trim().length >= 3;
  const toggle = (list: string[], set: (v: string[]) => void, id: string) => { set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]); };
  const lineOptions = (lines.data?.items ?? []).filter((l) => l.status === "ACTIVE");
  return (
    <section className="panel" aria-labelledby="tr-title" data-fid="transfer-form" data-testid="scenario-transfer">
      <div className="panel__head panel__head--wrap">
        <h2 id="tr-title">آزمایش سناریوی انتقال منابع</h2>
        <span className="code14" dir="ltr">{sc.code}</span>
      </div>
      <WhatIfBanner kind={sc.kind} />
      <div className="formgrid">
        <Field label="از خط">
          {(id) => (
            <select id={id} className="input" value={fromLine} onChange={(e) => { setFromLine(e.target.value); setPicked([]); setPickedM([]); }} data-testid="tr-from" disabled={!mayManage}>
              <option value="">انتخاب خط مبدأ</option>
              {lineOptions.map((l) => <option key={l.line_id} value={l.line_id}>{l.title_fa}</option>)}
            </select>
          )}
        </Field>
        <Field label="به خط">
          {(id) => (
            <select id={id} className="input" value={toLine} onChange={(e) => { setToLine(e.target.value); }} data-testid="tr-to" disabled={!mayManage}>
              <option value="">انتخاب خط مقصد</option>
              {lineOptions.filter((l) => l.line_id !== fromLine).map((l) => <option key={l.line_id} value={l.line_id}>{l.title_fa}</option>)}
            </select>
          )}
        </Field>
        <Field label="شیفت (شروع بازه)">
          {(id) => <input id={id} type="datetime-local" className="input" value={start} onChange={(e) => { setStart(e.target.value); }} data-testid="tr-start" disabled={!mayManage} />}
        </Field>
        <Field label="پایان بازه انتقال">
          {(id) => <input id={id} type="datetime-local" className="input" value={end} onChange={(e) => { setEnd(e.target.value); }} data-testid="tr-end" disabled={!mayManage} />}
        </Field>
        <Field label="دلیل انتقال (در ممیزی)">
          {(id) => <input id={id} className="input" value={reason} maxLength={500} onChange={(e) => { setReason(e.target.value); }} data-testid="tr-reason" disabled={!mayManage} />}
        </Field>
        <p className="field__hint formgrid__note">مهارت و حضور هر نفر را حل‌کننده بررسی می‌کند.</p>
      </div>
      <fieldset className="pickset pickset--inline" data-testid="tr-members">
        <legend className="parttitle">نفرات و ماشین‌های انتقالی (با نام، نه شمارنده)</legend>
        {fromLine === "" ? (
          <p className="field__hint">ابتدا خط مبدأ را انتخاب کنید.</p>
        ) : (
          <>
            {!can(PERM5.workforceRead) ? <p className="field__hint">فهرست نفرات برای نقش شما قابل مشاهده نیست.</p> : null}
            {(members.data?.items ?? []).map((m) => (
              <label key={m.member_id} className="check">
                <input type="checkbox" checked={picked.includes(m.member_id)} onChange={() => { toggle(picked, setPicked, m.member_id); }} disabled={!mayManage} />
                {m.display_label}
              </label>
            ))}
            {(machines.data?.items ?? []).filter((m) => m.status !== "RETIRED").map((m) => (
              <label key={m.machine_id} className="check">
                <input type="checkbox" checked={pickedM.includes(m.machine_id)} onChange={() => { toggle(pickedM, setPickedM, m.machine_id); }} disabled={!mayManage} />
                ماشین <bdi dir="ltr">{m.code}</bdi>
              </label>
            ))}
            {members.isSuccess && machines.isSuccess && members.data.items.length + machines.data.items.length === 0 ? <p className="field__hint">این خط نفر یا ماشینی ندارد.</p> : null}
          </>
        )}
      </fieldset>
      <ActionError error={propose.error ?? start5.error} />
      <div className="rowbuttons">
        <div className="actions">
          <button
            type="button"
            className="btn btn--outline btn--compact"
            disabled={!mayManage || !ready || propose.pending}
            title={!mayManage ? "ثبت انتقال نقش برنامه‌ریز یا سرپرست خط می‌خواهد." : undefined}
            onClick={() => {
              void propose.run(
                (key) => send5(`/planning/capacity-scenarios/${sc.scenario_id}/transfers`, g5.transfer, { from_line_id: fromLine, to_line_id: toLine, member_ids: picked, machine_ids: pickedM, start_at: startAt, end_at: endAt, reason: reason.trim() }, key),
                [K5.scenarios],
              ).then((t) => { if (t) { setPicked([]); setPickedM([]); setReason(""); } });
            }}
            data-testid="tr-propose"
          >
            ثبت پیشنهاد انتقال
          </button>
          <button
            type="button"
            className="btn btn--outline btn--compact"
            disabled={!mayManage || active || start5.pending}
            title={!mayManage ? "اجرای حل‌کننده نقش برنامه‌ریز می‌خواهد." : active ? "یک اجرا در جریان است." : undefined}
            onClick={() => {
              void start5.run((key) => send5(`/planning/capacity-scenarios/${sc.scenario_id}/runs`, g5.run, { time_limit_seconds: null }, key, etag), [K5.scenarios]);
            }}
            data-testid="run-start"
          >
            محاسبه مجدد
          </button>
        </div>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------- run panel
function RunPanel({ sc, etag, run, runsError }: { sc: CapacityScenario; etag: number; run: ScenarioRun | null; runsError: boolean }) {
  const { can, me } = useAuth();
  const act = useAction();
  const [ack, setAck] = useState<string[]>([]);
  const [dialog, setDialog] = useState<"reject" | "cancel" | null>(null);
  const violations = useQuery({
    queryKey: [...K5.scenarios, "violations", run?.run_id],
    enabled: run?.state === "SUCCEEDED" || run?.state === "FAILED",
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5(`/planning/scenario-runs/${run?.run_id ?? ""}/violations`, g5.violationPage, p, signal)).data, 5),
  });
  const runVersion = useQuery({
    queryKey: [...K5.scenarios, "run", run?.run_id, run?.row_version],
    enabled: run !== null,
    queryFn: async ({ signal }) => (await get5(`/planning/scenario-runs/${run?.run_id ?? ""}`, g5.run, undefined, signal)).version,
  });
  const warnCodes = Array.from(new Set((violations.data?.items ?? []).filter((v) => v.severity !== "HARD").map((v) => v.code)));
  const what = sc.kind === "WHAT_IF" || sc.kind === "WHAT_IF_UNVERIFIED";
  const succeeded = run?.state === "SUCCEEDED" && (run.solver_status === "OPTIMAL" || run.solver_status === "FEASIBLE");
  const ifm = runVersion.data ?? run?.row_version ?? null;
  const self = me?.user.user_id === sc.created_by;
  const approveReason = !can(PERM5.scenarioApprove)
    ? "تأیید نتیجه نقش مدیر برنامه‌ریزی می‌خواهد."
    : what
      ? "نتیجه سناریوی WHAT_IF تأیید و اعمال نمی‌شود؛ فقط برای مقایسه است."
      : !succeeded
        ? "اجرای موفق با جواب قابل‌اجرا لازم است."
        : run.approval_status !== "NONE"
          ? "این اجرا قبلاً تصمیم گرفته شده است."
          : self
            ? "این سناریو را خودتان ساخته‌اید؛ تأیید با فرد دیگری است."
            : !violations.isSuccess
              ? "هشدارهای این اجرا هنوز دریافت نشده است؛ تأیید پس از بررسی آن‌ها ممکن است."
              : warnCodes.some((c) => !ack.includes(c))
                ? "هر هشدار اجرا باید جداگانه تأیید شود."
                : null;
  const applyReason = !can(PERM5.scheduleApply)
    ? "اعمال برنامه نقش برنامه‌ریز یا مدیر برنامه‌ریزی می‌خواهد."
    : what
      ? "نتیجه WHAT_IF هرگز به برنامه متعهد تبدیل نمی‌شود."
      : run?.approval_status !== "APPROVED"
        ? "ابتدا نتیجه اجرا باید تأیید شود."
        : run.applied_schedule_version_id
          ? "این اجرا قبلاً اعمال شده است."
          : null;
  return (
    <section className="panel" aria-labelledby="run-title" data-testid="run-panel">
      <div className="panel__head panel__head--wrap">
        <h2 id="run-title">اجرای حل‌کننده، تأیید و اعمال</h2>
        <KindBadge kind={sc.kind} testId="run-kind" />
      </div>
      {runsError ? <p className="field__hint" role="status">فهرست اجراها دریافت نشد.</p> : null}
      {run === null ? (
        <p className="field__hint" data-testid="run-none">هنوز اجرایی برای این سناریو ثبت نشده است.</p>
      ) : (
        <>
          <dl className="meta meta--rows">
            <div><dt>وضعیت اجرا</dt><dd><RunLine run={run} /></dd></div>
            <div><dt>تأیید</dt><dd><StatusChip {...toneLabel(APPROVAL, run.approval_status)} testId="run-approval" /></dd></div>
            <div><dt>زمان ثبت در صف</dt><dd>{formatJalaliDateTime(run.queued_at)}</dd></div>
            <div><dt>سقف زمان حل</dt><dd>{toFaDigits(run.time_limit_seconds)} ثانیه</dd></div>
            <div><dt>هش ورودی</dt><dd><code dir="ltr" className="code-id" title={run.input_hash}>{run.input_hash.slice(0, 16)}</code></dd></div>
            <div><dt>نسخه قواعد</dt><dd><bdi dir="ltr">{run.rule_set_version}</bdi></dd></div>
            {run.error_code ? <div><dt>خطا</dt><dd><code dir="ltr">{run.error_code}</code></dd></div> : null}
          </dl>
          {run.firm_commit_blockers.length ? (
            <ul className="bullets" aria-label="موانع تعهد قطعی" data-testid="firm-blockers">
              {run.firm_commit_blockers.map((b) => (
                <li key={b.code} className="bullet"><strong>تعهد قطعی ممکن نیست — <bdi dir="ltr">{b.code}</bdi></strong><p>{b.message_fa}</p></li>
              ))}
            </ul>
          ) : null}
          {violations.data && violations.data.items.length ? (
            <TableWrap>
              <table className="table table--plain" data-testid="violations-table">
                <caption className="sr-only">تعارض‌ها و هشدارهای اجرا</caption>
                <thead><tr><th scope="col">کد</th><th scope="col">شدت</th><th scope="col">شرح</th><th scope="col">ماژول مالک</th></tr></thead>
                <tbody>
                  {violations.data.items.map((v) => (
                    <tr key={v.violation_id}>
                      <td><bdi dir="ltr">{v.code}</bdi></td>
                      <td><StatusChip {...toneLabel(SEVERITY, v.severity)} /></td>
                      <td>{v.message_fa}</td>
                      <td>{v.owner_module ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          ) : null}
          {warnCodes.length && !what && run.approval_status === "NONE" && can(PERM5.scenarioApprove) ? (
            <fieldset className="pickset" data-testid="ack-warnings">
              <legend className="parttitle">تأیید جداگانه هر هشدار پیش از تأیید نتیجه</legend>
              {warnCodes.map((c) => (
                <label key={c} className="check">
                  <input type="checkbox" checked={ack.includes(c)} onChange={() => { setAck(ack.includes(c) ? ack.filter((x) => x !== c) : [...ack, c]); }} />
                  <bdi dir="ltr">{c}</bdi>
                </label>
              ))}
            </fieldset>
          ) : null}
        </>
      )}
      <ActionError error={act.error} />
      <div className="rowbuttons">
        <span className="field__hint">{SCENARIO_KIND[sc.kind]?.hint}</span>
        <div className="actions">
          {run && ACTIVE.has(run.state) ? (
            <button type="button" className="btn btn--outline btn--compact" disabled={!can(PERM5.scenarioManage) || run.state === "CANCEL_REQUESTED"} onClick={() => { setDialog("cancel"); }} data-testid="run-cancel">لغو اجرا</button>
          ) : null}
          {approveReason ? (
            <DisabledAction label="تأیید برنامه‌ریزی" reason={approveReason} testId="run-approve" />
          ) : (
            <button type="button" className="btn btn--outline btn--compact" disabled={act.pending} onClick={() => { void act.run((key) => send5(`/planning/scenario-runs/${run?.run_id ?? ""}/approve`, g5.run, { acknowledged_warning_codes: ack, note: "" }, key, ifm), [K5.scenarios]); }} data-testid="run-approve">تأیید برنامه‌ریزی</button>
          )}
          {!approveReason || (run?.approval_status === "NONE" && succeeded && !what && can(PERM5.scenarioApprove) && !self) ? (
            <button type="button" className="btn btn--outline btn--compact" disabled={act.pending} onClick={() => { setDialog("reject"); }} data-testid="run-reject">رد نتیجه</button>
          ) : null}
          {applyReason ? (
            <DisabledAction primary label="اعمال به برنامه متعهد" reason={applyReason} testId="run-apply" />
          ) : (
            <button
              type="button"
              className="btn btn--primary btn--compact"
              disabled={act.pending}
              onClick={() => { void act.run((key) => send5(`/planning/scenario-runs/${run?.run_id ?? ""}/apply`, g5.schedule, undefined, key, ifm), [K5.all]).then((v) => { if (v) navigate("/planning/schedule"); }); }}
              data-testid="run-apply"
            >
              اعمال به برنامه متعهد
            </button>
          )}
        </div>
      </div>
      {dialog ? (
        <ReasonDialog
          title={dialog === "reject" ? "رد نتیجه اجرا" : "لغو اجرای حل‌کننده"}
          submitLabel={dialog === "reject" ? "رد نتیجه" : "لغو اجرا"}
          danger
          action={act}
          onClose={() => { setDialog(null); act.reset(); }}
          onSubmit={async (reason) => {
            const path = `/planning/scenario-runs/${run?.run_id ?? ""}/${dialog === "reject" ? "reject" : "cancel"}`;
            const out = await act.run((key) => send5(path, g5.run, { reason }, key, ifm), [K5.scenarios]);
            return out !== undefined;
          }}
        />
      ) : null}
      <p className="field__hint">نسخه سناریو: {toFaDigits(etag)}</p>
    </section>
  );
}

// ------------------------------------------------------------------------------------------- transfers
function TransferList({ sc }: { sc: CapacityScenario }) {
  const { can, me } = useAuth();
  const lines = useLines();
  const act = useAction();
  const q = useQuery({
    queryKey: [...K5.scenarios, "transfers", sc.scenario_id],
    queryFn: async ({ signal }) => (await get5(`/planning/capacity-scenarios/${sc.scenario_id}/transfers`, g5.transferPage, { page_size: 50 }, signal)).data,
  });
  const [dlg, setDlg] = useState<{ id: string; v: number; kind: "reject" | "remove" } | null>(null);
  return (
    <section className="panel" aria-labelledby="tl-title" data-testid="transfer-list">
      <div className="panel__head"><h2 id="tl-title">انتقال‌های منابع این سناریو</h2></div>
      <DataView query={q} loading="در حال دریافت انتقال‌ها…" errorTitle="انتقال‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "انتقالی ثبت نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain">
              <thead><tr><th scope="col">از خط</th><th scope="col">به خط</th><th scope="col">منابع</th><th scope="col">اثر خط مبدأ</th><th scope="col">اثر خط مقصد</th><th scope="col">وضعیت</th><th scope="col">اقدام</th></tr></thead>
              <tbody>
                {d.items.map((t) => {
                  const self = t.proposed_by === me?.user.user_id;
                  return (
                    <tr key={t.transfer_id} data-testid="transfer-row">
                      <td>{lineName(lines.data?.items, t.from_line_id)}</td>
                      <td>{lineName(lines.data?.items, t.to_line_id)}</td>
                      <td>{toFaDigits(t.member_ids.length)} نفر · {toFaDigits(t.machine_ids.length)} ماشین</td>
                      <td>{minutesText(t.donor_effect?.capacity_person_min_delta, "person")}</td>
                      <td>{minutesText(t.receiver_effect?.capacity_person_min_delta, "person")}</td>
                      <td><StatusChip tone={t.status === "APPROVED" ? "success" : t.status === "REJECTED" || t.status === "REMOVED" ? "neutral" : "info"} label={t.status === "PROPOSED" ? "پیشنهادی" : t.status === "APPROVED" ? "تأییدشده" : t.status === "REJECTED" ? "ردشده" : t.status === "REMOVED" ? "حذف‌شده" : t.status} /></td>
                      <td className="actions">
                        {t.status === "PROPOSED" && can(PERM5.transferApprove) && !self ? (
                          <>
                            <button type="button" className="btn btn--outline btn--small" disabled={act.pending} onClick={() => { void act.run((key) => send5(`/planning/resource-transfers/${t.transfer_id}/approve`, g5.transfer, { note: "" }, key, t.row_version), [K5.scenarios]); }} data-testid="transfer-approve">تأیید</button>
                            <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ id: t.transfer_id, v: t.row_version, kind: "reject" }); }}>رد</button>
                          </>
                        ) : null}
                        {t.status === "PROPOSED" && can(PERM5.scenarioManage) ? (
                          <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ id: t.transfer_id, v: t.row_version, kind: "remove" }); }}>حذف</button>
                        ) : null}
                        {t.status === "PROPOSED" && self && can(PERM5.transferApprove) ? <span className="field__hint">تأیید با فرد دیگر</span> : null}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <ActionError error={act.error} />
      {dlg ? (
        <ReasonDialog
          title={dlg.kind === "reject" ? "رد انتقال منابع" : "حذف انتقال منابع"}
          submitLabel={dlg.kind === "reject" ? "رد" : "حذف"}
          danger
          action={act}
          onClose={() => { setDlg(null); act.reset(); }}
          onSubmit={async (reason) => (await act.run((key) => send5(`/planning/resource-transfers/${dlg.id}/${dlg.kind}`, g5.transfer, { reason }, key, dlg.v), [K5.scenarios])) !== undefined}
        />
      ) : null}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- create
function NewScenarioDialog({ onClose }: { onClose: () => void }) {
  const act = useAction();
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<ScenarioKind>("WHAT_IF");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [lines, setLines] = useState<string[]>([]);
  const demands = useQuery({
    queryKey: [...K5.programs, "demands", "committable"],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/planning/demands", g5.demandPage, p, signal)).data, 5),
  });
  const held = (demands.data?.items ?? []).filter((d) => d.current_commitment_id !== null).map((d) => d.order_line_id);
  // a committing scenario keeps every order line that holds a current commitment in its scope (the apply never
  // drops a commitment silently: APPLY_SCOPE_INCOMPLETE); those boxes are shown checked and locked
  const keepHeld = kind === "COMMIT_CANDIDATE";
  const scope = keepHeld ? Array.from(new Set([...lines, ...held])) : lines;
  const fromUtc = localInputToUtc(from);
  const toUtc = localInputToUtc(to);
  const ok = /^[A-Z][A-Z0-9_-]{1,31}$/.test(code) && title.trim() !== "" && fromUtc !== null && toUtc !== null && scope.length > 0;
  return (
    <Dialog title="ذخیره پیش‌نویس سناریو" onClose={onClose} testId="scenario-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act
            .run((key) => send5("/planning/capacity-scenarios", g5.scenario, { code, title_fa: title.trim(), kind, horizon_from: fromUtc, horizon_to: toUtc, demand_scope: { order_line_ids: scope } }, key), [K5.scenarios])
            .then((s) => { if (s) { onClose(); navigate(`/planning/scenarios/${s.data.scenario_id}`); } });
        }}
      >
        <Field label="کد سناریو (حروف بزرگ لاتین، رقم، - و _)">
          {(id) => <input id={id} className="input" dir="ltr" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} required data-testid="sc-code" />}
        </Field>
        <Field label="عنوان">
          {(id) => <input id={id} className="input" value={title} maxLength={200} onChange={(e) => { setTitle(e.target.value); }} required data-testid="sc-title" />}
        </Field>
        <Field label="نوع سناریو">
          {(id) => (
            <select
              id={id}
              className="input"
              value={kind}
              onChange={(e) => { setKind(e.target.value as ScenarioKind); }}
              data-testid="sc-kind"
            >
              {(["WHAT_IF", "WHAT_IF_UNVERIFIED", "COMMIT_CANDIDATE"] as const).map((k) => <option key={k} value={k}>{SCENARIO_KIND[k]?.label}</option>)}
            </select>
          )}
        </Field>
        <p className="field__hint">{SCENARIO_KIND[kind]?.hint}</p>
        <div className="formgrid formgrid--two">
          <Field label="شروع افق (به وقت تهران)">
            {(id) => <input id={id} type="datetime-local" className="input" value={from} onChange={(e) => { setFrom(e.target.value); }} required data-testid="sc-from" />}
          </Field>
          <Field label="پایان افق">
            {(id) => <input id={id} type="datetime-local" className="input" value={to} onChange={(e) => { setTo(e.target.value); }} required data-testid="sc-to" />}
          </Field>
        </div>
        <fieldset className="pickset" data-testid="sc-demands">
          <legend className="parttitle">ردیف‌های سفارش قطعی در دامنه سناریو</legend>
          {demands.isPending ? <p className="field__hint">در حال دریافت تقاضای قطعی…</p> : null}
          {demands.isError ? <p className="field__hint">تقاضای قطعی دریافت نشد.</p> : null}
          {(demands.data?.items ?? []).map((d: Demand) => (
            <label key={d.order_line_id} className="check">
              <input type="checkbox" checked={scope.includes(d.order_line_id)} disabled={keepHeld && d.current_commitment_id !== null} onChange={() => { setLines(lines.includes(d.order_line_id) ? lines.filter((x) => x !== d.order_line_id) : [...lines, d.order_line_id]); }} data-testid="sc-demand" />
              ردیف <ShortId id={d.order_line_id} /> · {toFaDigits(d.quantity)} · موعد {d.requested_due_date ? formatJalaliDate(d.requested_due_date) : "ندارد"} {d.committable ? "" : "· قابل تعهد نیست (بسته فنی یا استاندارد زمان)"}{d.current_commitment_id ? (keepHeld ? " · دارای تعهد جاری (در دامنه می‌ماند)" : " · دارای تعهد جاری") : ""}
            </label>
          ))}
          {demands.isSuccess && demands.data.items.length === 0 ? <p className="field__hint">تقاضای قطعی آزادشده برای برنامه‌ریزی وجود ندارد.</p> : null}
        </fieldset>
        {keepHeld && held.length > 0 ? (
          <p className="field__hint" data-testid="sc-held-note">
            {toFaDigits(held.length)} ردیف دارای تعهد جاری در دامنه می‌ماند: اعمال برنامه جدید هیچ تعهدی را بی‌صدا حذف نمی‌کند.
          </p>
        ) : null}
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="sc-submit">{act.pending ? "در حال ذخیره…" : "ذخیره پیش‌نویس"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}


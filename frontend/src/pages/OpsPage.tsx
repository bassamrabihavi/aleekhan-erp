// Page 36 «سلامت سامانه و Job» (MOCK_UI_BINDING §6.1). PHASE_01 part: component status, outbox / job / security counters
// from GET /admin/health, audit integrity, job definitions (protected / cancellable flags), job runs with safe cancel
// (reason + MFA step-up). No invented "overall health %" (C-31).
// 01.6: event delivery freshness (lag, stale flag, aggregates blocked by a dead letter, open compensations).
// 01.7: housekeeping job monitoring (overdue / failing per job type); REV-0131: Farsi wording instead of
// "dead letter" (the technical term only as a tooltip).
// 11.5: the layout of the mockup, measured subsystems, events, queues, failed events and the repeat of a run
// (OpsRuntime.tsx). A forced stop does not exist (DEC-024): its button is always disabled, with the reason.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { opsGuards, read, write, type HealthDetail, type HousekeepingJobHealth, type Job, type JobDefinition } from "../api/phase01";
import { g11, PERM11, send11 } from "../api/phase11";
import { useAuth } from "../auth/context";
import { DataView, ForbiddenState } from "../components/DataView";
import { ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { COMPONENT_LABELS, COMPONENT_STATE, INTEGRITY_STATUS, JOB_STATE, toneLabel } from "../lib/labels";
import { QK, useCursor } from "../lib/queries";
import { OPS_REFRESH_MS, useHealth, useIntegrity, useJobDefinitions } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { DeadLettersPanel, EventsPanel, OpsKpis, QueuesPanel, RecoveryPanel, SubsystemsPanel } from "./OpsRuntime";
import { Section, ToggleBar } from "./phase05Shared";
import { Action11, CutHint, P11Tabs } from "./phase11Shared";
import { Pager } from "./SecurityPage";

function duration(j: Job): string {
  if (!j.started_at) return "—";
  const end = j.finished_at ? Date.parse(j.finished_at) : Date.now();
  const s = Math.max(0, Math.round((end - Date.parse(j.started_at)) / 1000));
  if (s < 60) return `${toFaDigits(s)} ثانیه`;
  return `${toFaDigits(Math.floor(s / 60))} دقیقه`;
}

const HEAD = { page: "مدیریت سیستم · ادمین · صفحه ۳۶", title: "مرکز سلامت سیستم و کنترل پردازش‌ها" };

export function OpsPage() {
  const { can, canAny } = useAuth();
  const [test, setTest] = useState<Test>({ state: "idle" });
  if (!canAny([PERM11.healthRead, PERM11.jobRead, PERM11.integrityRead])) {
    return (
      <div className="page" data-testid="page-ops">
        <PageHead {...HEAD} />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p11fit p11fit--p36" data-testid="page-ops">
      <PageHead
        {...HEAD}
        lead="پردازش‌ها، صف رویدادها، زیرسامانه‌ها و امنیت؛ عددها از سرور خوانده می‌شود."
        actions={
          <>
            <PageInfoButtons
              help={<p>عددها هر {toFaDigits(OPS_REFRESH_MS / 1000)} ثانیه از سرور تازه می‌شود. «پایان امن» درخواست لغو را با دلیل و تأیید دومرحله‌ای ثبت می‌کند و پردازش در نقطه امن بعدی می‌ایستد. توقف اجباری وجود ندارد (DEC-024). درصد سلامت، پردازنده و حافظه اندازه‌گیری نمی‌شود و نمایش داده نمی‌شود.</p>}
              owner="مدیریت سیستم · ادمین"
              sources={[
                { label: "زیرسامانه‌ها و صف‌ها", detail: "اندازه‌گیری لحظه‌ای سرور" },
                { label: "پردازش‌ها", detail: "سابقه اجرای همین سامانه (JobRun)" },
                { label: "امنیت و ممیزی", detail: "ورودهای ناموفق، کاربران قفل‌شده و زنجیره ممیزی" },
              ]}
            />
            {can(PERM11.jobRead) ? <SelfTest test={test} onTest={setTest} /> : null}
          </>
        }
      />
      <P11Tabs current="ops" />
      <SelfTestResult test={test} />
      <OpsKpis />
      <div className="grid-main">
        <JobsPanel />
        <SubsystemsPanel />
      </div>
      <div className="grid-half">
        <EventsPanel />
        <RecoveryPanel />
      </div>
      {can(PERM11.jobRead) ? <QueuesPanel /> : null}
      <DeadLettersPanel />
      {can(PERM11.healthRead) ? <HealthPanel /> : null}
      {can(PERM11.integrityRead) ? <IntegrityPanel /> : null}
      {can(PERM11.jobRead) ? <DefinitionsPanel /> : null}
    </div>
  );
}

type Test = { state: "idle" } | { state: "busy" } | { state: "done"; at: number; failed: number; all: number };

/** Measures again now: the same read-only checks of the server, nothing is started or changed. Not for a reader
 * of the summary only (the viewing managers): the card of 2027-01-02 says «دکمه‌ها را نه». */
function SelfTest({ test, onTest }: { test: Test; onTest: (t: Test) => void }) {
  const qc = useQueryClient();
  const busy = test.state === "busy";
  return (
    <Action11
      label={busy ? "در حال بررسی…" : "اجرای خودآزمایی"}
      perm={PERM11.healthRead}
      blocked={busy ? "بررسی در حال انجام است." : null}
      tone="primary"
      onClick={() => {
        onTest({ state: "busy" });
        // refetching never rejects: the state of each read says whether it brought a new answer
        void qc.refetchQueries({ queryKey: QK.ops, type: "active" }).then(() => {
          const reads = qc.getQueryCache().findAll({ queryKey: QK.ops, type: "active" }).filter((x) => !x.isDisabled());
          onTest({ state: "done", at: Date.now(), failed: reads.filter((x) => x.state.status !== "success").length, all: reads.length });
        });
      }}
      testId="self-test"
    />
  );
}

function SelfTestResult({ test }: { test: Test }) {
  if (test.state !== "done") return <p className="sr-only" role="status" data-testid="self-test-status">{test.state === "busy" ? "در حال اندازه‌گیری…" : ""}</p>;
  const at = formatJalaliDateTime(new Date(test.at).toISOString());
  const none = test.failed === test.all;
  return (
    <p className={test.failed === 0 ? "notice notice--info" : none ? "notice notice--error" : "notice notice--warning"} role="status" data-testid="self-test-status">
      {test.failed === 0
        ? `همه بخش‌های این صفحه دوباره خوانده شد (${at}).`
        : none
          ? "اندازه‌گیری انجام نشد: هیچ بخشی خوانده نشد. عددهای صفحه قدیمی است."
          : `اندازه‌گیری کامل نشد: ${toFaDigits(test.failed)} از ${toFaDigits(test.all)} بخش خوانده نشد. بخش‌های خوانده‌نشده خطا یا نشان «قدیمی» دارند.`}
    </p>
  );
}

// REV-0131: the UI says «رویداد شکست‌خورده نهایی»; the technical term stays in the tooltip for IT.
const DEAD = "رویداد شکست‌خورده نهایی";
const DEAD_TIP = "اصطلاح فنی: dead letter";

function Counter({ label, value, testId, title }: { label: string; value: number; testId: string; title?: string }) {
  return (
    <div className="counter" data-testid={testId} title={title}>
      <span className="counter__value">{toFaDigits(value)}</span>
      <span className="counter__label">{label}</span>
    </div>
  );
}

function HealthPanel() {
  const { can } = useAuth();
  const q = useHealth();
  return (
    <section className="panel panel--wide" aria-labelledby="health-title" data-testid="health-panel">
      <h2 id="health-title">سلامت اجزا</h2>
      <DataView query={q} loading="در حال دریافت سلامت سامانه…" errorTitle="سلامت سامانه دریافت نشد">
        {(h) => (
          <>
            <p className="panel__meta">بررسی سرور: {formatJalaliDateTime(h.checked_at)}</p>
            <ul className="chips" aria-label="وضعیت اجزا">
              {h.components.map((c) => {
                const st = COMPONENT_STATE[c.status];
                return (
                  <li key={c.name}>
                    {(COMPONENT_LABELS as Record<string, string | undefined>)[c.name] ?? c.name}: <StatusChip tone={st.tone} label={st.label} />
                  </li>
                );
              })}
            </ul>
            <div className="counters">
              <Counter label="رویداد خروجی در انتظار" value={h.outbox.pending} testId="c-outbox-pending" />
              <Counter label="رویداد خروجی ناموفق" value={h.outbox.failed} testId="c-outbox-failed" />
              <Counter label={DEAD} title={DEAD_TIP} value={h.outbox.dead_letter} testId="c-outbox-dead" />
              <Counter label="Job در حال اجرا" value={h.jobs.running} testId="c-jobs-running" />
              <Counter label="Job در صف" value={h.jobs.queued} testId="c-jobs-queued" />
              <Counter label="Job ناموفق (۲۴ ساعت)" value={h.jobs.failed_24h} testId="c-jobs-failed" />
              {h.security ? (
                <>
                  <Counter label="ورود ناموفق (۲۴ ساعت)" value={h.security.failed_logins_24h} testId="c-failed-logins" />
                  <Counter label="کاربر قفل‌شده" value={h.security.locked_users} testId="c-locked-users" />
                </>
              ) : null}
            </div>
            {h.outbox.oldest_pending_at ? <p className="panel__meta">قدیمی‌ترین رویداد در انتظار: {formatJalaliDateTime(h.outbox.oldest_pending_at)}</p> : null}
            {h.integration ? <IntegrationBlock i={h.integration} /> : null}
            {h.jobs.housekeeping || h.jobs.housekeeping_alerts !== undefined ? <HousekeepingBlock jobs={can(PERM11.jobRead) ? (h.jobs.housekeeping ?? []) : []} alerts={h.jobs.housekeeping_alerts ?? 0} /> : null}
          </>
        )}
      </DataView>
    </section>
  );
}

function lagText(seconds: number | null): string {
  if (seconds === null) return "رویداد تحویل‌نشده‌ای نیست";
  if (seconds < 60) return `${toFaDigits(seconds)} ثانیه`;
  return `${toFaDigits(Math.floor(seconds / 60))} دقیقه`;
}

// 01.6: delivery of events between modules (outbox -> consumers). "Stale" = the oldest undelivered event is older
// than the server's TECHNICAL DEFAULT threshold; aggregates blocked by a dead letter wait for an administrator.
function IntegrationBlock({ i }: { i: NonNullable<HealthDetail["integration"]> }) {
  // never "up to date" while events are still waiting: no lag -> all delivered; lag under the threshold -> in progress
  const [tone, label] =
    i.blocked_aggregates > 0
      ? (["danger", `جریان متوقف پشت ${DEAD}`] as const)
      : i.stale
        ? (["warning", "تأخیر در تحویل"] as const)
        : i.lag_seconds === null
          ? (["success", "همه رویدادها تحویل شده"] as const)
          : (["info", "در انتظار تحویل (زیر آستانه)"] as const);
  return (
    <div className="detail" data-testid="integration-health">
      <h3>تحویل رویداد بین ماژول‌ها</h3>
      <p className="panel__meta">
        وضعیت: <StatusChip tone={tone} label={label} testId="integration-stale" /> · تأخیر قدیمی‌ترین رویداد: {lagText(i.lag_seconds)}
        {" "}(آستانه {toFaDigits(Math.round(i.stale_after_seconds / 60))} دقیقه، پیش‌فرض فنی)
      </p>
      <div className="counters">
        <Counter label={`جریان متوقف پشت ${DEAD}`} title={DEAD_TIP} value={i.blocked_aggregates} testId="c-int-blocked" />
        <Counter label="رویداد منتظر پشت آن" value={i.held_events} testId="c-int-held" />
        <Counter label="تعارض باز" value={i.open_conflicts} testId="c-int-conflicts" />
        <Counter label="جبران دستی لازم" value={i.compensation_open} testId="c-int-compensation" />
      </div>
      {i.last_acked_at ? <p className="panel__meta">آخرین تحویل موفق: {formatJalaliDateTime(i.last_acked_at)}</p> : null}
    </div>
  );
}

// 01.7: one row per housekeeping job type. There is no scheduler in PHASE_01, so a job that never ran is shown as
// «عقب‌افتاده» (overdue) - honest, not an error of this page. Without the right to read jobs the server sends only the
// number of alerts (REV-1294): no line per job then.
function HousekeepingBlock({ jobs, alerts }: { jobs: HousekeepingJobHealth[]; alerts: number }) {
  const defs = useJobDefinitions();
  const name = new Map((defs.data?.items ?? []).map((d) => [d.job_type, d.name_fa]));
  return (
    <div className="detail" data-testid="housekeeping-health">
      <h3>کارهای نگهداری دوره‌ای</h3>
      <p className="panel__meta">
        هشدار: <StatusChip tone={alerts > 0 ? "warning" : "success"} label={alerts > 0 ? `${toFaDigits(alerts)} مورد نیازمند بررسی` : "همه به‌موقع"} testId="housekeeping-alerts" />
        {jobs[0] ? ` (به‌موقع یعنی اجرای موفق در ${toFaDigits(Math.round(jobs[0].max_age_seconds / 3600))} ساعت گذشته، پیش‌فرض فنی)` : null}
      </p>
      {jobs.length > 0 ? <ul className="list" aria-label="کارهای نگهداری">
        {jobs.map((j) => {
          const [tone, label] = j.failing
            ? (["danger", "ناموفق"] as const)
            : j.overdue
              ? (["warning", j.last_succeeded_at ? "عقب‌افتاده" : "هنوز اجرا نشده"] as const)
              : (["success", "به‌موقع"] as const);
          return (
            <li key={j.job_type} data-testid={`hk-${j.job_type}`}>
              {name.get(j.job_type) ?? <span dir="ltr">{j.job_type}</span>}: <StatusChip tone={tone} label={label} />
              {j.last_succeeded_at ? <span className="field__hint"> آخرین اجرای موفق: {formatJalaliDateTime(j.last_succeeded_at)}</span> : null}
              {j.failing && j.last_error_code ? <span className="field__hint" dir="ltr"> {j.last_error_code}</span> : null}
            </li>
          );
        })}
      </ul> : null}
    </div>
  );
}

function IntegrityPanel() {
  const q = useIntegrity();
  return (
    <section className="panel" aria-labelledby="integrity-title" data-testid="integrity-panel">
      <h2 id="integrity-title">یکپارچگی زنجیره ممیزی</h2>
      <DataView query={q} loading="در حال دریافت نتیجه بررسی…" errorTitle="نتیجه بررسی دریافت نشد">
        {(i) => {
          const st = toneLabel(INTEGRITY_STATUS, i.status);
          return (
            <dl className="meta meta--rows">
              <div><dt>وضعیت</dt><dd><StatusChip tone={st.tone} label={st.label} testId="integrity-status" /></dd></div>
              <div><dt>آخرین بررسی</dt><dd>{i.checked_at ? formatJalaliDateTime(i.checked_at) : "—"}</dd></div>
              <div><dt>رویدادهای بررسی‌شده</dt><dd>{toFaDigits(i.events_checked)}</dd></div>
              {i.first_broken_event_id ? <div><dt>نخستین رویداد ناسازگار</dt><dd><ShortId id={i.first_broken_event_id} /></dd></div> : null}
            </dl>
          );
        }}
      </DataView>
      <p className="field__hint">رویدادهای ممیزی فقط افزوده می‌شوند؛ هیچ API برای ویرایش یا حذف آن‌ها وجود ندارد.</p>
    </section>
  );
}

function DefinitionsPanel() {
  const defs = useJobDefinitions();
  return (
    <section className="panel panel--wide" aria-labelledby="defs-title">
      <h2 id="defs-title">انواع Job</h2>
      <DataView query={defs} loading="در حال دریافت انواع Job…" errorTitle="انواع Job دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "نوع Jobی تعریف نشده است." }}>
        {(d) => (
          <table className="table table--cards" data-testid="job-definitions">
            <caption className="sr-only">انواع Job</caption>
            <thead><tr><th scope="col">نوع</th><th scope="col">نام</th><th scope="col">محافظت‌شده</th><th scope="col">قابل لغو امن</th></tr></thead>
            <tbody>
              {d.items.map((x) => (
                <tr key={x.job_type}>
                  <td data-label="نوع"><code dir="ltr">{x.job_type}</code></td>
                  <td data-label="نام">{x.name_fa}</td>
                  <td data-label="محافظت‌شده">{x.protected ? <StatusChip tone="warning" label="بله — هرگز لغو نمی‌شود" /> : "خیر"}</td>
                  <td data-label="قابل لغو امن">{x.cancellable ? "بله" : "خیر"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </DataView>
    </section>
  );
}

type JobFilter = "" | "PROTECTED" | Job["state"];
const JOB_FILTERS: { id: JobFilter; label: string }[] = [
  { id: "", label: "همه پردازش‌ها" },
  { id: "RUNNING", label: "در حال اجرا" },
  { id: "SUCCEEDED", label: "تکمیل‌شده" },
  { id: "PROTECTED", label: "حفاظت‌شده" },
];
const NO_FORCE = "هیچ پردازشی با زور متوقف نمی‌شود؛ فقط «پایان امن» هست (DEC-024).";
/** Newest runs of each protected type: first, and after «بیشتر» (the largest page of the API). */
const PROTECTED_ROWS = 25;
const PROTECTED_MOST = 100;

/** Why «پایان امن» does not exist for this type of run; "" = it does. */
function cancelBlock(d: JobDefinition | undefined): string {
  if (!d) return "تعریف این نوع Job دریافت نشد";
  if (d.protected) return "محافظت‌شده — لغو نمی‌شود";
  if (!d.cancellable) return "این نوع قابل لغو نیست";
  return "";
}

function JobsPanel() {
  const { can } = useAuth();
  const [filter, setFilter] = useState<JobFilter>("");
  const [perType, setPerType] = useState(PROTECTED_ROWS);
  const cursor = useCursor();
  const action = useAction();
  const [dialog, setDialog] = useState<{ kind: "cancel" | "retry"; job: Job } | null>(null);
  const defs = useJobDefinitions();
  const defOf = new Map((defs.data?.items ?? []).map((d) => [d.job_type, d]));
  const guarded = (defs.data?.items ?? []).filter((d) => d.protected).map((d) => d.job_type);
  const jobs = useQuery({
    queryKey: [...QK.ops, "jobs", filter, cursor.cursor, filter === "PROTECTED" ? [guarded, perType] : null],
    enabled: can(PERM11.jobRead) && (filter !== "PROTECTED" || defs.isSuccess),
    refetchInterval: OPS_REFRESH_MS,
    queryFn: async ({ signal }) => {
      if (filter !== "PROTECTED") return (await read("/admin/jobs", opsGuards.jobPage, { state: filter, cursor: cursor.cursor, page_size: 25 }, signal)).data;
      // the API filters by one type: the newest runs of every protected type, together
      const pages = await Promise.all(guarded.map(async (job_type) => (await read("/admin/jobs", opsGuards.jobPage, { job_type, page_size: perType }, signal)).data));
      const items = pages.flatMap((p) => p.items).sort((a, b) => Date.parse(b.queued_at) - Date.parse(a.queued_at));
      return { items, cut: pages.some((p) => p.page.next_cursor !== null), page: { page_size: perType, next_cursor: null } };
    },
  });
  const pick = (f: JobFilter) => { cursor.reset(); setPerType(PROTECTED_ROWS); setFilter(f); };
  const open = (kind: "cancel" | "retry", job: Job) => { action.reset(); setDialog({ kind, job }); };

  return (
    <Section fid="jobs" title="مدیریت Job و پردازش‌های در حال اجرا" titleId="jobs-title" testId="jobs-panel">
      {can(PERM11.jobRead) ? (
        <>
          <div className="toolbar11">
            <ToggleBar value={filter} options={JOB_FILTERS} onChange={pick} label="فیلتر پردازش‌ها" testId="job-filter" />
            <label className="toolbar11__more">
              <span className="sr-only">وضعیت دیگر</span>
              <select className="input input--narrow" value={JOB_FILTERS.some((f) => f.id === filter) ? "" : filter} onChange={(e) => { pick(e.target.value as JobFilter); }} data-testid="job-state-filter">
                <option value="">وضعیت دیگر…</option>
                {Object.entries(JOB_STATE).filter(([k]) => k !== "RUNNING" && k !== "SUCCEEDED").map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </select>
            </label>
          </div>
          <DataView query={jobs} loading="در حال دریافت اجراها…" errorTitle="اجراهای Job دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "اجرایی با این شرط ثبت نشده است." }}>
            {(d) => (
              <>
                <TableWrap>
                  <table className="table table--plain" data-testid="jobs-table">
                    <caption className="sr-only">اجراهای Job</caption>
                    <thead><tr><th scope="col">شناسه</th><th scope="col">پردازش</th><th scope="col">وضعیت</th><th scope="col">پیشرفت</th><th scope="col">زمان</th><th scope="col">کنترل</th></tr></thead>
                    <tbody>
                      {d.items.map((j) => <JobRow key={j.job_id} j={j} def={defOf.get(j.job_type)} onOpen={open} />)}
                    </tbody>
                  </table>
                </TableWrap>
                <CutHint what="پردازش" />
                {"cut" in d && d.cut ? (
                  <div className="actions6" data-testid="protected-cut">
                    <span className="field__hint" role="status">از هر نوع فقط {toFaDigits(d.page.page_size)} اجرای تازه‌تر نشان داده شده است.</span>
                    {perType < PROTECTED_MOST ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setPerType(PROTECTED_MOST); }} data-testid="protected-more">بیشتر</button> : null}
                  </div>
                ) : null}
                {cursor.depth > 0 || d.page.next_cursor ? <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} /> : null}
              </>
            )}
          </DataView>
        </>
      ) : (
        <ForbiddenState />
      )}
      <p className="ruleline ruleline--danger ruleline--tight" data-testid="force-note">توقف اجباری وجود ندارد (DEC-024). «پایان امن» کار را در نزدیک‌ترین نقطه امن نگه می‌دارد؛ شاید کمی طول بکشد. دلیل و تأیید دومرحله‌ای می‌خواهد و ثبت می‌شود.</p>
      {dialog?.kind === "cancel" ? (
        <ReasonDialog
          title="پایان امن Job"
          description="درخواست لغو ثبت می‌شود؛ Job در نقطه امن بعدی متوقف می‌شود (Job در صف فوراً لغو می‌شود). این اقدام با دلیل در ممیزی ثبت می‌شود."
          submitLabel="ثبت درخواست پایان امن"
          danger
          action={action}
          onClose={() => { setDialog(null); }}
          onSubmit={async (reason) =>
            (await action.run((key) => write(`/admin/jobs/${dialog.job.job_id}/request-cancel`, opsGuards.job, { reason }, key, dialog.job.row_version), [QK.ops])) !== undefined
          }
          testId="job-cancel-dialog"
        />
      ) : null}
      {dialog?.kind === "retry" ? (
        <ReasonDialog
          title="اجرای دوباره Job"
          description={<><p>یک اجرای تازه در صف می‌گذارد و هر اجرا فقط یک بار تکرار می‌شود. فقط کارهای نگهداری این‌جا تکرار می‌شود؛ کار هر ماژول در صفحه خودش.</p><p className="gatenote">فقط مالک یا IT تکرار می‌کند (DEC-139).</p></>}
          submitLabel="درخواست اجرای دوباره"
          action={action}
          onClose={() => { setDialog(null); }}
          onSubmit={async (reason) => (await action.run((key) => send11(`/admin/jobs/${dialog.job.job_id}/retry`, g11.job, { reason }, key, dialog.job.row_version), [QK.ops])) !== undefined}
          testId="job-retry-dialog"
        />
      ) : null}
    </Section>
  );
}

function JobRow({ j, def, onOpen }: { j: Job; def: JobDefinition | undefined; onOpen: (kind: "cancel" | "retry", j: Job) => void }) {
  const { can } = useAuth();
  const st = toneLabel(JOB_STATE, j.state);
  const alive = j.state === "QUEUED" || j.state === "RUNNING";
  const why = cancelBlock(def) || (can(PERM11.jobCancel) ? "" : "مجوز لغو ندارید");
  return (
    <tr data-testid={`job-${j.job_type}`}>
      <td><ShortId id={j.job_id} /></td>
      <td title={j.job_type}>{def?.name_fa ?? <code dir="ltr">{j.job_type}</code>}</td>
      <td>
        <StatusChip tone={st.tone} label={st.label} />
        {j.cancel_reason ? <small className="cell-sub" title={j.cancel_reason}>دلیل لغو: {j.cancel_reason}</small> : null}
        {j.error_code ? <small className="cell-sub">کد خطا <code dir="ltr">{j.error_code}</code></small> : null}
      </td>
      <td>
        {j.progress === null ? (
          <span title="این پردازش پیشرفت گزارش نمی‌کند">گزارش نشده</span>
        ) : (
          <span className="progress11" role="progressbar" aria-valuenow={j.progress} aria-valuemin={0} aria-valuemax={100} aria-label={`پیشرفت ${def?.name_fa ?? j.job_type}`}>
            <i style={{ width: `${String(j.progress)}%` }} />
          </span>
        )}
      </td>
      <td title={`در صف از ${formatJalaliDateTime(j.queued_at)}`}>{duration(j)}</td>
      <td>
        <span className="rowactions11">
          {alive && why === "" ? (
            <button type="button" className="btn btn--outline btn--compact" onClick={() => { onOpen("cancel", j); }} data-testid="job-cancel">پایان امن</button>
          ) : (
            <DisabledAction label="پایان امن" reason={why || "این اجرا پایان یافته است."} />
          )}
          <span className="force11"><DisabledAction label="توقف اجباری" reason={NO_FORCE} testId="job-force-disabled" /></span>
          {j.state === "FAILED" || j.state === "CANCELLED" ? <Action11 label="اجرای دوباره" perm={PERM11.jobRetry} onClick={() => { onOpen("retry", j); }} testId="job-retry" /> : null}
          {alive && why !== "" ? <small className="field__hint" data-testid="job-not-cancellable">{why}</small> : null}
        </span>
      </td>
    </tr>
  );
}

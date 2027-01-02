// Page 36, PHASE_11 part (11.5): KPI cards, measured subsystems, events, queues and events that could not be delivered.
// Everything is a state word, a count or an age from the server. There is no percentage, CPU or memory figure (P11-C-14)
// and no stored health history before DEC-142; both are said on the page.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { opsGuards, read } from "../api/phase01";
import { g11, get11, K11, PERM11, send11, type DeadLetter, type SubsystemState } from "../api/phase11";
import { useAuth } from "../auth/context";
import { DataView, ForbiddenState } from "../components/DataView";
import { ReasonDialog, ShortId } from "../components/Form";
import { Kpi } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { INTEGRITY_STATUS, toneLabel, type ToneLabel } from "../lib/labels";
import { ageText, QUEUE_VERDICT, reasonText, SUBSYSTEM_STATE } from "../lib/labels11";
import { nowUtc, QK, useCursor } from "../lib/queries";
import { OPS_REFRESH_MS, useHealth, useIntegrity, useJobDefinitions, useSubsystems } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";
import { Action11, CutHint, WaitingNote } from "./phase11Shared";
import { Pager } from "./SecurityPage";

// the measurement of all parts is a costly read of the server (30 per minute and person): once a minute is enough
const SUBSYSTEM_REFRESH_MS = 60_000;
const HISTORY_DAYS = 7;
/** The list has a height limit: what needs attention comes first. */
const URGENCY: readonly SubsystemState[] = ["DOWN", "DEGRADED", "UNKNOWN", "UP"];

export function OpsKpis() {
  const { can } = useAuth();
  const health = useHealth();
  const parts = useSubsystems(SUBSYSTEM_REFRESH_MS);
  const h = health.data;
  const items = parts.data?.items;
  const down = items?.filter((x) => x.state === "DOWN").length ?? 0;
  const none = can(PERM11.healthRead) ? "دریافت نشده" : "مجوز دیدن ندارید";
  const late = h?.integration;
  // the last refresh failed: the figures stay, but every card and a line below say that they are old
  const oldHealth = health.isError && h !== undefined;
  const oldParts = parts.isError && items !== undefined;
  const note = (old: boolean, text: string) => (old ? `قدیمی — ${text}` : text);
  return (
    <>
    <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های سلامت">
      <Kpi label="سلامت کلی سامانه" value={items ? `${toFaDigits(items.filter((x) => x.state === "UP").length)} از ${toFaDigits(items.length)}` : "—"} note={note(oldParts, items ? "بخش سالم" : none)} tone={down > 0 ? "critical" : undefined} testId="kpi-health" />
      <Kpi label="پردازش‌های در حال اجرا" value={h ? toFaDigits(h.jobs.running) : "—"} note={note(oldHealth, h ? `${toFaDigits(h.jobs.queued)} در صف` : none)} testId="kpi-running" />
      <Kpi label="صف رویدادهای عقب‌افتاده" value={h ? toFaDigits(h.outbox.pending + h.outbox.failed) : "—"} note={note(oldHealth, late ? (late.stale ? "تحویل عقب افتاده است" : late.lag_seconds === null ? "همه تحویل شده" : "زیر آستانه تأخیر") : h ? "منتظر تحویل" : none)} tone={late?.stale ? "critical" : undefined} testId="kpi-events" />
      <Kpi label="اخطارهای امنیتی" value={h?.security ? toFaDigits(h.security.failed_logins_24h) : "—"} note={note(oldHealth, h?.security ? `ورود ناموفق ۲۴ ساعت؛ ${toFaDigits(h.security.locked_users)} کاربر قفل` : none)} tone={h?.security && h.security.failed_logins_24h + h.security.locked_users > 0 ? "critical" : undefined} testId="kpi-security" />
    </ul>
    {oldHealth || oldParts ? (
      <p className="stale" role="status" data-testid="kpis-stale">
        عددهای بالا قدیمی است (آخرین دریافت {formatJalaliDateTime(new Date(Math.min(oldHealth ? health.dataUpdatedAt : Infinity, oldParts ? parts.dataUpdatedAt : Infinity)).toISOString())})؛ تازه‌سازی ناموفق بود.
      </p>
    ) : null}
    </>
  );
}

export function SubsystemsPanel() {
  const { can } = useAuth();
  const q = useSubsystems(SUBSYSTEM_REFRESH_MS);
  return (
    <Section fid="subsystems" title="وضعیت زیرسامانه‌ها" titleId="p36-parts" testId="subsystems-panel">
      {can(PERM11.healthRead) ? (
        <DataView query={q} loading="در حال اندازه‌گیری زیرسامانه‌ها…" errorTitle="وضعیت زیرسامانه‌ها دریافت نشد">
          {(d) => (
            <>
            {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard */}
            <div className="parts11" role="region" aria-label="فهرست زیرسامانه‌ها" tabIndex={0}>
              <ul>
                {[...d.items].sort((a, b) => URGENCY.indexOf(a.state) - URGENCY.indexOf(b.state)).map((x) => {
                  const st = toneLabel(SUBSYSTEM_STATE, x.state);
                  return (
                    <li key={x.subsystem_key} data-testid={`part-${x.subsystem_key}`} title={x.last_success_at ? `آخرین موفقیت: ${formatJalaliDateTime(x.last_success_at)}` : "موفقیتی ثبت نشده است"}>
                      <span>{x.subsystem_key.startsWith("run_") || x.subsystem_key === "bom_import_dry_run" ? `اجراکننده ${x.name_fa}` : x.name_fa}{x.reason_codes.length > 0 ? <small className="cell-sub">{reasonText(x.reason_codes)}</small> : null}</span>
                      <StatusChip tone={st.tone} label={st.label} />
                    </li>
                  );
                })}
              </ul>
            </div>
            <CutHint what="بخش" />
            </>
          )}
        </DataView>
      ) : (
        <ForbiddenState />
      )}
      <p className="ruleline ruleline--warning ruleline--tight">پشتیبان‌گیری، تست بازیابی و RPO/RTO این‌جا اندازه‌گیری نمی‌شود؛ «سالم» بودن بخش‌ها به معنی درست بودن پشتیبان نیست.</p>
    </Section>
  );
}

interface EventRow {
  key: string;
  at: string;
  text: string;
  tone: ToneLabel;
  part: string;
}

/** Events from what the server stores today: failed runs, health samples, the last audit check and failed logins. */
export function EventsPanel() {
  const { can } = useAuth();
  const [from] = useState(() => new Date(Date.now() - HISTORY_DAYS * 86_400_000).toISOString().replace(/\.\d{3}Z$/, "Z"));
  const defs = useJobDefinitions();
  const health = useHealth();
  const integrity = useIntegrity();
  const parts = useSubsystems(SUBSYSTEM_REFRESH_MS);
  const failed = useQuery({
    queryKey: [...K11.ops, "failed-jobs"],
    enabled: can(PERM11.jobRead),
    refetchInterval: OPS_REFRESH_MS,
    queryFn: async ({ signal }) => (await read("/admin/jobs", opsGuards.jobPage, { state: "FAILED", page_size: 10 }, signal)).data,
  });
  const history = useQuery({
    queryKey: [...K11.ops, "history", from],
    enabled: can(PERM11.healthRead),
    queryFn: async ({ signal }) => (await get11("/admin/health/history", g11.samplePage, { from, to: nowUtc(), page_size: 50 }, signal)).data,
  });
  const jobName = (t: string) => defs.data?.items.find((d) => d.job_type === t)?.name_fa ?? t;
  const partName = (k: string) => parts.data?.items.find((p) => p.subsystem_key === k)?.name_fa ?? k;
  const rows: EventRow[] = [];
  for (const j of failed.data?.items ?? []) {
    rows.push({ key: j.job_id, at: j.finished_at ?? j.queued_at, text: `${jobName(j.job_type)}${j.error_code ? ` (${j.error_code})` : ""}`, tone: { label: "ناموفق", tone: "danger" }, part: "پردازش" });
  }
  for (const s of history.data?.items ?? []) {
    if (s.state !== "UP") rows.push({ key: s.sample_id, at: s.sampled_at, text: `${partName(s.subsystem_key)}: ${reasonText(s.reason_codes)}`, tone: toneLabel(SUBSYSTEM_STATE, s.state), part: "زیرسامانه" });
  }
  const sec = health.data?.security;
  if (health.data && sec && sec.failed_logins_24h > 0) {
    rows.push({ key: "logins", at: health.data.checked_at, text: `${toFaDigits(sec.failed_logins_24h)} ورود ناموفق در ۲۴ ساعت`, tone: { label: "امنیتی", tone: "danger" }, part: "ورود" });
  }
  if (integrity.data?.checked_at) {
    rows.push({ key: "integrity", at: integrity.data.checked_at, text: "بررسی زنجیره ممیزی", tone: toneLabel(INTEGRITY_STATUS, integrity.data.status), part: "ممیزی" });
  }
  rows.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  const missing = [failed, history, health, integrity].some((q) => q.isError);
  const loading = [failed, history, health, integrity].some((q) => q.isPending && q.fetchStatus !== "idle");
  return (
    <Section fid="events" title="رخدادهای زیرساختی و امنیت" titleId="p36-events" testId="events-panel">
      <TableWrap>
        <table className="table table--plain" data-testid="events-table">
          <caption className="sr-only">رخدادهای زیرساختی و امنیت</caption>
          <thead><tr><th scope="col">زمان</th><th scope="col">رخداد</th><th scope="col">شدت</th><th scope="col">بخش</th></tr></thead>
          <tbody>
            {rows.length === 0 ? <tr><td colSpan={4} className={loading ? "table__empty state--loading" : "table__empty"}>{loading ? "در حال دریافت رخدادها…" : missing ? "رخدادها دریافت نشد." : "رخدادی ثبت نشده است."}</td></tr> : null}
            {rows.map((r) => (
              <tr key={r.key} data-testid="event-row">
                <td>{formatJalaliDateTime(r.at)}</td>
                <td>{r.text}</td>
                <td><StatusChip tone={r.tone.tone} label={r.tone.label} /></td>
                <td>{r.part}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <CutHint what="رخداد" />
      {missing ? <p className="notice notice--warning" role="status" data-testid="events-partial">بخشی از رخدادها دریافت نشد؛ این فهرست کامل نیست.</p> : null}
      <WaitingNote decision="DEC-142" testId="history-note">تا آن زمان تاریخچه سلامت ذخیره نمی‌شود.</WaitingNote>
    </Section>
  );
}

export function RecoveryPanel() {
  return (
    <Section fid="recovery" title="رفتار Recovery و Audit" titleId="p36-recovery" testId="recovery-panel">
      <ul className="bullets">
        <li className="bullet"><strong>پایان امن</strong><p>درخواست لغو ثبت می‌شود؛ پردازش در نقطه امن بعدی می‌ایستد و نتیجه ثبت می‌شود.</p></li>
        <li className="bullet"><strong>توقف اجباری</strong><p>وجود ندارد (DEC-024)؛ داده نیمه‌کاره نمی‌ماند و پردازش محافظت‌شده هرگز متوقف نمی‌شود.</p></li>
        <li className="bullet"><strong>مصرف منابع</strong><p>پردازنده، حافظه و قفل پایگاه داده اندازه‌گیری نمی‌شود؛ عددی نشان داده نمی‌شود.</p></li>
      </ul>
    </Section>
  );
}

export function QueuesPanel() {
  const q = useQuery({
    queryKey: [...K11.ops, "queues"],
    refetchInterval: OPS_REFRESH_MS,
    queryFn: async ({ signal }) => (await get11("/admin/queues", g11.queues, undefined, signal)).data,
  });
  return (
    <Section title="صف‌ها" titleId="p36-queues" testId="queues-panel">
      <DataView query={q} loading="در حال دریافت صف‌ها…" errorTitle="صف‌ها دریافت نشد">
        {(d) => (
          <TableWrap>
            <table className="table table--plain" data-testid="queues-table">
              <caption className="sr-only">صف‌های سامانه</caption>
              <thead><tr><th scope="col">صف</th><th scope="col">وضعیت</th><th scope="col">در انتظار</th><th scope="col">در حال اجرا</th><th scope="col">ناموفق</th><th scope="col">شکست نهایی</th><th scope="col">قدیمی‌ترین انتظار</th></tr></thead>
              <tbody>
                {d.items.map((x) => (
                  <tr key={x.queue_key} data-testid={`queue-${x.queue_key}`}>
                    <td>{x.name_fa}</td>
                    <td><StatusChip {...toneLabel(QUEUE_VERDICT, x.verdict)} />{x.reason_codes.length > 0 ? <small className="cell-sub" title={reasonText(x.reason_codes)}>{reasonText(x.reason_codes)}</small> : null}</td>
                    <td>{toFaDigits(x.waiting)}</td>
                    <td>{toFaDigits(x.running)}</td>
                    <td>{toFaDigits(x.failed)}</td>
                    <td>{toFaDigits(x.dead_letter)}</td>
                    <td>{ageText(x.oldest_waiting_age_seconds)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
    </Section>
  );
}

const MOVES = {
  replay: { title: "ارسال دوباره رویداد", text: "رویداد دوباره به صف تحویل برمی‌گردد. فقط مالک یا IT.", button: "ارسال دوباره", perm: PERM11.deadReplay },
  discard: { title: "کنار گذاشتن رویداد", text: "رویداد هرگز تحویل نمی‌شود و رویدادهای منتظر پشت آن آزاد می‌شوند. فقط مالک.", button: "کنار گذاشتن", perm: PERM11.deadDiscard },
} as const;

export function DeadLettersPanel() {
  const { can } = useAuth();
  const cursor = useCursor();
  const action = useAction();
  const [move, setMove] = useState<{ kind: keyof typeof MOVES; row: DeadLetter } | null>(null);
  const allowed = can(PERM11.deadRead);
  const q = useQuery({
    queryKey: [...K11.ops, "dead-letters", cursor.cursor],
    enabled: allowed,
    refetchInterval: OPS_REFRESH_MS,
    queryFn: async ({ signal }) => (await get11("/admin/dead-letters", g11.deadLetterPage, { cursor: cursor.cursor, page_size: 25 }, signal)).data,
  });
  const open = (kind: keyof typeof MOVES, row: DeadLetter) => { action.reset(); setMove({ kind, row }); };
  return (
    <Section title="رویدادهای شکست‌خورده نهایی" titleId="p36-dead" testId="dead-letters-panel">
      <p className="gatenote" data-testid="dead-note">مالک و IT کار نگهداری یا رویداد ناموفق را تکرار می‌کنند؛ کنار گذاشتن همیشگی رویداد فقط با مالک است (DEC-139).</p>
      {allowed ? (
        <DataView query={q} loading="در حال دریافت رویدادها…" errorTitle="رویدادهای شکست‌خورده دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "رویداد شکست‌خورده‌ای نیست." }}>
          {(d) => (
            <>
              <TableWrap>
                <table className="table table--plain" data-testid="dead-letters-table">
                  <caption className="sr-only">رویدادهایی که تحویل نشدند</caption>
                  <thead><tr><th scope="col">شناسه</th><th scope="col">نوع</th><th scope="col">زمان</th><th scope="col">تلاش</th><th scope="col">منتظر پشت آن</th><th scope="col">اقدام</th></tr></thead>
                  <tbody>
                    {d.items.map((x) => (
                      <tr key={x.event_id} data-testid="dead-letter-row">
                        <td><ShortId id={x.event_id} /></td>
                        <td><code dir="ltr">{x.event_type}</code></td>
                        <td>{formatJalaliDateTime(x.occurred_at)}</td>
                        <td>{toFaDigits(x.attempts)}</td>
                        <td>{toFaDigits(x.held_behind)}</td>
                        <td>
                          <span className="rowactions11">
                            <Action11 label={MOVES.replay.button} perm={MOVES.replay.perm} onClick={() => { open("replay", x); }} testId="dead-replay" />
                            <Action11 label={MOVES.discard.button} perm={MOVES.discard.perm} tone="danger" onClick={() => { open("discard", x); }} testId="dead-discard" />
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
              {cursor.depth > 0 || d.page.next_cursor ? <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} /> : null}
            </>
          )}
        </DataView>
      ) : (
        <p className="field__hint" data-testid="dead-forbidden">
          {can(PERM11.jobRead)
            ? <>دیدن فهرست مجوز <bdi dir="ltr">{PERM11.deadRead}</bdi> می‌خواهد. تقسیم این مجوزها منتظر تصمیم کارفرما (DEC-134) است.</>
            : "شما به این فهرست دسترسی ندارید."}
        </p>
      )}
      {move ? (
        <ReasonDialog
          title={MOVES[move.kind].title}
          description={MOVES[move.kind].text}
          submitLabel={MOVES[move.kind].button}
          danger={move.kind === "discard"}
          action={action}
          onClose={() => { setMove(null); }}
          onSubmit={async (reason) => (await action.run((key) => send11(`/admin/dead-letters/${move.row.event_id}/${move.kind}`, g11.deadLetter, { reason }, key, move.row.row_version), [QK.ops])) !== undefined}
          testId="dead-letter-dialog"
        />
      ) : null}
    </Section>
  );
}

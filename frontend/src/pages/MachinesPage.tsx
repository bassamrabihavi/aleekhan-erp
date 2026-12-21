// Page 51 «نگهداری ماشین‌ها و کالیبراسیون» — PHASE_05 part only (MOCK_UI_BINDING §10.6): the machine register with
// its operating status, downtimes (record / release / cancel) and their effect on capacity (the machine calendar of
// the APPROVED line calendar minus downtimes; days without an approved revision are stated, never guessed).
// Maintenance orders, spare parts and calibration are PHASE_07 / PHASE_08: shown as «در دست ساخت», never sample rows.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g5, get5, K5, PERM5, send5, type Downtime, type DowntimeKind, type Machine } from "../api/phase05";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog, ShortId } from "../components/Form";
import { DisabledAction, Kpi, LATER_TEXT, LaterKpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { DOWNTIME_KIND, DOWNTIME_STATUS, faDay, faTime, localInputToUtc, MACHINE_STATUS, minutesText, tehranIsoDate, tehranMidnight } from "../lib/labels05";
import { fetchAllOptions } from "../lib/paging";
import { useAction } from "../lib/useAction";
import { lineName, useLines } from "../lib/queries05";
import { P5Tabs, Section } from "./phase05Shared";

const WEEK_MS = 7 * 86_400_000;

export function MachinesPage() {
  const { can } = useAuth();
  if (!can(PERM5.machineRead)) {
    return (
      <div className="page" data-testid="page-machines">
        <PageHead page="نگهداری و تعمیرات · صفحه ۵۱" title="نگهداری ماشین‌ها و کالیبراسیون" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p5fit--p51" data-testid="page-machines">
      <MachinesWorkspace />
    </div>
  );
}

function useMachines() {
  return useQuery({
    queryKey: [...K5.machines, "list"],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/maintenance/machines", g5.machinePage, p, signal)).data, 5),
  });
}
function useDowntimes() {
  return useQuery({
    queryKey: [...K5.machines, "downtimes"],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/maintenance/downtimes", g5.downtimePage, { ...p, status: "OPEN" }, signal)).data, 5),
  });
}

/** The OPEN downtime that stops the machine now (started, not yet released). */
function activeDown(list: readonly Downtime[], machineId: string, now: number): Downtime | undefined {
  return list.find((d) => d.machine_id === machineId && Date.parse(d.start_at) <= now && (d.estimated_recovery_at === null || Date.parse(d.estimated_recovery_at) > now));
}
/** The next OPEN planned service (starting in the future) of a machine. */
function nextService(list: readonly Downtime[], machineId: string, now: number): Downtime | undefined {
  return list
    .filter((d) => d.machine_id === machineId && d.kind === "PLANNED_SERVICE" && Date.parse(d.start_at) > now)
    .sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at))[0];
}

function MachinesWorkspace() {
  const { can } = useAuth();
  const machines = useMachines();
  const downs = useDowntimes();
  const lines = useLines();
  const [now] = useState(() => Date.now());
  const [recording, setRecording] = useState<string | null | false>(false);
  const [picked, setPicked] = useState<string | null>(null);
  const mayRecord = can(PERM5.downtimeRecord);
  const all = machines.data?.items ?? [];
  const open = downs.data?.items ?? [];
  const known = machines.isSuccess && downs.isSuccess;
  const inService = all.filter((m) => m.status === "IN_SERVICE").length;
  const breakdowns = open.filter((d) => d.kind === "BREAKDOWN" && Date.parse(d.start_at) <= now).length;
  const services = open.filter((d) => d.kind === "PLANNED_SERVICE" && Date.parse(d.start_at) > now && Date.parse(d.start_at) <= now + WEEK_MS).length;
  const chosen = picked ?? all[0]?.machine_id ?? null;
  return (
    <>
      <PageHead
        page="نگهداری و تعمیرات · صفحه ۵۱"
        title="نگهداری ماشین‌ها و کالیبراسیون"
        lead="وضعیت ماشین‌ها، ثبت و آزادسازی توقف و اثر آن روی ظرفیت ماشین."
        actions={
          <>
            <PageInfoButtons
              help={<p>هر توقف باز (خرابی، سرویس، نظافت یا رزرو) پنجره کاری ماشین را از تقویم تأییدشده خط کم می‌کند و برنامه‌ریز با «ترمیم برنامه» در صفحه ۳۱ اثر آن را بررسی می‌کند. روزهایی که تقویم تأییدشده ندارند ظرفیت نامشخص دارند، نه صفر.</p>}
              owner="نگهداری و تعمیرات · داده ظرفیت با برنامه‌ریزی"
              sources={[
                { label: "ماشین و توقف", detail: "Machine, Downtime (ثبت، آزادسازی، لغو با ممیزی)" },
                { label: "تقویم ماشین", detail: "تقویم تأییدشده خط منهای توقف‌های باز و آزادشده" },
                { label: "در فاز بعد", detail: "MaintenanceOrder و SparePartRequest (فاز ۷)، CalibrationRecord (فاز ۷/۸)" },
              ]}
            />
            {mayRecord ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setRecording(chosen); }} data-testid="downtime-new">
                درخواست تعمیر (ثبت توقف)
              </button>
            ) : (
              <DisabledAction primary label="درخواست تعمیر (ثبت توقف)" reason="ثبت توقف نقش نت، مدیر تولید یا سرپرست خط می‌خواهد." testId="downtime-new-disabled" />
            )}
          </>
        }
      />
      <P5Tabs current="machines" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های ماشین‌ها">
        <Kpi label="ماشین فعال" value={known ? toFaDigits(inService) : "—"} note={known ? `در خدمت از ${toFaDigits(all.length)} ماشین ثبت‌شده` : "در حال دریافت…"} testId="kpi-active" />
        <Kpi label="خرابی در جریان" value={known ? toFaDigits(breakdowns) : "—"} note="توقف خرابی باز؛ اثر برنامه‌ریزی" tone={breakdowns > 0 ? "critical" : undefined} testId="kpi-breakdowns" />
        <Kpi label="سرویس دوره‌ای پیش رو" value={known ? toFaDigits(services) : "—"} note="توقف سرویس ثبت‌شده در هفت روز آینده" testId="kpi-services" />
        <LaterKpi label="ابزار با کالیبراسیون منقضی" phase="PHASE_07" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Section fid="machines" title="ماشین‌آلات و وضعیت عملیات" titleId="p51-machines" testId="machines-panel">
          <DataView query={machines} loading="در حال دریافت ماشین‌ها…" errorTitle="فهرست ماشین‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "ماشینی در محدوده شما ثبت نشده است." }}>
            {(d) => (
              <TableWrap>
                <table className="table table--plain" data-testid="machines-table">
                  <thead><tr><th scope="col">ماشین</th><th scope="col">موقعیت</th><th scope="col">وضعیت</th><th scope="col">سرویس بعدی</th><th scope="col">اثر ظرفیت</th></tr></thead>
                  <tbody>
                    {d.items.map((m) => (
                      <MachineRow key={m.machine_id} m={m} lines={lines.data?.items} open={open} now={now} picked={m.machine_id === chosen} onPick={() => { setPicked(m.machine_id); }} />
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          <p className="ruleline ruleline--tight">توقف‌ها ظرفیت تقویم ماشین را کم می‌کنند؛ زمان‌بند روی بازه توقف عملیاتی نمی‌گذارد.</p>
        </Section>
        <MaintenancePanel machines={all} open={open} downs={downs} now={now} />
      </div>
      <Section fid="service-flow" title="گردش سرویس" titleId="p51-flow" testId="service-flow">
        <ol className="steps5 steps5--flow" aria-label="گردش سرویس">
          {[
            ["درخواست", true],
            ["تشخیص", false],
            ["تخصیص منابع", false],
            ["تعمیر/سرویس", false],
            ["تست بازگشت", false],
            ["آماده ظرفیت", true],
          ].map(([label, here]) => (
            <li key={String(label)} className={here ? "step5 step5--on" : "step5 step5--later"} data-fid-item title={here ? "در این فاز: ثبت یا آزادسازی توقف" : "دستور تعمیر در فاز ۷"}>
              {label}
              <span className="sr-only">{here ? " — در این فاز: ثبت یا آزادسازی توقف" : " — دستور تعمیر در فاز ۷"}</span>
            </li>
          ))}
        </ol>
      </Section>
      {chosen !== null ? <MachineCapacity machine={all.find((m) => m.machine_id === chosen) ?? null} lines={lines.data?.items} now={now} /> : null}
      {recording !== false ? <DowntimeDialog machines={all} initial={recording} onClose={() => { setRecording(false); }} /> : null}
    </>
  );
}

function MachineRow({ m, lines, open, now, picked, onPick }: { m: Machine; lines: Parameters<typeof lineName>[0]; open: readonly Downtime[]; now: number; picked: boolean; onPick: () => void }) {
  const down = activeDown(open, m.machine_id, now);
  const svc = nextService(open, m.machine_id, now);
  const effect = down
    ? down.estimated_recovery_at
      ? `توقف عملیات تا ${formatJalaliDateTime(down.estimated_recovery_at)} (برآورد)`
      : "توقف عملیات — بدون برآورد بازگشت"
    : m.status === "RETIRED"
      ? "بدون ظرفیت"
      : m.slots_approved === null
        ? "ظرفیت هم‌زمان تأیید نشده"
        : `فعال · ${toFaDigits(m.slots_approved)} کار هم‌زمان`;
  return (
    <tr data-testid="machine-row" aria-selected={picked}>
      <td>
        <button type="button" className="linkbtn" onClick={onPick} aria-pressed={picked} data-testid="machine-pick">
          <bdi dir="ltr">{m.code}</bdi>
        </button>
        <small className="cell-sub">{m.title_fa}</small>
      </td>
      <td>{m.shared ? "مشترک بین خطوط" : lineName(lines, m.home_line_id)}</td>
      <td><StatusChip {...toneLabel(MACHINE_STATUS, m.status)} /></td>
      <td>{svc ? formatJalaliDateTime(svc.start_at) : "ثبت نشده"}</td>
      <td data-testid="machine-effect">{effect}</td>
    </tr>
  );
}

function MaintenancePanel({ machines, open, downs, now }: { machines: readonly Machine[]; open: readonly Downtime[]; downs: ReturnType<typeof useDowntimes>; now: number }) {
  const { can } = useAuth();
  const act = useAction();
  const [dlg, setDlg] = useState<{ kind: "release" | "cancel"; d: Downtime } | null>(null);
  const code = (id: string) => machines.find((m) => m.machine_id === id)?.code ?? id.slice(0, 8);
  const mayRelease = can(PERM5.downtimeRelease);
  const mayRecord = can(PERM5.downtimeRecord);
  return (
    <Section fid="maintenance" title="تعمیرات، قطعات و آموزش" titleId="p51-maint" testId="downtime-panel">
      <DataView query={downs} loading="در حال دریافت توقف‌ها…" errorTitle="توقف‌ها دریافت نشد">
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="downtime-table">
              <thead><tr><th scope="col">درخواست (توقف)</th><th scope="col">نوع</th><th scope="col">وضعیت و اقدام</th><th scope="col">مالک</th></tr></thead>
              <tbody>
                {open.length === 0 ? (
                  <tr><td colSpan={4} className="table__empty">توقف بازی ثبت نشده است.</td></tr>
                ) : (
                  open.map((d) => (
                    <tr key={d.downtime_id} data-testid="downtime-row">
                      <td title={d.reason_text}>
                        <bdi dir="ltr">{code(d.machine_id)}</bdi>
                        <small className="cell-sub">از {formatJalaliDateTime(d.start_at)}{Date.parse(d.start_at) > now ? " (آینده)" : ""}</small>
                        <span className="sr-only">علت: {d.reason_text}</span>
                      </td>
                      <td>{DOWNTIME_KIND[d.kind] ?? d.kind}</td>
                      <td className="cell-actions">
                        <StatusChip {...toneLabel(DOWNTIME_STATUS, d.status)} />{" "}
                        {mayRelease ? (
                          <button type="button" className="btn btn--outline btn--small" onClick={() => { act.reset(); setDlg({ kind: "release", d }); }} data-testid="downtime-release">آزادسازی</button>
                        ) : null}
                        {mayRecord ? (
                          <button type="button" className="btn btn--outline btn--small" onClick={() => { act.reset(); setDlg({ kind: "cancel", d }); }} data-testid="downtime-cancel">لغو</button>
                        ) : null}
                      </td>
                      <td><ShortId id={d.recorded_by} /></td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <ActionError error={act.error} />
      <ul className="bullets bullets--tight">
        <li className="bullet"><strong>اثر خرابی</strong><p>توقف باز پنجره کاری ماشین را می‌بندد؛ ترمیم برنامه در صفحه ۳۱.</p></li>
        <li className="bullet bullet--later"><strong>قطعات یدکی</strong><p>{LATER_TEXT} (فاز ۷).</p></li>
        <li className="bullet bullet--later"><strong>کالیبراسیون</strong><p>{LATER_TEXT} (فاز ۷/۸).</p></li>
      </ul>
      {dlg?.kind === "release" ? <ReleaseDialog d={dlg.d} onClose={() => { setDlg(null); }} /> : null}
      {dlg?.kind === "cancel" ? (
        <ReasonDialog
          title="لغو توقف"
          description="توقف لغوشده از تقویم ماشین حذف می‌شود؛ برای توقفی که رخ داده است «آزادسازی» را بزنید."
          submitLabel="لغو توقف"
          action={act}
          danger
          testId="downtime-cancel-dialog"
          onClose={() => { setDlg(null); act.reset(); }}
          onSubmit={async (reason) => (await act.run((key) => send5(`/maintenance/downtimes/${dlg.d.downtime_id}/cancel`, g5.downtime, { reason }, key, dlg.d.row_version), [K5.machines, K5.all])) !== undefined}
        />
      ) : null}
    </Section>
  );
}

function ReleaseDialog({ d, onClose }: { d: Downtime; onClose: () => void }) {
  const act = useAction();
  const [at, setAt] = useState("");
  const [note, setNote] = useState("");
  const utc = localInputToUtc(at);
  const ok = utc !== null && Date.parse(utc) > Date.parse(d.start_at);
  return (
    <Dialog title="آزادسازی توقف (آماده ظرفیت)" onClose={onClose} testId="downtime-release-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!utc) return;
          void act.run((key) => send5(`/maintenance/downtimes/${d.downtime_id}/release`, g5.downtime, { actual_recovery_at: utc, note }, key, d.row_version), [K5.machines, K5.all]).then((v) => { if (v) onClose(); });
        }}
      >
        <p className="field__hint">شروع توقف: {formatJalaliDateTime(d.start_at)} · {DOWNTIME_KIND[d.kind] ?? d.kind}</p>
        <Field label="زمان واقعی بازگشت (به وقت تهران)">
          {(id) => <input id={id} type="datetime-local" className="input" value={at} onChange={(e) => { setAt(e.target.value); }} required data-testid="release-at" />}
        </Field>
        <Field label="یادداشت (اختیاری)">
          {(id) => <input id={id} className="input" value={note} maxLength={500} onChange={(e) => { setNote(e.target.value); }} data-testid="release-note" />}
        </Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="release-submit">{act.pending ? "در حال ثبت…" : "آزادسازی"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function DowntimeDialog({ machines, initial, onClose }: { machines: readonly Machine[]; initial: string | null; onClose: () => void }) {
  const act = useAction();
  const usable = machines.filter((m) => m.status !== "RETIRED");
  const [machineId, setMachineId] = useState(initial && usable.some((m) => m.machine_id === initial) ? initial : (usable[0]?.machine_id ?? ""));
  const [kind, setKind] = useState<DowntimeKind>("BREAKDOWN");
  const [reason, setReason] = useState("");
  const [start, setStart] = useState("");
  const [est, setEst] = useState("");
  const s = localInputToUtc(start);
  const e = est === "" ? null : localInputToUtc(est);
  const ok = machineId !== "" && reason.trim().length >= 3 && s !== null && (est === "" || (e !== null && Date.parse(e) > Date.parse(s)));
  return (
    <Dialog title="ثبت توقف ماشین" onClose={onClose} testId="downtime-dialog">
      <form
        className="form"
        onSubmit={(ev) => {
          ev.preventDefault();
          void act
            .run((key) => send5("/maintenance/downtimes", g5.downtime, { machine_id: machineId, kind, reason_text: reason.trim(), start_at: s, estimated_recovery_at: e }, key), [K5.machines, K5.all])
            .then((v) => { if (v) onClose(); });
        }}
      >
        <Field label="ماشین">
          {(id) => (
            <select id={id} className="input" value={machineId} onChange={(x) => { setMachineId(x.target.value); }} required data-testid="dt-machine">
              {usable.map((m) => <option key={m.machine_id} value={m.machine_id}>{m.code} · {m.title_fa}</option>)}
            </select>
          )}
        </Field>
        <Field label="نوع توقف">
          {(id) => (
            <select id={id} className="input" value={kind} onChange={(x) => { setKind(x.target.value as DowntimeKind); }} data-testid="dt-kind">
              {(["BREAKDOWN", "PLANNED_SERVICE", "CLEANING", "RESERVED"] as const).map((k) => <option key={k} value={k}>{DOWNTIME_KIND[k]}</option>)}
            </select>
          )}
        </Field>
        <Field label="شرح (در ممیزی ثبت می‌شود)">
          {(id) => <input id={id} className="input" value={reason} minLength={3} maxLength={500} onChange={(x) => { setReason(x.target.value); }} required data-testid="dt-reason" />}
        </Field>
        <div className="formgrid formgrid--two">
          <Field label="شروع توقف (به وقت تهران)">
            {(id) => <input id={id} type="datetime-local" className="input" value={start} onChange={(x) => { setStart(x.target.value); }} required data-testid="dt-start" />}
          </Field>
          <Field label="برآورد بازگشت (اختیاری)" hint="بدون برآورد، ماشین تا آزادسازی ظرفیت ندارد.">
            {(id, hint) => <input id={id} type="datetime-local" className="input" value={est} aria-describedby={hint} onChange={(x) => { setEst(x.target.value); }} data-testid="dt-est" />}
          </Field>
        </div>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="dt-submit">{act.pending ? "در حال ثبت…" : "ثبت توقف"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** Capacity effect of the selected machine over the next 7 local days: available windows from the machine calendar
 * and the per-day machine minutes of the capacity read model (null = no approved calendar, stated as unknown). */
function MachineCapacity({ machine, lines, now }: { machine: Machine | null; lines: Parameters<typeof lineName>[0]; now: number }) {
  const { can } = useAuth();
  const from = tehranMidnight(now);
  const to = from + WEEK_MS;
  const fromIso = new Date(from).toISOString().replace(/\.\d{3}Z$/, "Z");
  const toIso = new Date(to).toISOString().replace(/\.\d{3}Z$/, "Z");
  const id = machine?.machine_id ?? "";
  const cal = useQuery({
    queryKey: [...K5.machines, "calendar", id, fromIso],
    enabled: machine !== null,
    queryFn: async ({ signal }) => (await get5(`/maintenance/machines/${id}/calendar`, g5.machineCalendar, { from: fromIso, to: toIso }, signal)).data,
  });
  const cap = useQuery({
    queryKey: [...K5.machines, "capacity", fromIso],
    enabled: machine !== null && can(PERM5.capacityRead),
    queryFn: async ({ signal }) => (await get5("/planning/capacity/available", g5.capacity, { first_day: tehranIsoDate(from), last_day: tehranIsoDate(to - 1) }, signal)).data,
  });
  if (!machine) return null;
  const row = cap.data?.machines.find((x) => x.machine_id === machine.machine_id);
  return (
    <Section fid="machine-capacity" title={`اثر ظرفیت ماشین ${machine.code}`} titleId="p51-cap" testId="machine-capacity" extra={<a href="#/planning/schedule" className="btn btn--outline btn--small">ترمیم برنامه (صفحه ۳۱)</a>}>
      <p className="field__hint">{machine.title_fa} · {machine.shared ? "مشترک بین خطوط" : lineName(lines, machine.home_line_id)} · هفت روز از امروز (وقت تهران)</p>
      <DataView query={cal} loading="در حال دریافت تقویم ماشین…" errorTitle="تقویم ماشین دریافت نشد">
        {(c) => (
          <>
            {c.status === "NO_APPROVED_CALENDAR" ? (
              <p className="notice notice--blocked" data-testid="machine-no-calendar">برای همه یا بخشی از این بازه تقویم تأییدشده‌ای وجود ندارد؛ ظرفیت این روزها نامشخص است (صفر فرض نمی‌شود).</p>
            ) : null}
            <div className="grid-half">
              <div>
                <h3 className="parttitle">پنجره‌های کاری قابل‌استفاده</h3>
                {c.available_windows.length === 0 ? (
                  <p className="field__hint" data-testid="machine-no-window">در این بازه پنجره کاری قابل‌استفاده‌ای نیست.</p>
                ) : (
                  <ul className="ftlist" data-testid="machine-windows">
                    {c.available_windows.slice(0, 14).map((w) => (
                      <li key={w.start_at}>{faDay(Date.parse(w.start_at))} · {faTime(w.start_at)} تا {faTime(w.end_at)}</li>
                    ))}
                  </ul>
                )}
                <p className="field__hint">توقف‌های مؤثر در این بازه: {toFaDigits(c.downtime_ids.length)}</p>
              </div>
              <div>
                <h3 className="parttitle">ماشین-دقیقه در دسترس هر روز</h3>
                {!can(PERM5.capacityRead) ? (
                  <p className="field__hint">دیدن ظرفیت روزانه مجوز «خواندن ظرفیت» می‌خواهد.</p>
                ) : cap.isPending ? (
                  <p className="field__hint">در حال دریافت…</p>
                ) : cap.isError ? (
                  <p className="field__hint">ظرفیت روزانه دریافت نشد.</p>
                ) : !row ? (
                  <p className="field__hint">این ماشین در مدل ظرفیت نیست.</p>
                ) : (
                  <ul className="ftlist" data-testid="machine-days">
                    {row.days.map((day) => (
                      <li key={day.date}>{faDay(Date.parse(`${day.date}T12:00:00+03:30`))}: <span className={day.minutes === null ? "min min--unknown" : "min"}>{minutesText(day.minutes, "machine")}</span></li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}
      </DataView>
    </Section>
  );
}

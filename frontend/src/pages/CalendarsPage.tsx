// Calendar revision editor (MOCK_UI_BINDING §10.7: no catalogue mockup — shared layout of the signed-off pages, no new
// visual design). Calendars and their revisions: DRAFT -> SUBMITTED -> APPROVED / REJECTED (DEC-013 / DEC-034 (a)
// APPROVED by the employer: approval by another holder of resource.calendar.approve with fresh MFA; DEC-034 open
// part: overtime is not counted until its rule is given). A DRAFT is edited (validity,
// shifts with breaks, week pattern, exceptions) and previewed through its working windows before it is submitted.
// Only an APPROVED revision gives capacity; nothing here invents a working hour.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g5, get5, K5, patch5, PERM5, send5, type CalendarRevision, type ResourceCalendar, type ShiftDef } from "../api/phase05";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction, JalaliDateField, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { CAL_STATUS, faDay, faTime, minutesText, tehranDayStartIso, WEEKDAY } from "../lib/labels05";
import { fetchAllOptions } from "../lib/paging";
import { navigate, segments, useRoute } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";

const SCOPE: Record<string, string> = { FACTORY: "کارخانه", LINE: "خط", CREW: "گروه کاری" };
const EXC_KIND: Record<string, string> = { HOLIDAY: "تعطیل", CLOSURE: "تعطیلی کارخانه", SHORT_DAY: "روز کوتاه", EXTRA_DAY: "روز کاری اضافه" };
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;
const SHIFT_CODE = /^[A-Z][A-Z0-9_]{0,15}$/;
// ISO weekdays in the Iranian week order (Saturday first)
const WEEK_ORDER = [6, 7, 1, 2, 3, 4, 5];

export function CalendarsPage() {
  const { can } = useAuth();
  const route = useRoute();
  const [calendarId] = segments(route, "/resources/calendars");
  if (!can(PERM5.calendarRead)) {
    return (
      <div className="page" data-testid="page-calendars">
        <PageHead page="منابع · تقویم کاری" title="تقویم کاری و شیفت‌ها" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p5page" data-testid="page-calendars">
      <CalendarsWorkspace calendarId={calendarId ?? null} />
    </div>
  );
}

function CalendarsWorkspace({ calendarId }: { calendarId: string | null }) {
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);
  const list = useQuery({
    queryKey: [...K5.calendars, "list"],
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get5("/resources/calendars", g5.calendarPage, p, signal)).data, 5),
  });
  const chosen = calendarId ?? list.data?.items[0]?.calendar_id ?? null;
  const cal = list.data?.items.find((c) => c.calendar_id === chosen) ?? null;
  return (
    <>
      <PageHead
        page="منابع · تقویم کاری"
        title="تقویم کاری و شیفت‌ها"
        lead="نسخه‌های تقویم کاری: شیفت‌ها، استراحت‌ها، الگوی هفته و استثناها. فقط نسخه تأییدشده ظرفیت می‌سازد."
        actions={
          <>
            <PageInfoButtons
              help={<p>نسخه پیش‌نویس ویرایش و پیش‌نمایش می‌شود، سپس برای تأیید ارسال می‌شود. تأیید با فرد دیگری غیر از ارسال‌کننده و با تأیید هویت دوباره انجام می‌شود (DEC-013 / DEC-034 تأییدشده). اضافه‌کاری تا اعلام قاعده آن در ظرفیت حساب نمی‌شود. روزی که تقویم تأییدشده ندارد ظرفیت نامشخص دارد، نه صفر.</p>}
              owner="مدیر تولید / برنامه‌ریزی"
              sources={[
                { label: "تقویم", detail: "ResourceCalendar, CalendarRevision (شیفت، استراحت، الگوی هفته، چرخش، استثنا)" },
                { label: "پیش‌نمایش", detail: "پنجره‌های کاری هر نسخه به وقت تهران" },
              ]}
            />
            {can(PERM5.calendarManage) ? (
              <button type="button" className="btn btn--primary btn--compact" onClick={() => { setCreating(true); }} data-testid="calendar-new">تقویم جدید</button>
            ) : (
              <DisabledAction primary label="تقویم جدید" reason="ساخت تقویم نقش برنامه‌ریز ارشد یا مدیر تولید می‌خواهد." />
            )}
          </>
        }
      />
      <div className="grid-main grid-main--cal">
        <Section title="نسخه‌های تقویم" titleId="cal-revs" testId="calendar-revisions">
          {cal ? <Revisions cal={cal} /> : list.isSuccess ? <p className="field__hint">تقویمی انتخاب نشده است.</p> : null}
        </Section>
        <Section title="تقویم‌ها" titleId="cal-list" testId="calendar-list">
          <DataView query={list} loading="در حال دریافت تقویم‌ها…" errorTitle="تقویم‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تقویمی ثبت نشده است." }}>
            {(d) => (
              <ul className="ftlist">
                {d.items.map((c) => (
                  <li key={c.calendar_id}>
                    <a href={`#/resources/calendars/${c.calendar_id}`} aria-current={c.calendar_id === chosen ? "page" : undefined} data-testid="calendar-link">
                      <bdi dir="ltr">{c.code}</bdi> · {c.title_fa}
                    </a>
                    <small className="cell-sub">{SCOPE[c.scope_kind] ?? c.scope_kind} · {c.approved_revision_id ? "نسخه تأییدشده دارد" : "بدون نسخه تأییدشده"}</small>
                  </li>
                ))}
              </ul>
            )}
          </DataView>
        </Section>
      </div>
      {creating ? <NewCalendarDialog onClose={() => { setCreating(false); }} /> : null}
    </>
  );
}

function Revisions({ cal }: { cal: ResourceCalendar }) {
  const { can } = useAuth();
  const act = useAction();
  const [picked, setPicked] = useState<string | null>(null);
  const [newRev, setNewRev] = useState(false);
  const revs = useQuery({
    queryKey: [...K5.calendars, "revs", cal.calendar_id],
    queryFn: async ({ signal }) => (await get5(`/resources/calendars/${cal.calendar_id}/revisions`, g5.calRevPage, { page_size: 50 }, signal)).data,
  });
  const items = revs.data?.items ?? [];
  const chosen = items.find((r) => r.calendar_revision_id === picked) ?? items[0] ?? null;
  return (
    <>
      <p className="field__hint"><bdi dir="ltr">{cal.code}</bdi> · {cal.title_fa} · دامنه: {SCOPE[cal.scope_kind] ?? cal.scope_kind}</p>
      <DataView query={revs} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌ها دریافت نشد">
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="revision-table">
              <thead><tr><th scope="col">نسخه</th><th scope="col">وضعیت</th><th scope="col">اعتبار</th><th scope="col">شیفت‌ها</th></tr></thead>
              <tbody>
                {items.length === 0 ? (
                  <tr><td colSpan={4} className="table__empty">هنوز نسخه‌ای ساخته نشده است.</td></tr>
                ) : (
                  items.map((r) => (
                    <tr key={r.calendar_revision_id} data-testid="revision-row" aria-selected={r === chosen}>
                      <td><button type="button" className="linkbtn" aria-pressed={r === chosen} onClick={() => { setPicked(r.calendar_revision_id); }}>نسخه {toFaDigits(r.revision_no)}</button></td>
                      <td><StatusChip {...toneLabel(CAL_STATUS, r.status)} /></td>
                      <td>{formatJalaliDate(r.valid_from)} تا {r.valid_to ? formatJalaliDate(r.valid_to) : "نامحدود"}</td>
                      <td>{toFaDigits(r.shifts.length)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <div className="rowbuttons">
        {can(PERM5.calendarManage) ? (
          <button type="button" className="btn btn--outline btn--compact" onClick={() => { act.reset(); setNewRev(true); }} data-testid="revision-new">نسخه جدید{items[0] ? " (کپی از آخرین نسخه)" : ""}</button>
        ) : null}
      </div>
      {chosen ? <RevisionEditor key={`${chosen.calendar_revision_id}:${String(chosen.row_version)}`} rev={chosen} /> : null}
      {newRev ? <NewRevisionDialog cal={cal} copyFrom={items[0] ?? null} onClose={() => { setNewRev(false); }} onCreated={(id) => { setPicked(id); }} /> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------------ editor
interface Draft {
  valid_from: string | null;
  valid_to: string | null;
  shifts: ShiftDef[];
  week: Record<number, string[]>;
  exceptions: CalendarRevision["exceptions"];
}

function toDraft(r: CalendarRevision): Draft {
  const week: Record<number, string[]> = {};
  for (const w of r.week_pattern) week[w.iso_weekday] = [...w.shift_codes];
  return { valid_from: r.valid_from, valid_to: r.valid_to, shifts: r.shifts.map((s) => ({ ...s, breaks: s.breaks.map((b) => ({ ...b })) })), week, exceptions: r.exceptions.map((e) => ({ ...e, shift_codes: [...e.shift_codes] })) };
}

function draftProblems(d: Draft): string[] {
  const out: string[] = [];
  if (!d.valid_from) out.push("تاریخ شروع اعتبار لازم است.");
  if (d.valid_from && d.valid_to && d.valid_to < d.valid_from) out.push("پایان اعتبار پیش از شروع آن است.");
  const codes = new Set<string>();
  for (const s of d.shifts) {
    if (!SHIFT_CODE.test(s.shift_code)) out.push(`کد شیفت «${s.shift_code || "خالی"}» معتبر نیست (حرف بزرگ لاتین، رقم و _).`);
    if (codes.has(s.shift_code)) out.push(`کد شیفت «${s.shift_code}» تکراری است.`);
    codes.add(s.shift_code);
    if (!s.title_fa.trim()) out.push(`عنوان شیفت «${s.shift_code}» خالی است.`);
    if (!HHMM.test(s.start_local) || !HHMM.test(s.end_local)) out.push(`ساعت شیفت «${s.shift_code}» باید به شکل HH:MM باشد.`);
    for (const b of s.breaks) if (!HHMM.test(b.start_local) || !HHMM.test(b.end_local)) out.push(`ساعت استراحت شیفت «${s.shift_code}» باید به شکل HH:MM باشد.`);
  }
  for (const e of d.exceptions) if (e.note.trim() === "") out.push(`استثنای ${e.date} توضیح لازم دارد.`);
  return out;
}

function RevisionEditor({ rev }: { rev: CalendarRevision }) {
  const { can, me } = useAuth();
  const act = useAction();
  const [d, setD] = useState<Draft>(() => toDraft(rev));
  const [dirty, setDirty] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const editable = rev.status === "DRAFT" && can(PERM5.calendarManage);
  const problems = draftProblems(d);
  const set = (next: Draft) => { setD(next); setDirty(true); };
  const path = `/resources/calendar-revisions/${rev.calendar_revision_id}`;
  const save = () =>
    act.run(
      (key) =>
        patch5(path, g5.calRev, {
          valid_from: d.valid_from,
          valid_to: d.valid_to,
          shifts: d.shifts,
          week_pattern: WEEK_ORDER.filter((w) => (d.week[w] ?? []).length > 0).map((w) => ({ iso_weekday: w, shift_codes: (d.week[w] ?? []).filter((c) => d.shifts.some((s) => s.shift_code === c)) })),
          exceptions: d.exceptions,
        }, key, rev.row_version),
      [K5.calendars],
    );
  const self = rev.submitted_by !== null && rev.submitted_by === me?.user.user_id;
  return (
    <div className="caleditor" data-testid="revision-editor">
      <div className="panel__head panel__head--wrap">
        <h3 className="parttitle">نسخه {toFaDigits(rev.revision_no)} · <StatusChip {...toneLabel(CAL_STATUS, rev.status)} testId="revision-status" /></h3>
        <span className="field__hint">منطقه زمانی: <bdi dir="ltr">{rev.time_zone}</bdi>{rev.decided_at ? ` · تصمیم: ${formatJalaliDateTime(rev.decided_at)}` : ""}</span>
      </div>
      {rev.change_reason ? <p className="field__hint">دلیل تغییر: {rev.change_reason}</p> : null}
      {!editable ? <p className="field__hint" data-testid="revision-readonly">{rev.status === "DRAFT" ? "ویرایش نقش برنامه‌ریز ارشد یا مدیر تولید می‌خواهد." : "فقط نسخه پیش‌نویس ویرایش می‌شود؛ برای تغییر، نسخه جدید بسازید."}</p> : null}
      <fieldset className="pickset" disabled={!editable}>
        <legend className="parttitle">اعتبار</legend>
        <div className="formgrid formgrid--two">
          <JalaliDateField label="شروع اعتبار" value={d.valid_from} required onChange={(v) => { set({ ...d, valid_from: v }); }} testId="rev-from" />
          <JalaliDateField label="پایان اعتبار (اختیاری)" value={d.valid_to} onChange={(v) => { set({ ...d, valid_to: v }); }} testId="rev-to" />
        </div>
      </fieldset>
      <fieldset className="pickset" disabled={!editable} data-testid="rev-shifts">
        <legend className="parttitle">شیفت‌ها و استراحت‌ها (ساعت محلی تهران)</legend>
        {d.shifts.length === 0 ? <p className="field__hint">شیفتی تعریف نشده است.</p> : null}
        {d.shifts.map((s, i) => (
          <ShiftEditor
            key={i}
            s={s}
            onChange={(ns) => { const shifts = d.shifts.slice(); shifts[i] = ns; set({ ...d, shifts }); }}
            onRemove={() => { set({ ...d, shifts: d.shifts.filter((_, j) => j !== i) }); }}
          />
        ))}
        {editable && d.shifts.length < 6 ? (
          <button type="button" className="btn btn--outline btn--small" onClick={() => { set({ ...d, shifts: [...d.shifts, { shift_code: "", title_fa: "", start_local: "", end_local: "", crosses_midnight: false, breaks: [] }] }); }} data-testid="shift-add">افزودن شیفت</button>
        ) : null}
      </fieldset>
      <fieldset className="pickset" disabled={!editable} data-testid="rev-week">
        <legend className="parttitle">الگوی هفته</legend>
        <TableWrap>
          <table className="table table--plain">
            <thead><tr><th scope="col">روز</th>{d.shifts.map((s, i) => <th key={i} scope="col"><bdi dir="ltr">{s.shift_code || "—"}</bdi></th>)}</tr></thead>
            <tbody>
              {WEEK_ORDER.map((w) => (
                <tr key={w}>
                  <th scope="row">{WEEKDAY[w]}</th>
                  {d.shifts.map((s, i) => {
                    const on = (d.week[w] ?? []).includes(s.shift_code);
                    return (
                      <td key={i}>
                        <input
                          type="checkbox"
                          checked={on}
                          aria-label={`${WEEKDAY[w] ?? ""} — شیفت ${s.shift_code}`}
                          onChange={() => { const cur = d.week[w] ?? []; set({ ...d, week: { ...d.week, [w]: on ? cur.filter((c) => c !== s.shift_code) : [...cur, s.shift_code] } }); }}
                          data-testid="week-cell"
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </fieldset>
      <fieldset className="pickset" disabled={!editable} data-testid="rev-exceptions">
        <legend className="parttitle">استثناها (تعطیل، روز کوتاه، روز اضافه)</legend>
        <ExceptionsEditor d={d} onChange={(exceptions) => { set({ ...d, exceptions }); }} />
      </fieldset>
      {rev.rotation ? <p className="field__hint">این نسخه چرخش گروه‌های کاری دارد؛ چرخش هنگام کپی حفظ می‌شود و در این صفحه ویرایش نمی‌شود.</p> : null}
      {editable && problems.length > 0 ? (
        <ul className="notice notice--blocked" data-testid="rev-problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      ) : null}
      <ActionError error={act.error} />
      <div className="rowbuttons">
        {editable ? (
          <>
            <button type="button" className="btn btn--outline btn--compact" disabled={!dirty || problems.length > 0 || act.pending} onClick={() => { void save().then((v) => { if (v) setDirty(false); }); }} data-testid="rev-save">ذخیره پیش‌نویس</button>
            <button type="button" className="btn btn--primary btn--compact" disabled={dirty || act.pending || rev.shifts.length === 0} title={dirty ? "ابتدا تغییرها را ذخیره کنید" : undefined} onClick={() => { void act.run((key) => send5(`${path}/submit`, g5.calRev, {}, key, rev.row_version), [K5.calendars]); }} data-testid="rev-submit">ارسال برای تأیید</button>
          </>
        ) : null}
        {rev.status === "SUBMITTED" ? (
          can(PERM5.calendarApprove) && !self ? (
            <>
              <button type="button" className="btn btn--primary btn--compact" disabled={act.pending} onClick={() => { void act.run((key) => send5(`${path}/approve`, g5.calRev, { note: "" }, key, rev.row_version), [K5.calendars, K5.all]); }} data-testid="rev-approve">تأیید نسخه</button>
              <button type="button" className="btn btn--outline btn--compact" disabled={act.pending} onClick={() => { act.reset(); setRejecting(true); }} data-testid="rev-reject">رد نسخه</button>
            </>
          ) : (
            <DisabledAction label="تأیید نسخه" reason={self ? "ارسال‌کننده نسخه نمی‌تواند آن را تأیید کند (تفکیک وظایف)." : "تأیید تقویم نقش مدیر تولید یا مالک می‌خواهد."} testId="rev-approve-disabled" />
          )
        ) : null}
      </div>
      <WindowsPreview rev={rev} />
      {rejecting ? (
        <ReasonDialog
          title="رد نسخه تقویم"
          submitLabel="رد نسخه"
          action={act}
          danger
          testId="rev-reject-dialog"
          onClose={() => { setRejecting(false); act.reset(); }}
          onSubmit={async (reason) => (await act.run((key) => send5(`${path}/reject`, g5.calRev, { reason }, key, rev.row_version), [K5.calendars])) !== undefined}
        />
      ) : null}
    </div>
  );
}

function ShiftEditor({ s, onChange, onRemove }: { s: ShiftDef; onChange: (s: ShiftDef) => void; onRemove: () => void }) {
  return (
    <div className="shiftrow" data-testid="shift-row">
      <div className="formgrid formgrid--four">
        <Field label="کد شیفت">{(id) => <input id={id} className="input" dir="ltr" value={s.shift_code} maxLength={16} onChange={(e) => { onChange({ ...s, shift_code: e.target.value.toUpperCase() }); }} data-testid="shift-code" />}</Field>
        <Field label="عنوان">{(id) => <input id={id} className="input" value={s.title_fa} maxLength={100} onChange={(e) => { onChange({ ...s, title_fa: e.target.value }); }} data-testid="shift-title" />}</Field>
        <Field label="شروع (HH:MM)">{(id) => <input id={id} className="input" dir="ltr" placeholder="08:00" value={s.start_local} onChange={(e) => { onChange({ ...s, start_local: e.target.value }); }} data-testid="shift-start" />}</Field>
        <Field label="پایان (HH:MM)">{(id) => <input id={id} className="input" dir="ltr" placeholder="16:00" value={s.end_local} onChange={(e) => { onChange({ ...s, end_local: e.target.value }); }} data-testid="shift-end" />}</Field>
      </div>
      <label className="check"><input type="checkbox" checked={s.crosses_midnight} onChange={(e) => { onChange({ ...s, crosses_midnight: e.target.checked }); }} /> از نیمه‌شب می‌گذرد</label>
      {s.breaks.map((b, i) => (
        <div key={i} className="formgrid formgrid--four">
          <Field label="شروع استراحت">{(id) => <input id={id} className="input" dir="ltr" value={b.start_local} onChange={(e) => { const breaks = s.breaks.slice(); breaks[i] = { ...b, start_local: e.target.value }; onChange({ ...s, breaks }); }} data-testid="break-start" />}</Field>
          <Field label="پایان استراحت">{(id) => <input id={id} className="input" dir="ltr" value={b.end_local} onChange={(e) => { const breaks = s.breaks.slice(); breaks[i] = { ...b, end_local: e.target.value }; onChange({ ...s, breaks }); }} data-testid="break-end" />}</Field>
          <label className="check"><input type="checkbox" checked={b.counts_as_work} onChange={(e) => { const breaks = s.breaks.slice(); breaks[i] = { ...b, counts_as_work: e.target.checked }; onChange({ ...s, breaks }); }} /> جزو زمان کار</label>
          <button type="button" className="btn btn--outline btn--small" onClick={() => { onChange({ ...s, breaks: s.breaks.filter((_, j) => j !== i) }); }}>حذف استراحت</button>
        </div>
      ))}
      <div className="rowbuttons">
        <button type="button" className="btn btn--outline btn--small" onClick={() => { onChange({ ...s, breaks: [...s.breaks, { start_local: "", end_local: "", counts_as_work: false }] }); }} data-testid="break-add">افزودن استراحت</button>
        <button type="button" className="btn btn--outline btn--small" onClick={onRemove}>حذف شیفت</button>
      </div>
    </div>
  );
}

function ExceptionsEditor({ d, onChange }: { d: Draft; onChange: (e: Draft["exceptions"]) => void }) {
  const [date, setDate] = useState<string | null>(null);
  const [kind, setKind] = useState("HOLIDAY");
  const [note, setNote] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const needsShifts = kind === "SHORT_DAY" || kind === "EXTRA_DAY";
  return (
    <>
      {d.exceptions.length === 0 ? <p className="field__hint">استثنایی ثبت نشده است.</p> : (
        <ul className="ftlist" data-testid="exception-list">
          {d.exceptions.map((e, i) => (
            <li key={`${e.date}-${e.kind}`}>
              {formatJalaliDate(e.date)} · {EXC_KIND[e.kind] ?? e.kind}{e.shift_codes.length ? ` (${e.shift_codes.join("، ")})` : ""} · {e.note}
              <button type="button" className="btn btn--outline btn--small" onClick={() => { onChange(d.exceptions.filter((_, j) => j !== i)); }}>حذف</button>
            </li>
          ))}
        </ul>
      )}
      <div className="formgrid formgrid--four">
        <JalaliDateField label="تاریخ" value={date} onChange={setDate} testId="exc-date" />
        <Field label="نوع">{(id) => <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }} data-testid="exc-kind">{Object.entries(EXC_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
        <Field label="توضیح">{(id) => <input id={id} className="input" value={note} maxLength={500} onChange={(e) => { setNote(e.target.value); }} data-testid="exc-note" />}</Field>
      </div>
      {needsShifts ? (
        <div className="chips-inline">
          {d.shifts.map((s) => (
            <label key={s.shift_code} className="check"><input type="checkbox" checked={codes.includes(s.shift_code)} onChange={() => { setCodes(codes.includes(s.shift_code) ? codes.filter((c) => c !== s.shift_code) : [...codes, s.shift_code]); }} /> {s.shift_code}</label>
          ))}
        </div>
      ) : null}
      <button
        type="button"
        className="btn btn--outline btn--small"
        disabled={date === null || note.trim() === "" || (needsShifts && codes.length === 0)}
        onClick={() => {
          if (date === null) return;
          onChange([...d.exceptions.filter((e) => !(e.date === date && e.kind === kind)), { date, kind, note: note.trim(), shift_codes: needsShifts ? codes : [] }]);
          setNote("");
          setCodes([]);
        }}
        data-testid="exc-add"
      >
        افزودن استثنا
      </button>
    </>
  );
}

/** Working windows of the revision over 7 days from its start of validity (Tehran local). */
function WindowsPreview({ rev }: { rev: CalendarRevision }) {
  const from = tehranDayStartIso(rev.valid_from);
  const to = new Date(Date.parse(from) + 7 * 86_400_000).toISOString().replace(/\.\d{3}Z$/, "Z");
  const q = useQuery({
    queryKey: [...K5.calendars, "windows", rev.calendar_revision_id, rev.row_version],
    queryFn: async ({ signal }) => (await get5(`/resources/calendar-revisions/${rev.calendar_revision_id}/working-windows`, g5.windows, { from, to }, signal)).data,
  });
  return (
    <section className="windows" aria-labelledby={`win-${rev.calendar_revision_id}`} data-testid="working-windows">
      <h3 className="parttitle" id={`win-${rev.calendar_revision_id}`}>پیش‌نمایش پنجره‌های کاری — هفت روز از شروع اعتبار</h3>
      <DataView query={q} loading="در حال محاسبه پنجره‌های کاری…" errorTitle="پنجره‌های کاری دریافت نشد">
        {(w) => (
          <>
            <p className="field__hint">جمع زمان کار این بازه: <span data-testid="windows-total">{minutesText(w.working_minutes, "person")}</span>{rev.status !== "APPROVED" ? " — پیش‌نمایش؛ تا تأیید نسخه ظرفیتی نمی‌سازد." : ""}</p>
            {w.short_days.length > 0 ? <p className="notice notice--blocked">روز کوتاه بدون ساعت مشخص: {w.short_days.map((x) => formatJalaliDate(x)).join("، ")}</p> : null}
            {w.windows.length === 0 ? (
              <p className="field__hint" data-testid="windows-empty">در این بازه پنجره کاری‌ای نیست.</p>
            ) : (
              <ul className="ftlist">
                {w.windows.slice(0, 21).map((x) => (
                  <li key={`${x.start_at}-${x.shift_code}`}>{faDay(Date.parse(x.start_at))} · <bdi dir="ltr">{x.shift_code}</bdi> · {faTime(x.start_at)} تا {faTime(x.end_at)}</li>
                ))}
              </ul>
            )}
          </>
        )}
      </DataView>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ dialogs
function NewCalendarDialog({ onClose }: { onClose: () => void }) {
  const act = useAction();
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [scope, setScope] = useState("LINE");
  const ok = /^[A-Z][A-Z0-9_-]{1,31}$/.test(code) && title.trim() !== "";
  return (
    <Dialog title="تقویم جدید" onClose={onClose} testId="calendar-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act.run((key) => send5("/resources/calendars", g5.calendar, { code, title_fa: title.trim(), scope_kind: scope }, key), [K5.calendars]).then((c) => { if (c) { onClose(); navigate(`/resources/calendars/${c.data.calendar_id}`); } });
        }}
      >
        <Field label="کد (حروف بزرگ لاتین، رقم، - و _)">{(id) => <input id={id} className="input" dir="ltr" value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} required data-testid="cal-code" />}</Field>
        <Field label="عنوان">{(id) => <input id={id} className="input" value={title} maxLength={200} onChange={(e) => { setTitle(e.target.value); }} required data-testid="cal-title" />}</Field>
        <Field label="دامنه">{(id) => <select id={id} className="input" value={scope} onChange={(e) => { setScope(e.target.value); }} data-testid="cal-scope">{Object.entries(SCOPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="cal-submit">ثبت تقویم</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function NewRevisionDialog({ cal, copyFrom, onClose, onCreated }: { cal: ResourceCalendar; copyFrom: CalendarRevision | null; onClose: () => void; onCreated: (id: string) => void }) {
  const act = useAction();
  const [from, setFrom] = useState<string | null>(null);
  const [to, setTo] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [copy, setCopy] = useState(copyFrom !== null);
  const ok = from !== null && (to === null || to >= from);
  return (
    <Dialog title="نسخه جدید تقویم" onClose={onClose} testId="revision-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act
            .run((key) => send5(`/resources/calendars/${cal.calendar_id}/revisions`, g5.calRev, { copy_from_revision_id: copy && copyFrom ? copyFrom.calendar_revision_id : null, valid_from: from, valid_to: to, change_reason: reason.trim() }, key), [K5.calendars])
            .then((r) => { if (r) { onCreated(r.data.calendar_revision_id); onClose(); } });
        }}
      >
        {copyFrom ? <label className="check"><input type="checkbox" checked={copy} onChange={(e) => { setCopy(e.target.checked); }} data-testid="rev-copy" /> کپی شیفت‌ها و الگو از نسخه {toFaDigits(copyFrom.revision_no)}</label> : null}
        <div className="formgrid formgrid--two">
          <JalaliDateField label="شروع اعتبار" value={from} required onChange={setFrom} testId="newrev-from" />
          <JalaliDateField label="پایان اعتبار (اختیاری)" value={to} onChange={setTo} testId="newrev-to" />
        </div>
        <Field label="دلیل تغییر (در ممیزی)">{(id) => <input id={id} className="input" value={reason} maxLength={1000} onChange={(e) => { setReason(e.target.value); }} data-testid="newrev-reason" />}</Field>
        <ActionError error={act.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!ok || act.pending} data-testid="newrev-submit">ساخت نسخه</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

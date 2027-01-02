// Time study (sub-view of page 16, MOCK_UI_BINDING §9.4 / §9.5: no catalogue page, shared layout). Plan a study on one
// OPC operation, start / close / cancel it, record raw observations with four SEPARATE durations (person-active
// seconds per person, machine-busy, waiting, setup; TIME-02, never summed), correct an observation (a new correction
// row with a reason - the raw row never changes), flag an anomaly / request exclusion and decide it (another person;
// DEC-081: not after CLOSED), evaluate (count / median / min / max / range per duration) and draft a standard.
// DEC-011 (method sheet signed 2026-12-24): each observation carries the operator's number inside the study (never an
// identity, DEC-080); the evaluation shows the basic time (median) and the sampling verdict (3 measurements from 3
// operators); a standard is drafted with its allowance class (seated / standing / heavy or hot - the % is the approved
// policy's) and basis (measured, or an estimate «تخمین» that is never a delivery commitment); the head of engineering
// approves it against the approved policy (the signed sheet, registered here), planning publishes it, and a published
// standard is flagged for re-study with its cause (machine / tool, method, persons, part shape; never material alone).
// DEC-011 item 6 (matrix v6.4): style time groups (engineering makes, the head of engineering approves); a reused
// standard of another style of an APPROVED group is labelled «زمان استاندارد گروه».
// No operator identity is stored or shown (DEC-080); observers are platform users, picked by name when the caller may
// read a user list (see useObserverDirectory).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { orgGuards, read, type OrgTreeNode } from "../api/phase01";
import { DEC011_SHEET, g4, get4, GROUP_STANDARD_LABEL, isRuleNotApproved, K4, PERM4, read4, send4, type DurationSet, type StyleTimeGroup, type TimeEvaluation, type TimeObservation, type TimePolicy, type TimeStandard, type TimeStudy } from "../api/phase04";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { NotDecided, Panel, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { ALLOWANCE_CLASS, DURATION_LABEL, EXCLUSION, OBSERVATION_KIND, RESTUDY_CAUSE, REVISION4, SKILL_STATUS, STANDARD_BASIS, STANDARD_STATUS, STUDY_STATUS, STUDY_TYPES } from "../lib/labels04";
import { localInputToUtc, QK, useCursor, useUserOptions } from "../lib/queries";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { P3Head } from "./phase03Shared";
import { Durations, OpcOperationPicker, P4Tabs, Qty, Sid } from "./phase04Shared";
import { Pager } from "./SecurityPage";

const DEC011_TEXT = "برگه روش زمان‌سنجی امضا شده است (DEC-011): حداقل ۳ اندازه‌گیری معتبر از ۳ اپراتور مختلف؛ زمان پایه = میانه؛ بدون ضریب عملکرد اپراتور؛ فرجه روی زمان پایه: نشسته ۵٪، ایستاده ۷٪، سنگین یا گرم ۷٪. تأیید با مدیر مهندسی، انتشار با برنامه‌ریزی. «تخمین» تعهد تحویل نمی‌شود.";

export function TimeStudyPage({ studyId, planRevision, planOperation }: { studyId: string | null; planRevision: string | null; planOperation: string | null }) {
  const { can } = useAuth();
  if (!can(PERM4.studyRead)) {
    return (
      <div className="page p3page" data-testid="time-page">
        <P3Head page="زیرصفحه ۱۶ · فاز ۴" title="زمان‌سنجی عملیات" />
        <ForbiddenState />
      </div>
    );
  }
  return <TimeStudyView studyId={studyId} planRevision={planRevision} planOperation={planOperation} />;
}

function TimeStudyView({ studyId, planRevision, planOperation }: { studyId: string | null; planRevision: string | null; planOperation: string | null }) {
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [planning, setPlanning] = useState(planOperation !== null);
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K4.time, "studies", status, cursor.cursor],
    queryFn: async ({ signal }) => (await get4("/engineering/time-studies", g4.studyPage, { status: status || undefined, cursor: cursor.cursor, page_size: 25 }, signal)).data,
  });
  const selId = studyId ?? list.data?.items[0]?.time_study_id ?? null;
  return (
    <div className="page p3page p4page" data-testid="time-page">
      <P3Head
        page="زیرصفحه ۱۶ · فاز ۴"
        title="زمان‌سنجی عملیات"
        lead="مطالعه زمان روی یک عملیات OPC: مشاهده خام، اصلاحیه، ناهنجاری و ارزیابی؛ زمان نفر، ماشین، آماده‌سازی و انتظار جدا ثبت می‌شوند."
        actions={
          can(PERM4.studyManage) ? (
            <button type="button" className="btn btn--primary btn--compact" onClick={() => { setPlanning(true); }} data-testid="ts-new">
              <Icon name="plus" size={16} />
              برنامه مطالعه جدید
            </button>
          ) : null
        }
      />
      <P4Tabs active="time" />
      <div className="notice notice--info" role="note" data-testid="ts-dec011">
        <strong>{DEC011_TEXT}</strong>
      </div>
      <div className="p3grid p4split">
        <Panel title="مطالعه‌ها" titleId="ts-list-title" fid="study-list" testId="ts-list">
          <Field label="وضعیت">
            {(id) => (
              <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value); cursor.reset(); }} data-testid="ts-status-filter">
                <option value="">همه وضعیت‌ها</option>
                {Object.entries(STUDY_STATUS).map(([k, x]) => <option key={k} value={k}>{x.label}</option>)}
              </select>
            )}
          </Field>
          <DataView query={list} loading="در حال دریافت مطالعه‌ها…" errorTitle="مطالعه‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مطالعه زمانی ثبت نشده است.", hint: can(PERM4.studyManage) ? "از «برنامه مطالعه جدید» یا دکمه «زمان‌سنجی» یک عملیات OPC شروع کنید." : undefined }}>
            {(d) => (
              <>
                <ul className="p4list" data-testid="ts-rows">
                  {d.items.map((s) => (
                    <li key={s.time_study_id}>
                      <a href={`#/engineering/time-studies/${s.time_study_id}`} aria-current={s.time_study_id === selId ? "true" : undefined} className="p4list__item" data-testid="ts-row">
                        <bdi dir="ltr">{s.study_no}</bdi> · {OBSERVATION_KIND[s.observation_type] ?? s.observation_type} · <StatusChip {...toneLabel(STUDY_STATUS, s.status)} /> · {toFaDigits(s.observation_count)} مشاهده
                      </a>
                    </li>
                  ))}
                </ul>
                <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
              </>
            )}
          </DataView>
        </Panel>
        {selId ? <StudyDetail key={selId} studyId={selId} /> : <Panel title="جزئیات مطالعه" titleId="ts-detail-title" testId="ts-detail"><p className="muted">مطالعه‌ای انتخاب نشده است.</p></Panel>}
      </div>
      {can(PERM4.groupRead) ? <StyleTimeGroups /> : null}
      {planning ? <PlanStudy revision={planRevision} operation={planOperation} onClose={() => { setPlanning(false); }} /> : null}
    </div>
  );
}

// ------------------------------------------------------------------------------------------ style time groups
const GROUP_CODE_RE = /^[A-Z][A-Z0-9_-]{1,31}$/;

/** DEC-011 item 6 (matrix v6.4): groups of styles approved by the head of engineering. Inside an APPROVED group a
 * published standard of one style is reused for the same operation code of another style, when no re-study
 * cause differs (machine / tool, method, number of people, part shape; material may differ). */
function StyleTimeGroups() {
  const { can, me } = useAuth();
  const action = useAction();
  const [creating, setCreating] = useState(false);
  const [reject, setReject] = useState<StyleTimeGroup | null>(null);
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K4.time, "groups", cursor.cursor],
    queryFn: async ({ signal }) => (await get4("/engineering/style-time-groups", g4.groupPage, { cursor: cursor.cursor, page_size: 25 }, signal)).data,
  });
  const inv = [K4.time];
  const own = (g: StyleTimeGroup) => !!me && (g.created_by === me.user.user_id || g.submitted_by === me.user.user_id);
  return (
    <Panel
      title="گروه‌های زمان مدل"
      titleId="ts-groups-title"
      fid="style-time-groups"
      testId="ts-groups"
      actions={can(PERM4.groupManage) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setCreating(true); }} data-testid="ts-group-new"><Icon name="plus" size={16} />گروه جدید</button> : null}
    >
      <p className="field__hint" data-testid="ts-groups-rule">
        در گروه تأییدشده مهندسی، زمان منتشرشده یک مدل برای همان کد عملیات در مدل دیگر گروه به‌کار می‌رود؛ فقط اگر ماشین یا ابزار، روش، تعداد نفرات و شکل قطعه یکسان باشد (تفاوت جنس مانع نیست). برچسب آن «{GROUP_STANDARD_LABEL}» است.
      </p>
      <ActionError error={action.error} />
      <DataView query={list} loading="در حال دریافت گروه‌ها…" errorTitle="گروه‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "گروه زمان مدلی ثبت نشده است.", hint: can(PERM4.groupManage) ? "از «گروه جدید» دست‌کم دو مدل را انتخاب کنید." : undefined }}>
        {(d) => (
          <>
            <ul className="p4list" data-testid="ts-group-rows">
              {d.items.map((g) => (
                <li key={g.style_time_group_id} className="p4std" data-testid="ts-group-row">
                  <p>
                    <bdi dir="ltr">{g.group_code}</bdi> · {g.name_fa} · نسخه {toFaDigits(g.revision_no)} · <StatusChip {...toneLabel(REVISION4, g.status)} testId="ts-group-status" />
                  </p>
                  <p className="field__hint" data-testid="ts-group-members">
                    مدل‌ها: {g.members.map((m) => `${m.name_fa} (${toFaDigits(m.style_no)})`).join("، ")}
                  </p>
                  {g.status === "REJECTED" && g.decision_reason ? <p className="field__hint" data-testid="ts-group-reason">دلیل رد: {g.decision_reason}</p> : null}
                  <div className="actions">
                    {g.status === "SUBMITTED" && can(PERM4.groupApprove) && own(g) ? <span className="field__hint" data-testid="ts-group-own">سازنده یا ارسال‌کننده این گروه نمی‌تواند آن را تأیید کند (تفکیک وظایف).</span> : null}
                    {g.status === "DRAFT" && can(PERM4.groupManage) ? <button type="button" className="btn btn--outline btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/style-time-groups/${g.style_time_group_id}/submit`, g4.group, {}, key, g.row_version), inv)} data-testid="ts-group-submit">ارسال برای تأیید</button> : null}
                    {g.status === "SUBMITTED" && can(PERM4.groupApprove) && !own(g) ? <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/style-time-groups/${g.style_time_group_id}/approve`, g4.group, {}, key, g.row_version), inv)} data-testid="ts-group-approve">تأیید گروه</button> : null}
                    {g.status === "SUBMITTED" && can(PERM4.groupApprove) && !own(g) ? <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setReject(g); }} data-testid="ts-group-reject">رد</button> : null}
                  </div>
                </li>
              ))}
            </ul>
            <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
          </>
        )}
      </DataView>
      {creating ? <GroupDialog onClose={() => { setCreating(false); }} /> : null}
      {reject ? <ReasonDialog title="رد گروه زمان مدل" submitLabel="رد" danger action={action} onClose={() => { setReject(null); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`/engineering/style-time-groups/${reject.style_time_group_id}/reject`, g4.group, { reason }, key, reject.row_version), inv))} /> : null}
    </Panel>
  );
}

function GroupDialog({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const options = useQuery({
    queryKey: [...K4.time, "group-styles"],
    queryFn: async ({ signal }) => (await get4("/engineering/style-time-group-styles", g4.styleOptionPage, { page_size: 100 }, signal)).data,
  });
  const valid = GROUP_CODE_RE.test(code) && name.trim().length > 0 && picked.length >= 2;
  const toggle = (id: string) => { setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id])); };
  return (
    <Dialog title="گروه زمان مدل جدید" onClose={onClose} testId="ts-group-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run((key) => send4("/engineering/style-time-groups", g4.group, { group_code: code, name_fa: name.trim(), style_ids: picked, ...(reason.trim() ? { change_reason: reason.trim() } : {}) }, key), [K4.time]).then((out) => { if (out) onClose(); });
        }}
      >
        <Field label="کد گروه" hint="حروف بزرگ لاتین، رقم، «-» یا «_»؛ مثال: GRP-01">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} data-testid="ts-group-code" />}</Field>
        <Field label="نام گروه">{(id) => <input id={id} className="input" maxLength={200} value={name} onChange={(e) => { setName(e.target.value); }} data-testid="ts-group-name" />}</Field>
        <fieldset className="p4stack p4observers" data-testid="ts-group-styles">
          <legend>مدل‌های گروه (دست‌کم دو مدل)</legend>
          <DataView query={options} loading="در حال دریافت مدل‌ها…" errorTitle="مدل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "مدلی با OPC ثبت نشده است." }}>
            {(d) => (
              <>
                {d.items.map((o) => (
                  <label key={o.style_id} className="check">
                    <input type="checkbox" checked={picked.includes(o.style_id)} onChange={() => { toggle(o.style_id); }} data-testid="ts-group-style" />
                    {o.name_fa} ({toFaDigits(o.style_no)}){o.product_name_fa ? ` · ${o.product_name_fa}` : ""}
                  </label>
                ))}
                {d.page.next_cursor ? <p className="field__hint">فقط ۱۰۰ مدل تازه‌تر نشان داده شده است.</p> : null}
              </>
            )}
          </DataView>
        </fieldset>
        <Field label="دلیل تغییر (برای نسخه بعدی یک کد)">{(id) => <input id={id} className="input" maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="ts-group-reason-input" />}</Field>
        <p className="field__hint">پس از ثبت و ارسال، مدیر مهندسی (فرد دیگری) گروه را تأیید می‌کند.</p>
        <ActionError error={action.error} />
        <div className="actions">
          <button type="submit" className="btn btn--primary" disabled={!valid || action.pending} data-testid="ts-group-create">ثبت گروه</button>
          <button type="button" className="btn btn--outline" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------ detail
function StudyDetail({ studyId }: { studyId: string }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [cancel, setCancel] = useState(false);
  const [record, setRecord] = useState(false);
  const one = useQuery({
    queryKey: [...K4.time, "study", studyId],
    queryFn: ({ signal }) => get4(`/engineering/time-studies/${studyId}`, g4.study, undefined, signal),
  });
  const s: TimeStudy | null = one.data?.data ?? null;
  // REV-0454: If-Match only from the loaded study (its ETag, else its row_version) - never a guessed 0; every
  // mutating action stays disabled until it is known
  const version: number | null = one.data ? (one.data.version ?? one.data.data.row_version) : null;
  const base = `/engineering/time-studies/${studyId}`;
  const inv = [K4.time];
  const observer = !!s && !!me && (s.observer_ids.includes(me.user.user_id) || s.owner_id === me.user.user_id);
  return (
    <div className="p4stack">
      <Panel title="جزئیات مطالعه" titleId="ts-detail-title" fid="study-detail" testId="ts-detail">
        <DataView query={one} loading="در حال دریافت مطالعه…" errorTitle="مطالعه دریافت نشد">
          {() =>
            s ? (
              <>
                <dl className="p3facts p3facts--2">
                  <div className="p3facts__row"><dt>شماره</dt><dd><bdi dir="ltr" data-testid="ts-no">{s.study_no}</bdi></dd></div>
                  <div className="p3facts__row"><dt>وضعیت</dt><dd><StatusChip {...toneLabel(STUDY_STATUS, s.status)} testId="ts-status" /></dd></div>
                  <div className="p3facts__row"><dt>عملیات</dt><dd><a href={`#/engineering/opc/${s.opc_revision_id}`}>OPC <Sid id={s.opc_revision_id} /></a> · <Sid id={s.opc_operation_id} /></dd></div>
                  <div className="p3facts__row"><dt>نوع مشاهده</dt><dd>{OBSERVATION_KIND[s.observation_type] ?? s.observation_type}</dd></div>
                  <div className="p3facts__row"><dt>هدف</dt><dd>{s.purpose}</dd></div>
                  <div className="p3facts__row"><dt>روش</dt><dd>{s.method_text || "—"}</dd></div>
                  <div className="p3facts__row"><dt>پیکربندی نفر</dt><dd>{s.resource_config.persons === undefined ? "—" : toFaDigits(s.resource_config.persons)}</dd></div>
                  <div className="p3facts__row"><dt>ناظران</dt><dd>{toFaDigits(s.observer_ids.length)} نفر (فقط شناسه کاربر؛ بدون هویت اپراتور)</dd></div>
                  <div className="p3facts__row"><dt>مشاهده‌ها</dt><dd data-testid="ts-count">{toFaDigits(s.observation_count)}</dd></div>
                  <div className="p3facts__row"><dt>برنامه نمونه‌گیری</dt><dd>{s.planned_sample_note || "—"}</dd></div>
                </dl>
                <div className="actions">
                  {s.status === "STUDY_PLANNED" && can(PERM4.studyManage) ? <button type="button" className="btn btn--primary btn--compact" disabled={action.pending || version === null} onClick={() => { if (version !== null) void action.run((key) => send4(`${base}/start`, g4.study, {}, key, version), inv); }} data-testid="ts-start">شروع ثبت مشاهده</button> : null}
                  {s.status === "COLLECTING" && can(PERM4.observationRecord) && observer ? <button type="button" className="btn btn--primary btn--compact" onClick={() => { setRecord(true); }} data-testid="ts-record">ثبت مشاهده</button> : null}
                  {s.status === "COLLECTING" && can(PERM4.observationRecord) && !observer ? <span className="field__hint">فقط ناظران نام‌برده این مطالعه مشاهده ثبت می‌کنند.</span> : null}
                  {s.status === "COLLECTING" && can(PERM4.studyManage) ? <button type="button" className="btn btn--outline btn--compact" disabled={action.pending || version === null} onClick={() => { if (version !== null) void action.run((key) => send4(`${base}/close`, g4.study, {}, key, version), inv); }} data-testid="ts-close">بستن مطالعه</button> : null}
                  {(s.status === "STUDY_PLANNED" || s.status === "COLLECTING") && can(PERM4.studyManage) ? <button type="button" className="btn btn--danger-outline btn--compact" disabled={version === null} onClick={() => { setCancel(true); }} data-testid="ts-cancel">لغو</button> : null}
                </div>
                <ActionError error={action.error} />
              </>
            ) : null
          }
        </DataView>
      </Panel>
      {s ? <Observations study={s} /> : null}
      {s ? <Evaluation study={s} /> : null}
      {s ? <Standards study={s} /> : null}
      {record && s ? <ObservationDialog study={s} onClose={() => { setRecord(false); }} /> : null}
      {cancel && version !== null ? <ReasonDialog title="لغو مطالعه" submitLabel="لغو مطالعه" danger action={action} onClose={() => { setCancel(false); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`${base}/cancel`, g4.study, { reason }, key, version), inv))} /> : null}
    </div>
  );
}

// ------------------------------------------------------------------------------------- observations
function Observations({ study }: { study: TimeStudy }) {
  const { can, me } = useAuth();
  const cursor = useCursor();
  const [correct, setCorrect] = useState<TimeObservation | null>(null);
  const [flag, setFlag] = useState<TimeObservation | null>(null);
  const [decide, setDecide] = useState<{ o: TimeObservation; decision: "APPROVED" | "REJECTED" } | null>(null);
  const action = useAction();
  const list = useQuery({
    queryKey: [...K4.time, "observations", study.time_study_id, cursor.cursor],
    queryFn: async ({ signal }) => (await get4(`/engineering/time-studies/${study.time_study_id}/observations`, g4.observationPage, { cursor: cursor.cursor, page_size: 50 }, signal)).data,
  });
  const open = study.status === "COLLECTING";
  return (
    <Panel title="مشاهده‌های خام" titleId="ts-obs-title" fid="observations" testId="ts-observations">
      <p className="field__hint">مشاهده خام تغییر نمی‌کند؛ اصلاح با ردیف اصلاحیه و دلیل ثبت می‌شود. چهار زمان جدا (ثانیه) نگه داشته می‌شود و جمع زده نمی‌شود.</p>
      <ActionError error={action.error} />
      <DataView query={list} loading="در حال دریافت مشاهده‌ها…" errorTitle="مشاهده‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز مشاهده‌ای ثبت نشده است." }}>
        {(d) => (
          <>
            <TableWrap wide phoneScroll>
              <table className="p3table" data-testid="ts-obs-table">
                <caption className="sr-only">مشاهده‌های خام</caption>
                <thead>
                  <tr>
                    <th scope="col">نوع</th>
                    <th scope="col">اپراتور (شماره در مطالعه)</th>
                    <th scope="col">شروع / پایان</th>
                    <th scope="col">نفر-فعال (ثانیه، هر نفر)</th>
                    <th scope="col">ماشین (ثانیه)</th>
                    <th scope="col">انتظار (ثانیه)</th>
                    <th scope="col">آماده‌سازی (ثانیه)</th>
                    <th scope="col">ورودی / سالم / ضایعات</th>
                    <th scope="col">وضعیت تحلیل</th>
                    <th scope="col">عملیات</th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((o) => (
                    <tr key={o.time_observation_id} data-testid="ts-obs-row">
                      <td>
                        {OBSERVATION_KIND[o.observation_kind] ?? o.observation_kind}
                        {o.corrected ? <><br /><span className="p3tag p3tag--warn" data-testid="ts-obs-corrected">اصلاحیه دارد</span></> : null}
                        {o.anomaly_flag ? <><br /><span className="p3tag p3tag--warn" data-testid="ts-obs-anomaly" title={o.anomaly_reason}>ناهنجاری</span></> : null}
                      </td>
                      <td data-testid="ts-obs-operator">{o.operator_no === null ? <span className="muted">—</span> : toFaDigits(o.operator_no)}</td>
                      <td>
                        {formatJalaliDateTime(o.start_utc)}
                        <br />
                        {formatJalaliDateTime(o.end_utc)}
                        <br />
                        <small className="muted">مدت: <Qty value={o.elapsed_seconds} unit="s" /></small>
                      </td>
                      <td data-testid="ts-obs-person">{o.person_active_seconds.length ? <bdi dir="ltr">{o.person_active_seconds.join(" | ")}</bdi> : <span className="muted">بدون نفر</span>}</td>
                      <td><Qty value={o.machine_busy_seconds} /></td>
                      <td><Qty value={o.waiting_seconds} testId="ts-obs-wait" /></td>
                      <td><Qty value={o.setup_seconds} /></td>
                      <td><Qty value={o.quantity_input} /> / <Qty value={o.quantity_good} /> / <Qty value={o.quantity_scrap} /></td>
                      <td><StatusChip {...toneLabel(EXCLUSION, o.exclusion)} testId="ts-obs-exclusion" /></td>
                      <td>
                        <span className="p4rowactions">
                          {open && can(PERM4.observationRecord) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setCorrect(o); }} data-testid="ts-obs-correct">اصلاحیه</button> : null}
                          {open && can(PERM4.observationRecord) && !o.anomaly_flag ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setFlag(o); }} data-testid="ts-obs-flag">ناهنجاری</button> : null}
                          {open && o.exclusion === "REQUESTED" && can(PERM4.observationReview) && o.observer_id !== me?.user.user_id ? (
                            <>
                              <button type="button" className="btn btn--outline btn--small" onClick={() => { setDecide({ o, decision: "APPROVED" }); }} data-testid="ts-obs-exclude">حذف از تحلیل</button>
                              <button type="button" className="btn btn--outline btn--small" onClick={() => { setDecide({ o, decision: "REJECTED" }); }} data-testid="ts-obs-keep">نگه‌داشتن</button>
                            </>
                          ) : null}
                        </span>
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
      {correct ? <CorrectionDialog o={correct} onClose={() => { setCorrect(null); }} /> : null}
      {flag ? <AnomalyDialog o={flag} onClose={() => { setFlag(null); }} /> : null}
      {decide ? (
        <ReasonDialog
          title={decide.decision === "APPROVED" ? "حذف مشاهده از تحلیل" : "نگه‌داشتن مشاهده در تحلیل"}
          submitLabel="ثبت تصمیم"
          action={action}
          testId="ts-decide-dialog"
          onClose={() => { setDecide(null); }}
          onSubmit={async (reason) => !!(await action.run((key) => send4(`/engineering/time-observations/${decide.o.time_observation_id}/exclusion-decision`, g4.observation, { decision: decide.decision, reason }, key, decide.o.row_version), [K4.time]))}
        />
      ) : null}
    </Panel>
  );
}

function localNow(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

const DEC = /^[0-9]+(\.[0-9]+)?$/;
const decOrNull = (v: string): string | null => (v.trim() === "" ? null : v.trim());

function ObservationDialog({ study, onClose }: { study: TimeStudy; onClose: () => void }) {
  const action = useAction();
  const [kind, setKind] = useState<string>(study.observation_type);
  const [start, setStart] = useState(localNow());
  const [end, setEnd] = useState("");
  const [persons, setPersons] = useState("");
  const [machine, setMachine] = useState("");
  const [wait, setWait] = useState("");
  const [setup, setSetup] = useState("");
  const [qin, setQin] = useState("");
  const [qgood, setQgood] = useState("");
  const [qscrap, setQscrap] = useState("");
  const [skill, setSkill] = useState("UNKNOWN");
  const [note, setNote] = useState("");
  const [operator, setOperator] = useState("");
  const operatorBad = operator.trim() !== "" && !(/^[0-9]{1,2}$/.test(operator.trim()) && Number(operator.trim()) >= 1);
  const personList = persons.split(/[,،\s]+/).map((x) => x.trim()).filter(Boolean);
  const invalid = operatorBad || personList.some((x) => !DEC.test(x)) || [machine, wait, setup, qin, qgood, qscrap].some((x) => x.trim() !== "" && !DEC.test(x.trim()));
  const submit = () => {
    const body: Record<string, unknown> = {
      observation_kind: kind,
      start_utc: localInputToUtc(start),
      end_utc: localInputToUtc(end),
      person_active_seconds: personList,
      machine_busy_seconds: decOrNull(machine),
      waiting_seconds: decOrNull(wait),
      setup_seconds: decOrNull(setup),
      quantity_input: decOrNull(qin),
      quantity_good: decOrNull(qgood),
      quantity_scrap: decOrNull(qscrap),
      skill_status: skill,
      condition_note: note.trim(),
      operator_no: operator.trim() === "" ? null : Number(operator.trim()),
    };
    void action.run((key) => send4(`/engineering/time-studies/${study.time_study_id}/observations`, g4.observation, body, key), [K4.time]).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title={`ثبت مشاهده — ${study.study_no}`} onClose={onClose} testId="ts-obs-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <Field label="نوع مشاهده">
          {(id) => (
            <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }} data-testid="obs-kind">
              {Object.entries(OBSERVATION_KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          )}
        </Field>
        <div className="formgrid">
          <Field label="شروع">{(id) => <input id={id} className="input" type="datetime-local" step={1} value={start} onChange={(e) => { setStart(e.target.value); }} data-testid="obs-start" />}</Field>
          <Field label="پایان">{(id) => <input id={id} className="input" type="datetime-local" step={1} value={end} onChange={(e) => { setEnd(e.target.value); }} data-testid="obs-end" />}</Field>
        </div>
        <div className="actions">
          <button type="button" className="btn btn--outline btn--small" onClick={() => { setEnd(localNow()); }} data-testid="obs-end-now">پایان = اکنون</button>
        </div>
        <fieldset className="p4fieldset">
          <legend>چهار زمان جدا (ثانیه؛ خالی = نامشخص)</legend>
          <Field label="نفر-فعال هر نفر (با ویرگول جدا؛ بدون نام اپراتور)" hint="مثلاً 118, 120 برای دو نفر">{(id, h) => <input id={id} className="input" dir="ltr" aria-describedby={h} value={persons} onChange={(e) => { setPersons(e.target.value); }} data-testid="obs-person" />}</Field>
          <div className="formgrid">
            <Field label="کار ماشین">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={machine} onChange={(e) => { setMachine(e.target.value); }} data-testid="obs-machine" />}</Field>
            <Field label="انتظار">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={wait} onChange={(e) => { setWait(e.target.value); }} data-testid="obs-wait" />}</Field>
            <Field label="آماده‌سازی">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={setup} onChange={(e) => { setSetup(e.target.value); }} data-testid="obs-setup" />}</Field>
          </div>
        </fieldset>
        <div className="formgrid">
          <Field label="ورودی">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={qin} onChange={(e) => { setQin(e.target.value); }} data-testid="obs-qin" />}</Field>
          <Field label="سالم">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={qgood} onChange={(e) => { setQgood(e.target.value); }} data-testid="obs-qgood" />}</Field>
          <Field label="ضایعات">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={qscrap} onChange={(e) => { setQscrap(e.target.value); }} />}</Field>
        </div>
        <Field label="شماره اپراتور در این مطالعه" hint="۱ تا ۹۹؛ فقط برای قاعده «۳ اپراتور مختلف» (DEC-011). نام یا کد پرسنلی ثبت نمی‌شود.">{(id, h) => <input id={id} className="input" dir="ltr" inputMode="numeric" maxLength={2} aria-describedby={h} value={operator} onChange={(e) => { setOperator(e.target.value); }} data-testid="obs-operator" />}</Field>
        <Field label="وضعیت مهارت">
          {(id) => (
            <select id={id} className="input" value={skill} onChange={(e) => { setSkill(e.target.value); }}>
              {Object.entries(SKILL_STATUS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          )}
        </Field>
        <Field label="شرایط / یادداشت">{(id) => <input id={id} className="input" maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        {invalid ? <p className="field__error" role="alert">{operatorBad ? "شماره اپراتور باید عددی از ۱ تا ۹۹ باشد." : "مقدارها باید عدد اعشاری با نقطه باشند."}</p> : null}
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!start || !end || invalid || action.pending} data-testid="obs-submit">ثبت مشاهده</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** A correction is a new row with a reason; only the fields filled here are corrected. */
function CorrectionDialog({ o, onClose }: { o: TimeObservation; onClose: () => void }) {
  const action = useAction();
  const [persons, setPersons] = useState(o.person_active_seconds.join(", "));
  const [machine, setMachine] = useState(o.machine_busy_seconds ?? "");
  const [wait, setWait] = useState(o.waiting_seconds ?? "");
  const [setup, setSetup] = useState(o.setup_seconds ?? "");
  const [reason, setReason] = useState("");
  const submit = () => {
    const corrected: Record<string, unknown> = {};
    const list = persons.split(/[,،\s]+/).map((x) => x.trim()).filter(Boolean);
    if (list.join("|") !== o.person_active_seconds.join("|")) corrected.person_active_seconds = list;
    if (machine.trim() !== (o.machine_busy_seconds ?? "")) corrected.machine_busy_seconds = decOrNull(machine);
    if (wait.trim() !== (o.waiting_seconds ?? "")) corrected.waiting_seconds = decOrNull(wait);
    if (setup.trim() !== (o.setup_seconds ?? "")) corrected.setup_seconds = decOrNull(setup);
    void action.run((key) => send4(`/engineering/time-observations/${o.time_observation_id}/corrections`, g4.correction, { corrected, reason: reason.trim() }, key), [K4.time]).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title="اصلاحیه مشاهده" onClose={onClose} testId="ts-correct-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <p className="lead">مقدار خام دست نمی‌خورد؛ این اصلاحیه با دلیل کنار آن ثبت می‌شود.</p>
        <Field label="نفر-فعال هر نفر (ثانیه)">{(id) => <input id={id} className="input" dir="ltr" value={persons} onChange={(e) => { setPersons(e.target.value); }} data-testid="corr-person" />}</Field>
        <div className="formgrid">
          <Field label="کار ماشین">{(id) => <input id={id} className="input" dir="ltr" value={machine} onChange={(e) => { setMachine(e.target.value); }} />}</Field>
          <Field label="انتظار">{(id) => <input id={id} className="input" dir="ltr" value={wait} onChange={(e) => { setWait(e.target.value); }} data-testid="corr-wait" />}</Field>
          <Field label="آماده‌سازی">{(id) => <input id={id} className="input" dir="ltr" value={setup} onChange={(e) => { setSetup(e.target.value); }} />}</Field>
        </div>
        <Field label="دلیل اصلاح">{(id) => <textarea id={id} className="input" rows={2} required minLength={3} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="corr-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={reason.trim().length < 3 || action.pending} data-testid="corr-submit">ثبت اصلاحیه</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function AnomalyDialog({ o, onClose }: { o: TimeObservation; onClose: () => void }) {
  const action = useAction();
  const [reason, setReason] = useState("");
  const [exclude, setExclude] = useState(true);
  return (
    <Dialog title="علامت ناهنجاری" onClose={onClose} testId="ts-anomaly-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4(`/engineering/time-observations/${o.time_observation_id}/anomaly`, g4.observation, { reason: reason.trim(), request_exclusion: exclude }, key, o.row_version), [K4.time]).then((r) => { if (r) onClose(); }); }}>
        <Field label="دلیل ناهنجاری">{(id) => <textarea id={id} className="input" rows={2} required minLength={3} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="anomaly-reason" />}</Field>
        <label className="check">
          <input type="checkbox" checked={exclude} onChange={(e) => { setExclude(e.target.checked); }} data-testid="anomaly-exclude" /> درخواست حذف از تحلیل (تصمیم با فرد دیگر)
        </label>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={reason.trim().length < 3 || action.pending} data-testid="anomaly-submit">ثبت</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------- evaluation
function Evaluation({ study }: { study: TimeStudy }) {
  const ev = useQuery({
    queryKey: [...K4.time, "evaluation", study.time_study_id, study.row_version, study.observation_count],
    queryFn: async () => (await read4(`/engineering/time-studies/${study.time_study_id}/evaluation`, g4.evaluation)).data,
  });
  return (
    <Panel title="ارزیابی آماری" titleId="ts-eval-title" fid="evaluation" testId="ts-evaluation">
      <DataView query={ev} loading="در حال ارزیابی…" errorTitle="ارزیابی انجام نشد">
        {(d: TimeEvaluation) => (
          <>
            <p data-testid="ts-eval-counts">
              مشاهده‌ها {toFaDigits(d.observation_count)} · معتبر در تحلیل {toFaDigits(d.valid_count)} · حذف‌شده {toFaDigits(d.excluded_count)}
            </p>
            <TableWrap>
              <table className="p3table" data-testid="ts-eval-table">
                <caption className="sr-only">آمار هر زمان (دقیقه)</caption>
                <thead>
                  <tr>
                    <th scope="col">زمان</th>
                    <th scope="col">تعداد</th>
                    <th scope="col">میانه</th>
                    <th scope="col">کمینه</th>
                    <th scope="col">بیشینه</th>
                    <th scope="col">دامنه</th>
                  </tr>
                </thead>
                <tbody>
                  {(Object.keys(DURATION_LABEL) as (keyof DurationSet)[]).map((k) => {
                    const st = d.statistics[k];
                    return (
                      <tr key={k}>
                        <th scope="row">{DURATION_LABEL[k]}</th>
                        <td>{toFaDigits(st.count)}</td>
                        <td><Qty value={st.median} /></td>
                        <td><Qty value={st.min} /></td>
                        <td><Qty value={st.max} /></td>
                        <td><Qty value={st.range} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </TableWrap>
            <div data-testid="ts-sampling">
              {d.sampling_rule_met ? (
                <p><StatusChip tone="success" label="قاعده نمونه‌گیری برقرار است" /> · {toFaDigits(d.distinct_operators)} اپراتور مختلف</p>
              ) : (
                <>
                  <p><StatusChip tone="warning" label="نمونه کافی نیست" /> · حداقل ۳ اندازه‌گیری معتبر از ۳ اپراتور مختلف لازم است (DEC-011)؛ تا آن زمان فقط «تخمین» ثبت می‌شود.</p>
                  <ul data-testid="ts-sampling-shortfall">
                    {d.sampling_shortfall.map((x) => (
                      <li key={x.duration}>{DURATION_LABEL[x.duration]}: {toFaDigits(x.measurements)} اندازه‌گیری، {toFaDigits(x.operators)} اپراتور</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
            <div data-testid="ts-candidate">
              <strong>زمان پایه (میانه، بدون فرجه): </strong>
              {isRuleNotApproved(d.candidate) ? <NotDecided decision={d.candidate.decision_id} text="برگه روش مطالعه زمان امضا نشده" /> : <Durations value={d.candidate} />}
            </div>
          </>
        )}
      </DataView>
    </Panel>
  );
}

// ---------------------------------------------------------------------------------------- standards
function Standards({ study }: { study: TimeStudy }) {
  const { can } = useAuth();
  const action = useAction();
  const [draft, setDraft] = useState(false);
  const [reject, setReject] = useState<TimeStandard | null>(null);
  const [restudy, setRestudy] = useState<TimeStandard | null>(null);
  const list = useQuery({
    queryKey: [...K4.time, "standards", study.style_revision_id],
    enabled: can(PERM4.standardRead),
    queryFn: async ({ signal }) => (await get4("/engineering/time-standards", g4.standardPage, { style_revision_id: study.style_revision_id, page_size: 100 }, signal)).data,
  });
  const resolution = useQuery({
    queryKey: [...K4.time, "resolution", study.style_revision_id, study.opc_operation_id],
    enabled: can(PERM4.standardRead),
    queryFn: async ({ signal }) => (await get4("/engineering/time-standard-resolution", g4.resolution, { style_revision_id: study.style_revision_id, opc_operation_id: study.opc_operation_id }, signal)).data,
  });
  const policies = useQuery({
    queryKey: [...K4.time, "policies"],
    enabled: can(PERM4.standardRead),
    queryFn: async ({ signal }) => (await get4("/engineering/time-policies", g4.policyPage, { page_size: 25 }, signal)).data,
  });
  if (!can(PERM4.standardRead)) return null;
  const approvedPolicy = policies.data?.items.find((p) => p.status === "APPROVED") ?? null;
  const mine = (list.data?.items ?? []).filter((x) => x.opc_operation_id === study.opc_operation_id);
  return (
    <Panel
      title="استاندارد زمان این عملیات"
      titleId="ts-std-title"
      fid="standards"
      testId="ts-standards"
      actions={study.status === "CLOSED" && can(PERM4.standardManage) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDraft(true); }} data-testid="ts-std-draft">پیش‌نویس استاندارد</button> : null}
    >
      <p data-testid="ts-resolution">
        استاندارد قابل استفاده برای ظرفیت:{" "}
        {resolution.data ? (resolution.data.result === "MATCHED" ? <strong>منتشرشده{resolution.data.basis === "ESTIMATE" ? " («تخمین» — تعهد تحویل قطعی نمی‌سازد)" : ""}</strong> : <span className="p4nostd">استاندارد منتشرشده ندارد (NO_APPROVED_STANDARD)</span>) : resolution.isError ? "—" : "…"}
        {resolution.data?.result === "MATCHED" && resolution.data.reuse ? (
          <>
            {" "}
            <span className="p3tag p3tag--group" data-testid="ts-resolution-group">«{GROUP_STANDARD_LABEL}»</span>{" "}
            <span className="field__hint" data-testid="ts-resolution-group-source">
              از مدل دیگر گروه <bdi dir="ltr">{resolution.data.reuse.group_code}</bdi> (نسخه مدل منبع <Sid id={resolution.data.reuse.source_style_revision_id} />)
            </span>
          </>
        ) : null}
      </p>
      <ActionError error={action.error} />
      <DataView query={list} loading="در حال دریافت استانداردها…" errorTitle="استانداردها دریافت نشد" isEmpty={() => mine.length === 0} empty={{ title: "برای این عملیات پیش‌نویس استانداردی نیست.", hint: study.status === "CLOSED" ? undefined : "پیش‌نویس استاندارد فقط از مطالعه بسته‌شده ساخته می‌شود." }}>
        {() => (
          <ul className="p4list">
            {mine.map((x) => (
              <li key={x.time_standard_id} className="p4std" data-testid="ts-std-row">
                <p>
                  <bdi dir="ltr">{x.standard_no}</bdi> · <StatusChip {...toneLabel(STANDARD_STATUS, x.status)} testId="ts-std-status" /> · <StatusChip {...toneLabel(STANDARD_BASIS, x.basis)} testId="ts-std-basis" /> · نمونه {toFaDigits(x.sample_count)}
                  {x.allowance_class ? <> · فرجه: <span data-testid="ts-std-allowance">{ALLOWANCE_CLASS[x.allowance_class] ?? x.allowance_class}{x.allowance_fraction ? ` (${toFaDigits(pct(x.allowance_fraction))}٪)` : ""}</span></> : null}
                </p>
                {x.basis === "ESTIMATE" ? <p className="field__hint" data-testid="ts-std-estimate">«تخمین» است: ذخیره و نمایش می‌شود ولی هرگز تعهد تحویل قطعی نمی‌سازد.</p> : null}
                {x.revalidation_required ? <p className="field__hint" data-testid="ts-std-restudy"><span className="p3tag p3tag--warn">نیاز به مطالعه دوباره</span> {x.revalidation_cause ? RESTUDY_CAUSE[x.revalidation_cause] ?? x.revalidation_cause : ""} — {x.revalidation_reason}</p> : null}
                {x.status === "PUBLISHED" ? <Durations value={x.durations} compact /> : <p className="field__hint">مقدار پیش‌نویس استاندارد نیست و نمایش داده نمی‌شود تا منتشر شود.</p>}
                <div className="actions">
                  {x.status === "DRAFT" && can(PERM4.standardManage) ? <button type="button" className="btn btn--outline btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/time-standards/${x.time_standard_id}/submit`, g4.standard, {}, key, x.row_version), [K4.time])} data-testid="ts-std-submit">ارسال برای بررسی</button> : null}
                  {x.status === "UNDER_REVIEW" && can(PERM4.standardApprove) ? (
                    <button type="button" className="btn btn--primary btn--small" disabled={action.pending || approvedPolicy === null} title={approvedPolicy === null ? "برگه روش تأییدشده‌ای ثبت نشده است" : undefined} onClick={() => { if (approvedPolicy) void action.run((key) => send4(`/engineering/time-standards/${x.time_standard_id}/approve`, g4.standard, { policy_revision_id: approvedPolicy.time_policy_id }, key, x.row_version), [K4.time]); }} data-testid="ts-std-approve">تأیید استاندارد</button>
                  ) : null}
                  {x.status === "UNDER_REVIEW" && can(PERM4.standardApprove) ? <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setReject(x); }} data-testid="ts-std-reject">رد</button> : null}
                  {x.status === "APPROVED" && can(PERM4.standardPublish) ? <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/time-standards/${x.time_standard_id}/publish`, g4.standard, {}, key, x.row_version), [K4.time])} data-testid="ts-std-publish">انتشار استاندارد</button> : null}
                  {x.status === "PUBLISHED" && !x.revalidation_required && can(PERM4.standardApprove) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setRestudy(x); }} data-testid="ts-std-restudy-open">نیاز به مطالعه دوباره</button> : null}
                </div>
                {x.status === "UNDER_REVIEW" && can(PERM4.standardApprove) && approvedPolicy === null ? <p className="field__hint" data-testid="ts-std-approve-reason">تأیید استاندارد به برگه روش تأییدشده نیاز دارد.</p> : null}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      <PolicyBox policies={policies.data?.items ?? null} />
      {draft ? <StandardDraftDialog study={study} onClose={() => { setDraft(false); }} /> : null}
      {reject ? <ReasonDialog title="رد پیش‌نویس استاندارد" submitLabel="رد" danger action={action} onClose={() => { setReject(null); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`/engineering/time-standards/${reject.time_standard_id}/reject`, g4.standard, { reason }, key, reject.row_version), [K4.time]))} /> : null}
      {restudy ? <RestudyDialog s={restudy} onClose={() => { setRestudy(null); }} /> : null}
    </Panel>
  );
}

/** "0.05" -> "5" (display only; the stored fraction is the policy's text). */
function pct(fraction: string): string {
  const n = Number(fraction) * 100;
  return Number.isFinite(n) ? String(Math.round(n * 100) / 100) : fraction;
}

/** The time policy = the signed DEC-011 sheet as data: engineering registers and submits it, the approver approves
 * it (another person); the server refuses anything that is not the signed sheet. */
function PolicyBox({ policies }: { policies: TimePolicy[] | null }) {
  const { can } = useAuth();
  const action = useAction();
  const [reason, setReason] = useState("");
  if (policies === null) return null;
  const approved = policies.find((p) => p.status === "APPROVED") ?? null;
  const open = policies.find((p) => p.status === "DRAFT" || p.status === "SUBMITTED") ?? null;
  const inv = [K4.time];
  return (
    <div className="p4stack" data-testid="ts-policy">
      <p>
        <strong>برگه روش (سیاست زمان): </strong>
        {approved ? <><StatusChip {...toneLabel(REVISION4, approved.status)} testId="ts-policy-status" /> نسخه {toFaDigits(approved.revision_no)} · <bdi dir="ltr">{approved.decision_id}</bdi></> : <span className="muted" data-testid="ts-policy-none">برگه روش تأییدشده‌ای ثبت نشده است.</span>}
      </p>
      {open ? (
        <div className="actions">
          <span>نسخه {toFaDigits(open.revision_no)}: <StatusChip {...toneLabel(REVISION4, open.status)} testId="ts-policy-open-status" /></span>
          {open.status === "DRAFT" && can(PERM4.policyManage) ? <button type="button" className="btn btn--outline btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/time-policies/${open.time_policy_id}/submit`, g4.policy, {}, key, open.row_version), inv)} data-testid="ts-policy-submit">ارسال برای تأیید</button> : null}
          {open.status === "SUBMITTED" && can(PERM4.policyApprove) ? <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/time-policies/${open.time_policy_id}/approve`, g4.policy, {}, key, open.row_version), inv)} data-testid="ts-policy-approve">تأیید برگه روش</button> : null}
        </div>
      ) : !approved && can(PERM4.policyManage) ? (
        <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4("/engineering/time-policies", g4.policy, { ...DEC011_SHEET, change_reason: reason.trim() }, key), inv); }}>
          <p className="field__hint">مقادیر همان برگه امضاشده است و تغییر داده نمی‌شود؛ پس از ثبت، فرد دیگری آن را تأیید می‌کند.</p>
          <Field label="توضیح ثبت">{(id) => <input id={id} className="input" minLength={3} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="ts-policy-reason" />}</Field>
          <button type="submit" className="btn btn--outline btn--small" disabled={reason.trim().length < 3 || action.pending} data-testid="ts-policy-create">ثبت برگه روش امضاشده</button>
        </form>
      ) : null}
      <ActionError error={action.error} />
    </div>
  );
}

function RestudyDialog({ s, onClose }: { s: TimeStandard; onClose: () => void }) {
  const action = useAction();
  const [cause, setCause] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Dialog title={`نیاز به مطالعه دوباره — ${s.standard_no}`} onClose={onClose} testId="ts-restudy-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4(`/engineering/time-standards/${s.time_standard_id}/revalidation`, g4.standard, { cause, reason: reason.trim() }, key, s.row_version), [K4.time]).then((r) => { if (r) onClose(); }); }}>
        <p className="lead">تغییر ماشین یا ابزار، روش، تعداد نفر یا شکل قطعه مطالعه دوباره می‌خواهد؛ تغییر فقط مواد نمی‌خواهد (DEC-011).</p>
        <Field label="علت">
          {(id) => (
            <select id={id} className="input" required value={cause} onChange={(e) => { setCause(e.target.value); }} data-testid="restudy-cause">
              <option value="">انتخاب کنید</option>
              {Object.entries(RESTUDY_CAUSE).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          )}
        </Field>
        <Field label="شرح تغییر">{(id) => <textarea id={id} className="input" rows={2} required minLength={3} maxLength={500} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="restudy-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!cause || reason.trim().length < 3 || action.pending} data-testid="restudy-submit">ثبت</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function StandardDraftDialog({ study, onClose }: { study: TimeStudy; onClose: () => void }) {
  const action = useAction();
  const [method, setMethod] = useState(study.method_text ? "STUDY_METHOD" : "");
  const [reason, setReason] = useState("");
  const [allowance, setAllowance] = useState("");
  const [basis, setBasis] = useState<"MEASURED" | "ESTIMATE">("MEASURED");
  const body = { time_study_id: study.time_study_id, method_key: method.trim(), change_reason: reason.trim(), allowance_class: allowance, basis };
  return (
    <Dialog title="پیش‌نویس استاندارد از مطالعه" onClose={onClose} testId="ts-std-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4("/engineering/time-standards", g4.standard, body, key), [K4.time]).then((r) => { if (r) onClose(); }); }}>
        <p className="lead">زمان استاندارد = میانه نمونه مطالعه (بدون ضریب عملکرد) × (۱ + فرجه)؛ فرجه فقط روی زمان کار نفر اعمال می‌شود. تأیید با مدیر مهندسی و انتشار با برنامه‌ریزی است.</p>
        <Field label="کلید روش (لاتین)">{(id) => <input id={id} className="input" dir="ltr" maxLength={64} value={method} onChange={(e) => { setMethod(e.target.value); }} data-testid="std-method" />}</Field>
        <Field label="نوع کار (فرجه)">
          {(id) => (
            <select id={id} className="input" required value={allowance} onChange={(e) => { setAllowance(e.target.value); }} data-testid="std-allowance">
              <option value="">انتخاب کنید</option>
              {Object.entries(ALLOWANCE_CLASS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          )}
        </Field>
        <Field label="مبنا" hint="«تخمین» وقتی نمونه به ۳ اندازه‌گیری از ۳ اپراتور نرسیده است؛ هرگز تعهد تحویل قطعی نمی‌سازد.">
          {(id, h) => (
            <select id={id} className="input" aria-describedby={h} value={basis} onChange={(e) => { setBasis(e.target.value === "ESTIMATE" ? "ESTIMATE" : "MEASURED"); }} data-testid="std-basis">
              {Object.entries(STANDARD_BASIS).map(([k, x]) => <option key={k} value={k}>{x.label}</option>)}
            </select>
          )}
        </Field>
        <Field label="دلیل">{(id) => <textarea id={id} className="input" rows={2} minLength={3} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="std-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!method.trim() || !allowance || reason.trim().length < 3 || action.pending} data-testid="std-submit">ایجاد پیش‌نویس</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------ plan
function PlanStudy({ revision, operation, onClose }: { revision: string | null; operation: string | null; onClose: () => void }) {
  const { me } = useAuth();
  const action = useAction();
  const [rev, setRev] = useState(revision ?? "");
  const [op, setOp] = useState(operation ?? "");
  const [purpose, setPurpose] = useState("");
  const [type, setType] = useState<string>("REPETITIVE_UNIT");
  const [method, setMethod] = useState("");
  const [persons, setPersons] = useState("1");
  const [sample, setSample] = useState("");
  const [others, setOthers] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const directory = useObserverDirectory();
  const extra = directory.source ? picked : others.split(/[,،\s]+/).map((x) => x.trim()).filter(Boolean);
  const submit = () => {
    const observers = [...new Set([...(me ? [me.user.user_id] : []), ...extra])];
    const body: Record<string, unknown> = { opc_operation_id: op, purpose: purpose.trim(), observation_type: type, resource_config: { persons: Number(persons) }, planned_sample_note: sample.trim(), observer_ids: observers };
    if (method.trim()) body.method_text = method.trim();
    void action.run((key) => send4("/engineering/time-studies", g4.study, body, key), [K4.time]).then((r) => {
      if (r) {
        onClose();
        navigate(`/engineering/time-studies/${r.data.time_study_id}`);
      }
    });
  };
  return (
    <Dialog title="برنامه مطالعه زمان" onClose={onClose} testId="ts-plan-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <OpcOperationPicker revision={rev} onRevision={setRev} value={op} onChange={setOp} />
        <Field label="هدف مطالعه">{(id) => <input id={id} className="input" maxLength={500} required minLength={3} value={purpose} onChange={(e) => { setPurpose(e.target.value); }} data-testid="ts-purpose" />}</Field>
        <div className="formgrid">
          <Field label="نوع مشاهده">
            {(id) => (
              <select id={id} className="input" value={type} onChange={(e) => { setType(e.target.value); }} data-testid="ts-type">
                {STUDY_TYPES.map((k) => <option key={k} value={k}>{OBSERVATION_KIND[k]}</option>)}
              </select>
            )}
          </Field>
          <Field label="تعداد نفر پیکربندی">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={persons} onChange={(e) => { setPersons(e.target.value); }} />}</Field>
        </div>
        <Field label="شرح روش (اختیاری)">{(id) => <input id={id} className="input" maxLength={1000} value={method} onChange={(e) => { setMethod(e.target.value); }} />}</Field>
        <Field label="برنامه نمونه‌گیری (متن)">{(id) => <input id={id} className="input" maxLength={500} value={sample} onChange={(e) => { setSample(e.target.value); }} />}</Field>
        {directory.source ? (
          <ObserverPicker directory={directory} self={me?.user.user_id ?? null} value={picked} onChange={setPicked} />
        ) : (
          <Field label="ناظران دیگر (شناسه کاربر، با ویرگول)" hint={`شما به‌عنوان ناظر ثبت می‌شوید. ${NO_DIRECTORY}`}>{(id, h) => <input id={id} className="input" dir="ltr" aria-describedby={h} value={others} onChange={(e) => { setOthers(e.target.value); }} data-testid="ts-observers" />}</Field>
        )}
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!op || purpose.trim().length < 3 || action.pending} data-testid="ts-plan-submit">ثبت برنامه</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------ observers
const NO_DIRECTORY = "فهرست نام کاربران مجوز «مشاهده کاربران» یا «مشاهده درخت سازمانی» می‌خواهد که نقش شما ندارد؛ شناسه کاربر ناظر را مالک سامانه می‌دهد.";

interface ObserverOption {
  user_id: string;
  name: string;
}
interface ObserverDirectory {
  source: "users" | "org" | null;
  options: ObserverOption[] | undefined;
  isError: boolean;
  truncated: boolean;
}

/** Other observers by NAME (DEC-152 UAT): the names come from an existing endpoint the caller may read - the user
 * list (/admin/users, platform.identity.user.read) or, else, the holders of the org tree (/org/tree,
 * platform.org.read). No new permission: matrix v4.0 gives the planner roles (engineering officer / approver)
 * neither, so without one of them the field stays the user-id text. Line-terminal accounts (OPERATOR) and
 * inactive users are not offered (an observer is a platform person, never an operator identity: DEC-080). */
function useObserverDirectory(): ObserverDirectory {
  const { can } = useAuth();
  const viaUsers = can("platform.identity.user.read");
  const viaOrg = !viaUsers && can("platform.org.read");
  const users = useUserOptions(viaUsers);
  const tree = useQuery({
    queryKey: [...QK.org, "tree", "observers"],
    enabled: viaOrg,
    queryFn: async ({ signal }) => (await read("/org/tree", orgGuards.tree, { depth: 6 }, signal)).data,
  });
  if (viaUsers) {
    const options = users.data?.items.filter((u) => u.status === "ACTIVE" && u.account_kind === "PERSON").map((u) => ({ user_id: u.user_id, name: u.display_name || u.username }));
    return { source: "users", options, isError: users.isError, truncated: false };
  }
  if (viaOrg) {
    let truncated = false;
    let options: ObserverOption[] | undefined;
    if (tree.data) {
      const seen = new Map<string, string>();
      const walk = (n: OrgTreeNode): void => {
        if (n.truncated) truncated = true;
        n.positions.forEach((p) => { p.holders.forEach((h) => { if (!seen.has(h.user_id)) seen.set(h.user_id, h.display_name); }); });
        n.children.forEach(walk);
      };
      tree.data.roots.forEach(walk);
      options = [...seen].map(([user_id, name]) => ({ user_id, name })).sort((a, b) => a.name.localeCompare(b.name, "fa"));
    }
    return { source: "org", options, isError: tree.isError, truncated };
  }
  return { source: null, options: undefined, isError: false, truncated: false };
}

function ObserverPicker({ directory, self, value, onChange }: { directory: ObserverDirectory; self: string | null; value: string[]; onChange: (v: string[]) => void }) {
  const [term, setTerm] = useState("");
  const all = (directory.options ?? []).filter((o) => o.user_id !== self);
  const shown = all.filter((o) => !term.trim() || o.name.includes(term.trim()) || value.includes(o.user_id));
  const toggle = (id: string) => { onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]); };
  return (
    <fieldset className="pickset" data-testid="ts-observers">
      <legend className="parttitle">ناظران دیگر</legend>
      <p className="field__hint">
        شما به‌عنوان ناظر ثبت می‌شوید. {directory.source === "org" ? "فهرست از متصدیان سمت‌های درخت سازمانی است." : "فهرست کاربران فعال سامانه."}
        {directory.truncated ? " درخت سازمانی کامل بارگذاری نشده؛ ممکن است همه نام‌ها نباشند." : ""}
      </p>
      {directory.isError ? (
        <p className="field__hint" role="alert" data-testid="ts-observers-error">فهرست نام‌ها دریافت نشد؛ دوباره تلاش کنید.</p>
      ) : !directory.options ? (
        <p className="field__hint">در حال دریافت فهرست نام‌ها…</p>
      ) : all.length === 0 ? (
        <p className="field__hint" data-testid="ts-observers-empty">نام دیگری برای انتخاب نیست.</p>
      ) : (
        <>
          <Field label="جستجوی نام">{(id) => <input id={id} className="input" type="search" value={term} onChange={(e) => { setTerm(e.target.value); }} data-testid="ts-observers-search" />}</Field>
          <div className="p4observers">
            {shown.map((o) => (
              <label key={o.user_id} className="check">
                <input type="checkbox" checked={value.includes(o.user_id)} onChange={() => { toggle(o.user_id); }} /> {o.name}
              </label>
            ))}
          </div>
          <p className="field__hint" data-testid="ts-observers-count">{toFaDigits(value.length)} ناظر دیگر انتخاب شده</p>
        </>
      )}
    </fieldset>
  );
}

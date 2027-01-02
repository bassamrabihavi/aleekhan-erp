// Page 38 «مهارت‌ها، آموزش و درخواست تغییر حقوق» (PHASE_10_DISCOVERY §9). Skills, certificates and training of one
// person or of everybody; pay is in HrPay.tsx. The PHASE_10 answers name a person and a group by id; the names come from
// the workforce and OPC modules or, for HR, from the names-only reads of P10-D14 (lib/queries10.ts). No «about to expire» rule, no skill scale (P10-D6) and no shift data exist
// here: the page says so instead of guessing.
import { useState } from "react";

import { PERM4 } from "../api/phase04";
import { PERM5 } from "../api/phase05";
import { g10, K10, PERM10, send10, type Certificate, type SkillAssessment, type TrainingRecord } from "../api/phase10";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { JalaliDateField, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { useAction10 } from "../lib/action10";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { shortId } from "../lib/labels06";
import { CERTIFICATE_STATUS, faCount, offMark, OPEN10, PERIOD_STATUS, RESTRICTED, TRAINING_RESULT, UUID } from "../lib/labels10";
import { HR_MEMBERS, pickMember, pickResourceClass, SKILL_GROUPS } from "../lib/pickers10";
import { usePayRequests } from "../lib/payRequests";
import { liveRow, useAll10, useClassNames, useMemberNames, useMemberSkills } from "../lib/queries10";
import { LabourRun } from "./HrLabourRun";
import { NewPayRequest, NewPayRequestButton, PayBox, PayRequests } from "./HrPay";
import { Section } from "./phase05Shared";
import { ActionError10, DecideCell, DecisionDialog, DeniedPage, FormButtons, P10Tabs, RefField, TextDialog } from "./phase10Shared";

const PAGE = "منابع انسانی · صفحه ۳۸";
const TITLE = "مهارت‌ها، آموزش و درخواست تغییر حقوق";

export function HrSkillsPage() {
  const { canAny } = useAuth();
  if (!canAny([PERM10.skillRead, PERM10.payRead, PERM10.payRequestRead, PERM10.labourRun])) return <DeniedPage page={PAGE} title={TITLE} text="دسترسی به مهارت و آموزش کارکنان برای نقش شما تعریف نشده است." testId="page-hr-skills" />;
  return (
    <div className="page p5page p5fit p10fit p10fit--p38" data-testid="page-hr-skills">
      <Workspace />
    </div>
  );
}

type Dlg =
  | { kind: "assess" | "certificate" | "training" | "pay" }
  | { kind: "decide"; row: SkillAssessment }
  | { kind: "revoke"; row: Certificate }
  | { kind: "complete"; row: TrainingRecord }
  | null;

function Workspace() {
  const { can, me } = useAuth();
  const may = can(PERM10.skillRead);
  const manage = can(PERM10.skillManage);
  const approve = can(PERM10.skillApprove);
  const skills = useAll10([...K10.hr, "skills"], "/hr/skill-assessments", g10.assessmentPage, {}, may);
  const certs = useAll10([...K10.hr, "certs"], "/hr/certificates", g10.certificatePage, {}, may);
  const trainings = useAll10([...K10.hr, "training"], "/hr/training-records", g10.trainingPage, {}, may);
  const members = useMemberNames();
  const classes = useClassNames();
  const pay = usePayRequests();
  const [member, setMember] = useState("");
  const [typing, setTyping] = useState(false);
  const [typed, setTyped] = useState("");
  const [dlg, setDlg] = useState<Dlg>(null);
  const names = new Map(members.list.map((m) => [m.id, m.name + offMark(m.active)]));
  const label = (id: string): string | null => names.get(id) ?? null;
  const activity = (id: string): boolean | null => members.list.find((m) => m.id === id)?.active ?? null;
  const ids = [...new Set([...members.list.map((m) => m.id), ...(skills.data?.items ?? []).map((x) => x.member_id), ...(certs.data?.items ?? []).map((x) => x.member_id), ...(trainings.data?.items ?? []).map((x) => x.member_id)])];
  const known = ids.map((id) => ({ id, label: label(id) ?? `فرد ${shortId(id)}` })).sort((a, b) => a.label.localeCompare(b.label, "fa"));
  const memberId = typing ? (UUID.test(typed) ? typed : null) : member || null;
  const ofMember = <T extends { member_id: string }>(rows: readonly T[] | undefined): T[] => (rows ?? []).filter((r) => (typing && !memberId ? false : !memberId || r.member_id === memberId));
  const memberSkills = useMemberSkills(memberId);
  // skill entry -> its group and person: from the names of HR for everybody, else from the skills of the chosen person
  const held = [
    ...members.list.flatMap((m) => (m.skills ?? []).map((s) => ({ ...s, member_id: m.id }))),
    ...memberSkills.filter((s) => s.status === "APPROVED"),
  ];
  const validity = new Map([...memberSkills, ...held].map((s) => [s.skill_validity_id, s]));
  const skillName = (id: string) => {
    const v = validity.get(id);
    const n = v ? classes.get(v.resource_class_id) : undefined;
    return n ?? <>مهارت <code dir="ltr" title={id}>{shortId(id)}</code></>;
  };
  const className = (id: string) => classes.get(id) ?? <code dir="ltr" title={id}>{shortId(id)}</code>;
  const who = (id: string) => label(id) ?? <code dir="ltr" title={id}>{shortId(id)}</code>;
  const rows = ofMember(skills.data?.items).sort((a, b) => b.assessed_on.localeCompare(a.assessed_on));
  const expired = certs.data?.items.filter((c) => c.status === "EXPIRED").length;
  const openPay = pay.rows?.filter((r) => ["DRAFT", "PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"].includes(r.stage)).length;
  const active = members.list.filter((m) => m.active).length;
  const close = () => { setDlg(null); };
  return (
    <>
      <PageHead
        page={PAGE}
        title={TITLE}
        lead="مهارت، گواهی و آموزش هر فرد؛ حقوق فقط با مجوز، هدف مشاهده و ثبت."
        actions={
          <>
            <PageInfoButtons
              help={<p>فرد را انتخاب کنید تا مهارت، گواهی و آموزش او را ببینید. سطح مهارت پیشنهاد و با نفر دوم تأیید می‌شود. زمان‌بندی از اعتبار مهارت استفاده می‌کند، نه از شماره سطح. مبلغ حقوق در هیچ فهرستی نیست؛ دیدن آن هدف و کد دومرحله‌ای می‌خواهد، ثبت می‌شود و پس از چند ثانیه پنهان می‌شود. درخواست تغییر حقوق را به ترتیب مدیر تولید، مدیر منابع انسانی و مالک تأیید می‌کنند؛ هر نفر فقط یک مرحله و هیچ‌کس درباره خودش. درباره حقوق خود یک تصمیم‌گیرنده، جانشین تعیین‌شده او تصمیم می‌گیرد. تغییر تأییدشده را تا روز پیش از شروع می‌توان با دلیل و تأیید مالک لغو کرد؛ تا لغو تأیید نشود، تغییر سر تاریخ خود اجرا می‌شود.</p>}
              owner="منابع انسانی"
              sources={[{ label: "مهارت", detail: "ارزیابی ثبت‌شده و تأیید نفر دوم" }, { label: "نام فرد", detail: "فهرست نیروی برنامه‌ریزی، فقط برای دیدن؛ جایی که نام خوانده نشود، شناسه کوتاه می‌آید. نام فرد در درخواست حقوق همراه خود درخواست می‌آید" }, { label: "حقوق", detail: "پرونده رمزگذاری‌شده؛ فقط منابع انسانی مجاز و مالک؛ مدیر تولید و جانشین‌ها فقط مبلغ درخواستی را که منتظر تصمیم آن‌هاست" }]}
            />
            <NewPayRequestButton onOpen={() => { setDlg({ kind: "pay" }); }} />
          </>
        }
      />
      <P10Tabs group="hr" current="skills" />
      <ul className="kpis" data-fid="kpis" aria-label="خلاصه منابع انسانی">
        <Kpi label="کارکنان فعال" value={members.query.isSuccess ? toFaDigits(active) : members.query.isFetching ? "…" : "—"} note={members.query.isSuccess ? "فهرست نیروی برنامه‌ریزی" : members.query.isFetching ? "در حال دریافت فهرست نیرو" : members.query.isError ? "فهرست نیرو دریافت نشد" : "فهرست نیرو برای شما باز نیست"} testId="kpi-active" />
        <Kpi label="مهارت‌های ارزیابی‌شده" value={may ? faCount(skills.data?.items.filter((s) => s.status === "APPROVED").length, skills.isLoading) : "—"} note={may ? "سطح تأییدشده" : RESTRICTED} testId="kpi-skills" />
        <Kpi label="گواهی رو به انقضا" value={may && certs.data ? `${toFaDigits(expired ?? 0)} منقضی` : may && certs.isLoading ? "…" : "—"} note="مهلت هشدار تعریف نشده" {...(expired ? { tone: "critical" as const } : {})} testId="kpi-certs" />
        <Kpi label="درخواست افزایش حقوق" value={can(PERM10.payRequestRead) ? faCount(openPay) : "—"} note={!can(PERM10.payRequestRead) ? RESTRICTED : pay.rows ? "باز؛ بدون مبلغ" : "با «نمایش فهرست» خوانده می‌شود"} testId="kpi-pay" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Section fid="skill-file" title="پرونده مهارت و صلاحیت فرد" titleId="p38-file" testId="skill-file" extra={manage ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDlg({ kind: "assess" }); }} data-testid="skill-new">پیشنهاد سطح مهارت</button> : undefined}>
          <div className="formgrid">
            <Field label="انتخاب کارمند">
              {(id) => (
                <select id={id} className="input" value={typing ? "typed" : member} disabled={!may} onChange={(e) => { setTyping(e.target.value === "typed"); if (e.target.value !== "typed") setMember(e.target.value); }} data-testid="member-select">
                  <option value="">همه افراد</option>
                  {known.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
                  <option value="typed">با شناسه…</option>
                </select>
              )}
            </Field>
            <Field label="شیفت">{(id) => <select id={id} className="input" disabled title="شیفت افراد در داده این صفحه نیست."><option>در این صفحه داده ندارد</option></select>}</Field>
            {typing ? <Field label="شناسه فرد">{(id) => <input id={id} className="input" dir="ltr" autoComplete="off" value={typed} aria-invalid={typed !== "" && !UUID.test(typed)} onChange={(e) => { setTyped(e.target.value.trim()); }} data-testid="member-id" />}</Field> : null}
          </div>
          {may && members.query.isError ? <p className="p10hint" data-testid="members-closed">نام افراد دریافت نشد؛ شناسه کوتاه نشان داده می‌شود.</p> : null}
          <h3 className="p10part">مهارت‌های ثبت‌شده</h3>
          {may ? (
            <DataView query={skills} loading="در حال دریافت مهارت‌ها…" errorTitle="مهارت‌ها دریافت نشد">
              {() => (
                <TableWrap>
                  <table className="table table--plain" data-testid="skills-table">
                    <thead><tr><th scope="col">مهارت</th><th scope="col">سطح (۱ تا ۵)</th><th scope="col">اعتبار</th><th scope="col">تاریخ بازبینی</th><th scope="col">وضعیت</th><th scope="col">اقدام</th></tr></thead>
                    <tbody>
                      {rows.length === 0 ? <tr><td colSpan={6} className="table__empty"><span className="p10vis">{skills.data?.items.length === 0 ? `هنوز سطح مهارتی ثبت نشده است؛ مقیاس سطح منتظر تصمیم است (${OPEN10.skillLevels.id}).` : "برای این فرد سطحی ثبت نشده است."}</span></td></tr> : null}
                      {rows.map((s) => (
                        <tr key={s.id} data-testid="skill-row">
                          <td>{skillName(s.skill_validity_id)}{memberId ? null : <small className="cell-sub">{who(s.member_id)}</small>}</td>
                          <td><span className="chip chip--info chip--inline">{toFaDigits(s.level)}</span></td>
                          <td>{s.schedulable ? <StatusChip tone="success" label="معتبر برای زمان‌بندی" /> : <StatusChip tone="warning" label="در زمان‌بندی به کار نمی‌رود" />}</td>
                          <td>{s.review_due ? <>{formatJalaliDate(s.review_due)}{s.review_due < todayTehranIso() ? <span className="chip chip--danger chip--inline">گذشته</span> : null}</> : "تعیین نشده"}</td>
                          <td><StatusChip {...toneLabel(PERIOD_STATUS, s.status)} testId="skill-status" /></td>
                          <td><DecideCell open={s.status === "PROPOSED"} may={approve} own={s.proposed_by === me?.user.user_id} who="مدیر منابع انسانی" by={s.decided_by} onDecide={() => { setDlg({ kind: "decide", row: s }); }} testId="skill-decide" /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          ) : <TableWrap><table className="table table--plain" data-testid="skills-table"><thead><tr><th scope="col">مهارت</th><th scope="col">سطح (۱ تا ۵)</th><th scope="col">اعتبار</th><th scope="col">تاریخ بازبینی</th></tr></thead><tbody><tr><td colSpan={4} className="table__empty"><span className="p10vis">{RESTRICTED}</span></td></tr></tbody></table></TableWrap>}
          {!may ? <p className="p10hint" role="status" data-testid="skills-restricted">مهارت و آموزش برای نقش شما باز نیست (hr.skill.read).</p> : null}
          <p className="ruleline ruleline--warning ruleline--tight">زمان‌بندی فقط از مهارت و گواهی معتبر استفاده می‌کند؛ شماره سطح به‌تنهایی برای عملیات حساس کافی نیست.</p>
        </Section>
        <Section fid="pay-effect" title="عملکرد، آموزش و تأثیر بر حقوق" titleId="p38-pay" testId="pay-effect">
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>خلاصه عملکرد ۳/۶/۱۲ ماه</strong><p>داده آن با فاز ۷ می‌آید؛ اکنون خلاصه‌ای نیست.</p></li>
            <li className="bullet"><strong>مقایسه منصفانه</strong><p>پیچیدگی OPC و توقف باید لحاظ شود؛ مقایسه‌ای نیست.</p></li>
            <li className="bullet"><strong>تصمیم انسانی</strong><p>سامانه تغییر حقوق را پیشنهاد یا خودکار اجرا نمی‌کند.</p></li>
          </ul>
          <PayBox memberId={memberId} memberLabel={memberId ? label(memberId) : null} />
        </Section>
      </div>
      <PayRequests state={pay} memberLabel={label} activity={activity} />
      {can(PERM10.labourRun) ? <LabourRun known={[...new Set((certs.data?.items ?? []).map((c) => c.resource_class_id))].map((id) => ({ id, label: classes.get(id) ?? `گروه ${shortId(id)}` }))} className={className} memberLabel={who} /> : null}
      {may ? (
        <div className="grid-half">
          <Section title="گواهی‌ها" titleId="p38-certs" testId="certificates" extra={manage ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDlg({ kind: "certificate" }); }} data-testid="cert-new">ثبت گواهی</button> : undefined}>
            <DataView query={certs} loading="در حال دریافت گواهی‌ها…" errorTitle="گواهی‌ها دریافت نشد" isEmpty={(d) => ofMember(d.items).length === 0} empty={{ title: "گواهی‌ای ثبت نشده است." }}>
              {(d) => (
                <TableWrap>
                  <table className="table table--plain" data-testid="cert-table">
                    <thead><tr><th scope="col">گواهی</th><th scope="col">فرد</th><th scope="col">گروه</th><th scope="col">صدور / پایان اعتبار</th><th scope="col">وضعیت</th><th scope="col">اقدام</th></tr></thead>
                    <tbody>{ofMember(d.items).map((c) => (
                      <tr key={c.id} data-testid="cert-row"><td>{c.title}</td><td>{who(c.member_id)}</td><td>{className(c.resource_class_id)}</td><td>{formatJalaliDate(c.issued_on)} — {c.valid_until ? formatJalaliDate(c.valid_until) : "بدون پایان"}</td><td><StatusChip {...toneLabel(CERTIFICATE_STATUS, c.status)} testId="cert-status" /></td>
                        <td>{c.status === "VALID" && approve ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ kind: "revoke", row: c }); }} data-testid="cert-revoke">ابطال (MFA)</button> : "—"}</td></tr>
                    ))}</tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          </Section>
          <Section title="آموزش" titleId="p38-training" testId="training" extra={manage ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDlg({ kind: "training" }); }} data-testid="training-new">ثبت آموزش</button> : undefined}>
            <DataView query={trainings} loading="در حال دریافت آموزش‌ها…" errorTitle="آموزش‌ها دریافت نشد" isEmpty={(d) => ofMember(d.items).length === 0} empty={{ title: "آموزشی ثبت نشده است." }}>
              {(d) => (
                <TableWrap>
                  <table className="table table--plain" data-testid="training-table">
                    <thead><tr><th scope="col">آموزش</th><th scope="col">فرد</th><th scope="col">شروع / پایان</th><th scope="col">نتیجه</th><th scope="col">اقدام</th></tr></thead>
                    <tbody>{ofMember(d.items).map((t) => (
                      <tr key={t.id} data-testid="training-row"><td>{t.title}</td><td>{who(t.member_id)}</td><td>{formatJalaliDate(t.started_on)} — {t.ended_on ? formatJalaliDate(t.ended_on) : "در جریان"}</td><td><StatusChip {...toneLabel(TRAINING_RESULT, t.result)} testId="training-result" /></td>
                        <td>{t.result === "IN_PROGRESS" && manage ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setDlg({ kind: "complete", row: t }); }} data-testid="training-complete">ثبت نتیجه</button> : "—"}</td></tr>
                    ))}</tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
          </Section>
        </div>
      ) : null}
      {dlg?.kind === "pay" ? <NewPayRequest memberId={memberId} known={known} onClose={close} onCreated={() => void pay.load()} /> : null}
      {dlg?.kind === "assess" ? <AssessDialog known={[...new Map((skills.data?.items ?? []).filter((s) => !memberId || s.member_id === memberId).map((s) => [s.skill_validity_id, { id: s.skill_validity_id, label: `مهارت ${shortId(s.skill_validity_id)} · ${label(s.member_id) ?? shortId(s.member_id)}` }])).values()]} fromMember={held.filter((s) => !memberId || s.member_id === memberId).map((s) => ({ id: s.skill_validity_id, label: `${label(s.member_id) ?? shortId(s.member_id)} — ${classes.get(s.resource_class_id) ?? shortId(s.resource_class_id)}` })).sort((a, b) => a.label.localeCompare(b.label, "fa"))} onClose={close} /> : null}
      {dlg?.kind === "certificate" ? <CertificateDialog memberId={memberId} known={known} onClose={close} /> : null}
      {dlg?.kind === "training" ? <TrainingDialog memberId={memberId} known={known} onClose={close} /> : null}
      {dlg?.kind === "complete" ? <CompleteDialog row={liveRow(trainings.data?.items, dlg.row)} onClose={close} /> : null}
      {dlg?.kind === "decide" ? <DecisionDialog title="تصمیم سطح مهارت" summary={<p>سطح {toFaDigits(dlg.row.level)} · ارزیابی {formatJalaliDate(dlg.row.assessed_on)}</p>} send={(body, key) => send10(`/hr/skill-assessments/${dlg.row.id}/decide`, g10.assessment, body, key, liveRow(skills.data?.items, dlg.row).row_version)} invalidate={[K10.hr]} onClose={close} /> : null}
      {dlg?.kind === "revoke" ? <TextDialog title={`ابطال گواهی ${dlg.row.title}`} label="دلیل ابطال (در سابقه گواهی می‌ماند)" submit="ابطال گواهی" danger send={(reason, key) => send10(`/hr/certificates/${dlg.row.id}/revoke`, g10.certificate, { reason }, key, liveRow(certs.data?.items, dlg.row).row_version)} invalidate={[K10.hr]} onClose={close} testId="cert-revoke-dialog" /> : null}
    </>
  );
}

function AssessDialog({ known, fromMember, onClose }: { known: { id: string; label: string }[]; fromMember: { id: string; label: string }[]; onClose: () => void }) {
  const action = useAction10();
  const [skill, setSkill] = useState("");
  const [level, setLevel] = useState("");
  const [on, setOn] = useState<string | null>(() => todayTehranIso());
  const [due, setDue] = useState<string | null>(null);
  const options = [...fromMember, ...known.filter((k) => !fromMember.some((o) => o.id === k.id))];
  const body = UUID.test(skill) && level && on ? { skill_validity_id: skill, level: Number(level), assessed_on: on, ...(due ? { review_due: due } : {}) } : null;
  return (
    <Dialog title="پیشنهاد سطح مهارت" onClose={onClose} testId="skill-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10("/hr/skill-assessments", g10.assessment, body, key), [K10.hr], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <p className="gatenote" data-testid="skill-gate">مقیاس سطح مهارت هنوز تصویب نشده است ({OPEN10.skillLevels.id})؛ سرور ثبت سطح را تا تصمیم کارفرما رد می‌کند.</p>
        {options.length > 0 ? <Field label="مهارت ثبت‌شده فرد">{(id) => <select id={id} className="input" value={options.some((o) => o.id === skill) ? skill : ""} onChange={(e) => { setSkill(e.target.value); }} data-testid="skill-known"><option value="">— انتخاب یا وارد کردن شناسه —</option>{options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}</select>}</Field> : null}
        <Field label={options.length > 0 ? "یا شناسه مهارت ثبت‌شده" : "شناسه مهارت ثبت‌شده"} hint="مهارت هر فرد را برنامه‌ریزی ثبت و تأیید می‌کند؛ فقط مهارتی که آنجا ثبت شده است سطح می‌گیرد.">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" autoComplete="off" value={skill} aria-invalid={skill !== "" && !UUID.test(skill)} onChange={(e) => { setSkill(e.target.value.trim()); }} data-testid="skill-id" />}</Field>
        <Field label="سطح">{(id) => <select id={id} className="input" value={level} onChange={(e) => { setLevel(e.target.value); }} data-testid="skill-level"><option value="">— انتخاب —</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={String(n)}>{toFaDigits(n)}</option>)}</select>}</Field>
        <JalaliDateField label="تاریخ ارزیابی" required value={on} onChange={setOn} testId="skill-on" />
        <JalaliDateField label="تاریخ بازبینی (اختیاری)" value={due} onChange={setDue} testId="skill-due" />
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت پیشنهاد" disabled={!body} onClose={onClose} testId="skill-submit" />
      </form>
    </Dialog>
  );
}

function CertificateDialog({ memberId, known, onClose }: { memberId: string | null; known: { id: string; label: string }[]; onClose: () => void }) {
  const action = useAction10();
  const [member, setMember] = useState(memberId ?? "");
  const [cls, setCls] = useState("");
  const [title, setTitle] = useState("");
  const [on, setOn] = useState<string | null>(null);
  const [until, setUntil] = useState<string | null>(null);
  const body = UUID.test(member) && UUID.test(cls) && title.trim() && on ? { member_id: member, resource_class_id: cls, title: title.trim(), issued_on: on, ...(until ? { valid_until: until } : {}) } : null;
  return (
    <Dialog title="ثبت گواهی" onClose={onClose} testId="cert-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10("/hr/certificates", g10.certificate, body, key), [K10.hr], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <RefField label="کارمند" noun="فرد" testId="cert-member" value={member} onChange={setMember} permission={PERM5.workforceRead} queryKey={[...K10.ref, "member"]} fetchPage={pickMember} searchable={false} or={[HR_MEMBERS]} known={known} />
        <RefField label="گروه مهارت یا ماشین" noun="گروه منبع" testId="cert-class" value={cls} onChange={setCls} permission={PERM4.opcRead} queryKey={[...K10.ref, "classes", "all"]} fetchPage={pickResourceClass()} searchable={false} or={SKILL_GROUPS} unnamed="گروه ماشین" />
        <Field label="عنوان گواهی">{(id) => <input id={id} className="input" maxLength={128} value={title} onChange={(e) => { setTitle(e.target.value); }} data-testid="cert-title" />}</Field>
        <JalaliDateField label="تاریخ صدور" required value={on} onChange={setOn} testId="cert-on" />
        <JalaliDateField label="پایان اعتبار (اختیاری)" value={until} onChange={setUntil} testId="cert-until" />
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت گواهی" disabled={!body} onClose={onClose} testId="cert-submit" />
      </form>
    </Dialog>
  );
}

function TrainingDialog({ memberId, known, onClose }: { memberId: string | null; known: { id: string; label: string }[]; onClose: () => void }) {
  const action = useAction10();
  const [member, setMember] = useState(memberId ?? "");
  const [title, setTitle] = useState("");
  const [on, setOn] = useState<string | null>(() => todayTehranIso());
  const body = UUID.test(member) && title.trim() && on ? { member_id: member, title: title.trim(), started_on: on, result: "IN_PROGRESS" } : null;
  return (
    <Dialog title="ثبت آموزش" onClose={onClose} testId="training-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10("/hr/training-records", g10.training, body, key), [K10.hr], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <RefField label="کارمند" noun="فرد" testId="training-member" value={member} onChange={setMember} permission={PERM5.workforceRead} queryKey={[...K10.ref, "member"]} fetchPage={pickMember} searchable={false} or={[HR_MEMBERS]} known={known} />
        <Field label="عنوان آموزش">{(id) => <input id={id} className="input" maxLength={128} value={title} onChange={(e) => { setTitle(e.target.value); }} data-testid="training-title" />}</Field>
        <JalaliDateField label="شروع" required value={on} onChange={setOn} testId="training-on" />
        <p className="p10hint">آموزش «در جریان» ثبت می‌شود؛ نتیجه را پس از پایان ثبت کنید.</p>
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت آموزش" disabled={!body} onClose={onClose} testId="training-submit" />
      </form>
    </Dialog>
  );
}

function CompleteDialog({ row, onClose }: { row: TrainingRecord; onClose: () => void }) {
  const action = useAction10();
  const [result, setResult] = useState("");
  const [on, setOn] = useState<string | null>(() => todayTehranIso());
  const body = result && on ? { result, ended_on: on } : null;
  return (
    <Dialog title={`نتیجه آموزش ${row.title}`} onClose={onClose} testId="training-complete-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (body) void action.run((key) => send10(`/hr/training-records/${row.id}/complete`, g10.training, body, key, row.row_version), [K10.hr], JSON.stringify(body)).then((r) => { if (r) onClose(); }); }}>
        <Field label="نتیجه">{(id) => <select id={id} className="input" value={result} onChange={(e) => { setResult(e.target.value); }} data-testid="training-result-select"><option value="">— انتخاب —</option><option value="PASSED">گذرانده</option><option value="NOT_PASSED">نگذرانده</option></select>}</Field>
        <JalaliDateField label="پایان" required value={on} onChange={setOn} testId="training-ended" />
        <ActionError10 error={action.error} />
        <FormButtons action={action} label="ثبت نتیجه" disabled={!body} onClose={onClose} testId="training-complete-submit" />
      </form>
    </Dialog>
  );
}

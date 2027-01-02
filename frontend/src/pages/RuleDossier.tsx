// Page 47, dossier of one rule (11.5; route /rules/{rule_id}): its revisions, the content of the chosen one, what it was
// tested with (golden cases, read back from the server), the difference to the revision in force, the simulated effect and
// the path DRAFT -> review -> approval -> publication -> rollback. A rule of another module is shown read-only (DEC-133).
// An author never approves or publishes (DEC-111): his buttons are disabled with the reason and the server refuses too.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { g11, get11, K11, PERM11, send11, type GoldenCaseResult, type Rule, type RuleRevision, type RuleSimulation } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { ReasonDialog, ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { changedPart, changedValue, sideDir, MODULE_FA, MODULE_PAGE, REVISION11, RULE_GROUP, SCOPE_LEVEL, SIM_DOMAIN, SIM_STATE, SIM_UNAVAILABLE, VALUE_TYPE } from "../lib/labels11";
import { useGoldenCases, useLastSimulation, useOlderRevisions, useRevisions } from "../lib/queries11";
import { expressionText } from "../lib/ruleExpression";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";
import { Action11, OlderRows, RESTORED_OWN, RestoreNote, ScopeOrderNote, Who } from "./phase11Shared";
import { GoldenCaseDialog, RevisionDialog } from "./RuleEditor";

const POLL_MS = 5000;

export function RuleDossier({ rule }: { rule: Rule }) {
  const head = useRef<HTMLDivElement>(null);
  useEffect(() => {
    head.current?.focus();
    head.current?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <div ref={head} tabIndex={-1} className="dossier11" data-testid="rule-dossier">
      <Section title={`پرونده قانون: ${rule.label_fa}`} titleId="p47-dossier" extra={<a href="#/rules" className="linkbtn">بستن پرونده</a>}>
        <dl className="meta meta--rows">
          <div><dt>کلید فنی</dt><dd><bdi dir="ltr">{rule.rule_key}</bdi></dd></div>
          <div><dt>خانواده</dt><dd>{RULE_GROUP[rule.group]}</dd></div>
          <div><dt>تصمیم پشتیبان</dt><dd><bdi dir="ltr">{rule.decision_id ?? "—"}</bdi></dd></div>
        </dl>
        {rule.origin === "MODULE" ? <ModuleRule rule={rule} /> : <Revisions rule={rule} />}
      </Section>
    </div>
  );
}

function ModuleRule({ rule }: { rule: Rule }) {
  const page = MODULE_PAGE[rule.rule_key];
  return (
    <div data-testid="module-rule">
      <p className="ruleline">
        این قاعده متعلق به ماژول «{MODULE_FA[rule.owner_module] ?? rule.owner_module}» است. نسخه، آزمون و تأیید آن فقط همان‌جا انجام می‌شود و این صفحه آن را تغییر نمی‌دهد (DEC-133).
      </p>
      {page ? <a className="btn btn--outline btn--compact" href={page}>رفتن به صفحه مالک</a> : <p className="field__hint">این ماژول هنوز صفحه وب برای این قاعده ندارد.</p>}
    </div>
  );
}

function Revisions({ rule }: { rule: Rule }) {
  const q = useRevisions(rule.rule_id);
  const [picked, setPicked] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const older = useOlderRevisions(rule.rule_id, q.data);
  const rows = [...(q.data?.items ?? []), ...older.rows];
  const rev = rows.find((r) => r.revision_id === picked) ?? rows[0];
  return (
    <>
      <div className="actions6">
        <Action11 label="نسخه تازه" perm={PERM11.ruleDraft} onClick={() => { setCreating(true); }} testId="revision-new" />
      </div>
      <DataView query={q} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌های قانون دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این قانون هنوز نسخه‌ای ندارد؛ تا انتشار نسخه، هیچ مقداری به‌کار نمی‌رود." }}>
        {() => (
          <TableWrap>
            <table className="table table--plain" data-testid="revisions-table">
              <caption className="sr-only">نسخه‌های قانون</caption>
              <thead><tr><th scope="col">نسخه</th><th scope="col">وضعیت</th><th scope="col">فرمول</th><th scope="col">دامنه</th><th scope="col">تاریخ اثر</th><th scope="col">آزمون</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.revision_id} aria-selected={r === rev} data-testid={`revision-${String(r.revision_no)}`}>
                    <td><button type="button" className="linkbtn" aria-pressed={r === rev} onClick={() => { setPicked(r.revision_id); }}>نسخه {toFaDigits(r.revision_no)}</button></td>
                    <td><StatusChip {...toneLabel(REVISION11, r.status)} />{r.revision_id === rule.current_revision_id ? " جاری" : ""}</td>
                    <td><bdi dir="ltr" className="cell-clip">{expressionText(r.expression)}</bdi></td>
                    <td>{SCOPE_LEVEL[r.scope.level]}</td>
                    <td>{formatJalaliDateTime(r.effective_from)}</td>
                    <td>{r.golden_case_count === 0 ? "ندارد" : r.golden_passed ? "همه درست" : <span className="chip chip--danger chip--inline">رد شده</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <OlderRows shown={rows.length} older={older} />
      {rev ? <RevisionDetail key={rev.revision_id} rule={rule} rev={rev} rows={rows} /> : null}
      {creating ? <RevisionDialog rules={[rule]} ruleId={rule.rule_id} edit={null} onClose={() => { setCreating(false); }} onDone={() => { setCreating(false); setPicked(null); }} /> : null}
    </>
  );
}

type Decision = "approve" | "reject" | "publish" | "rollback";
const DECIDE: Record<Decision, { title: string; text: string; button: string }> = {
  approve: { title: "تأیید نسخه", text: "نسخه تأیید می‌شود و منتظر انتشار می‌ماند.", button: "تأیید" },
  reject: { title: "رد نسخه", text: "نسخه رد می‌شود و دیگر تغییر نمی‌کند؛ نویسنده نسخه تازه می‌سازد.", button: "رد" },
  publish: { title: "انتشار نسخه", text: "نسخه از تاریخ اثر خودش جاری می‌شود. نتیجه‌های گذشته تغییر نمی‌کند.", button: "انتشار" },
  rollback: { title: "بازگشت به این نسخه", text: "محتوای این نسخه به‌صورت یک نسخه تازه «منتظر تأیید» ثبت می‌شود. نفر دوم آن را تأیید و منتشر می‌کند؛ تا آن زمان نسخه جاری می‌ماند.", button: "ثبت بازگشت" },
};

function RevisionDetail({ rule, rev, rows }: { rule: Rule; rev: RuleRevision; rows: readonly RuleRevision[] }) {
  const { me } = useAuth();
  const [dialog, setDialog] = useState<"edit" | Decision | null>(null);
  const submit = useAction();
  const decide = useAction();
  const path = `/admin/rules/${rule.rule_id}/revisions/${rev.revision_id}`;
  const mine = me !== null && rev.author_ids.includes(me.user.user_id); // creator, editors and the submitter
  const own = mine ? rev.restored_from_revision_id ? RESTORED_OWN : "شما در نوشتن این نسخه نقش داشته‌اید؛ نفر دوم یا مالک باید تصمیم بگیرد (DEC-111)." : null;
  const who = (id: string | null, name?: string | null) => <Who id={id} name={name} me={me?.user.user_id} />;
  const source = rows.find((r) => r.revision_id === rev.restored_from_revision_id);
  const decision = dialog === "edit" ? null : dialog;
  return (
    <div className="detail" data-testid="revision-detail">
      <h3>نسخه {toFaDigits(rev.revision_no)} <StatusChip {...toneLabel(REVISION11, rev.status)} testId="revision-status" /></h3>
      <dl className="meta meta--rows">
        <div><dt>فرمول</dt><dd><bdi dir="ltr" data-testid="revision-expression">{expressionText(rev.expression)}</bdi></dd></div>
        <div><dt>نتیجه</dt><dd>{VALUE_TYPE[rev.result_type]}{rev.result_uom ? <> · <bdi dir="ltr">{rev.result_uom}</bdi></> : null}</dd></div>
        <div><dt>ورودی‌ها</dt><dd>{rev.inputs.length === 0 ? "ندارد" : rev.inputs.map((x) => `${x.key} (${VALUE_TYPE[x.value_type]}${x.uom ? `، ${x.uom}` : ""})`).join("؛ ")}</dd></div>
        <div><dt>دامنه</dt><dd>{SCOPE_LEVEL[rev.scope.level]} {rev.scope.entity_id ? <ShortId id={rev.scope.entity_id} /> : null}</dd></div>
        <div><dt>تاریخ اثر</dt><dd>{formatJalaliDateTime(rev.effective_from)}</dd></div>
        <div><dt>نویسنده / تأییدکننده / منتشرکننده</dt><dd data-testid="revision-people">{who(rev.created_by, rev.created_by_name)} / {who(rev.approved_by, rev.approved_by_name)} / {who(rev.published_by, rev.published_by_name)}</dd></div>
        <div><dt>دلیل</dt><dd>{rev.reason}</dd></div>
        {rev.restored_from_revision_id ? <div><dt>بازگشت از</dt><dd>{source ? `نسخه ${toFaDigits(source.revision_no)}` : <ShortId id={rev.restored_from_revision_id} />}</dd></div> : null}
      </dl>
      <ScopeOrderNote testId="scope-order-note" />
      <div className="actions6" data-testid="revision-actions">
        {rev.status === "DRAFT" ? (
          <>
            <Action11 label="تغییر پیش‌نویس" perm={PERM11.ruleDraft} onClick={() => { setDialog("edit"); }} testId="revision-edit" />
            <Action11
              label="ارسال برای تأیید"
              perm={PERM11.ruleDraft}
              blocked={submit.pending ? "در حال ارسال…" : null}
              tone="primary"
              onClick={() => { void submit.run((key) => send11(`${path}/submit-review`, g11.revision, {}, key, rev.row_version), [K11.rules]); }}
              testId="revision-submit-review"
            />
          </>
        ) : null}
        {rev.status === "IN_REVIEW" ? (
          <>
            <Action11 label="تأیید" perm={PERM11.ruleApprove} blocked={own} tone="primary" onClick={() => { decide.reset(); setDialog("approve"); }} testId="revision-approve" />
            <Action11 label="رد" perm={PERM11.ruleApprove} blocked={own} tone="danger" onClick={() => { decide.reset(); setDialog("reject"); }} testId="revision-reject" />
          </>
        ) : null}
        {rev.status === "APPROVED" ? <Action11 label="انتشار" perm={PERM11.rulePublish} blocked={own} tone="primary" onClick={() => { decide.reset(); setDialog("publish"); }} testId="revision-publish" /> : null}
        {rev.status === "SUPERSEDED" ? <Action11 label="بازگشت به این نسخه" perm={PERM11.rulePublish} onClick={() => { decide.reset(); setDialog("rollback"); }} testId="revision-rollback" /> : null}
      </div>
      {own && (rev.status === "IN_REVIEW" || rev.status === "APPROVED") ? <p className="gatenote" data-testid="author-note">{own}</p> : null}
      {rev.status === "SUPERSEDED" ? <RestoreNote testId="rollback-note" /> : null}
      <ActionError error={submit.error} />
      <GoldenCases rev={rev} />
      <Diff rev={rev} rows={rows} />
      <Simulation rev={rev} />
      {dialog === "edit" ? <RevisionDialog rules={[rule]} ruleId={rule.rule_id} edit={rev} onClose={() => { setDialog(null); }} onDone={() => { setDialog(null); }} /> : null}
      {decision ? (
        <ReasonDialog
          title={`${DECIDE[decision].title} ${toFaDigits(rev.revision_no)}`}
          description={DECIDE[decision].text}
          submitLabel={DECIDE[decision].button}
          danger={decision === "reject"}
          action={decide}
          onClose={() => { setDialog(null); }}
          onSubmit={async (reason) =>
            (await decide.run(
              (key) =>
                decision === "rollback"
                  ? send11(`/admin/rules/${rule.rule_id}/rollback`, g11.revision, { target_revision_id: rev.revision_id, reason }, key, rule.row_version)
                  : send11(`${path}/${decision}`, g11.revision, { reason }, key, rev.row_version),
              [K11.rules],
            )) !== undefined
          }
          testId="decide-dialog"
        />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- golden cases
function GoldenCases({ rev }: { rev: RuleRevision }) {
  const q = useGoldenCases(rev.rule_id, rev.revision_id);
  const [edit, setEdit] = useState<GoldenCaseResult | "new" | null>(null);
  const next = Math.max(0, ...(q.data?.items ?? []).map((c) => c.case_no)) + 1;
  return (
    <section aria-labelledby="cases-title" data-testid="golden-cases">
      <h4 id="cases-title" className="panel__sub">نمونه‌های آزمون این نسخه</h4>
      {rev.restored_from_revision_id ? <p className="field__hint">این نسخه با بازگشت ساخته شده؛ نمونه‌های نسخه اصلی برای آن شمرده می‌شود.</p> : null}
      <DataView query={q} loading="در حال دریافت نمونه‌ها…" errorTitle="نمونه‌های آزمون دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "نمونه آزمونی ثبت نشده است؛ بدون آن نسخه برای تأیید ارسال نمی‌شود." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain">
              <caption className="sr-only">نمونه‌های آزمون</caption>
              <thead><tr><th scope="col">شماره</th><th scope="col">ورودی</th><th scope="col">انتظار</th><th scope="col">نتیجه</th><th scope="col">منبع</th>{rev.status === "DRAFT" ? <th scope="col"><span className="sr-only">اقدام</span></th> : null}</tr></thead>
              <tbody>
                {d.items.map((c) => (
                  <tr key={c.case_no} data-testid={`case-${String(c.case_no)}`}>
                    <td>{toFaDigits(c.case_no)}</td>
                    <td><bdi dir="ltr">{Object.entries(c.inputs).map(([k, v]) => `${k} = ${v}`).join(", ") || "—"}</bdi></td>
                    <td><bdi dir="ltr">{c.expected}</bdi></td>
                    <td><StatusChip tone={c.passed ? "success" : "danger"} label={c.passed ? "درست" : "نادرست"} /></td>
                    <td>{c.source_ref}</td>
                    {rev.status === "DRAFT" ? <td><Action11 label="تغییر" perm={PERM11.ruleDraft} onClick={() => { setEdit(c); }} testId="case-edit" /></td> : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      {rev.status === "DRAFT" ? <div className="actions6"><Action11 label="افزودن نمونه آزمون" perm={PERM11.ruleDraft} blocked={q.isSuccess ? null : "فهرست نمونه‌ها هنوز دریافت نشده است."} onClick={() => { setEdit("new"); }} testId="case-add" /></div> : null}
      {edit ? <GoldenCaseDialog rev={rev} edit={edit === "new" ? null : edit} nextNo={next} onClose={() => { setEdit(null); }} /> : null}
    </section>
  );
}

function Diff({ rev, rows }: { rev: RuleRevision; rows: readonly RuleRevision[] }) {
  const q = useQuery({
    queryKey: [...K11.rules, "diff", rev.revision_id],
    queryFn: async ({ signal }) => (await get11(`/admin/rules/${rev.rule_id}/revisions/${rev.revision_id}/diff`, g11.diff, undefined, signal)).data,
  });
  const base = rows.find((r) => r.revision_id === q.data?.base_revision_id);
  return (
    <section aria-labelledby="diff-title" data-testid="revision-diff">
      <h4 id="diff-title" className="panel__sub">تفاوت با نسخه جاری همین دامنه</h4>
      <DataView query={q} loading="در حال مقایسه…" errorTitle="مقایسه دریافت نشد">
        {(d) =>
          d.base_revision_id === null ? (
            <p className="field__hint">نسخه جاری دیگری برای این دامنه نیست؛ چیزی برای مقایسه وجود ندارد.</p>
          ) : d.changes.length === 0 ? (
            <p className="field__hint">محتوا با نسخه جاری یکی است.</p>
          ) : (
            <TableWrap>
              <table className="table table--plain">
                <caption className="sr-only">تفاوت دو نسخه</caption>
                <thead><tr><th scope="col">بخش</th><th scope="col">قبل{base ? ` (نسخه ${toFaDigits(base.revision_no)})` : ""}</th><th scope="col">بعد</th></tr></thead>
                <tbody>
                  {d.changes.map((c) => (
                    <tr key={c.path}>
                      <td>{changedPart(c.path)} <small className="cell-sub" dir="ltr">{c.path}</small></td>
                      <td><bdi dir={sideDir(c.path)}>{changedValue(c.path, c.before)}</bdi></td>
                      <td><bdi dir={sideDir(c.path)}>{changedValue(c.path, c.after)}</bdi></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )
        }
      </DataView>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ simulation
function Simulation({ rev }: { rev: RuleRevision }) {
  const action = useAction();
  const last = useLastSimulation(rev.rule_id, rev.revision_id);
  const [asked, setAsked] = useState<string | null>(null);
  const id = asked ?? last.data?.items[0]?.simulation_id ?? null;
  return (
    <section aria-labelledby="sim-title" data-testid="revision-simulation">
      <h4 id="sim-title" className="panel__sub">شبیه‌سازی اثر</h4>
      <Action11
        label="شبیه‌سازی اثر این نسخه"
        perm={PERM11.ruleSimulate}
        blocked={action.pending ? "در حال ارسال…" : null}
        onClick={() => {
          void action
            .run((key) => send11(`/admin/rules/${rev.rule_id}/revisions/${rev.revision_id}/simulate`, g11.simulation, {}, key, rev.row_version))
            .then((r) => { if (r) setAsked(r.data.simulation_id); });
        }}
        testId="simulate-revision"
      />
      <ActionError error={action.error} />
      {id ? <SimulationResult id={id} /> : last.isError ? <p className="field__hint" data-testid="simulation-unread">شبیه‌سازی‌های پیشین این نسخه خوانده نشد؛ نبودن نتیجه این‌جا به معنی انجام نشدن آن نیست.</p> : null}
    </section>
  );
}

const waits = (s: RuleSimulation | undefined) => s === undefined || s.state === "QUEUED" || s.state === "RUNNING";

/** The answer of one simulation; it is read again until the server runner has closed it. */
export function SimulationResult({ id }: { id: string }) {
  const q = useQuery({
    queryKey: [...K11.rules, "simulation", id],
    queryFn: async ({ signal }): Promise<RuleSimulation> => (await get11(`/admin/rule-simulations/${id}`, g11.simulation, undefined, signal)).data,
    refetchInterval: (x) => (waits(x.state.data) ? POLL_MS : false),
  });
  return (
    <div data-testid="simulation-result" aria-live="polite">
      <DataView query={q} loading="در حال دریافت نتیجه شبیه‌سازی…" errorTitle="نتیجه شبیه‌سازی دریافت نشد">
        {(s) => (
          <>
            <p className="panel__meta">
              <StatusChip {...toneLabel(SIM_STATE, s.state)} testId="simulation-state" /> <span data-testid="simulation-time">درخواست: {formatJalaliDateTime(s.requested_at)}.</span>
              {waits(s) ? " محاسبه را اجراکننده سرور انجام می‌دهد؛ تا اجرا نشدن آن نتیجه‌ای نیست و عددی حدس زده نمی‌شود." : null}
              {s.golden_passed === null ? null : s.golden_passed ? " نمونه‌های آزمون درست بودند." : " دست‌کم یک نمونه آزمون نادرست بود یا نمونه‌ای نبود."}
              {s.error_code ? <> کد خطا <code dir="ltr">{s.error_code}</code></> : null}
            </p>
            {s.impacts.length > 0 ? (
              <ul className="plain-list">
                {s.impacts.map((i) => (
                  <li key={i.domain}>
                    {SIM_DOMAIN[i.domain] ?? i.domain}:{" "}
                    {i.availability === "COMPUTED" && i.affected_count !== null
                      ? `${toFaDigits(i.affected_count)} مورد نتیجه متفاوت می‌گیرد`
                      : i.availability === "DENIED"
                        ? "مجوز دیدن این بخش را ندارید"
                        : `محاسبه نشد — ${SIM_UNAVAILABLE[i.unavailable_reason ?? ""] ?? i.unavailable_reason ?? "دلیل ثبت نشده"}`}
                  </li>
                ))}
              </ul>
            ) : null}
            {s.impacts.some((i) => i.availability === "COMPUTED") ? <p className="field__hint" data-testid="simulation-scope">برای هر مورد، نتیجه امروز با نتیجه پس از اجرای این نسخه سنجیده می‌شود. موردی که نتیجه‌اش از بین می‌رود یا تازه نتیجه می‌گیرد هم در این عدد است. نسخه‌های خاص خط و واحد، و نسخه‌های منتشرشده‌ای که هنوز شروع نشده‌اند، در سنجش نیستند.</p> : null}
          </>
        )}
      </DataView>
    </div>
  );
}

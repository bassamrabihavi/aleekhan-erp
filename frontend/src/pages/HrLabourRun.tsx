// «محاسبه نرخ گروه مهارت» on page 38 (10.5b): HR starts a labour rate run. The answer holds no amount; the rate itself
// appears for Finance when the cost officer proposes it (page 34, rates). Nothing is guessed: missing data refuse the
// run, and the box says what is missing, the first day of a calendar gap, and the members only when the server names
// them (it does so for a caller who may read pay). HR has no list of runs, so a run is shown only here, once.
import { useState, type ReactNode } from "react";

import { ApiError } from "../api/client";
import { PERM4 } from "../api/phase04";
import { g10, K10, PERM10, send10, type LabourRunSummary } from "../api/phase10";
import { useAuth } from "../auth/context";
import { JalaliDateField } from "../components/Phase02";
import type { PickOption } from "../components/SearchPicker";
import { useAction10 } from "../lib/action10";
import { toFaDigits } from "../lib/format";
import { formatJalaliDate, todayTehranIso } from "../lib/jalali";
import { hiddenWhy, LABOUR_AGAIN, LABOUR_FIX, LABOUR_RUN_429, LABOUR_UNKNOWN, REASON10, UUID } from "../lib/labels10";
import { pickResourceClass, SKILL_GROUPS } from "../lib/pickers10";
import { Section } from "./phase05Shared";
import { ActionError10, RefField } from "./phase10Shared";

const MEMBER = /^member:(.+)$/;

/** A refused run: what is missing and who can add it. */
function Refusal({ error, memberLabel, mayNames }: { error: unknown; memberLabel: (id: string) => ReactNode; mayNames: boolean }) {
  const e = error instanceof ApiError ? error : null;
  const code = e?.fieldErrors.find((f) => f.code.startsWith("LABOUR_"))?.code;
  if (!e || code === undefined) return <ActionError10 error={error} next={{ "429": LABOUR_RUN_429 }} />;
  const members = e.fieldErrors.flatMap((f) => { const m = MEMBER.exec(f.field)?.[1]; return m ? [m] : []; });
  const again = LABOUR_AGAIN.has(code); // nothing is missing: these texts name neither pay nor people; members come only from the server, as for every refusal
  const known = code in LABOUR_FIX;
  return (
    <div className="notice notice--error" role="alert" data-testid="run-refused" data-reason={code}>
      <strong>محاسبه انجام نشد: {known ? REASON10[code] : LABOUR_UNKNOWN.reason}</strong>
      <p>{known ? LABOUR_FIX[code] : LABOUR_UNKNOWN.fix}{known && !again ? " سامانه جای داده ناموجود را با حدس پر نمی‌کند." : ""}</p>
      {e.detailDate ? <p data-testid="run-first-day">اولین روز: <strong>{formatJalaliDate(e.detailDate)}</strong></p> : null}
      {members.length > 0 ? (
        <>
          <p>افراد:</p>
          <ul className="notice__list" data-testid="run-members">{members.map((m) => <li key={m}>{memberLabel(m)}</li>)}</ul>
        </>
      ) : code === "LABOUR_GROUP_EMPTY" || again || !known || mayNames ? null : <p data-testid="run-no-names">نام افراد فقط به کسی گفته می‌شود که مجوز دیدن حقوق دارد.</p>}
    </div>
  );
}

function Result({ run, className }: { run: LabourRunSummary; className: (id: string) => ReactNode }) {
  return (
    <div className="notice notice--success" role="status" data-testid="run-done">
      <strong>محاسبه ثبت شد.</strong>
      <p>{className(run.resource_class_id)} · روز {formatJalaliDate(run.as_of)} · {toFaDigits(run.member_count)} نفر · شناسه محاسبه <code dir="ltr">{run.id}</code></p>
      <p data-testid="run-hidden">{run.hidden_reason ? `نرخ این محاسبه برای مالی پنهان است: ${hiddenWhy(run.hidden_reason)}.` : "نرخ این محاسبه برای مالی دیدنی است."} مبلغ در این پاسخ نیست. گام بعد: کارشناس بها در صفحه نرخ‌ها از همین محاسبه نرخ پیشنهاد می‌دهد.</p>
    </div>
  );
}

export function LabourRun({ known, className, memberLabel }: { known: readonly PickOption[]; className: (id: string) => ReactNode; memberLabel: (id: string) => ReactNode }) {
  const { can } = useAuth();
  const action = useAction10();
  const [cls, setCls] = useState("");
  const [on, setOn] = useState<string | null>(() => todayTehranIso());
  const [done, setDone] = useState<LabourRunSummary | null>(null);
  const future = on !== null && on > todayTehranIso();
  const body = UUID.test(cls) && on && !future ? { resource_class_id: cls, as_of: on } : null;
  const edit = <T,>(set: (v: T) => void) => (v: T) => { set(v); setDone(null); action.reset(); };
  return (
    <Section title="محاسبه نرخ گروه مهارت" titleId="p38-run" testId="labour-run">
      <form className="form" onSubmit={(ev) => {
        ev.preventDefault();
        if (!body || done) return;
        void action.run((key) => send10("/hr/labour-rate-runs", g10.labourRun, body, key), [], JSON.stringify(body)).then((r) => { if (r) setDone(r.data); });
      }}>
        <p className="lead">حقوق سالانه همه افراد فعال گروه بر دقیقه‌های حضور آن‌ها در همان سال شمسی تقسیم می‌شود. مبلغ را کسی وارد نمی‌کند و اینجا نشان داده نمی‌شود؛ مالی نرخ هر دقیقه را می‌بیند، مگر آنکه برای محرمانگی حقوق پنهان باشد.</p>
        <p className="ruleline ruleline--warning ruleline--tight" data-testid="run-calendar">پیش از محاسبه، تقویم کاری همه روزهای همان سال شمسی، از اول فروردین تا آخر اسفند، باید تأیید شده باشد.</p>
        <div className="formgrid formgrid--two">
          <RefField label="گروه مهارت" noun="گروه مهارت" testId="run-class" value={cls} onChange={edit(setCls)} permission={PERM4.opcRead} queryKey={[...K10.ref, "classes", "SKILL"]} fetchPage={pickResourceClass("SKILL")} searchable={false} or={SKILL_GROUPS} known={known} />
          <JalaliDateField label="روز مبنای حقوق و اعضا" required value={on} onChange={edit(setOn)} testId="run-on" />
        </div>
        {future ? <p className="field__error" role="alert">روز آینده پذیرفته نمی‌شود؛ محاسبه از پرداخت واقعی است.</p> : null}
        {action.error ? <Refusal error={action.error} memberLabel={memberLabel} mayNames={can(PERM10.payRead)} /> : null}
        {done ? <Result run={done} className={className} /> : null}
        <div className="form__actions"><button type="submit" className="btn btn--primary" disabled={!body || action.pending || done !== null} data-testid="run-submit">{action.pending ? "در حال محاسبه…" : "محاسبه (با MFA)"}</button></div>
      </form>
    </Section>
  );
}

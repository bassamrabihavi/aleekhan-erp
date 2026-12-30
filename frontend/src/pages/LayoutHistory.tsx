// Page 42, history of one form layout (11.5): revisions, difference to the one in force and the decisions. A second person
// approves or rejects and publishes; whoever wrote on the revision never decides, the owner included (DEC-136). A roll
// back repeats an older released revision as a new one in review; neither its authors nor who put it back decide (DEC-135,
// APPROVED).
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useState } from "react";

import { g11, get11, K11, PERM11, send11, type FieldChoice, type FormLayout, type LayoutRevision, type Page } from "../api/phase11";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { ReasonDialog, ShortId } from "../components/Form";
import { TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { changedValue, FORM_SCOPE, REVISION11, sideDir } from "../lib/labels11";
import type { Older } from "../lib/queries11";
import { useAction } from "../lib/useAction";
import { Section } from "./phase05Shared";
import { Action11, NOT_IN_FORMS, OlderRows, RESTORED_OWN, RestoreNote, Who } from "./phase11Shared";

type Move = "approve" | "reject" | "publish" | "rollback";
const MOVES: Record<Move, { title: string; text: string; button: string }> = {
  approve: { title: "تأیید چیدمان", text: "چیدمان تأیید می‌شود و منتظر انتشار می‌ماند.", button: "تأیید" },
  reject: { title: "رد چیدمان", text: "این نسخه بسته می‌شود؛ نویسنده پیش‌نویس تازه می‌سازد.", button: "رد" },
  publish: { title: "انتشار چیدمان", text: `این نسخه با تاریخ اثر خود «منتشرشده» ثبت می‌شود. ${NOT_IN_FORMS} این کار فرم‌ها را تغییر نمی‌دهد.`, button: "انتشار" },
  rollback: { title: "بازگشت به این چیدمان", text: `محتوای این نسخه به‌صورت یک نسخه تازه «منتظر تأیید» ثبت می‌شود و نفر دوم آن را تأیید و منتشر می‌کند؛ تا آن زمان چیدمان جاری می‌ماند. اگر فیلدی از آن بازنشسته شده باشد، بازگشت رد می‌شود. ${NOT_IN_FORMS} این کار فرم‌ها را تغییر نمی‌دهد.`, button: "ثبت بازگشت" },
};
const OWN = "شما در نوشتن این نسخه نقش داشته‌اید؛ نفر دوم تصمیم می‌گیرد و مالک هم استثنا نیست (DEC-136).";

interface Props {
  layout: FormLayout | null;
  scope: string;
  query: UseQueryResult<Page<LayoutRevision>>;
  /** the newest ones and the older ones read so far */
  rows: readonly LayoutRevision[];
  older: Older<LayoutRevision>;
  rev: LayoutRevision | null;
  choices: ReadonlyMap<string, FieldChoice> | undefined;
  dirty: boolean;
  onPick: (id: string) => void;
}

export function LayoutHistory({ layout, scope, query, rows, older, rev, choices, dirty, onPick }: Props) {
  const { can } = useAuth();
  return (
    <Section title={`نسخه‌های چیدمان فرم ${FORM_SCOPE[scope] ?? scope}`} titleId="p42-history" testId="layout-history">
      {!can(PERM11.layoutRead) ? (
        <p className="field__hint">مجوز <bdi dir="ltr">{PERM11.layoutRead}</bdi> را ندارید؛ تقسیم این مجوزها منتظر تصمیم کارفرما (DEC-134) است.</p>
      ) : !layout ? (
        <p className="field__hint">چیدمانی برای این فرم نیست.</p>
      ) : (
        <>
          <DataView query={query} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌های چیدمان دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "نسخه‌ای ثبت نشده است." }}>
            {() => (
              <>
                <TableWrap>
                  <table className="table table--plain" data-testid="layout-revisions">
                    <caption className="sr-only">نسخه‌های چیدمان</caption>
                    <thead><tr><th scope="col">نسخه</th><th scope="col">وضعیت</th><th scope="col">فیلدها</th><th scope="col">تاریخ اثر</th><th scope="col">دلیل</th></tr></thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.revision_id} aria-selected={r === rev} data-testid={`layout-revision-${String(r.revision_no)}`}>
                          <td><button type="button" className="linkbtn" aria-pressed={r === rev} disabled={dirty} title={dirty ? "تغییر ذخیره‌نشده دارید." : undefined} onClick={() => { onPick(r.revision_id); }}>نسخه {toFaDigits(r.revision_no)}</button></td>
                          <td><StatusChip {...toneLabel(REVISION11, r.status)} />{r.revision_id === layout.published_revision_id ? (Date.parse(r.effective_from) > query.dataUpdatedAt ? " از تاریخ اثر" : " آخرین منتشرشده") : ""}</td>
                          <td>{toFaDigits(r.fields.length)}</td>
                          <td>{formatJalaliDateTime(r.effective_from)}</td>
                          <td>{r.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
                <OlderRows shown={rows.length} older={older} />
              </>
            )}
          </DataView>
          {rev ? <Decide key={rev.revision_id} layout={layout} rev={rev} rows={rows} choices={choices} /> : null}
        </>
      )}
    </Section>
  );
}

function Decide({ layout, rev, rows, choices }: { layout: FormLayout; rev: LayoutRevision; rows: readonly LayoutRevision[]; choices: Props["choices"] }) {
  const { me } = useAuth();
  const [move, setMove] = useState<Move | null>(null);
  const action = useAction();
  const base = `/admin/form-layouts/${layout.layout_id}`;
  const path = `${base}/revisions/${rev.revision_id}`;
  const own = me !== null && rev.author_ids.includes(me.user.user_id) ? (rev.restored_from_revision_id ? RESTORED_OWN : OWN) : null;
  const who = (id: string | null, name?: string | null) => <Who id={id} name={name} me={me?.user.user_id} />;
  const start = (m: Move) => () => { action.reset(); setMove(m); };
  const waiting = rev.status === "IN_REVIEW" || rev.status === "APPROVED";
  const source = rows.find((r) => r.revision_id === rev.restored_from_revision_id);
  const notYet = "پس از ارسال برای تأیید ممکن می‌شود.";
  const over = "این نسخه منتظر تصمیم نیست.";
  const review = rev.status === "IN_REVIEW" ? own : rev.status === "DRAFT" ? notYet : over;
  return (
    <div className="detail" data-testid="layout-detail">
      <h3>نسخه {toFaDigits(rev.revision_no)} <StatusChip {...toneLabel(REVISION11, rev.status)} testId="layout-detail-status" /></h3>
      <dl className="meta meta--rows">
        <div><dt>نویسنده / تأییدکننده / منتشرکننده</dt><dd data-testid="layout-people">{who(rev.created_by, rev.created_by_name)} / {who(rev.approved_by, rev.approved_by_name)} / {who(rev.published_by, rev.published_by_name)}</dd></div>
        <div><dt>تاریخ اثر</dt><dd>{formatJalaliDateTime(rev.effective_from)}</dd></div>
        {rev.restored_from_revision_id ? <div><dt>بازگشت از</dt><dd>{source ? `نسخه ${toFaDigits(source.revision_no)}` : <ShortId id={rev.restored_from_revision_id} />}</dd></div> : null}
      </dl>
      <div className="actions6" data-testid="layout-actions">
        <Action11 label="تأیید" perm={PERM11.layoutApprove} blocked={review} tone="primary" onClick={start("approve")} testId="layout-approve" />
        <Action11 label="رد" perm={PERM11.layoutApprove} blocked={review} tone="danger" onClick={start("reject")} testId="layout-reject" />
        <Action11 label="انتشار" perm={PERM11.layoutPublish} blocked={rev.status === "APPROVED" ? own : rev.status === "DRAFT" || rev.status === "IN_REVIEW" ? "نخست نفر دوم باید تأیید کند." : over} tone="primary" onClick={start("publish")} testId="layout-publish" />
        <Action11 label="بازگشت به این نسخه" perm={PERM11.layoutPublish} blocked={rev.status === "SUPERSEDED" ? null : "فقط به نسخه منتشرشده پیشین می‌توان بازگشت."} onClick={start("rollback")} testId="layout-rollback" />
      </div>
      {own && waiting ? <p className="gatenote" data-testid="layout-author-note">{own}</p> : null}
      {rev.status === "SUPERSEDED" ? <RestoreNote testId="layout-rollback-note" /> : null}
      <Difference path={path} rev={rev} rows={rows} choices={choices} />
      {move ? (
        <ReasonDialog
          title={`${MOVES[move].title} ${toFaDigits(rev.revision_no)}`}
          description={MOVES[move].text}
          submitLabel={MOVES[move].button}
          danger={move === "reject"}
          action={action}
          onClose={() => { setMove(null); }}
          onSubmit={async (reason) =>
            (await action.run(
              (key) => (move === "rollback" ? send11(`${base}/rollback`, g11.layoutRevision, { target_revision_id: rev.revision_id, reason }, key, layout.row_version) : send11(`${path}/${move}`, g11.layoutRevision, { reason }, key, rev.row_version)),
              [K11.config],
            )) !== undefined
          }
          testId="layout-decide-dialog"
        />
      ) : null}
    </div>
  );
}

const PART: Readonly<Record<string, string>> = { zone_key: "محل نمایش", display_order: "ترتیب", required: "اجباری", required_if: "شرط اجباری بودن", access: "دسترسی" };

function Difference({ path, rev, rows, choices }: { path: string; rev: LayoutRevision; rows: readonly LayoutRevision[]; choices: Props["choices"] }) {
  const q = useQuery({
    queryKey: [...K11.config, "diff", rev.revision_id, rev.row_version],
    queryFn: async ({ signal }) => (await get11(`${path}/diff`, g11.diff, undefined, signal)).data,
  });
  const base = rows.find((r) => r.revision_id === q.data?.base_revision_id);
  const name = (p: string) => {
    const [, key, part] = /^fields\.([a-z0-9_]+)\.?([a-z_]*)/.exec(p) ?? [];
    if (!key) return p === "effective_from" ? "تاریخ اثر" : p;
    return `${choices?.get(key)?.label_fa ?? key}${part ? ` — ${PART[part] ?? part}` : ""}`;
  };
  return (
    <section aria-labelledby="layout-diff" data-testid="layout-diff">
      <h4 id="layout-diff" className="panel__sub">تفاوت با آخرین چیدمان منتشرشده</h4>
      <DataView query={q} loading="در حال مقایسه…" errorTitle="مقایسه دریافت نشد">
        {(d) =>
          d.base_revision_id === null ? (
            <p className="field__hint">چیدمان منتشرشده دیگری نیست؛ چیزی برای مقایسه وجود ندارد.</p>
          ) : d.changes.length === 0 ? (
            <p className="field__hint">محتوا با آخرین چیدمان منتشرشده یکی است.</p>
          ) : (
            <TableWrap>
              <table className="table table--plain">
                <caption className="sr-only">تفاوت دو نسخه</caption>
                <thead><tr><th scope="col">بخش</th><th scope="col">قبل{base ? ` (نسخه ${toFaDigits(base.revision_no)})` : ""}</th><th scope="col">بعد</th></tr></thead>
                <tbody>
                  {d.changes.map((c) => (
                    <tr key={c.path}><td title={c.path}>{name(c.path)}</td><td><bdi dir={sideDir(c.path)}>{changedValue(c.path, c.before)}</bdi></td><td><bdi dir={sideDir(c.path)}>{changedValue(c.path, c.after)}</bdi></td></tr>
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

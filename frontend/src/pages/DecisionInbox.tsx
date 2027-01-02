// Page 39 approval inbox, PHASE_02 part (employer decision 2026-11-15): the order confirmations, change-request
// decisions, planning decisions and code-rule approvals waiting for ME (GET /me/decision-inbox, contract
// 0.8.3-draft). The server lists only kinds I may decide and never my own requests; the decision itself is made
// on the linked page (fresh MFA, maker-checker and version re-checked there).
// 10.5l (REV-1530): pay changes and their cancellations by number and time only. Who asked and whom it is about is said on
// page 38, behind the MFA. A kind or a record this page does not know is named as such, without its code and without a link.
import { useQuery } from "@tanstack/react-query";

import { g, get, K2, type DecisionItem } from "../api/phase02";
import { DataView } from "../components/DataView";
import { Requester } from "../components/Form";
import { Num } from "../components/Phase02";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { DECISION_KIND } from "../lib/labels02";

function href(it: DecisionItem): string | null {
  switch (it.entity_type as string) {
    case "customer_order": return `#/orders/${it.entity_id}`;
    case "change_request": return `#/changes/${it.entity_id}`;
    case "code_rule_revision": return `#/code-rules/${it.entity_id}`;
    case "pay_change_request": return "#/hr/skills"; // one list for all; it asks for the code itself
    default: return null;
  }
}
const isPay = (it: DecisionItem): boolean => it.entity_type === "pay_change_request";

function Card({ it }: { it: DecisionItem }) {
  const kind = DECISION_KIND[it.kind];
  const to = kind ? href(it) : null;
  return (
    <li className="card" data-testid={`decision-${it.kind}`}>
      <div className="card__head">
        <strong>{kind ?? "تصمیمی از نوع دیگر"}</strong>
      </div>
      <dl className="meta">
        <div>
          <dt>شماره</dt>
          <dd>{it.number ? <Num value={it.number} /> : it.revision_no ? `نسخه ${toFaDigits(it.revision_no)}` : "—"}</dd>
        </div>
        {it.requested_by && !isPay(it) ? <div><dt>درخواست‌کننده</dt><dd><Requester id={it.requested_by} name={it.requested_by_name} /></dd></div> : null}
        <div><dt>زمان</dt><dd>{formatJalaliDateTime(it.requested_at)}</dd></div>
      </dl>
      {isPay(it) && to ? <p className="field__hint">نام فرد و جزئیات فقط در صفحه حقوق و با کد MFA دیده می‌شود: «نمایش فهرست» را بزنید و همین شماره را پیدا کنید.</p> : null}
      {to ? <a className="btn btn--secondary" href={to} data-testid="decision-open">باز کردن و تصمیم</a> : <p className="field__hint" data-testid="decision-unknown">این صفحه این نوع را نمی‌شناسد. آن را از منوی بخش مربوط باز کنید؛ اگر پیدا نشد، به واحد IT خبر دهید.</p>}
    </li>
  );
}

export function DecisionsTab() {
  const q = useQuery({
    queryKey: [...K2.inbox],
    queryFn: async ({ signal }) => (await get("/me/decision-inbox", g.inbox, undefined, signal)).data,
  });
  return (
    <section className="panel panel--wide" aria-labelledby="decisions-title">
      <h2 id="decisions-title">تصمیم‌های منتظر من</h2>
      <p className="field__hint">فقط مواردی که شما اجازه تصمیم دارید و درخواست خودتان نیستند. تصمیم در صفحه هر مورد ثبت می‌شود.</p>
      <DataView query={q} loading="در حال دریافت تصمیم‌ها…" errorTitle="تصمیم‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تصمیمی منتظر شما نیست." }}>
        {(d) => (
          <>
            <ul className="cards" data-testid="decisions-list">
              {d.items.map((it) => <Card key={`${it.kind}:${it.entity_id}`} it={it} />)}
            </ul>
            {d.truncated ? <p className="field__hint">موارد بیشتری هم هست؛ فهرست کامل را در صفحه هر بخش ببینید.</p> : null}
          </>
        )}
      </DataView>
    </section>
  );
}

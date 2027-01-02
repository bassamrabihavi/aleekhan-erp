// Page 28: the supervisor of a shift is absent and the handover of an earlier day waits for him (DEC-161). The production manager names another supervisor of that line, with a reason.
//   * the server says which handovers wait and who may take over (getShiftSupervisorChoice); nobody else can be chosen;
//   * the dialog says before what changes for both; the new one finds the waiting handover on his own page 28;
//   * the reason may speak of a person: it is read by the production manager and in the audit only.
import { useState } from "react";

import { g7, send7, type SupervisorChoice } from "../api/phase07";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { formatJalaliDateTime } from "../lib/format";
import { formatJalaliDate } from "../lib/jalali";
import { nameText } from "../lib/labels07";
import { useSupervisorChoice } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Save } from "../lib/useSaver";
import { moved, useSeen } from "../lib/useSeen";
import { Choices, GoneDialog, Name, StepDialog, WhyField } from "./phase07Shared";

const TITLE = "تعیین سرپرست جایگزین";
const FIELDS: Readonly<Record<string, string>> = { supervisor_user_id: "سرپرست جایگزین", reason: "دلیل" };
interface Act { intent: Intent; save: Save; onClose: () => void }

/** Its frame: the choice is read when the dialog opens, and again after every answer. */
export function StandinDialog({ shiftId, lineTitle, intent, save, onClose }: Act & { shiftId: string; lineTitle: string }) {
  const q = useSupervisorChoice(shiftId);
  if (!q.data) {
    return (
      <Dialog title={TITLE} onClose={onClose} testId="standin-dialog">
        <DataView query={q} loading="در حال دریافت تحویل‌های منتظر…" errorTitle="سرپرست‌های این خط دریافت نشد">{() => null}</DataView>
        <div className="form__actions"><button type="button" className="btn btn--secondary p7step__go" onClick={onClose}>بستن</button></div>
      </Dialog>
    );
  }
  if (q.data.waiting_handovers.length === 0) return <GoneDialog title={TITLE} intent={intent} onClose={onClose}>دیگر تحویلی منتظر سرپرست این شیفت نیست؛ جایگزین لازم نیست.</GoneDialog>;
  return <Standin choice={q.data} lineTitle={lineTitle} intent={intent} save={save} onClose={onClose} />;
}

function Standin({ choice, lineTitle, intent, save, onClose }: Act & { choice: SupervisorChoice; lineTitle: string }) {
  const [picked, setPicked] = useState("");
  const [why, setWhy] = useState("");
  const { seen, changed, look } = useSeen(choice);
  const news = changed ? { lines: [moved("سرپرست این شیفت", seen?.supervisor.display_name, choice.supervisor.display_name)], look } : null;
  const next = choice.candidates.find((c) => c.user_id === picked);
  const old = choice.supervisor.display_name;
  const send = () =>
    save("تعیین سرپرست جایگزین", `${next ? nameText(next.display_name, next.name_mark, "USERNAME") : "سرپرست تازه"} به‌جای ${old} تحویل را بررسی می‌کند. سامانه به او پیام نمی‌فرستد؛ خودتان خبر بدهید.`, (key) =>
      send7(`/production/shifts/${choice.shift_instance_id}/supervisor`, g7.shift, { supervisor_user_id: picked, reason: why.trim() }, key, (seen ?? choice).row_version));
  return (
    <StepDialog title={TITLE} onClose={onClose} intent={intent} changed={news} testId="standin-dialog" fields={FIELDS} submit="تعیین جایگزین" disabled={!next || why.trim().length < 3} onSubmit={send}>
      <p className="lead">{lineTitle}؛ سرپرست شیفتی که باید تحویل را بررسی کند، اکنون <strong data-testid="standin-present">{old}</strong> است.{choice.replaced_at ? ` او خود در ${formatJalaliDateTime(choice.replaced_at)} جایگزین شده است.` : ""}</p>
      <div>
        <h3 className="field__label">تحویل‌هایی که منتظر او هستند</h3>
        <ul className="p7presence" data-testid="standin-waiting">
          {choice.waiting_handovers.map((h) => <li key={h.handover_id} className="p7presence__row"><span>شیفت {formatJalaliDate(h.business_date)} — منتظر از {formatJalaliDateTime(h.submitted_at)}</span></li>)}
        </ul>
      </div>
      <Choices legend="چه کسی به‌جای او بررسی کند؟" value={next ? picked : ""} onChange={setPicked} testId="standin-candidate" empty="سرپرست دیگری برای این خط نیست که بتواند جایگزین شود. اول باید نقش سرپرست این خط به کسی داده شود." options={choice.candidates.map((c) => ({ id: c.user_id, label: <Name name={c.display_name} mark={c.name_mark} kind="USERNAME" /> }))} />
      <div className="p6warn" data-testid="standin-effect">
        <strong>چه چیزی عوض می‌شود؟</strong>
        <ul className="notice__list">
          <li>سرپرست جایگزین: تحویل منتظر را در همین صفحه می‌بیند و او می‌پذیرد یا مغایرت ثبت می‌کند.</li>
          <li>سرپرست قبلی ({old}): دیگر این تحویل را تأیید نمی‌کند و این شیفت را هم برنمی‌گرداند. ثبت‌های قبلی و کارهای دیگر او روی خط همان می‌ماند.</li>
        </ul>
      </div>
      <WhyField value={why} onChange={setWhy} />
      <p className="field__hint">دلیل را فقط مدیر تولید و ممیزی می‌بینند.</p>
    </StepDialog>
  );
}

// Page 28: the late entries of a line, and voiding a wrong one (DEC-164).
//   * everybody who may record a stop reads them, also the voided ones: who voided it, when and why stand beside the entry;
//   * the production manager alone voids a finished one, with a reason, once. It leaves the figures; the right stop is then
//     recorded late again. One that still runs is cancelled from the list of open stops.
import { useState } from "react";

import { g7, PERM7, send7, type ProductionStop, type ReasonCode } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { formatJalaliDateTime } from "../lib/format";
import { stopCounts } from "../lib/labels07";
import { useLateStops } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Save } from "../lib/useSaver";
import { useSeen } from "../lib/useSeen";
import { FactLines, GoneDialog, StepDialog, WhyField } from "./phase07Shared";

const TITLE = "باطل کردن توقف دیرهنگام";
const SAYS: Readonly<Record<string, string>> = { REVERSAL_WINDOW_CLOSED: "ثبت دیرهنگام اشتباه را فقط مدیر تولید باطل می‌کند." };
const until = (s: ProductionStop) => (s.ended_at ? formatJalaliDateTime(s.ended_at) : "اکنون");

/** Beside a late stop whose minutes count for nobody (REV-2103). A voided or cancelled one says already that it is out. */
export function NoMinutes({ stop }: { stop: ProductionStop }) {
  if (stop.counts_for_people !== false || !stopCounts(stop)) return null;
  return <strong className="p7late__void" data-testid="late-no-minutes">برای نفرات دقیقه‌ای حساب نمی‌شود؛ چون این توقف دیگر با توقف ماشین یکی نیست.</strong>;
}

export function LateEntriesDialog({ lineId, reasons, onVoid, onClose }: { lineId: string; reasons: ReadonlyMap<string, ReasonCode> | undefined; onVoid: (s: ProductionStop) => void; onClose: () => void }) {
  const manager = useAuth().rolesFor(PERM7.downtimeRecord).has("production_manager");
  const list = useLateStops(lineId);
  return (
    <Dialog title="ثبت‌های دیرهنگام این خط" onClose={onClose} testId="late-entries">
      <DataView query={list} loading="در حال دریافت ثبت‌ها…" errorTitle="ثبت‌های دیرهنگام دریافت نشد" isEmpty={(d) => d.length === 0} empty={{ title: "برای این خط توقفی دیرهنگام ثبت نشده است." }}>
        {(rows) => (
          <ul className="p7presence">
            {rows.map((s) => {
              const name = reasons?.get(s.reason_code_id)?.title_fa ?? "توقف";
              return (
                <li key={s.production_downtime_id} className="p7presence__row" data-testid="late-entry">
                  <span>
                    {name} — {formatJalaliDateTime(s.started_at)} تا {s.status === "CANCELLED" ? "—" : until(s)}. دلیل ثبت: {s.late_reason}
                    {s.status === "VOIDED" && s.voided_at ? <strong className="p7late__void" data-testid="late-void-note">باطل شده؛ {s.voided_by?.display_name ?? "—"} در {formatJalaliDateTime(s.voided_at)}. دلیل: {s.void_reason}</strong> : null}
                    {s.status === "CANCELLED" ? <strong className="p7late__void">لغو شده</strong> : null}
                    <NoMinutes stop={s} />
                  </span>
                  {manager && s.status === "RESOLVED" ? <button type="button" className="btn btn--outline" aria-label={`باطل کردن ${name}، ${formatJalaliDateTime(s.started_at)}`} onClick={() => { onVoid(s); }} data-testid="late-void">باطل کردن</button> : null}
                </li>
              );
            })}
          </ul>
        )}
      </DataView>
      <div className="form__actions"><button type="button" className="btn btn--secondary p7step__go" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

/** `opened`: the entry as chosen; the fresh list says when somebody was faster. */
export function VoidDialog({ opened, lineId, name, intent, save, onClose }: { opened: ProductionStop; lineId: string; name: string; intent: Intent; save: Save; onClose: () => void }) {
  const now = useLateStops(lineId).data?.find((s) => s.production_downtime_id === opened.production_downtime_id);
  const [why, setWhy] = useState("");
  const { seen, changed, look } = useSeen(now ?? opened);
  const stop = seen ?? opened;
  if (now && now.status !== "RESOLVED") return <GoneDialog title={TITLE} intent={intent} onClose={onClose}>این توقف قبلاً باطل شده است و در سابقه می‌ماند.</GoneDialog>;
  const send = () =>
    save(TITLE, `توقف ${formatJalaliDateTime(stop.started_at)} باطل شد و با دلیل آن در سابقه می‌ماند.`, (key) =>
      send7(`/production/downtimes/${stop.production_downtime_id}/void`, g7.stop, { reason: why.trim() }, key, stop.row_version));
  return (
    <StepDialog title={TITLE} onClose={onClose} intent={intent} changed={changed ? { lines: [], look } : null} testId="void-dialog" says={SAYS} submit="باطل کردن این توقف" disabled={why.trim().length < 3} onSubmit={send}>
      <FactLines
        rows={[
          { label: "علت توقف", value: name },
          { label: "از", value: formatJalaliDateTime(stop.started_at) },
          { label: "تا", value: until(stop) },
          { label: "دلیل ثبت دیرهنگام", value: stop.late_reason },
        ]}
      />
      <p className="p6warn" data-testid="void-effect">این توقف از رقم‌های آن روز کنار می‌رود و برگردانده نمی‌شود. ثبت اول، نام شما، زمان و دلیل در سابقه می‌ماند. اگر توقف زمان درست دیگری داشته است، بعد از این آن را دوباره ثبت کنید.</p>
      <WhyField value={why} onChange={setWhy} />
    </StepDialog>
  );
}

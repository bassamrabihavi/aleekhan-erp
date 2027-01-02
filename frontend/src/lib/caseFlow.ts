// Page 50 (08.5d): where a case of nonconformity stands and who does what next. It repeats the rules of the server
// (quality/services/{ncr,capa}.py, pure.py) only to explain them; the server decides each time. Who changed the words of an
// open case is not in its read, so a refusal for that reason alone comes from the server.
import { PERM8, type CapaAction, type Ncr } from "../api/phase08";

/** The seven steps of the mockup; the six stored states are shown on them. */
export const CASE_STEPS = ["NCR ثبت شد", "مهار (Containment)", "علت ریشه‌ای", "CAPA", "اجرا", "اثربخشی", "بسته‌شدن"] as const;

export type Work = "contain" | "investigate" | "plan" | "approve" | "complete" | "check" | "verify" | "close";
export interface Next {
  /** Index of the step of CASE_STEPS that is open now; 7 = all done. */
  at: number;
  work: Work | null;
  text: string;
  who: string;
  /** Why this person cannot do it; null = he can. */
  why: string | null;
}

const INSPECTOR = "بازرس کیفیت";
const MANAGER = "مدیر کیفیت";
export const OWN_WORK = "شما این پرونده را باز، مهار یا ریشه‌یابی کرده‌اید، یا مسئول یا انجام‌دهنده اقدام آن بوده‌اید؛ مدیر کیفیت دیگری باید این قدم را انجام دهد.";
const OWN_PLAN = "شما این پرونده یا اقدام برنامه‌ریزی‌شده آن را ثبت کرده‌اید یا مسئول آن اقدام هستید؛ مدیر کیفیت دیگری باید برنامه را تأیید کند.";

/** A NOT_EFFECTIVE action without a live answer. */
export const unanswered = (actions: readonly CapaAction[]): CapaAction[] => actions.filter((a) => a.state === "NOT_EFFECTIVE" && !a.superseded_by_action_id);
const canStillWork = (actions: readonly CapaAction[]): boolean => actions.some((a) => a.kind === "CORRECTIVE" && a.state !== "CANCELLED" && a.state !== "NOT_EFFECTIVE");

/** Opened, contained or analysed the case, or owns or did an action: he does not check, verify or close. */
export function workedOn(n: Ncr, actions: readonly CapaAction[], me: string): boolean {
  return [n.created_by, n.contained_by, n.investigated_by].includes(me) || actions.some((a) => a.owner_user_id === me || a.completed_by === me);
}

/** An action may be planned now. In an approved plan only where an action failed or was cancelled (the server looks again). */
export function mayPlan(n: Ncr, actions: readonly CapaAction[]): boolean {
  return n.state === "INVESTIGATED" || (n.state === "ACTION_APPROVED" && (unanswered(actions).length > 0 || actions.some((a) => a.state === "CANCELLED")));
}

export function nextStep(n: Ncr, actions: readonly CapaAction[], me: string, can: (p: string) => boolean): Next {
  const of = (at: number, work: Work, text: string, who: string, right: string, own = false, mine = OWN_WORK): Next => ({
    at, work, text, who, why: !can(right) ? `این قدم با ${who} است.` : own ? mine : null,
  });
  switch (n.state) {
    case "OPEN":
      return of(1, "contain", "ثبت مهار فوری: کالا کجا و چگونه از بقیه جدا شد.", INSPECTOR, PERM8.ncrManage);
    case "CONTAINED":
      return of(2, "investigate", "ثبت علت ریشه‌ای.", INSPECTOR, PERM8.ncrManage);
    case "INVESTIGATED": {
      const planned = actions.filter((a) => a.state === "PLANNED");
      if (planned.length === 0 || !canStillWork(actions)) return of(3, "plan", "ثبت دست‌کم یک اقدام اصلاحی با مسئول آن.", INSPECTOR, PERM8.capaManage);
      const author = n.created_by === me || planned.some((a) => a.owner_user_id === me || a.created_by === me);
      return of(3, "approve", "تأیید برنامه اقدام.", MANAGER, PERM8.ncrApprove, author, OWN_PLAN);
    }
    case "ACTION_APPROVED": {
      const waiting = actions.filter((a) => a.state === "APPROVED");
      if (waiting.length > 0) {
        const mine = waiting.some((a) => a.owner_user_id === me) && can(PERM8.capaComplete);
        return { at: 4, work: "complete", text: "انجام اقدام و ثبت آن با مدرک.", who: "مسئول اقدام", why: mine ? null : "این قدم با مسئول همان اقدام است." };
      }
      if (actions.some((a) => a.state === "DONE")) return of(5, "check", "بررسی اثر اقدام انجام‌شده، با مدرک.", MANAGER, PERM8.capaCheck, workedOn(n, actions, me));
      if (unanswered(actions).length > 0 || !canStillWork(actions)) return of(3, "plan", "اقدام قبلی اثر نداشت یا لغو شد؛ اقدام اصلاحی تازه لازم است.", INSPECTOR, PERM8.capaManage);
      return of(5, "verify", "راستی‌آزمایی پرونده، با مدرک.", MANAGER, PERM8.ncrVerify, workedOn(n, actions, me));
    }
    case "VERIFIED":
      return of(6, "close", "بستن پرونده، با مدرک.", MANAGER, PERM8.ncrClose, workedOn(n, actions, me));
    case "CLOSED":
      return { at: 7, work: null, text: "پرونده بسته است. تکرار عیب، پرونده تازه می‌خواهد.", who: "", why: null };
  }
}

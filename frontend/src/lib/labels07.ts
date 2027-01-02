// Persian labels and pure helpers of the PHASE_07 pages (07.5; PHASE_07_DISCOVERY.md section 10). Machine values stay in
// the API. No SWU figure, no price and no score exists here.
import { DISPLAY_TIME_ZONE, toFaDigits } from "./format";
import { toLatinDigits } from "./jalali";
import type { ToneLabel } from "./labels";
import type { Downtime, Machine } from "../api/phase05";
import type { MaintenanceOrder, MeasuringInstrument } from "../api/phase07";

/** Topic of the decisions the PHASE_07 rule gates name. */
export const DECISION7: Readonly<Record<string, string>> = {
  "DEC-018": "کار بدون شبکه، دستگاه و برچسب",
  "DEC-113": "عدد SWU و اعتبار کار",
  "DEC-114": "یک سفارش در دو خط",
  "DEC-115": "ضایعات و جایگزین",
  "DEC-116": "شرط شروع کار",
  "DEC-117": "اصلاح ثبت اشتباه",
  "DEC-118": "تحویل شیفت",
  "DEC-119": "توقف خط و علت آن",
  "DEC-120": "حضور و کارکرد نفر",
  "DEC-121": "تابلوی عمومی سالن",
  "DEC-122": "مواد در کف سالن",
  "DEC-123": "لغو دستور کار آزادشده",
  "DEC-124": "دستور نگهداری و ابزار اندازه‌گیری",
  "DEC-158": "برگرداندن شمارش تحویل بین دو خط",
  "DEC-159": "ثبت دیرهنگام توقف خط",
  "DEC-160": "شروع کار روی خط دیگر",
  "DEC-161": "جایگزینی سرپرست غایب",
  "DEC-164": "باطل کردن توقف دیرهنگام",
};

/** Persian text of every refusal reason and start blocker (production/refusals.py R7; src/phase07.test.tsx pins the
 * list against the contract). */
export const REASON7: Readonly<Record<string, string>> = {
  REQUIRED: "این مقدار لازم است.",
  INVALID: "این مقدار درست نیست.",
  QUANTITY_NOT_INTEGER: "تعداد باید عدد صحیح باشد.",
  UOM_MISMATCH: "واحد با واحد سفارش یکی نیست.",
  TOO_MANY_PERSONS: "تعداد نفرات از حد این عملیات بیشتر است.",
  STATE_NOT_ALLOWED: "این اقدام در وضعیت فعلی مجاز نیست.",
  OUTPUT_EXCEEDS_INPUT: "بیشتر از تعدادی است که از مرحله قبل رسیده است.",
  BATCH_QTY_EXCEEDS_ORDER: "تعداد دسته از تعداد سفارش بیشتر است.",
  NODE_QUANTITY_NOT_COUNTABLE: "تعداد این قطعه در BOM عدد صحیح نیست.",
  CUT_QTY_MISMATCH: "تعداد برش با BOM یکی نیست.",
  SEPARATE_PIECES_NOT_CONFIRMED: "جدا بودن قطعه‌های دو عملیات هم‌زمان تأیید نشده است.",
  PACKAGE_NOT_RELEASED: "بسته فنی این سریال آزاد نشده است.",
  SERIAL_NOT_RELEASED: "این سریال هنوز برای برنامه آزاد نشده است.",
  SERIAL_CANCELLED: "سفارش مشتری این سریال لغو شده است.",
  WORK_ORDER_EXISTS: "برای این سریال دستور کار باز وجود دارد.",
  WORK_ORDER_ON_HOLD: "دستور کار متوقف است.",
  MATERIAL_NOT_ACCEPTED: "تحویل مواد این دسته به تولید ثبت نشده است.",
  MATERIAL_NOT_MEASURED: "این ماده در فهرست مواد اندازه‌گیری نیست؛ مصرف آن از روی BOM حساب می‌شود.",
  TRANSFER_NOT_RECEIVED: "خط هنوز این دسته را تحویل نگرفته است.",
  MACHINE_DOWN: "ماشین متوقف است.",
  TOOL_NOT_READY: "ابزار این عملیات آماده نیست.",
  BATCH_ON_QUALITY_HOLD: "دسته در توقف کیفی است.",
  LOT_ON_QUALITY_HOLD: "مواد این دسته در توقف کیفی است.",
  SKILL_NOT_APPROVED: "مهارت لازم این عملیات برای شما ثبت و تأیید نشده است.",
  SKILL_NOT_VALID: "اعتبار مهارت شما برای این عملیات تمام شده است.",
  WORK_ORDER_NOT_SETTLED: "تکلیف همه کالاهای این دستور کار روشن نیست.",
  SCRAP_USED_BY_REPLACEMENT: "برای این ضایعات جایگزین درخواست شده است.",
  REPLACEMENT_ALREADY_USED: "جایگزین مصرف شده است.",
  DISPOSITION_GOODS_RECEIVED: "کالا به انبار رسیده است؛ رأی کیفیت برنمی‌گردد.",
  DISPOSITION_REWORK_STARTED: "دوباره‌کاری شروع شده است.",
  DISPOSITION_UNITS_MOVED: "کالا به مرحله بعد رفته است.",
  DISPOSITION_REVERSED: "رأی کیفیت برگشت خورده است.",
  QUALITY_ENTRY_NOT_REVERSIBLE: "این ثبت کار کنترل کیفیت است و اینجا برنمی‌گردد.",
  WORK_ORDER_CLOSED: "دستور کار بسته است.",
  FINAL_GATE_UNCLEAR: "کنترل نهایی در مسیر عملیات روشن نیست.",
  RETURN_EXCEEDS_RETURNED_QTY: "از تعداد کالای برگشتی بیشتر است.",
  RETURN_BATCH_NOT_ALLOWED: "برای کالای برگشتی مجاز نیست.",
  RECEIPT_EXCEEDS_FINISHED: "رسید از تعداد تمام‌شده بیشتر است.",
  RECEIPT_EXCEEDS_RELEASED: "رسید از تعداد آزادشده کیفیت بیشتر است.",
  RECEIPT_CONTENT_DIFFERS: "این رسید قبلاً با محتوای دیگری ثبت شده است.",
  RECEIPT_REVERSED: "رسید برگشت خورده است.",
  QC_RELEASE_UNKNOWN: "آزادسازی کیفیت پیدا نشد.",
  RECEIPT_GOODS_SENT_BACK: "کالای این رسید برگشت داده شده است.",
  GOODS_ALREADY_RECEIVED: "کالا به انبار رسیده است.",
  SPLIT_UNITS_NOT_FREE: "این تعداد برای تقسیم آزاد نیست.",
  SPLIT_TAKES_WHOLE_BATCH: "تقسیم، همه دسته را برمی‌دارد.",
  MERGE_BATCH_NOT_FREE: "این دسته برای ادغام آزاد نیست.",
  ENTRY_NOT_REVERSIBLE: "این ثبت برگشت‌پذیر نیست.",
  QUALITY_HOLD_UNKNOWN: "وضعیت توقف کیفی معلوم نیست (بخش کیفیت هنوز وصل نشده است).",
  PARALLEL_LINE_NEEDS_SPLIT_APPROVAL: "کار هم‌زمان در دو خط تأیید لازم دارد.",
  SPLIT_POINT_NOT_UNIFORM: "نقطه تقسیم دسته یکسان نیست.",
  BATCH_HAS_OPEN_WORK: "روی این دسته کار باز وجود دارد.",
  OPERATION_NOT_OPTIONAL: "این عملیات اختیاری نیست.",
  ALREADY_REVERSED: "این ثبت قبلاً برگشت خورده است.",
  REVERSAL_BREAKS_NEXT_OPERATION: "مرحله بعد از این تعداد استفاده کرده است.",
  REVERSAL_WINDOW_CLOSED: "اصلاح این ثبت اکنون با نقش شما نیست: تا تحویل شیفت، و حداکثر تا پایان همان روز، با خود اپراتور یا سرپرست خط است؛ بعد از آن فقط با مدیر تولید.",
  SUBMISSION_EXCEEDS_READY: "از تعداد آماده بیشتر است.",
  DISPOSITION_EXCEEDS_UNDECIDED: "از تعداد بی‌رأی بیشتر است.",
  DISPOSITION_CONTENT_DIFFERS: "این رأی قبلاً با محتوای دیگری ثبت شده است.",
  REWORK_EXCEEDS_OPEN: "از دوباره‌کاری باز بیشتر است.",
  REPLACEMENT_EXCEEDS_SCRAP: "جایگزین از ضایعات بیشتر است.",
  ISSUE_ALREADY_ACCEPTED: "این حواله قبلاً پذیرفته شده است.",
  CONSUMPTION_EXCEEDS_ACCEPTED: "مصرف از مواد پذیرفته‌شده بیشتر است.",
  COMPLETE_SETS_EXCEEDED: "از تعداد دست کامل بیشتر است.",
  UNITS_HANDED_OVER: "خط دیگری این تعداد را شمرده و تحویل گرفته است.",
  TRANSFER_UNITS_USED: "خط گیرنده همه این تعداد را مصرف کرده است؛ چیزی برای برگرداندن نمانده است.",
  CALENDAR_NOT_APPROVED: "تقویم کاری تأییدشده برای این خط و روز وجود ندارد.",
  SHIFT_ALREADY_OPEN: "شیفت امروز این خط قبلاً باز شده است.",
  SHIFT_CLOSED: "شیفت بسته شده است.",
  COMMAND_CANCELLED: "این ثبت رها شده بود و چیزی از آن ثبت نشد. اگر لازم است از نو ثبت کنید.",
  SHIFT_NOT_TODAY: "شیفت فقط در روز خودش باز یا برگردانده می‌شود.",
  HANDOVER_PENDING: "تحویل این شیفت قبلاً ثبت شده است.",
  NO_HANDOVER_WAITS: "هیچ تحویلی منتظر تأیید سرپرست این شیفت نیست؛ جایگزینی لازم نیست.",
  SUPERVISOR_NOT_OF_LINE: "این فرد اکنون سرپرست این خط نیست.",
  REASON_CODE_NOT_ACTIVE: "این علت در فهرست تأییدشده نیست.",
  MACHINE_DOWNTIME_REQUIRED: "این علت، توقف ثبت‌شده ماشین در نگهداری را لازم دارد.",
  STOP_OVERLAPS: "برای این زمان، توقف دیگری روی همین خط ثبت شده است.",
  WIP_NOT_DISPOSED: "تکلیف کار نیمه‌تمام روشن نیست.",
  LABEL_VOID: "برچسب باطل است.",
  DEVICE_REVOKED: "دستگاه باطل شده است.",
  OFFLINE_TIME_IMPLAUSIBLE: "ساعت دستگاه درست نیست.",
  OFFLINE_ACTIVITY_CHANGED: "کار در این فاصله تغییر کرده است.",
  SHARED_UNIT_ROUTE_NOT_SUPPORTED: "این شکل کار هم‌زمان روی یک قطعه شمردنی نیست.",
  OPERATION_UNIT_UNCLEAR: "معلوم نیست دو عملیات روی یک قطعه هستند یا نه.",
  OPERATION_ON_BUILT_IN_PART: "این قطعه قبلاً در محصول سوار شده است.",
  PART_RATIO_NOT_WHOLE: "نسبت تعداد قطعه‌ها عدد صحیح نیست.",
  LAST_OPERATION_UNCLEAR: "آخرین عملیات مسیر روشن نیست.",
  UNIT_POSITION_UNCLEAR: "معلوم نیست قطعه کدام عملیات هم‌زمان را گذرانده است؛ سرپرست خط آن را ثبت کند.",
  ALTERNATIVE_NOT_CHOSEN: "از عملیات جایگزین یکی انتخاب نشده است.",
  PLAN_NOT_COMMITTED: "برنامه تأییدشده ندارد (هشدار؛ مانع شروع نیست).",
  OFFLINE_NOT_ALLOWED: "بدون شبکه چیزی ثبت نمی‌شود.",
  OFFLINE_LIMITS_NOT_SET: "حد زمان کار بدون شبکه تعیین نشده است.",
  OFFLINE_OUT_OF_ORDER: "ترتیب ثبت‌های دستگاه به هم خورده است.",
  OFFLINE_EARLIER_CONFLICT: "ثبت قبلی همین کار منتظر تصمیم است.",
  OPERATION_HAS_NO_LINE: "خط این عملیات تعیین نشده است.",
  STATION_ON_OTHER_LINE: "این ایستگاه روی خط دیگری است.",
  LINE_NOT_OWN: "این کار روی خط شما نیست؛ شروع یا ادامه آن با سرپرست همان خط است.",
  PERSON_HAS_NO_LINE: "خطی برای شما ثبت نشده است؛ تا ثبت خط، شروع یا ادامه کار فقط با سرپرست خط است.",
  CODE_ALREADY_USED: "این کد قبلاً استفاده شده است.",
  INTERFACE_NOT_CONNECTED: "بخش مربوط هنوز وصل نشده است.",
  SCRAP_NOT_CONFIRMED: "ضایعات شدن کالای برگشتی تأیید نشده است.",
  APPROVER_IS_REQUESTER: "تأییدکننده نباید درخواست‌کننده باشد.",
  RECEIVER_IS_SENDER: "تحویل‌گیرنده نباید تحویل‌دهنده باشد.",
  SUPERVISOR_HANDED_OVER: "کسی که شیفت قبل را تحویل داده است نمی‌تواند همان تحویل را تأیید کند.",
  SUPERVISOR_IS_MANAGER: "مدیر تولید نمی‌تواند خودش یا مدیر تولید دیگری را سرپرست جایگزین کند.",
  RESOLVER_IS_AUTHOR: "تعیین تکلیف با کسی جز ثبت‌کننده است.",
  DECIDER_IS_SUBMITTER: "رأی کیفیت با کسی جز تحویل‌دهنده است.",
  CANCELLER_IS_RELEASER: "لغو با کسی جز آزادکننده است.",
  OFFLINE_ACTOR_MISMATCH: "این ثبت از شخص دیگری است.",
  CREDIT_RULE_NOT_APPROVED: "قاعده اعتبار کار تصویب نشده است.",
  LINE_SPLIT_RULE_NOT_APPROVED: "قاعده کار در دو خط تصویب نشده است.",
  SCRAP_RULE_NOT_APPROVED: "قاعده ضایعات تصویب نشده است.",
  START_RULE_NOT_APPROVED: "قاعده شروع کار تصویب نشده است.",
  REVERSAL_RULE_NOT_APPROVED: "قاعده اصلاح ثبت تصویب نشده است.",
  CANCEL_RULE_NOT_APPROVED: "قاعده لغو دستور کار تصویب نشده است.",
  OFFLINE_RULE_NOT_APPROVED: "قاعده کار بدون شبکه تصویب نشده است.",
  STOP_RULE_NOT_APPROVED: "قاعده توقف تصویب نشده است.",
  PERSONAL_DATA_RULE_NOT_APPROVED: "قاعده حضور و کارکرد تصویب نشده است.",
  BOARD_RULE_NOT_APPROVED: "قاعده تابلوی سالن تصویب نشده است.",
  MATERIAL_RULE_NOT_APPROVED: "قاعده مواد در سالن تصویب نشده است.",
  MAINTENANCE_RULE_NOT_APPROVED: "قاعده دستور نگهداری تصویب نشده است.",
  OWN_LINE_RULE_NOT_APPROVED: "قاعده شروع کار روی خط دیگر تصویب نشده است.",
  SEND_BACK_RULE_NOT_APPROVED: "قاعده برگرداندن شمارش تحویل بین دو خط تصویب نشده است.",
  LATE_STOP_RULE_NOT_APPROVED: "قاعده ثبت دیرهنگام توقف خط تصویب نشده است.",
  VOID_STOP_RULE_NOT_APPROVED: "قاعده باطل کردن توقف دیرهنگام تصویب نشده است.",
  SUPERVISOR_RULE_NOT_APPROVED: "قاعده جایگزینی سرپرست غایب تصویب نشده است.",
  IDEMPOTENCY_PAYLOAD_MISMATCH: "ثبت قبلی شما با مقدار دیگری به سرور رسیده است؛ فهرست ثبت‌ها را ببینید.",
};
/** The start blockers that forbid the person the line itself: they are true of a paused work too. */
export const LINE_BLOCKERS: readonly string[] = ["LINE_NOT_OWN", "PERSON_HAS_NO_LINE", "OWN_LINE_RULE_NOT_APPROVED"];
export function reason7(code: string): string {
  return REASON7[code] ?? code;
}

export const ENTRY_KIND: Record<string, ToneLabel> = {
  OUTPUT: { label: "خروجی سالم", tone: "success" },
  SCRAP: { label: "ضایعات", tone: "danger" },
  REWORK_OPEN: { label: "ارجاع به دوباره‌کاری", tone: "warning" },
};
export const ENTRY_STATUS: Record<string, ToneLabel> = {
  RECORDED: { label: "ثبت شده", tone: "success" },
  REVERSED: { label: "برگشت خورده", tone: "neutral" },
};
export const SHIFT_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "باز", tone: "success" },
  HANDOVER_PENDING: { label: "منتظر تأیید تحویل", tone: "warning" },
  CLOSED: { label: "بسته", tone: "neutral" },
  WITHDRAWN: { label: "برگردانده شده", tone: "neutral" },
};
export const HALL_STATE: Record<string, ToneLabel> = {
  RUNNING: { label: "در حال کار", tone: "success" },
  STOPPED: { label: "متوقف", tone: "danger" },
  NO_SHIFT: { label: "شیفت باز نشده", tone: "neutral" },
};
export const HALL_ALERT: Record<string, string> = {
  STOP_OPEN: "توقف باز",
  MACHINE_DOWN: "خرابی ماشین",
  BATCH_ON_QUALITY_HOLD: "دسته در توقف کیفی",
};

/** Why there is no SWU figure: one text for every place that waits for it (DEC-113 (a)). */
export const NO_SWU = "تعیین نشده";
export const NO_SWU_WHY = "عدد SWU هنوز داده نشده است؛ تا آن زمان درصد و معادل حساب نمی‌شود.";

/** A whole number of pieces from what a person typed: Persian, Arabic-Indic or Latin digits. Anything else, zero, or more
 * than the contract allows is null; nothing is rounded or guessed. */
export function pieces(text: string, min = 1): number | null {
  const t = toLatinDigits(text.trim());
  if (!/^[0-9]{1,8}$/.test(t)) return null;
  const v = Number(t);
  return v >= min && v <= 1_000_000 ? v : null;
}

/** A decimal text of minutes as typed ("۴۵۰", "450.5", "۴۵۰٫۵"), or null. */
export function minutesInput(text: string): string | null {
  const t = toLatinDigits(text.trim()).replace("٫", ".");
  return /^[0-9]{1,8}(\.[0-9]{1,4})?$/.test(t) ? t : null;
}

const clock = new Intl.DateTimeFormat("fa-IR-u-nu-arabext", { timeZone: DISPLAY_TIME_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
/** «۰۸:۳۰» in Asia/Tehran. */
export function clockFa(iso: string | null | undefined): string {
  if (!iso || Number.isNaN(Date.parse(iso))) return "—";
  return toFaDigits(clock.format(new Date(iso)));
}
/** Person-minutes, shortened to a tenth for reading; the exact text goes to the tooltip. */
export function minutesFa(v: string | null | undefined): string {
  if (!v || !/^[0-9]+(\.[0-9]+)?$/.test(v)) return "—";
  return toFaDigits(String(Math.round(Number.parseFloat(v) * 10) / 10)).replace(".", "٫");
}

/** Minutes of the union of the stops inside [from, now]: two stops at the same time count once. */
export function stopMinutes(stops: readonly { started_at: string; ended_at: string | null }[], from: string, now: string): number {
  const lo = Date.parse(from);
  const hi = Date.parse(now);
  const spans = stops
    .map((s) => [Math.max(lo, Date.parse(s.started_at)), Math.min(hi, s.ended_at ? Date.parse(s.ended_at) : hi)] as const)
    .filter(([a, b]) => b > a)
    .sort((x, y) => x[0] - y[0]);
  let total = 0;
  let end = lo;
  for (const [a, b] of spans) {
    if (b <= end) continue;
    total += b - Math.max(a, end);
    end = b;
  }
  return Math.floor(total / 60_000);
}

/** A Latin text (a batch number) kept together inside a Persian one, where no element can stand: options, labels. */
export const ltr = (x: string): string => `\u2066${x}\u2069`;
/** A name in a plain text, with the username beside it when the server marks that somebody else has the same name (REV-1964). */
export const nameText = (name: string, mark?: string | null, kind?: MarkKind): string => (mark ? `${name} (${MARK_FA[kind ?? "UNKNOWN"]} ${ltr(mark)})` : name);
/** What the mark of a person is. The server sends only the mark; the kind is known where the list of people is read too: who
 * has an account is marked by his username, everybody else by his crew (backend workforce/namesakes.py). */
export type MarkKind = "USERNAME" | "CREW" | "UNKNOWN";
export const MARK_FA: Readonly<Record<MarkKind, string>> = { USERNAME: "نام کاربری", CREW: "گروه", UNKNOWN: "نشان" };
/** Both lists must agree: one of them may be a minute older than the other. */
export const markKind = (member: { user_id: string | null; crew_code: string | null } | undefined, mark: string | null | undefined): MarkKind =>
  !member || !mark ? "UNKNOWN" : member.user_id === null ? (mark === member.crew_code ? "CREW" : "UNKNOWN") : mark === member.crew_code ? "UNKNOWN" : "USERNAME";
/** Beside two people of one name whom nothing tells apart. */
export const TWIN_SHORT = "هم‌نام، بدون نشان";
export const NO_TWIN_MARK = "هم‌نام؛ سامانه نشانی برای جدا کردن ندارد. با ثبت گروه کاری جدا می‌شوند.";
/** One kind of yeh, kaf, space and case: when two names are the same for the server. */
export const plainName = (s: string): string => s.replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/\u200c/g, " ").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
/** Those of a list who have no mark although somebody else in it has the same name. */
export function twinsOf(people: readonly { id: string; name: string; mark?: string | null | undefined }[]): ReadonlySet<string> {
  const ids = new Map<string, Set<string>>();
  for (const p of people) { const k = plainName(p.name); ids.set(k, (ids.get(k) ?? new Set()).add(p.id)); }
  return new Set(people.filter((p) => !p.mark && (ids.get(plainName(p.name))?.size ?? 0) > 1).map((p) => p.id));
}

/** «08:30» of what a person typed («۸:۳۰», "8:30"), or null. */
export function hhmm(text: string): string | null {
  const m = /^([01]?[0-9]|2[0-3]):([0-5][0-9])$/.exec(toLatinDigits(text.trim()));
  return m ? `${(m[1] ?? "").padStart(2, "0")}:${m[2] ?? ""}` : null;
}

/** Start and end of a stop of an earlier day, in the time of the factory (UTC+03:30). An end that is not after the start
 * belongs to the next day; an empty end: it still runs. Null while something is missing or wrong. */
export function lateSpan(day: string | null, start: string, end: string | null): { started_at: string; ended_at?: string; nextDay: boolean } | null {
  const at = (t: string) => { const c = hhmm(t); return c && day ? Date.parse(`${day}T${c}:00+03:30`) : Number.NaN; };
  const a = at(start);
  if (Number.isNaN(a)) return null;
  if (end === null) return { started_at: new Date(a).toISOString(), nextDay: false };
  const b = at(end);
  if (Number.isNaN(b) || a === b) return null;
  return { started_at: new Date(a).toISOString(), ended_at: new Date(b > a ? b : b + 86_400_000).toISOString(), nextDay: b < a };
}

/** A stop that counts: neither cancelled nor voided. */
export const stopCounts = (s: { status: string }): boolean => s.status === "OPEN" || s.status === "RESOLVED";

/** Did this machine stand at some moment of that time? The rule of the server for a late stop: the end itself does not count. */
export const stoodThen = (stop: { start_at: string; actual_recovery_at: string | null }, time: { started_at: string; ended_at?: string }): boolean =>
  (stop.actual_recovery_at === null || Date.parse(stop.actual_recovery_at) > Date.parse(time.started_at)) && (time.ended_at === undefined || Date.parse(stop.start_at) < Date.parse(time.ended_at));

// ------------------------------------------------------------------------------------------- maintenance (51)
export const ORDER_KIND: Record<string, string> = { REPAIR: "تعمیر", PLANNED_SERVICE: "سرویس" };
export const ORDER_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "باز", tone: "warning" },
  DONE: { label: "پایان‌یافته", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const CALIBRATION: Record<string, ToneLabel> = {
  FAILED: { label: "مردود", tone: "danger" },
  EXPIRED: { label: "منقضی", tone: "danger" },
  NEVER_CALIBRATED: { label: "کالیبره نشده", tone: "warning" },
  VALID: { label: "معتبر", tone: "success" },
};
export const NO_CERTIFICATE = "بدون گواهی";
/** Persian names of the fields the server refuses on page 51. */
export const FIELD51: Readonly<Record<string, string>> = {
  machine_id: "ماشین",
  machine_downtime_id: "توقف مرتبط",
  due_on: "روز برنامه",
  description: "شرح",
  qty: "مقدار",
  uom: "واحد",
  material_id: "ماده",
  result_note: "نتیجه کار",
  completed_at: "زمان پایان",
  reason: "دلیل",
  status: "وضعیت",
  spare_parts: "قطعه‌ها",
  instrument_no: "شماره ابزار",
  title_fa: "نام ابزار",
  instrument_id: "ابزار",
  calibrated_on: "روز کالیبراسیون",
  valid_until: "پایان اعتبار",
  result: "نتیجه",
  certificate_document_revision_id: "گواهی",
  reason_text: "شرح",
  start_at: "شروع توقف",
  estimated_recovery_at: "برآورد بازگشت",
  actual_recovery_at: "زمان واقعی بازگشت",
  note: "یادداشت",
};

export const machineCode = (machines: readonly Machine[], id: string): string => machines.find((m) => m.machine_id === id)?.code ?? id.slice(0, 8);

/** A quantity as typed ("۲٫۵", "2.5") as decimal text of the contract, or null; nothing is rounded. */
export function quantityInput(text: string): string | null {
  const t = toLatinDigits(text.trim()).replace("٫", ".");
  return /^[0-9]{1,18}(\.[0-9]{1,6})?$/.test(t) && /[1-9]/.test(t) ? t : null;
}
/** «۲٫۵» of "2.500000". */
export function quantityFa(v: string): string {
  return toFaDigits(v.includes(".") ? v.replace(/0+$/, "").replace(/\.$/, "") : v).replace(".", "٫");
}
const DAY_MS = 86_400_000;
/** Whole days from one ISO day to another. */
export const daysBetween = (from: string, to: string): number => Math.round((Date.parse(to) - Date.parse(from)) / DAY_MS);

const isService = (o: MaintenanceOrder) => o.status === "OPEN" && o.kind === "PLANNED_SERVICE";
/** Planned service of the next seven days: open service orders by their day and recorded service stops; a stop that belongs
 * to a counted order is not counted again. `late`: orders whose day is over; `undated`: orders without a day. */
export function servicesAhead(orders: readonly MaintenanceOrder[], stops: readonly Downtime[], today: string, now: number) {
  const mine = orders.filter(isService);
  const days = (o: MaintenanceOrder) => (o.due_on === null ? null : daysBetween(today, o.due_on));
  const soon = mine.filter((o) => { const d = days(o); return d !== null && d >= 0 && d <= 7; });
  const linked = new Set(soon.map((o) => o.machine_downtime_id));
  const ahead = stops.filter((s) => s.kind === "PLANNED_SERVICE" && Date.parse(s.start_at) > now && Date.parse(s.start_at) <= now + 7 * DAY_MS && !linked.has(s.downtime_id));
  return { soon: soon.length + ahead.length, late: mine.filter((o) => (days(o) ?? 0) < 0).length, undated: mine.filter((o) => o.due_on === null).length };
}
/** The nearest planned service of a machine: the day of an order or the start of a recorded stop. */
export function nextServiceOf(machineId: string, orders: readonly MaintenanceOrder[], stops: readonly Downtime[], today: string, now: number): { day: string; late: boolean } | { at: string } | "UNDATED" | null {
  const mine = orders.filter((o) => isService(o) && o.machine_id === machineId);
  const day = mine.flatMap((o) => (o.due_on === null ? [] : [o.due_on])).sort()[0];
  const stop = stops.filter((s) => s.machine_id === machineId && s.kind === "PLANNED_SERVICE" && Date.parse(s.start_at) > now).map((s) => s.start_at).sort((a, b) => Date.parse(a) - Date.parse(b))[0];
  if (day !== undefined && (stop === undefined || Date.parse(`${day}T00:00:00+03:30`) <= Date.parse(stop))) return { day, late: day < today };
  if (stop !== undefined) return { at: stop };
  return mine.length > 0 ? "UNDATED" : null;
}

const RANK: Record<string, number> = { FAILED: 0, EXPIRED: 1, NEVER_CALIBRATED: 2, VALID: 3 };
/** What needs attention first, then the validity that ends first; retired instruments last. */
export function byUrgency(a: MeasuringInstrument, b: MeasuringInstrument): number {
  const rank = (i: MeasuringInstrument) => (i.status === "RETIRED" ? 9 : (RANK[i.calibration_state] ?? 4));
  return rank(a) - rank(b) || (a.calibration_valid_until ?? "").localeCompare(b.calibration_valid_until ?? "") || a.instrument_no.localeCompare(b.instrument_no);
}

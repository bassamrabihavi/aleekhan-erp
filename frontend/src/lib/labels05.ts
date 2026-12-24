// Persian labels and pure helpers of the PHASE_05 pages (MOCK_UI_BINDING §10). Machine values stay in the API.
// Minutes and quantities arrive as decimal TEXT; sums are exact (scaled BigInt), an unknown (null) value never
// becomes 0: a sum with any unknown part is unknown. Person-minutes and machine-minutes are never added together.
import { toFaDigits, DISPLAY_TIME_ZONE } from "./format";
import type { ToneLabel } from "./labels";

export const UNKNOWN_MIN = "نامشخص — تقویم/زمان تأییدشده ندارد";

// ----------------------------------------------------------------------------------------- decimals
const SCALE = 6;
function toScaled(v: string): bigint | null {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(v.trim());
  if (!m) return null;
  const frac = (m[3] ?? "").slice(0, SCALE).padEnd(SCALE, "0");
  const n = BigInt(m[2] ?? "0") * 10n ** BigInt(SCALE) + BigInt(frac || "0");
  return m[1] === "-" ? -n : n;
}
function fromScaled(n: bigint): string {
  const neg = n < 0n;
  const a = neg ? -n : n;
  const base = 10n ** BigInt(SCALE);
  const int = a / base;
  const frac = (a % base).toString().padStart(SCALE, "0").replace(/0+$/, "");
  return `${neg ? "-" : ""}${int.toString()}${frac ? `.${frac}` : ""}`;
}
/** Exact sum of decimal texts; null when the list is empty or any value is null / not a decimal. */
export function decSum(values: readonly (string | null | undefined)[]): string | null {
  if (values.length === 0) return null;
  let acc = 0n;
  for (const v of values) {
    if (v === null || v === undefined) return null;
    const s = toScaled(v);
    if (s === null) return null;
    acc += s;
  }
  return fromScaled(acc);
}
/** a - b (null if either is unknown). */
export function decSub(a: string | null, b: string | null): string | null {
  if (a === null || b === null) return null;
  const x = toScaled(a);
  const y = toScaled(b);
  return x === null || y === null ? null : fromScaled(x - y);
}
/** a / b as a share (0..n); null when unknown or b is 0. */
export function decShare(a: string | null, b: string | null): number | null {
  if (a === null || b === null) return null;
  const x = Number(a);
  const y = Number(b);
  if (!Number.isFinite(x) || !Number.isFinite(y) || y === 0) return null;
  return x / y;
}
/** Decimal text in Persian digits with thousands separators; null -> null. */
export function faDec(v: string | null | undefined): string | null {
  if (v === null || v === undefined) return null;
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(v);
  if (!m) return toFaDigits(v);
  const int = (m[2] ?? "0").replace(/\B(?=(\d{3})+(?!\d))/g, "٬");
  return toFaDigits(`${m[1] === "-" ? "−" : ""}${int}${m[3] ? `٫${m[3]}` : ""}`);
}
/** Signed delta («+۱۲۰» / «−۴۰»); null -> null. */
export function faDelta(v: string | null | undefined): string | null {
  if (v === null || v === undefined) return null;
  const f = faDec(v);
  return f === null ? null : v.startsWith("-") ? f : `+${f}`;
}
/** Minutes with their unit; unknown is stated, never 0. */
export function minutesText(v: string | null | undefined, unit: "person" | "machine"): string {
  const f = faDec(v);
  if (f === null) return UNKNOWN_MIN;
  return `${f} ${unit === "person" ? "نفر-دقیقه" : "ماشین-دقیقه"}`;
}
export function pctText(share: number | null): string {
  return share === null ? "نامشخص" : `${toFaDigits(Math.round(share * 100))}٪`;
}

// ----------------------------------------------------------------------------------------- time
const hm = new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-arabext", { timeZone: DISPLAY_TIME_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const dayShort = new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-arabext", { timeZone: DISPLAY_TIME_ZONE, weekday: "short", day: "numeric", month: "short" });
/** «۰۸:۳۰» in Asia/Tehran. */
export function faTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : toFaDigits(hm.format(d));
}
/** «د ۱۲ اسف» style short day label in Asia/Tehran. */
export function faDay(ms: number): string {
  return toFaDigits(dayShort.format(new Date(ms)));
}
const TEHRAN_OFFSET_MS = 3.5 * 3_600_000; // Asia/Tehran has no DST since 2022
/** Local (Tehran) midnight of the day containing `ms`, as epoch ms. */
export function tehranMidnight(ms: number): number {
  const local = ms + TEHRAN_OFFSET_MS;
  return local - (((local % 86_400_000) + 86_400_000) % 86_400_000) - TEHRAN_OFFSET_MS;
}
/** ISO date (YYYY-MM-DD) of Tehran local day -> UTC timestamp of its midnight. */
export function tehranDayStartIso(isoDate: string): string {
  return new Date(Date.parse(`${isoDate}T00:00:00+03:30`)).toISOString().replace(/\.\d{3}Z$/, "Z");
}
/** Tehran local date (YYYY-MM-DD) of an epoch ms. */
export function tehranIsoDate(ms: number): string {
  return new Date(ms + TEHRAN_OFFSET_MS).toISOString().slice(0, 10);
}
/** A datetime-local value (Tehran wall time) -> UTC RFC 3339, null if empty / invalid. */
export function localInputToUtc(v: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(v)) return null;
  const ms = Date.parse(`${v}:00+03:30`);
  return Number.isNaN(ms) ? null : new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}
/** UTC -> datetime-local value in Tehran wall time. */
export function utcToLocalInput(iso: string): string {
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? "" : new Date(ms + TEHRAN_OFFSET_MS).toISOString().slice(0, 16);
}

// ----------------------------------------------------------------------------------------- enums
export const PROGRAM_KIND: Record<string, string> = { SEASON: "فصل", MONTH: "ماه", WEEK: "هفته", CAMPAIGN: "کمپین" };
export const VERSION_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  SUBMITTED: { label: "ارسال برای تأیید", tone: "info" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  CLOSED: { label: "بسته", tone: "neutral" },
};
export const SCENARIO_KIND: Record<string, ToneLabel & { hint: string }> = {
  WHAT_IF: { label: "سناریو — تعهد نمی‌سازد (WHAT_IF)", tone: "warning", hint: "فقط برای مقایسه؛ هرگز به برنامه متعهد یا تعهد تحویل تبدیل نمی‌شود." },
  WHAT_IF_UNVERIFIED: { label: "بدون زمان تأییدشده — فقط مقایسه", tone: "warning", hint: "از برآورد برنامه‌ریزی به‌جای استاندارد منتشرشده استفاده می‌کند و هرگز اعمال نمی‌شود." },
  COMMIT_CANDIDATE: { label: "نامزد تعهد (COMMIT_CANDIDATE)", tone: "info", hint: "پس از تأیید مدیر برنامه‌ریزی (فرد دیگر) قابل اعمال به‌عنوان برنامه متعهد است؛ تعهدها تا تصویب قواعد فقط موقت (TENTATIVE) هستند." },
  REPAIR: { label: "ترمیم برنامه (REPAIR)", tone: "info", hint: "ترمیم برنامه متعهد؛ برنامه متعهد مستقیم ویرایش نمی‌شود." },
};
export const RUN_STATE: Record<string, ToneLabel> = {
  QUEUED: { label: "در صف حل‌کننده", tone: "info" },
  RUNNING: { label: "در حال حل", tone: "info" },
  CANCEL_REQUESTED: { label: "درخواست لغو", tone: "warning" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
  SUCCEEDED: { label: "پایان یافت", tone: "success" },
  FAILED: { label: "ناموفق", tone: "danger" },
};
/** Solver status with the gap; never «بهینه» after a time limit (TC14). */
export function solverText(status: string | null, stop: string | null, gap: string | null): string {
  if (status === null) return "هنوز نتیجه‌ای ندارد";
  if (status === "OPTIMAL" && stop !== "TIME_LIMIT") return "بهینه (اثبات‌شده)";
  if (status === "FEASIBLE" || (status === "OPTIMAL" && stop === "TIME_LIMIT")) {
    const g = gap !== null && Number.isFinite(Number(gap)) ? ` — فاصله ${faDec((Number(gap) * 100).toFixed(1)) ?? ""}٪` : " — فاصله نامشخص";
    return `قابل‌اجرا، بهینگی اثبات نشده${g}`;
  }
  if (status === "INFEASIBLE") return "ناممکن با محدودیت‌های فعلی";
  return `بدون جواب (${status})`;
}
export const APPROVAL: Record<string, ToneLabel> = {
  NONE: { label: "تأییدنشده", tone: "neutral" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const COMMIT_STATUS: Record<string, ToneLabel> = {
  ON_TRACK: { label: "طبق برنامه", tone: "success" },
  AT_RISK: { label: "در معرض ریسک", tone: "warning" },
  LATE: { label: "دیرکرد", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const FIRMNESS: Record<string, ToneLabel> = {
  FIRM: { label: "قطعی (FIRM)", tone: "success" },
  TENTATIVE: { label: "موقت (TENTATIVE)", tone: "warning" },
};
export const UNVERIFIED: Record<string, string> = {
  MATERIAL: "مواد هنوز بررسی نشده",
  QUALITY_HOLD: "کیفیت هنوز بررسی نشده",
  WIP_PROGRESS: "پیشرفت هنوز بررسی نشده",
  TOOL_PROMISE: "وعده ابزار",
};
export const BLOCKED_REASON: Record<string, string> = {
  NO_APPROVED_STANDARD: "استاندارد زمان منتشرشده ندارد",
  CALENDAR_NOT_APPROVED: "تقویم تأییدشده ندارد",
  TOOL_NOT_AVAILABLE: "ابزار در دسترس نیست",
};
export const FT_STATUS: Record<string, ToneLabel> = {
  REQUESTED: { label: "درخواست‌شده", tone: "info" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  WITHDRAWN: { label: "انصراف", tone: "neutral" },
  EXPIRED: { label: "منقضی", tone: "neutral" },
};
export const DECISION_KIND: Record<string, { title: string; href: string; action: string }> = {
  FAST_TRACK: { title: "درخواست مسیر سریع (Fast Track)", href: "#/planning/schedule", action: "مشاهده درخواست و تصمیم" },
  RESOURCE_TRANSFER: { title: "پیشنهاد انتقال منابع بین خطوط", href: "#/planning/scenarios", action: "مقایسه سناریوها" },
  SCENARIO_APPROVAL: { title: "تأیید نتیجه اجرای سناریو", href: "#/planning/scenarios", action: "بررسی نتیجه و تأیید" },
  CALENDAR_APPROVAL: { title: "تأیید نسخه تقویم کاری", href: "#/resources/calendars", action: "بررسی تقویم" },
  SKILL_APPROVAL: { title: "تأیید اعتبار مهارت", href: "#/work", action: "بررسی مهارت" },
};
export const MACHINE_STATUS: Record<string, ToneLabel> = {
  IN_SERVICE: { label: "در خدمت", tone: "success" },
  DOWN: { label: "متوقف", tone: "danger" },
  RETIRED: { label: "از رده خارج", tone: "neutral" },
};
export const DOWNTIME_KIND: Record<string, string> = {
  PLANNED_SERVICE: "سرویس برنامه‌ریزی‌شده",
  BREAKDOWN: "خرابی",
  CLEANING: "نظافت",
  RESERVED: "رزرو",
};
export const DOWNTIME_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "باز", tone: "warning" },
  RELEASED: { label: "آزادشده", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const SEVERITY: Record<string, ToneLabel> = {
  HARD: { label: "سخت", tone: "danger" },
  SOFT: { label: "نرم", tone: "warning" },
  WARNING: { label: "هشدار", tone: "warning" },
  BLOCKING: { label: "مانع", tone: "danger" },
};
export const RESOURCE_KIND: Record<string, string> = { PERSON: "نفر", MACHINE: "ماشین", TOOL: "ابزار", RACK: "قفسه", SKILL: "مهارت" };
export const CAL_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  SUBMITTED: { label: "ارسال برای تأیید", tone: "info" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const WEEKDAY: Record<number, string> = { 1: "دوشنبه", 2: "سه‌شنبه", 3: "چهارشنبه", 4: "پنجشنبه", 5: "جمعه", 6: "شنبه", 7: "یکشنبه" };

/** Short id for display (first 8 characters, LTR); the full id stays in the title. */
export function short(id: string | null | undefined): string {
  return id ? id.slice(0, 8) : "—";
}

/** PHASE_05 refusal reasons (errors[].code of planning/refusals.py R5) with a Persian text. Generic texts only:
 * the user sees why the action was refused, never the machine code alone (DEC-152 UAT). */
export const REASON5: Record<string, string> = {
  QUANTITY_FORMAT: "مقدار باید عدد اعشاری متنی و بزرگ‌تر از صفر باشد",
  INTERVAL_INVALID: "پایان بازه باید بعد از شروع آن باشد",
  HORIZON_TOO_LONG: "بازه برنامه از سقف مجاز طولانی‌تر است",
  OUTSIDE_HORIZON: "بازه انتقال باید درون افق سناریو باشد",
  TIME_LIMIT_OUT_OF_RANGE: "سقف زمان حل‌کننده بیرون از بازه مجاز است",
  PERIOD_OUTSIDE_PROGRAM: "دوره ردیف پیش‌بینی باید درون دوره برنامه باشد",
  UNIT_MISMATCH: "واحد با واحد خروجی نمی‌خواند (عدد با جفت یکی نیست)",
  FORECAST_LINE_OVERLAP: "این ردیف پیش‌بینی با ردیف دیگری از همین نسخه هم‌پوشانی دارد (همان استایل/مشتری در دوره هم‌پوشان)",
  OPEN_VERSION_EXISTS: "این برنامه یک نسخه باز (پیش‌نویس یا در تأیید) دارد",
  PROGRAM_VERSION_EMPTY: "نسخه برنامه هیچ ردیف پیش‌بینی ندارد",
  CONSUMPTION_PREVIEW_STALE: "پیش‌نمایش مصرف پیش‌بینی کهنه شده است؛ دوباره پیش‌نمایش بگیرید",
  CALENDAR_REVISION_EMPTY: "نسخه تقویم شیفت و الگوی هفتگی یا چرخشی ندارد",
  CALENDAR_NOT_APPROVED: "تقویم کاری تأییدشده نیست",
  SCENARIO_NOT_DRAFT: "این کار فقط روی سناریوی پیش‌نویس انجام می‌شود",
  SCENARIO_NOT_COMMITTABLE: "سناریوی فرضی هرگز به برنامه متعهد تبدیل نمی‌شود",
  RUN_ALREADY_ACTIVE: "این سناریو یک اجرای فعال دارد",
  RUN_NOT_FINISHED: "اجرا هنوز با موفقیت تمام نشده است",
  RUN_HAS_NO_PLAN: "اجرا برنامه قابل‌اجرا ندارد (ناممکن یا نامعلوم)",
  RUN_NOT_APPROVED: "اجرا هنوز تأیید نشده است",
  WARNINGS_NOT_ACKNOWLEDGED: "هشدارهای اجرا باید پیش از تأیید دیده و پذیرفته شوند",
  INPUT_SNAPSHOT_STALE: "داده‌های ورودی بعد از صف‌شدن اجرا تغییر کرده است؛ دوباره اجرا کنید",
  FROZEN_OPERATION_MOVED: "عملیات منجمد نباید جابه‌جا شود",
  NO_COMMITTED_SCHEDULE: "هنوز برنامه متعهدی برای ترمیم وجود ندارد",
  APPLY_SCOPE_INCOMPLETE: "اعمال این اجرا تعهدهای بیرون از دامنه سناریو را حذف می‌کند و پذیرفته نشد",
  TRANSFER_EFFECT_NOT_COMPUTED: "اثر این انتقال هنوز محاسبه نشده است؛ ابتدا سناریو را اجرا کنید تا اثر آن معلوم شود",
  TRANSFER_MEMBER_NOT_ON_DONOR_LINE: "این نفر در خط مبدأ انتقال نیست",
  TRANSFER_MACHINE_NOT_ON_DONOR_LINE: "این ماشین در خط مبدأ انتقال نیست",
  TRANSFER_EMPTY: "انتقال باید دست‌کم یک نفر یا یک ماشین داشته باشد",
  ESTIMATE_SCENARIO_NOT_UNVERIFIED: "برآورد برنامه‌ریزی فقط در سناریوی «بدون زمان تأییدشده» به کار می‌رود",
  FASTTRACK_ALREADY_OPEN: "این سریال یک درخواست مسیر سریع باز دارد",
  FASTTRACK_SERIAL_NOT_IN_DEMAND: "این سریال در تقاضای برنامه‌ریزی (ردیف سفارش ارسال‌شده) نیست",
  FASTTRACK_IMPACT_RUN_INVALID: "اجرای اثر باید یک اجرای موفق سناریوی فرضی با همین سریال باشد",
  MACHINE_IN_COMMITTED_SCHEDULE: "این ماشین در برنامه متعهد به کار رفته است",
  PERIOD_OVERLAP: "این دوره با دوره ثبت‌شده دیگری هم‌پوشانی دارد",
  APPROVER_IS_MAKER: "سازنده نمی‌تواند خودش تأیید کند",
  DECIDER_IS_PROPOSER: "پیشنهاددهنده نمی‌تواند خودش تصمیم بگیرد",
  APPROVER_IS_SCENARIO_CREATOR: "سازنده سناریو نمی‌تواند نتیجه آن را تأیید کند",
  FASTTRACK_RULE_NOT_APPROVED: "قاعده مسیر سریع تصویب نشده است (DEC-014)",
  IDEMPOTENCY_PAYLOAD_MISMATCH: "این درخواست با همان کلید اما محتوای دیگری قبلاً ارسال شده است",
};

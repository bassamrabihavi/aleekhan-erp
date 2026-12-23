// Persian labels of the PHASE_11 pages (11.5). Machine values stay in the API; an unknown code is shown as the code.
import type { RuleGroup, ScopeLevel, ValueType } from "../api/phase11";
import { toFaDigits } from "./format";
import type { ToneLabel } from "./labels";

/** Subject of the decisions PHASE_11 waits for (control/decisions; no answer is implied). */
export const DECISION_FA11: Readonly<Record<string, string>> = {
  "DEC-024": "توقف اجباری یک پردازش",
  "DEC-134": "چه کسی کدام اقدام پلتفرم را انجام دهد",
  "DEC-135": "بازگشت به نسخه قبلی یک قاعده با تأیید چند نفر",
  "DEC-136": "فیلدهای پویا و چیدمان فرم‌ها",
  "DEC-138": "پیشنهادهای دستیار",
  "DEC-139": "اجرای دوباره پردازش و رسیدگی به رویداد شکست‌خورده از وب",
  "DEC-140": "تأمین‌کننده، قرارداد و سقف هزینه دستیار",
  "DEC-142": "مدت نگهداری تاریخچه سلامت",
  "DEC-144": "اولویت دو دامنه هم‌زمان یک قاعده",
};

/** Persian text of the PHASE_11 refusal reasons (errors[].code; backend rules/refusals.py R11). */
export const REASON11: Readonly<Record<string, string>> = {
  ALREADY_EXISTS: "از قبل وجود دارد.",
  NO_CHANGE: "تغییری داده نشده است.",
  RULE_EXPRESSION_INVALID: "ساختار فرمول درست نیست.",
  RULE_EXPRESSION_CYCLE: "فرمول‌ها به‌صورت حلقه به هم وابسته‌اند.",
  RULE_UOM_MISMATCH: "واحدها یکی نیستند؛ سامانه واحد را تبدیل نمی‌کند.",
  RULE_TYPE_MISMATCH: "نوع مقدارها با هم جور نیست.",
  RULE_EFFECTIVE_IN_PAST: "تاریخ اثر باید در آینده باشد.",
  RULE_INPUT_INVALID: "مقدار ورودی کم، ناشناخته یا بدشکل است.",
  RULE_SCOPE_INVALID: "دامنه معتبر نیست.",
  RULE_KEY_USED_AS_INPUT: "قاعده دیگری ورودی هم‌نام این کلید دارد.",
  STATE_NOT_ALLOWED: "این اقدام در وضعیت فعلی مجاز نیست.",
  RULE_GOLDEN_FAILED: "نمونه آزمون نتیجه مورد انتظار را نمی‌دهد.",
  RULE_GOLDEN_MISSING: "قاعده دست‌کم یک نمونه آزمون لازم دارد.",
  RULE_OWNED_BY_MODULE: "این قاعده فقط در ماژول خودش تغییر می‌کند.",
  REVISION_OUTDATED: "نسخه تازه‌تری برای همین دامنه منتشر شده است.",
  NOTHING_TO_RESTORE: "این نسخه منتشر نشده یا هم‌اکنون جاری است.",
  RULE_DIVISION_BY_ZERO: "تقسیم بر صفر رخ می‌دهد.",
  RULE_RESULT_OUT_OF_RANGE: "نتیجه بیرون از محدوده قابل ذخیره است.",
  JOB_NOT_RETRYABLE: "این اجرا قابل تکرار نیست (ناموفق یا لغوشده نیست، یا قبلاً تکرار شده است).",
  JOB_OWNED_BY_MODULE: "این پردازش فقط از صفحه ماژول خودش تکرار می‌شود.",
  JOB_FORCE_CANCEL_PROTECTED: "پردازش محافظت‌شده متوقف نمی‌شود.",
  APPROVER_IS_AUTHOR: "نویسنده نسخه نمی‌تواند آن را تأیید یا رد کند (DEC-111).",
  PUBLISHER_IS_AUTHOR: "نویسنده نسخه نمی‌تواند آن را منتشر کند (DEC-111).",
  RULE_DECISION_NOT_APPROVED: "تصمیمی که این قاعده به آن تکیه دارد هنوز در فهرست تصمیم‌های تصویب‌شده سامانه نیست.",
  RULE_NOT_IN_FORCE: "نسخه جاری وجود ندارد.",
  GOVERNANCE_NOT_OPEN: "کارفرما هنوز درباره این اقدام تصمیم نگرفته است.",
  PROPOSAL_NOT_DECIDED: "کارفرما هنوز درباره این اقدام تصمیم نگرفته است.",
};

// --------------------------------------------------------------------------------------------------- rules (47)
export const RULE_GROUP: Readonly<Record<RuleGroup, string>> = {
  PLANNING: "برنامه‌ریزی",
  QUALITY: "کیفیت",
  SUPPLY: "تأمین",
  CODING: "کدگذاری",
  WAREHOUSE: "انبار",
  PRODUCTION: "تولید",
  COSTING: "بهای تمام‌شده",
  PLATFORM: "سامانه",
};
/** The four families of the mockup first, then the other families of the contract. */
export const GROUP_ORDER: readonly RuleGroup[] = ["PLANNING", "QUALITY", "SUPPLY", "CODING", "WAREHOUSE", "PRODUCTION", "COSTING", "PLATFORM"];
export const REVISION11: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  IN_REVIEW: { label: "منتظر تأیید", tone: "warning" },
  APPROVED: { label: "تأییدشده، منتظر انتشار", tone: "info" },
  PUBLISHED: { label: "منتشرشده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const SCOPE_LEVEL: Readonly<Record<ScopeLevel, string>> = { FACTORY: "کارخانه", UNIT: "واحد", LINE: "خط", PRODUCT: "محصول", STYLE: "استایل" };
export const VALUE_TYPE: Readonly<Record<ValueType, string>> = { DECIMAL: "عدد اعشاری", INTEGER: "عدد صحیح", BOOLEAN: "بله / خیر", TEXT: "متن", ENUM: "گزینه", DATE: "تاریخ" };
export const MODULE_FA: Readonly<Record<string, string>> = {
  product_identity: "هویت محصول",
  engineering: "مهندسی",
  planning: "برنامه‌ریزی",
};
/** Web page of a rule that belongs to another module; a rule that has no page there yet is not in this map. */
export const MODULE_PAGE: Readonly<Record<string, string>> = {
  product_code_rule: "#/code-rules",
  capacity_solver_rule_set: "#/planning/scenarios",
};
export const SIM_STATE: Record<string, ToneLabel> = {
  QUEUED: { label: "در صف محاسبه", tone: "info" },
  RUNNING: { label: "در حال محاسبه", tone: "info" },
  SUCCEEDED: { label: "محاسبه شد", tone: "success" },
  FAILED: { label: "محاسبه نشد", tone: "danger" },
};
export const SIM_DOMAIN: Readonly<Record<string, string>> = { ORDERS: "سفارش‌ها", PLANNING: "برنامه و تعهدها", WAREHOUSE: "انبار", PRODUCTION: "تولید", QUALITY: "کیفیت", COSTING: "بهای تمام‌شده" };
export const SIM_UNAVAILABLE: Readonly<Record<string, string>> = {
  NEEDS_PHASE_06: "به بخش انبار وصل نیست",
  NEEDS_PHASE_07: "به فاز ۷ (تولید) نیاز دارد",
  NEEDS_PHASE_08: "به فاز ۸ (کیفیت) نیاز دارد",
  NEEDS_PHASE_10: "به فاز ۱۰ (بهای تمام‌شده) نیاز دارد",
  INPUT_NOT_PROVIDED: "این بخش همه ورودی‌های قاعده را ندارد",
  UNIT_NOT_COMPARABLE: "واحد مقدارها یکی نیست",
};
const FIELD_FA: Readonly<Record<string, string>> = { scope: "دامنه", inputs: "ورودی‌ها", expression: "فرمول", result_type: "نوع نتیجه", result_uom: "واحد نتیجه", effective_from: "تاریخ اثر" };

/** Persian name of the changed part (the first element of a FieldChange path). */
export function changedPart(path: string): string {
  const head = /^[a-z_]+/.exec(path)?.[0] ?? path;
  return FIELD_FA[head] ?? head;
}

// ---------------------------------------------------------------------------------------------- operations (36)
export const SUBSYSTEM_STATE: Record<string, ToneLabel> = {
  UP: { label: "سالم", tone: "success" },
  DEGRADED: { label: "نیازمند بررسی", tone: "warning" },
  DOWN: { label: "از کار افتاده", tone: "danger" },
  UNKNOWN: { label: "نامعلوم", tone: "neutral" },
};
export const QUEUE_VERDICT: Record<string, ToneLabel> = {
  OK: { label: "عادی", tone: "success" },
  WARN: { label: "هشدار", tone: "warning" },
  CRITICAL: { label: "بحرانی", tone: "danger" },
};
export const HEALTH_REASON: Readonly<Record<string, string>> = {
  CHECK_FAILED: "پاسخ نداد",
  READING_FAILED: "اندازه‌گیری انجام نشد",
  NOT_MEASURED: "هنوز اندازه‌گیری نشده",
  RUNNER_LOST: "اجراکننده در میانه کار قطع شده",
  RUNNER_SILENT: "اجراکننده خبری نداده",
  RUNNER_NEVER_SEEN: "اجراکننده هنوز راه‌اندازی نشده",
  AI_GATEWAY_OFF: "دستیار خاموش است",
  AI_GATEWAY_SUSPENDED: "دستیار متوقف شده است",
  AI_LAST_REQUEST_FAILED: "آخرین پرسش ناموفق بود",
  DEAD_LETTER_PRESENT: "رویداد شکست‌خورده نهایی دارد",
  STALE_DISPATCHED: "رویداد ارسال‌شده بی‌پاسخ مانده",
  DUE_BACKLOG: "رویداد سررسیده در صف مانده",
  DELIVERY_STALE: "تحویل رویداد عقب افتاده",
  ORDERING_BLOCKED: "رویدادهای بعدی منتظر مانده‌اند",
  QUEUE_BACKLOG: "صف عقب افتاده",
  RUN_STALE: "اجرا نیمه‌کاره مانده",
  HOUSEKEEPING_FAILING: "کار نگهداری ناموفق دارد",
  HOUSEKEEPING_OVERDUE: "کار نگهداری عقب افتاده",
  IMPORT_APPLY_FAILED: "ثبت داده ورودی ناموفق بود",
  DXF_RUN_STALE: "خواندن نقشه نیمه‌کاره مانده",
  DXF_QUEUE_BACKLOG: "صف خواندن نقشه عقب افتاده",
  BOM_DRY_RUN_STALE: "خواندن آزمایشی BOM نیمه‌کاره مانده",
  BOM_DRY_RUN_RETRY_NEEDED: "خواندن آزمایشی BOM باید تکرار شود",
  CAPACITY_SOLVE_STALE: "حل ظرفیت نیمه‌کاره مانده",
  CAPACITY_SOLVE_BACKLOG: "صف حل ظرفیت عقب افتاده",
  PLANNING_INPUT_LOST: "ورودی برنامه‌ریزی از دست رفته",
};
export const reasonText = (codes: readonly string[]): string => codes.map((c) => HEALTH_REASON[c] ?? c).join("، ");

/** Age in words from seconds (null = nothing waits). */
export function ageText(seconds: number | null): string {
  if (seconds === null) return "—";
  if (seconds < 60) return `${toFaDigits(seconds)} ثانیه`;
  if (seconds < 3600) return `${toFaDigits(Math.floor(seconds / 60))} دقیقه`;
  if (seconds < 86_400) return `${toFaDigits(Math.floor(seconds / 3600))} ساعت`;
  return `${toFaDigits(Math.floor(seconds / 86_400))} روز`;
}

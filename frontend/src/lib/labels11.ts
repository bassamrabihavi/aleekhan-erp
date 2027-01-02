// Persian labels of the PHASE_11 pages (11.5). Machine values stay in the API; an unknown code is shown as the code.
import type { AiRequestState, FieldAccess, FieldType, RuleGroup, ScopeLevel, ValueType } from "../api/phase11";
import { formatJalaliDateTime, toFaDigits } from "./format";
import type { ToneLabel } from "./labels";

/** Subject of the decisions PHASE_11 waits for (control/decisions; no answer is implied). */
export const DECISION_FA11: Readonly<Record<string, string>> = {
  "DEC-134": "چه کسی کدام اقدام پلتفرم را انجام دهد",
  "DEC-135": "بازگشت به نسخه قبلی قاعده یا چیدمان و بازنشسته کردن فیلد با تأیید چند نفر",
  "DEC-138": "یادداشت پیشنهاد دستیار",
  "DEC-139": "اجرای دوباره پردازش و رسیدگی به رویداد شکست‌خورده از وب",
  "DEC-140": "تأمین‌کننده، قرارداد و سقف هزینه دستیار",
  "DEC-141": "داده‌های بیشتر برای دستیار (ظرفیت، توقف، کسری مواد و تولید)",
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
  JOB_FORCE_CANCEL_NOT_AVAILABLE: "هیچ پردازشی با زور متوقف نمی‌شود؛ از «پایان امن» استفاده کنید (DEC-024).",
  APPROVER_IS_AUTHOR: "نویسنده نسخه نمی‌تواند آن را تأیید یا رد کند (DEC-111).",
  PUBLISHER_IS_AUTHOR: "نویسنده نسخه نمی‌تواند آن را منتشر کند (قاعده‌ها: DEC-111، چیدمان و فیلد: DEC-136).",
  RULE_DECISION_NOT_APPROVED: "تصمیمی که این قاعده به آن تکیه دارد هنوز در فهرست تصمیم‌های تصویب‌شده سامانه نیست.",
  RULE_NOT_IN_FORCE: "نسخه جاری وجود ندارد.",
  LAYOUT_FIELD_NOT_PUBLISHED: "این فیلد منتشر نشده یا بازنشسته شده است.",
  LAYOUT_ACCESS_WIDENED: "ماژول اجازه ویرایش این فیلد را نمی‌دهد؛ چیدمان فقط می‌تواند محدودتر کند.",
  LAYOUT_REQUIRED_HIDDEN: "فیلد اجباری باید قابل ویرایش باشد؛ وگرنه کسی نمی‌تواند آن را پر کند.",
  LAYOUT_MANDATORY_MISSING: "ماژول این فیلد را لازم دارد؛ باید در چیدمان و قابل ویرایش باشد.",
  LAYOUT_CONDITION_INVALID: "شرط اجباری بودن باید نتیجه بله یا خیر بدهد و فقط از فیلدهای دیگر همین چیدمان استفاده کند.",
  LAYOUT_EFFECTIVE_IN_PAST: "تاریخ اثر باید در آینده باشد.",
  FORM_NOT_SUPPORTED: "فقط پنج فرم مشتری، محصول، استایل، سفارش و سریال تنظیم می‌شود.",
  FIELD_KEY_IS_BUILTIN: "ماژول فیلدی با همین کلید دارد.",
  FIELD_OPTIONS_INVALID: "فهرست گزینه‌ها یا فرم مرجع کامل نیست.",
  FIELD_CLASS_NOT_ALLOWED: "داده شخصی و حقوقی (S3) در فیلد فرم نمی‌آید.",
  FIELD_NOT_EDITABLE: "این فیلد در این فرم برای شما نیست.",
  FIELD_VALUE_INVALID: "مقدار با نوع فیلد جور نیست.",
  FIELD_REQUIRED: "این فیلد لازم است.",
  FIELD_MANDATORY_IN_USE: "چیدمان جاری این فیلد را اجباری کرده است؛ نخست چیدمان تازه منتشر شود.",
  FIELD_CONDITION_IN_USE: "شرط یک فیلد دیگر در چیدمان جاری یا آینده این فیلد را می‌خواند؛ نخست چیدمان تازه‌ای بدون آن شرط منتشر شود.",
  RECORD_NOT_EDITABLE: "این رکورد در وضعیت فعلی ویرایش نمی‌شود.",
  AI_PROVIDER_UNKNOWN: "این تأمین‌کننده در فهرست بررسی‌شده سامانه نیست.",
  AI_GATEWAY_OFF: "دستیار خاموش است.",
  AI_GATEWAY_SUSPENDED: "دستیار متوقف شده است.",
  AI_BUDGET_NOT_SET: "نخست مالک سقف هزینه را تعیین می‌کند.",
  AI_BUDGET_REACHED: "سقف هزینه این دوره پر شده است.",
  AI_QUOTA_EXCEEDED: "پرسش‌های باز یا پرسش‌های این ساعت به حد مجاز رسیده است.",
  AI_DATA_NOT_APPROVED: "کارفرما فرستادن این داده به دستیار را هنوز نپذیرفته است.",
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

/** One side of a FieldChange as a person reads it: a start time in the Jalali calendar of Tehran, the rest as it is. */
export function changedValue(path: string, value: string | null): string {
  if (value === null) return "—";
  return path === "effective_from" ? formatJalaliDateTime(value) : value;
}
export const sideDir = (path: string): "rtl" | "ltr" => (path === "effective_from" ? "rtl" : "ltr");

// ------------------------------------------------------------------------------------- fields and layouts (42)
/** The only five forms whose layout can be changed (DEC-136). */
export const FORM_SCOPE: Readonly<Record<string, string>> = { order: "سفارش", serial: "سریال", style: "استایل", product: "محصول", customer: "مشتری" };
/** Names of the places of a form. The API stores the key only; another key is shown as it is. */
export const ZONE: Readonly<Record<string, string>> = { order_spec: "مشخصات سفارش", product_spec: "مشخصات محصول", customer_spec: "مشخصات مشتری", more_info: "اطلاعات تکمیلی" };
export const HOME_ZONE: Readonly<Record<string, string>> = { order: "order_spec", serial: "order_spec", style: "product_spec", product: "product_spec", customer: "customer_spec" };
export const FIELD_TYPE: Readonly<Record<FieldType, string>> = { STRING: "متن", INTEGER: "عدد صحیح", DECIMAL: "عدد اعشاری", BOOLEAN: "بله / خیر", DATE: "تاریخ", ENUM: "انتخابی", REFERENCE: "ارجاع به رکورد" };
export const FIELD_ACCESS: Readonly<Record<FieldAccess, string>> = { EDITABLE: "قابل ویرایش", READ_ONLY: "فقط خواندنی", HIDDEN: "مخفی" };
export const FIELD_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  PUBLISHED: { label: "منتشرشده", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const RETIREMENT_STATUS: Record<string, ToneLabel> = {
  PENDING: { label: "منتظر نفر دوم", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  WITHDRAWN: { label: "پس‌گرفته‌شده", tone: "neutral" },
};
export const SECURITY_CLASS: Readonly<Record<string, string>> = { S0: "S0 · عمومی", S1: "S1 · داخلی", S2: "S2 · محرمانه", S3: "S3 · شخصی و حقوقی" };

// --------------------------------------------------------------------------------------------- assistant (45)
export const GATEWAY_STATE: Record<string, ToneLabel> = {
  OFF: { label: "خاموش", tone: "neutral" },
  ON: { label: "روشن", tone: "success" },
  SUSPENDED: { label: "متوقف‌شده", tone: "danger" },
};
export const AI_STATE: Record<AiRequestState, ToneLabel> = {
  NEEDS_CONFIRMATION: { label: "منتظر تأیید شما", tone: "warning" },
  QUEUED: { label: "در صف", tone: "info" },
  RUNNING: { label: "در حال پاسخ", tone: "info" },
  ANSWERED: { label: "پاسخ داده شد", tone: "success" },
  REFUSED: { label: "رد شد", tone: "danger" },
  FAILED: { label: "ناموفق", tone: "danger" },
  CANCELLED: { label: "لغو شد", tone: "neutral" },
};
export const AI_REFUSAL: Readonly<Record<string, string>> = {
  PROVIDER_DISABLED: "دستیار روشن نیست یا متوقف شده است.",
  TOOL_DENIED: "پاسخ به ابزاری نیاز داشت که مجوز آن را ندارید یا وجود ندارد.",
  DATA_CLASS_EXCLUDED: "پرسش درباره حقوق، قیمت، اطلاعات تماس یا داده دیگری است که هرگز به دستیار داده نمی‌شود.",
  INJECTION_SUSPECTED: "متن شبیه دستور به دستیار بود؛ متن‌ها فقط داده‌اند.",
  NO_SOURCE: "برای پاسخ منبعی در سامانه پیدا نشد؛ پاسخ بی‌منبع نشان داده نمی‌شود.",
  OUTPUT_BLOCKED: "پاسخ از کنترل خروجی رد نشد و نشان داده نمی‌شود.",
  QUOTA_EXCEEDED: "تعداد پرسش‌ها به حد مجاز رسیده است.",
  BUDGET_REACHED: "سقف هزینه تعیین نشده یا پر شده است.",
  PERSONAL_DATA_IN_QUESTION: "پرسش اطلاعات شخصی داشت؛ ذخیره و ارسال نشد.",
  WRITE_NOT_SUPPORTED: "دستیار چیزی را تغییر نمی‌دهد؛ تغییر را در صفحه خودش انجام دهید.",
};
export const AI_ERROR: Readonly<Record<string, string>> = {
  PROVIDER_UNREACHABLE: "تأمین‌کننده در دسترس نبود.",
  PROVIDER_TIMEOUT: "تأمین‌کننده در زمان مجاز پاسخ نداد.",
  PROVIDER_FAILED: "تأمین‌کننده خطا داد.",
  AI_TEXT_KEY_MISSING: "کلید متن این پرسش دیگر وجود ندارد.",
  AI_KEY_STORE_UNUSABLE: "محل نگهداری کلیدهای دستیار در دسترس نبود.",
  COST_REPORT_ABOVE_BOUND: "هزینه گزارش‌شده بیش از حد ممکن بود؛ دستیار خودش متوقف شد.",
};
/** A question that is still in the queue for a reason (REV-1245). */
export const WAITS: Readonly<Record<string, string>> = {
  AI_KEY_STORE_UNUSABLE: "فایل کلید متن آن خراب است. اگر فایل به‌زودی برگردد، پرسش فرستاده می‌شود؛ وگرنه بسته می‌شود.",
};
export const TOOL_CLOSED: Readonly<Record<string, string>> = {
  AI_DATA_NOT_APPROVED: "منتظر تصمیم کارفرما (DEC-141)",
  PHASE_06_GATE: "پس از پذیرش فاز ۶ (انبار)",
  GOVERNANCE_NOT_OPEN: "منتظر تصمیم کارفرما",
  PERMISSION_MISSING: "مجوز این داده را ندارید",
  TOOL_NOT_GRANTED: "برای نقش شما فعال نشده",
};
export const TOOL_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "منتظر تأیید", tone: "warning" },
  ACTIVE: { label: "فعال", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  REVOKED: { label: "قطع‌شده", tone: "neutral" },
};
export const TOOL_OUTCOME: Readonly<Record<string, string>> = { RETURNED: "داده برگشت", DENIED: "رد شد", INVALID_ARGUMENTS: "ورودی نادرست", FAILED: "ناموفق", TIMEOUT: "زمان تمام شد" };
export const BUDGET_STATE: Record<string, ToneLabel> = {
  NOT_SET: { label: "تعیین نشده", tone: "warning" },
  WITHIN: { label: "زیر سقف", tone: "success" },
  REACHED: { label: "سقف پر شده", tone: "danger" },
};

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
  RUNNER_SLOW: "اجراکننده زنده است ولی کند پیش می‌رود",
  AI_GATEWAY_OFF: "دستیار خاموش است",
  AI_GATEWAY_SUSPENDED: "دستیار متوقف شده است",
  AI_GATEWAY_COST_STOP: "سیستم به‌خاطر گزارش هزینه غیرعادی آن را متوقف کرد؛ فقط مالک دوباره روشن می‌کند",
  AI_TEXTS_OVERDUE: "متن‌های قدیمی پس از مهلت حذف نشده‌اند",
  AI_KEYS_OVERDUE: "کلید ماهانه متن‌های قدیمی پس از مهلت نابود نشده است",
  AI_KEY_STORE_UNUSABLE: "محل نگهداری کلیدهای دستیار در دسترس نیست",
  AI_LAST_REQUEST_FAILED: "آخرین پرسش ناموفق بود",
  DEAD_LETTER_PRESENT: "رویداد شکست‌خورده نهایی دارد",
  STALE_DISPATCHED: "رویداد ارسال‌شده بی‌پاسخ مانده",
  DUE_BACKLOG: "رویداد سررسیده در صف مانده",
  DELIVERY_STALE: "تحویل رویداد عقب افتاده",
  ORDERING_BLOCKED: "رویدادهای بعدی منتظر مانده‌اند",
  QUEUE_BACKLOG: "صف عقب افتاده",
  RUN_STALE: "اجرا نیمه‌کاره مانده",
  RUN_SLOW: "اجرا زنده است ولی طول کشیده",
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

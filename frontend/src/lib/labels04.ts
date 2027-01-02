// Persian labels of the PHASE_04 codes (contract 0.12.0-draft enums; engine refusal reasons of
// backend/platform_core/engineering/phase04_refusals.py). Unknown codes are shown as the code itself (LTR).
import type { ToneLabel } from "./labels";
import { PACKAGE_PROBLEM } from "./labels03";

export const REVISION4: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  SUBMITTED: { label: "ارسال برای تأیید", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const MATERIAL_STATUS: Record<string, ToneLabel> = {
  IMPORTED_UNVERIFIED: { label: "واردشده (بازبینی‌نشده)", tone: "info" },
  ACTIVE: { label: "فعال", tone: "success" },
  DISPUTED: { label: "مورد اختلاف", tone: "danger" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const ALIAS_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "پیشنهادی", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const CONVERSION_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "پیشنهادی", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const UNIT_GROUP: Record<string, string> = { COUNT: "تعداد", LENGTH: "طول", AREA: "مساحت", WEIGHT: "وزن", VOLUME: "حجم" };
export const OUTPUT_UOM: Record<string, string> = { PIECE: "عدد", PAIR: "جفت" };
export const NODE_KIND: Record<string, string> = { PRODUCT: "محصول", ASSEMBLY: "مجموعه", PART: "قطعه" };
export const WASTE_SOURCE: Record<string, ToneLabel> = {
  LINE: { label: "مقدار همین ردیف (با BOM تأیید می‌شود)", tone: "info" },
  RULE: { label: "قاعده پرت تأییدشده", tone: "success" },
  UNKNOWN: { label: "نامشخص", tone: "danger" },
};
export const RESOLUTION: Record<string, ToneLabel> = {
  RESOLVED: { label: "شناخته‌شده", tone: "success" },
  UNRESOLVED: { label: "شناخته‌نشده", tone: "warning" },
  CONFLICT: { label: "تعارض کد و نام", tone: "danger" },
};
export const LINE_ORIGIN: Record<string, string> = { MANUAL: "دستی", PROPOSED_IMPORT: "پیشنهاد از فایل", PROPOSED_DXF: "پیشنهاد از DXF" };
export const BOM_ORIGIN: Record<string, string> = { MANUAL: "دستی", COPY: "کپی از نسخه دیگر", LEGACY_IMPORT: "ورود از فایل قدیمی" };
export const OP_KIND: Record<string, string> = { MANUAL: "دستی", MACHINE: "ماشینی", WAIT: "انتظار", QC: "کنترل کیفیت", SETUP: "آماده‌سازی" };
export const RESOURCE_KIND: Record<string, string> = { SKILL: "مهارت", MACHINE_CLASS: "رده ماشین", TOOL_KIND: "نوع ابزار", RACK: "قفسه / خشک‌کن" };
export const STUDY_STATUS: Record<string, ToneLabel> = {
  STUDY_PLANNED: { label: "برنامه‌ریزی‌شده", tone: "neutral" },
  COLLECTING: { label: "در حال ثبت مشاهده", tone: "info" },
  CLOSED: { label: "بسته‌شده", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const STANDARD_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  UNDER_REVIEW: { label: "در بررسی", tone: "warning" },
  APPROVED: { label: "تأییدشده (منتشرنشده)", tone: "info" },
  PUBLISHED: { label: "منتشرشده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
/** DEC-011 item 7: a stored estimate is labelled «تخمین» and is never a delivery commitment. */
export const STANDARD_BASIS: Record<string, ToneLabel> = {
  MEASURED: { label: "اندازه‌گیری‌شده", tone: "success" },
  ESTIMATE: { label: "تخمین", tone: "warning" },
};
/** DEC-011 item 4: the allowance row of a standard (the fraction is the approved policy's data). */
export const ALLOWANCE_CLASS: Record<string, string> = {
  SEATED: "کار نشسته",
  STANDING: "کار ایستاده",
  HEAVY_OR_HOT: "کار سنگین یا گرم",
};
/** DEC-011 item 8: what needs a re-study; a material change alone does not (the server refuses it). */
export const RESTUDY_CAUSE: Record<string, string> = {
  MACHINE_OR_TOOL: "تغییر ماشین یا ابزار",
  METHOD: "تغییر روش کار",
  PERSON_COUNT: "تغییر تعداد نفر",
  PART_SHAPE: "تغییر شکل قطعه",
};
export const OBSERVATION_KIND: Record<string, string> = {
  REPETITIVE_UNIT: "تکرار واحد",
  BATCH: "دسته‌ای",
  SETUP: "آماده‌سازی",
  MANUAL: "دستی",
  MACHINE_ACTIVE: "کار ماشین",
  WAIT: "انتظار",
  REWORK: "دوباره‌کاری",
  SCRAP: "ضایعات",
  DOWNTIME: "توقف",
};
export const STUDY_TYPES = ["REPETITIVE_UNIT", "BATCH", "SETUP", "MANUAL", "MACHINE_ACTIVE", "WAIT"] as const;
export const SKILL_STATUS: Record<string, string> = { UNKNOWN: "نامعلوم", TRAINED: "آموزش‌دیده", LEARNER: "کارآموز" };
export const EXCLUSION: Record<string, ToneLabel> = {
  NONE: { label: "در تحلیل", tone: "success" },
  REQUESTED: { label: "درخواست حذف از تحلیل", tone: "warning" },
  APPROVED: { label: "حذف از تحلیل (تأییدشده)", tone: "neutral" },
  REJECTED: { label: "درخواست حذف رد شد", tone: "info" },
};
export const SHEET_STATUS: Record<string, ToneLabel> = {
  ISSUED: { label: "صادرشده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const MIRROR: Record<string, string> = { NONE: "بدون قرینه", PAIR_LEFT_RIGHT: "چپ و راست" };
export const VERDICT: Record<string, ToneLabel> = {
  MATCH: { label: "منطبق", tone: "success" },
  MISMATCH: { label: "مغایرت دارد", tone: "danger" },
  NO_PATTERN_PIECES: { label: "قطعه‌ای از الگوی DXF استخراج نشده", tone: "warning" },
};
export const DISCREPANCY: Record<string, string> = {
  PIECE_COUNT_MISMATCH: "تعداد قطعه‌های BOM و الگو برابر نیست",
  PART_NOT_IN_DXF: "قطعه BOM در الگو نیست",
  DXF_PIECE_NOT_IN_BOM: "قطعه الگو در BOM نیست",
  CUT_PART_WITHOUT_APPROVED_DIE: "قطعه برش بدون تیغه تأییدشده",
  DUPLICATE_LABEL: "برچسب تکراری",
  PIECE_WITHOUT_LABEL: "قطعه بدون برچسب",
};
export const CHANGE_KIND: Record<string, ToneLabel> = {
  ADDED: { label: "اضافه", tone: "success" },
  REMOVED: { label: "حذف", tone: "danger" },
  CHANGED: { label: "تغییر", tone: "warning" },
};
export const MATCH_BASIS: Record<string, string> = {
  APPROVED_ALIAS: "نام مترادف تأییدشده",
  FOLDED_NAME: "نام یکسان",
  CODE_EXACT: "کد یکسان",
  SIMILAR_ALIAS: "شبیه نام مترادف",
  SIMILAR_NAME: "شبیه نام",
};
/** Five separate durations (TIME-02): labels of the DurationSet keys; never one total. */
export const DURATION_LABEL: Record<string, string> = {
  person_min_per_unit: "نفر-دقیقه / واحد",
  machine_min_per_unit: "ماشین-دقیقه / واحد",
  setup_person_min_per_batch: "آماده‌سازی نفر / دسته",
  setup_machine_min_per_batch: "آماده‌سازی ماشین / دسته",
  wait_calendar_min: "انتظار (دقیقه تقویمی)",
};

/** Engine refusal reasons (errors[].code) and release-check problem codes with a Persian text. */
export const REASON4: Record<string, string> = {
  ...PACKAGE_PROBLEM,
  QUANTITY_FORMAT: "مقدار باید عدد اعشاری متنی باشد",
  BOM_TREE_INVALID: "ساختار درخت BOM معتبر نیست",
  UOM_GROUP_MISMATCH: "واحد با گروه واحد قطعه نمی‌خواند",
  OPC_EDGE_OUTSIDE_REVISION: "وابستگی بیرون از این نسخه OPC است",
  OBSERVATION_INVALID_INTERVAL: "زمان پایان باید بعد از شروع باشد",
  OBSERVATION_QUANTITY_INCONSISTENT: "مقدار سالم و ضایعات با ورودی نمی‌خواند",
  OBSERVATION_IDENTITY_FORBIDDEN: "ثبت هویت اپراتور مجاز نیست (DEC-080)",
  WAIT_HAS_PERSONS: "عملیات انتظار نباید نفر داشته باشد",
  STATE_NOT_ALLOWED: "در وضعیت فعلی این کار مجاز نیست",
  BOM_MATERIAL_CODE_NAME_CONFLICT: "کد و نام ماده با هم نمی‌خوانند",
  BOM_LINE_UNRESOLVED: "ماده ردیف شناخته نشده است",
  BOM_QUANTITY_UNKNOWN: "مقدار مصرف ردیف معلوم نیست",
  WASTE_SOURCE_UNKNOWN: "منبع و مقدار پرت ردیف معلوم نیست",
  WASTE_VALUE_NOT_APPROVED: "مقدار پرت با قاعده تأییدشده نمی‌خواند",
  BOM_EMPTY: "BOM هیچ ردیف موادی ندارد",
  PART_DIE_NOT_USABLE: "قطعه به تیغه تأییدنشده اشاره دارد",
  UOM_CONVERSION_NOT_APPROVED: "تبدیل واحد تأییدشده نیست",
  REVISION_IMMUTABLE: "نسخه تأییدشده تغییرناپذیر است؛ نسخه جدید بسازید",
  OPEN_REVISION_EXISTS: "یک نسخه باز (پیش‌نویس یا در تأیید) هست",
  MATERIAL_NOT_LIVE: "ماده فعال نیست (مورد اختلاف یا بازنشسته)",
  ALIAS_TAKEN: "این نام مترادف قبلاً به ماده دیگری وصل است",
  OPC_DEPENDENCY_CYCLE: "این وابستگی یک حلقه می‌سازد و پذیرفته نشد",
  OPC_EMPTY: "این مسیر هیچ عملیاتی ندارد",
  SHOE_ROUTE_NOT_CONFIRMED: "مسیر جفتی (کفش) بدون تأیید صریح مسیر تأیید نمی‌شود",
  STUDY_NOT_COLLECTING: "مطالعه در حال ثبت مشاهده نیست",
  STUDY_NOT_CLOSED: "مطالعه هنوز بسته نشده است",
  STUDY_CLOSED: "مطالعه بسته شده است (DEC-081)",
  STUDY_HAS_NO_SAMPLE: "مطالعه مشاهده معتبر ندارد",
  OBSERVATION_IMMUTABLE: "مشاهده خام تغییرناپذیر است؛ اصلاحیه ثبت کنید",
  NO_APPROVED_STANDARD: "استاندارد منتشرشده ندارد",
  STANDARD_SAMPLE_STALE: "نمونه مطالعه بعد از پیش‌نویس تغییر کرده است",
  TIME_POLICY_NOT_APPROVED: "برگه روش زمان‌سنجی تأیید نشده است",
  OPC_NOT_APPROVED: "OPC تأییدشده نیست",
  RELEASE_HAS_PROBLEMS: "کنترل‌های آزادسازی برقرار نیست",
  PACKAGE_NOT_RELEASED: "بسته فنی آزادشده برای این سریال نیست",
  OUTPUT_UNIT_MISMATCH: "واحد سفارش با واحد خروجی BOM یکی نیست",
  APPROVER_IS_MAKER: "سازنده نمی‌تواند خودش تأیید کند",
  PUBLISHER_IS_APPROVER: "منتشرکننده نباید تأییدکننده باشد",
  DECIDER_IS_PROPOSER: "پیشنهاددهنده نمی‌تواند خودش تصمیم بگیرد",
  DECIDER_IS_OBSERVER: "ناظر مشاهده نمی‌تواند درباره آن تصمیم بگیرد",
  OBSERVER_NOT_OF_STUDY: "شما ناظر این مطالعه نیستید",
  TEMPLATE_APPROVAL_CLOSED: "تأیید الگوی عمومی عملیات بسته است (DEC-010)",
  TIME_METHOD_NOT_APPROVED: "روش زمان‌سنجی با برگه امضاشده (DEC-011) یکی نیست",
  RATING_NOT_ALLOWED: "زمان‌ها بدون ضریب عملکرد اپراتور ثبت می‌شوند (DEC-011)",
  SAMPLE_RULE_NOT_MET: "حداقل ۳ اندازه‌گیری معتبر از ۳ اپراتور مختلف لازم است؛ می‌توانید «تخمین» ثبت کنید",
  ESTIMATE_CANNOT_REPLACE_MEASURED: "«تخمین» جای استاندارد اندازه‌گیری‌شده منتشرشده را نمی‌گیرد",
  MATERIAL_CHANGE_NEEDS_NO_RESTUDY: "تغییر فقط مواد نیاز به مطالعه دوباره ندارد (DEC-011)",
  WASTE_RULE_NOT_APPROVED: "قاعده پرت تصویب نشده (DEC-031)",
  BOM_IMPORT_MAPPING_NOT_APPROVED: "نگاشت فایل قدیمی BOM تصویب نشده (DEC-031)",
  RECONCILIATION_RULE_NOT_DECIDED: "قاعده تطبیق BOM و DXF تعیین نشده (DEC-077)",
  NO_APPROVED_BOM: "BOM تأییدشده برای این استایل نیست",
  NO_APPROVED_OPC: "OPC تأییدشده برای این استایل نیست",
  TIME_VALUE_NOT_PUBLISHED: "زمانی از استاندارد منتشرنشده در مسیر هست",
};

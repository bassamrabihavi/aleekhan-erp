// Persian labels of the PHASE_03 states (backend engineering / supply / toolroom TextChoices). The colour never
// carries meaning alone: every chip shows its label.
import type { ToneLabel } from "./labels";

export const DXF_STATUS: Record<string, ToneLabel> = {
  REGISTERED: { label: "ثبت‌شده (تأییدنشده)", tone: "warning" },
  CURRENT_APPROVED: { label: "نسخه جاری تأییدشده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const DXF_PURPOSE: Record<string, string> = {
  PATTERN: "الگو",
  DIE: "تیغه",
  JIG: "مقر",
  SKIVING: "لیویس",
  CLICHE_PLACEMENT: "محل کلیشه",
  OTHER: "سایر",
};
export const RUN_STATE: Record<string, ToneLabel> = {
  QUEUED: { label: "در صف اجرا", tone: "info" },
  RUNNING: { label: "در حال اجرا", tone: "info" },
  SUCCEEDED: { label: "موفق", tone: "success" },
  FAILED: { label: "ناموفق", tone: "danger" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const CANDIDATE_STATUS: Record<string, ToneLabel> = {
  EXTRACTED: { label: "استخراج‌شده، منتظر بررسی", tone: "warning" },
  NEEDS_INFO: { label: "نیاز به اطلاعات", tone: "warning" },
  REJECTED: { label: "ردشده", tone: "neutral" },
  TRIAGED: { label: "بررسی‌شده (تطبیق / پیشنهاد)", tone: "info" },
  LINKED_TO_TRACKER: { label: "ثبت در بانک تیغه", tone: "success" },
  CODE_PENDING: { label: "کد رزرو، منتظر راهکاران", tone: "info" },
  ERP_MATCHED: { label: "کد تأییدشده در راهکاران", tone: "success" },
  ENGINEERING_APPROVED: { label: "نسخه تیغه تأییدشده", tone: "success" },
  TOOL_READY: { label: "ابزار آماده", tone: "success" },
};
export const TRIAGE: Record<string, string> = {
  REJECT: "رد",
  NEEDS_INFO: "نیاز به اطلاعات",
  MATCH_EXISTING: "تطبیق با تیغه موجود",
  PROPOSE_NEW: "پیشنهاد تیغه جدید",
};
export const DIE_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  ACTIVE: { label: "فعال", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
  DISPUTED: { label: "مغایرت (غیرقابل استفاده)", tone: "danger" },
};
export const MATERIAL: Record<string, string> = { WOOD: "چوبی", METAL: "فلزی" };
export const CODE_STATUS3: Record<string, ToneLabel> = {
  RESERVED: { label: "رزرو (منتظر تأیید نفر دوم)", tone: "warning" },
  CONFIRMED: { label: "تأییدشده", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
  NONE: { label: "بدون کد", tone: "neutral" },
};
export const REV_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  SUBMITTED: { label: "ارسال برای تأیید", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const CLICHE_STATUS: Record<string, ToneLabel> = {
  IMPORTED_UNVERIFIED: { label: "واردشده، تأییدنشده", tone: "warning" },
  DISPUTED: { label: "مغایرت (غیرقابل استفاده)", tone: "danger" },
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  ACTIVE: { label: "فعال (کد یکتا)", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const CUSTOMER_APPROVAL: Record<string, ToneLabel> = {
  NOT_REQUESTED: { label: "درخواست نشده", tone: "neutral" },
  PENDING: { label: "منتظر بازرگانی", tone: "warning" },
  APPROVED: { label: "تأیید بازرگانی", tone: "success" },
  REJECTED: { label: "رد بازرگانی", tone: "danger" },
};
export const TOOL_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  ACTIVE: { label: "فعال", tone: "success" },
  REVIEW_REQUIRED: { label: "نیازمند بازبینی (الگو تغییر کرد)", tone: "warning" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const PACKAGE_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  UNDER_REVIEW: { label: "در بررسی", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  RELEASED: { label: "آزادشده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const ITEM_KIND: Record<string, string> = {
  PATTERN_DXF: "الگوی DXF",
  DIE_REVISION: "تیغه",
  CLICHE_REVISION: "کلیشه",
  JIG_REVISION: "مقر",
  SKIVING_REVISION: "لیویس",
  BOM: "BOM",
  OPC: "OPC",
  QUALITY_SPEC: "مشخصات کیفی",
  SAMPLE_APPROVAL: "تأیید نمونه",
};
export const FAB_STATUS: Record<string, ToneLabel> = {
  NEED_DRAFT: { label: "پیش‌نویس نیاز (مهندسی)", tone: "neutral" },
  NEED_APPROVED: { label: "نیاز تأییدشده", tone: "info" },
  IN_SUPPLY: { label: "پذیرفته در تأمین", tone: "info" },
  IN_FABRICATION: { label: "در حال ساخت", tone: "info" },
  READY_ANNOUNCED: { label: "اعلام آماده‌تحویل", tone: "warning" },
  PARTIALLY_RECEIVED: { label: "دریافت ناقص انبارک", tone: "warning" },
  RECEIVED: { label: "دریافت انبارک", tone: "success" },
  READY_FOR_USE: { label: "آماده مصرف", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const NEED_TYPE: Record<string, string> = { NEW: "ساخت جدید", ADDITIONAL_COPY: "نسخه اضافه", REPAIR: "تعمیر" };
export const TOOL_KIND: Record<string, string> = { DIE: "تیغه", CLICHE: "کلیشه", JIG: "مقر", SKIVING: "لیویس" };
export const CONDITION: Record<string, ToneLabel> = {
  QUARANTINED: { label: "قرنطینه", tone: "warning" },
  AVAILABLE: { label: "سالم و در دسترس", tone: "success" },
  ISSUED: { label: "تحویل به سریال", tone: "info" },
  UNDER_REPAIR: { label: "در تعمیر", tone: "warning" },
  MISSING: { label: "مفقود", tone: "danger" },
  SCRAPPED: { label: "اسقاط", tone: "neutral" },
};
/** Six stages of a fabrication request (FABRICATION_STAGE of the API). */
export const FAB_STAGES = ["تأیید نیاز مهندسی", "درخواست ساخت", "پیگیری ساخت", "اعلام آماده‌تحویل", "دریافت فیزیکی", "تأیید و آماده مصرف"];
/** Problems of the package compatibility check (engineering/packages.py). */
export const PACKAGE_PROBLEM: Record<string, string> = {
  PATTERN_DXF_MISSING: "الگوی DXF در بسته نیست",
  PATTERN_DXF_NOT_CURRENT: "الگوی DXF بسته نسخه جاری تأییدشده نیست",
  NO_TOOL_REVISION: "هیچ نسخه ابزاری (تیغه، کلیشه، مقر، لیویس) در بسته نیست",
  REVISION_NOT_APPROVED: "نسخه‌ای از بسته تأییدشده نیست",
  CLICHE_CUSTOMER_NOT_APPROVED: "طرح کلیشه تأیید بازرگانی ندارد",
  CLICHE_DISPUTED: "کلیشه در مغایرت است",
};

// Persian labels and pure helpers of the PHASE_06 pages (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9). Machine values
// stay in the API. Quantities are decimal TEXT and are shown as text (Persian digits, the unit next to them); an
// unknown value (null) is «نامشخص», never 0. No price / cost / tax label exists here (Gate; DEC-103 (a)).
import { toFaDigits } from "./format";
import type { ToneLabel } from "./labels";

/** Topic of each decision named by a PHASE_06 rule gate or withheld permission (warehouse/gates.py; DEC-094 packet).
 * Whether it is approved comes from api/phase06 DECISIONS6 (the one gating table), never from this text. */
export const DECISION_FA: Readonly<Record<string, string>> = {
  "DEC-015": "معنای موجودی آزاد، رزرو و منفی",
  "DEC-016": "اعتبار و حساب‌کردن Snapshot راهکاران",
  "DEC-017": "جدول تبدیل واحد مواد",
  "DEC-095": "روش مانده افتتاحیه",
  "DEC-096": "قاعده گرید و مالکیت لات (هم‌خوانی گرید)",
  "DEC-097": "قاعده رزرو قطعی لات‌ها",
  "DEC-098": "بستن یا لغو پرونده GAP",
  "DEC-101": "نمایش سلول‌های خام و متن فرمول",
  "DEC-104": "موتور تأمین (سفارش، وعده و تحویل)",
  "DEC-106": "قاعده نیاز خالص",
  "DEC-143": "تصمیم آزادسازی کیفی با مدیر کیفیت (فاز ۸)",
};

/** «در انتظار تصمیم DEC-xxx — …» for every decision of a gate (MOCK_UI_BINDING §1 rule 2). */
export function gateText(decisions: readonly string[]): string {
  return decisions.map((d) => `${d}: ${DECISION_FA[d] ?? "تصمیم کارفرما"}`).join("؛ ");
}

/** Persian text of the PHASE_06 refusal reasons (errors[].code of a problem+json; refusals.py R6). */
export const REASON6: Readonly<Record<string, string>> = {
  QUANTITY_FORMAT: "مقدار باید عدد اعشاری مثبت باشد.",
  UOM_MISMATCH: "واحد با واحد لات یا ماده یکی نیست.",
  HEADER_NOT_MAPPED: "هدر فایل در نسخه پروفایل نگاشت نشده است.",
  SHEET_NOT_FOUND: "شیت نسخه پروفایل در فایل نیست.",
  WORKBOOK_UNREADABLE: "فایل Excel خوانا نیست.",
  MAPPING_INVALID: "نگاشت نامعتبر است (فیلد تکراری یا ناشناخته).",
  STATE_NOT_ALLOWED: "این اقدام در وضعیت فعلی مجاز نیست.",
  INSUFFICIENT_AVAILABLE_STOCK: "موجودی آزاد کافی نیست.",
  NEGATIVE_STOCK_REFUSED: "موجودی منفی پذیرفته نمی‌شود.",
  RESERVED_STOCK_NOT_FREE: "این مقدار رزرو شده و آزاد نیست.",
  LOT_IN_QUARANTINE: "لات در قرنطینه است.",
  LOT_ON_QUALITY_HOLD: "لات در توقف کیفی است.",
  LOT_REJECTED: "لات رد شده است.",
  LOT_GRADE_INELIGIBLE: "گرید لات با گرید موردنیاز هم‌خوان نیست.",
  LOT_OWNER_INELIGIBLE: "لات متعلق به مشتری دیگری است.",
  LOT_EXPIRED: "لات منقضی شده است.",
  RESERVATION_EXCEEDS_REQUIREMENT: "رزرو از نیاز ردیف بیشتر است.",
  ISSUE_EXCEEDS_RESERVATION: "حواله از رزرو بیشتر است.",
  UOM_CONVERSION_MISSING: "تبدیل واحد تأییدشده وجود ندارد.",
  PACKAGE_NOT_RELEASED: "بسته فنی آزادشده برای این سریال وجود ندارد.",
  BOM_INCOMPLETE: "BOM آزادشده ردیف ماده ندارد.",
  SERIAL_NOT_IN_DEMAND: "سریال در سفارش آزادشده برای برنامه نیست.",
  SEPARATION_ALREADY_OPEN: "برای این سریال تفکیک باز وجود دارد.",
  GAP_UNCONFIRMED_RECEIPT: "رسید تأییدشده انبار برای GAP نیست.",
  GAP_ALREADY_CLOSED: "پرونده GAP بسته است.",
  GAP_EXCEEDS_SHORTAGE: "مقدار GAP از کسری پوشش‌نشده ردیف بیشتر است.",
  SNAPSHOT_ALREADY_ACCOUNTED: "این Snapshot قبلاً ثبت شده است.",
  SNAPSHOT_OLDER_THAN_CURRENT: "Snapshot از Snapshot جاری قدیمی‌تر است.",
  SNAPSHOT_AS_OF_MISSING: "تاریخ Snapshot منبع ثبت نشده است.",
  SNAPSHOT_CONTROL_TOTALS_FAILED: "جمع‌های کنترلی Snapshot نادرست است.",
  BATCH_NOT_VALIDATED: "دسته ورود اعتبارسنجی نشده است.",
  PROFILE_NOT_APPROVED: "نسخه پروفایل ورود تأیید نشده است.",
  OPENING_BALANCE_EXISTS: "مانده افتتاحیه قبلاً ثبت شده است.",
  COUNT_NOT_SUBMITTED: "شمارش هنوز ارسال نشده است.",
  COUNT_EMPTY: "شمارش ردیف ندارد.",
  COUNT_STALE: "پس از ارسال شمارش موجودی تغییر کرده است؛ دوباره بشمارید.",
  RETURN_EXCEEDS_ISSUE: "برگشت از حواله سریال بیشتر است.",
  LOCATION_NOT_EMPTY: "مکان خالی نیست.",
  LOCATION_NOT_ACTIVE: "مکان فعال نیست.",
  FINDINGS_STILL_OPEN: "یافته باز وجود دارد؛ امضا ممکن نیست.",
  APPROVER_IS_MAKER: "تأییدکننده نباید سازنده باشد.",
  SIGNER_IS_CREATOR: "امضاکننده نباید سازنده تطبیق باشد.",
  COUNT_APPROVER_IS_COUNTER: "تأییدکننده شمارش نباید شمارنده باشد.",
  QA_RELEASE_NOT_BY_WAREHOUSE: "آزادسازی کیفی فقط با کنترل کیفیت است.",
  RECEIPT_NOT_BY_SUPPLY: "رسید فقط با انبار است، نه تأمین.",
  IDEMPOTENCY_PAYLOAD_MISMATCH: "این کلید یکتایی با داده دیگری استفاده شده است.",
  STOCK_RULE_NOT_APPROVED: "قاعده موجودی تصویب نشده است (DEC-015).",
  SNAPSHOT_RULE_NOT_APPROVED: "قاعده Snapshot راهکاران تصویب نشده است (DEC-016).",
  UOM_RULE_NOT_APPROVED: "جدول تبدیل واحد تصویب نشده است (DEC-017).",
  OPENING_RULE_NOT_APPROVED: "روش مانده افتتاحیه تصویب نشده است (DEC-095).",
  GRADE_RULE_NOT_APPROVED: "قاعده گرید و مالکیت لات تصویب نشده است (DEC-096).",
  RESERVATION_RULE_NOT_APPROVED: "قاعده رزرو تصویب نشده است (DEC-097).",
  GAP_RULE_NOT_APPROVED: "قاعده بستن یا لغو GAP تصویب نشده است (DEC-098).",
  RAW_CELL_RULE_NOT_APPROVED: "نمایش سلول خام تصویب نشده است (DEC-101).",
  REQUIREMENT_RULE_NOT_APPROVED: "قاعده نیاز خالص تصویب نشده است (DEC-106).",
};

export const FRESHNESS: Record<string, ToneLabel> = {
  FRESH: { label: "تازه", tone: "success" },
  STALE: { label: "کهنه", tone: "danger" },
  UNKNOWN: { label: "نامعلوم", tone: "neutral" },
};
export const BASIS: Record<string, string> = {
  PARAMETER: "پارامتر مصوب",
  OWNER_APPROVED: "مصوب مالک",
  TECHNICAL_DEFAULT: "پیش‌فرض فنی (تصویب‌نشده)",
  UNKNOWN: "نامعلوم",
};
export const SNAPSHOT_FLAG: Record<string, string> = {
  SAME_AS_OF: "هم‌تاریخ با Snapshot دیگر (SAME_AS_OF)",
};
export const SNAPSHOT_STATUS: Record<string, ToneLabel> = {
  STAGED: { label: "در Staging", tone: "info" },
  ACCOUNTED: { label: "ثبت‌شده (جاری)", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const BATCH_STATUS: Record<string, ToneLabel> = {
  RECEIVED: { label: "دریافت‌شده", tone: "info" },
  STAGED: { label: "در Staging", tone: "info" },
  VALIDATED: { label: "اعتبارسنجی‌شده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
  APPLIED: { label: "اعمال‌شده", tone: "success" },
  COMPENSATED: { label: "جبران‌شده", tone: "warning" },
};
export const PROFILE_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  ACTIVE: { label: "فعال", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const REVISION_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "پیشنهادی (منتظر تأیید)", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};
export const TARGET_FIELD: Record<string, string> = {
  item_code: "کد کالا",
  item_name: "نام کالا",
  uom_label: "واحد",
  store_code: "کد انبار",
  opening_qty: "مقدار اول دوره",
  inbound_qty: "وارده",
  outbound_qty: "صادره",
  closing_qty: "مانده",
  document_no: "شماره سند",
  document_date: "تاریخ سند",
  IGNORED: "نادیده (ذخیره نمی‌شود)",
  IGNORED_SENSITIVE: "حساس — هرگز ذخیره نمی‌شود",
};
export const ROW_STATUS: Record<string, ToneLabel> = {
  NEW: { label: "جدید", tone: "info" },
  PENDING_REVIEW: { label: "منتظر بررسی", tone: "warning" },
  ERROR: { label: "خطا", tone: "danger" },
  MATCHED: { label: "تطبیق‌شده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  APPROVED: { label: "تأییدشده", tone: "success" },
};
export const RECON_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "باز", tone: "warning" },
  SIGNED_OFF: { label: "امضاشده", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const FINDING_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "باز — نیازمند تصمیم", tone: "warning" },
  DECIDED: { label: "تصمیم‌گرفته", tone: "success" },
};
export const RESOLUTION: Record<string, string> = {
  EXPLAINED: "توضیح داده شد",
  COUNT_REQUESTED: "درخواست شمارش",
  ERP_ADJUSTMENT_REQUESTED: "درخواست سند اصلاحی در راهکاران",
  OPERATIONAL_CORRECTION_REQUESTED: "درخواست اصلاح عملیاتی",
  DUPLICATE_SOURCE_ROW: "ردیف تکراری منبع",
};
export const LOT_STATUS: Record<string, ToneLabel> = {
  QUARANTINE: { label: "قرنطینه", tone: "warning" },
  RELEASED: { label: "مجاز", tone: "success" },
  ON_HOLD: { label: "Hold کیفی", tone: "warning" },
  REJECTED: { label: "ردشده", tone: "danger" },
};
export const LOT_KIND: Record<string, string> = {
  LOT: "Lot",
  ROLL: "Roll",
  REMNANT: "Remnant",
  UNLOTTED: "بدون لات (افتتاحیه)",
};
export const LOCATION_KIND: Record<string, string> = {
  WAREHOUSE: "انبار",
  ZONE: "Zone",
  RACK: "Rack",
  BIN: "Bin",
};
export const COUNT_KIND: Record<string, string> = {
  OPENING: "شمارش افتتاحیه",
  CYCLE: "Cycle Count",
  AD_HOC: "شمارش موردی",
};
export const COUNT_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "منتظر شمارش", tone: "warning" },
  SUBMITTED: { label: "ارسال‌شده — منتظر تأیید", tone: "info" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const LEDGER_KIND: Record<string, string> = {
  OPENING: "مانده افتتاحیه",
  RECEIPT: "رسید",
  ISSUE: "حواله به تولید",
  RETURN: "برگشت از تولید",
  MOVE: "جابه‌جایی",
  COUNT_ADJUSTMENT_IN: "اصلاح شمارش (+)",
  COUNT_ADJUSTMENT_OUT: "اصلاح شمارش (−)",
  REMNANT_SPLIT: "جداسازی Remnant",
  REVERSAL: "برگشت سند",
};
export const HOLD_KIND: Record<string, string> = {
  INCOMING_QUARANTINE: "قرنطینه ورودی",
  QUALITY_HOLD: "توقف کیفی",
};
export const HOLD_STATUS: Record<string, ToneLabel> = {
  ACTIVE: { label: "فعال", tone: "warning" },
  RELEASED: { label: "آزادشده", tone: "success" },
  LOT_REJECTED: { label: "لات رد شد", tone: "danger" },
};
export const SEP_STATUS: Record<string, ToneLabel> = {
  OPEN: { label: "در جریان", tone: "info" },
  CLOSED: { label: "بسته", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const LINE_STATE: Record<string, ToneLabel> = {
  REQUESTED: { label: "درخواست‌شده", tone: "info" },
  RESERVED: { label: "رزرو کامل", tone: "success" },
  SHORTAGE: { label: "کسری", tone: "danger" },
  PARTIALLY_ISSUED: { label: "تحویل بخشی", tone: "warning" },
  ISSUED: { label: "تحویل‌شده", tone: "success" },
  CLOSED: { label: "بسته", tone: "neutral" },
};
export const RES_STATE: Record<string, ToneLabel> = {
  RESERVED: { label: "رزرو", tone: "success" },
  PARTIALLY_ISSUED: { label: "تحویل بخشی", tone: "warning" },
  ISSUED: { label: "تحویل‌شده", tone: "success" },
  RELEASED: { label: "آزادشده", tone: "neutral" },
  CLOSED: { label: "بسته", tone: "neutral" },
};
export const GAP_STATE: Record<string, ToneLabel> = {
  OPEN: { label: "باز", tone: "danger" },
  REFERRED_TO_SUPPLY: { label: "در تأمین", tone: "warning" },
  SUPPLY_ANNOUNCED: { label: "منتظر تأیید انبار", tone: "info" },
  CLOSED: { label: "بسته", tone: "success" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const COVERAGE: Record<string, ToneLabel> = {
  COMPLETE: { label: "BOM کامل", tone: "success" },
  PARTIAL_BOM: { label: "BOM ناقص", tone: "warning" },
  NO_BOM: { label: "بدون BOM", tone: "danger" },
  UOM_MISSING: { label: "تبدیل واحد ندارد", tone: "danger" },
};
export const ROLE_FA: Record<string, string> = {
  MAIN_LEATHER: "چرم اصلی",
  EXTRA_LEATHER: "چرم فرعی",
  LINING: "آستر",
  BACKING: "لایه پشت",
  HARDWARE: "یراق",
};

/** A decimal text with Persian digits and its unit; «نامشخص» when unknown (never 0). */
export function qty(v: string | null | undefined, unit?: string | null): string {
  if (v === null || v === undefined) return "نامشخص";
  return `${toFaDigits(v)}${unit ? ` ${unit}` : ""}`;
}

/** True when a decimal text is greater than zero. */
export function positive(v: string | null | undefined): boolean {
  if (!v) return false;
  return /^-?\d+(\.\d+)?$/.test(v) && Number.parseFloat(v) > 0;
}

/** A short id of a record that has no readable code in the caller's permissions (e.g. a material without
 * material.master.read): the first 8 characters, never a guessed name. */
export function shortId(id: string | null | undefined): string {
  return id ? id.slice(0, 8) : "—";
}

/** A count for a KPI: «…» while loading, «—» when unknown or not readable. */
export function countOf(n: number | null | undefined, loading = false): string {
  if (loading) return "…";
  return n === null || n === undefined ? "—" : toFaDigits(n);
}

/** A scalar of a JSON record (control totals) as text; anything else is «—». */
export function scalarText(v: unknown): string {
  return typeof v === "string" || typeof v === "number" ? String(v) : "—";
}

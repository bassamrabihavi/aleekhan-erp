// Persian labels and pure helpers of the PHASE_09 page 27 (09.5 part A). Machine values stay in the API.
import type { SalesDocument, ShipmentState } from "../api/phase09";
import type { ToneLabel } from "./labels";

export const SHIPMENT_STATE: Readonly<Record<ShipmentState, ToneLabel>> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  DOCUMENT_MATCHED: { label: "حواله تطبیق شد", tone: "success" },
  PICKED: { label: "برداشت شد", tone: "info" },
  DISPATCHED: { label: "ارسال شد", tone: "info" },
  CUSTOMER_RECEIVED: { label: "تحویل مشتری", tone: "success" },
  RETURN_PENDING: { label: "برگشت باز", tone: "warning" },
  RECONCILED: { label: "تسویه شد", tone: "success" },
  CANCELLED: { label: "لغو شد", tone: "danger" },
};
export const DOCUMENT_STOPPED: ToneLabel = { label: "حواله متوقف است", tone: "danger" };
/** States that a shipment can reach today; the others belong to part B. */
export const REACHABLE_STATES: readonly ShipmentState[] = ["DRAFT", "DOCUMENT_MATCHED", "CANCELLED"];

export const DOCUMENT_STATE: Readonly<Record<SalesDocument["state"], ToneLabel>> = {
  ENTERED: { label: "ثبت شد (تطبیق نشده)", tone: "warning" },
  MATCHED: { label: "تطبیق شد", tone: "success" },
  CONFLICT: { label: "متعارض", tone: "danger" },
  CANCELLED: { label: "لغو شد", tone: "neutral" },
};
export const LOCATION_KIND9: Readonly<Record<string, string>> = { STORAGE: "نگهداری", QUARANTINE: "قرنطینه" };
export const LOCATION_STATUS9: Readonly<Record<string, ToneLabel>> = {
  ACTIVE: { label: "فعال", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};

/** Persian text of every refusal reason that the operations of part A can return (dispatch/refusals.py R9, the
 * eligibility findings of dispatch/rules.py, and the body checks). */
export const REASON9: Readonly<Record<string, string>> = {
  ERP_DOCUMENT_REQUIRED: "همه ردیف‌های ارسال باید به یک ردیف حواله وصل باشند.",
  ERP_DOCUMENT_CONFLICT: "این شماره حواله قبلاً با محتوای دیگری ثبت شده است. چیزی ثبت نشد و حواله اول هم تا رفع اختلاف متوقف است. شماره و ردیف‌ها را با راهکاران مقایسه کنید؛ برای رفع اختلاف، حواله اول را لغو و حواله درست را دوباره ثبت کنید.",
  DOCUMENT_QTY_EXCEEDED: "مقدار از باقی‌مانده ردیف حواله بیشتر است.",
  DOCUMENT_SERIAL_MISMATCH: "سریال یا مشتری حواله با ارسال یکی نیست.",
  SHIP_EXCEEDS_ORDER: "جمع برنامه‌های ارسال این سریال از مقدار سفارش بیشتر می‌شود.",
  SERIAL_NOT_SHIPPABLE: "ردیف سفارش یا سریال در وضعیتی نیست که ارسال شود.",
  SALES_DOCUMENT_NOT_VALID: "حواله لغو شده یا متعارض است و قابل استفاده نیست.",
  SALES_DOCUMENT_IN_USE: "حواله در یک ارسال تطبیق‌شده استفاده شده است؛ اول آن ارسال را به پیش‌نویس برگردانید یا لغو کنید.",
  CODE_ALREADY_EXISTS: "این کد قبلاً ثبت شده است.",
  ORDER_ON_HOLD: "سفارش متوقف است یا هنوز آزاد نشده است.",
  QC_RELEASE_NOT_ACTIVE: "آزادسازی کیفی فعال وجود ندارد.",
  QC_HOLD_ACTIVE: "کالا در توقف کیفی است.",
  GRADE_NOT_ELIGIBLE: "گرید کالا برای این سفارش مجاز نیست.",
  LOCATION_IN_QUARANTINE: "محل کالا قرنطینه است.",
  OUT_OF_RANGE: "عدد خارج از محدوده مجاز است.",
  PATTERN_MISMATCH: "قالب مقدار درست نیست.",
  INVALID_DATE: "تاریخ معتبر نیست.",
  INVALID_TYPE: "نوع مقدار درست نیست.",
  INVALID_CURSOR: "نشانی صفحه فهرست معتبر نیست؛ از صفحه اول شروع کنید.",
  NULL_NOT_ALLOWED: "این مقدار نباید خالی باشد.",
  NOT_AN_OBJECT: "ساختار درخواست درست نیست.",
};
/** Texts that only fit page 27; the shared text of the same code is more general. */
export const REASON9_HERE: Readonly<Record<string, string>> = {
  APPROVER_IS_MAKER: "شما این حواله را ثبت کرده‌اید؛ تطبیق آن با شخص دیگری است.",
  STATE_NOT_ALLOWED: "این اقدام در وضعیت فعلی این رکورد مجاز نیست؛ داده را دوباره بارگذاری کنید.",
};
export const reasonText = (code: string): string => REASON9_HERE[code] ?? REASON9[code] ?? code;

/** Contract fields that the API names in `not_available`. */
export const NOT_AVAILABLE: Readonly<Record<string, string>> = {
  actual_grades: "گرید واقعی",
  picks: "برداشت از انبار",
  received_qty: "تحویل‌شده به مشتری",
  refused_qty: "پذیرفته‌نشده",
  lost_qty: "گم‌شده",
  in_transit_qty: "در راه",
  delivered_qty: "تحویل‌شده",
  net_shipped_qty: "ارسال خالص",
  outstanding_qty: "مانده سریال",
  dispatchable_qty: "قابل ارسال",
};
export const NOT_AVAILABLE_WHY = "برداشت، خروج، تحویل مشتری و برگشت هنوز ساخته نشده‌اند؛ تا آن زمان سامانه این مقدارها را نمی‌داند.";

/** Conditions of a departure that the API names in `not_checked`. */
export const NOT_CHECKED: Readonly<Record<string, { label: string; why: string }>> = {
  QC_RELEASE: { label: "آزادسازی QC", why: "به کنترل کیفیت نهایی (فاز ۸) وصل نیست." },
  GRADE: { label: "گرید", why: "قاعده گرید مجاز برای هر سفارش هنوز تصویب نشده است (DEC-019)." },
  STOCK: { label: "موجودی", why: "دفتر موجودی محصول نهایی هنوز ساخته نشده است." },
  LOCATION: { label: "محل کالا", why: "تا رسید محصول ساخته نشود، محل کالا معلوم نیست." },
  NET_SHIPPED: { label: "ارسال قبلی", why: "ثبت خروج هنوز ساخته نشده است؛ مقدار ارسال‌شده قبلی معلوم نیست." },
  RAHKARAN_RECEIPT: { label: "رسید راهکاران", why: "رسید محصول راهکاران هنوز به این بخش وصل نیست." },
};
export const notChecked = (code: string): { label: string; why: string } => NOT_CHECKED[code] ?? { label: code, why: "هنوز در دسترس نیست." };

export const DOCUMENT_WARNING: Readonly<Record<string, string>> = {
  SIMILAR_NUMBER: "حواله دیگری از همین مشتری شماره‌ای بسیار شبیه دارد (صفر اول یا سال متفاوت). مطمئن شوید این همان حواله نیست.",
  NUMBER_OF_CANCELLED_DOCUMENT: "حواله‌ای با همین شماره قبلاً لغو شده است.",
};

export const REPLAYED9 = "این درخواست قبلاً در سرور ثبت شده بود و این بار چیز تازه‌ای ثبت نشد. وضعیت فعلی را در فهرست ببینید؛ اگر باید دوباره ثبت شود، یک بار دیگر انجام دهید.";
export const CONFLICT_TITLE9 = "این شماره حواله قبلاً با محتوای دیگری ثبت شده است.";

export const LATER9 = {
  summary: "شمارش ارسال‌ها به خلاصه ارسال (getDispatchSummary) نیاز دارد که هنوز ساخته نشده است.",
  pick: "برداشت و تحویل فروش هنوز ساخته نشده است (بخش دوم فاز ۹).",
  dispatch: "ثبت خروج هنوز ساخته نشده است (بخش دوم فاز ۹).",
  receipt: "ثبت تحویل مشتری هنوز ساخته نشده است (بخش دوم فاز ۹).",
  returns: "ثبت برگشت هنوز ساخته نشده است (بخش دوم فاز ۹).",
  closeout: "بستن سریال هنوز ساخته نشده است (بخش دوم فاز ۹).",
  events: "تاریخچه رویدادها هنوز در دسترس نیست.",
} as const;

export const MAX_NUMBER9 = 1_000_000;
/** A whole number 1 .. 1,000,000 typed with Persian, Arabic or Latin digits; anything else is null (never rounded). */
export function wholeNumber(text: string): number | null {
  const latin = text.trim().replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
  if (!/^[0-9]{1,7}$/.test(latin)) return null;
  const n = Number(latin);
  return n >= 1 && n <= MAX_NUMBER9 ? n : null;
}

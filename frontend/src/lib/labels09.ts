// Persian labels and pure helpers of the PHASE_09 pages 26 and 27. Machine values stay in the API.
import type { DispatchReturn, Disposition9, Eligibility, FgCount, ReceiptState, ReturnOrigin, ReturnState, SalesDocument, ShipmentState } from "../api/phase09";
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

/** Persian text of every refusal reason of PHASE_09 (dispatch/refusals.py R9 and the body checks), and of what Production and
 * Quality may refuse inside one of our commands. */
export const REASON9: Readonly<Record<string, string>> = {
  ERP_DOCUMENT_REQUIRED: "همه ردیف‌های ارسال باید به یک ردیف حواله وصل باشند.",
  ERP_DOCUMENT_CONFLICT: "این شماره حواله قبلاً با محتوای دیگری ثبت شده است. چیزی ثبت نشد و حواله اول هم تا رفع اختلاف متوقف است. شماره و ردیف‌ها را با راهکاران مقایسه کنید؛ برای رفع اختلاف، حواله اول را لغو و حواله درست را دوباره ثبت کنید.",
  DOCUMENT_QTY_EXCEEDED: "مقدار از باقی‌مانده ردیف حواله بیشتر است.",
  DOCUMENT_SERIAL_MISMATCH: "سریال یا مشتری حواله با ارسال یکی نیست.",
  SHIP_EXCEEDS_ORDER: "جمع برنامه‌های ارسال این سریال از مقدار سفارش بیشتر می‌شود.",
  SERIAL_NOT_SHIPPABLE: "ردیف سفارش یا سریال در وضعیتی نیست که ارسال شود.",
  SALES_DOCUMENT_NOT_VALID: "حواله لغو شده یا متعارض است و قابل استفاده نیست.",
  SALES_DOCUMENT_IN_USE: "حواله در یک ارسال تطبیق‌شده استفاده شده است؛ اول آن ارسال را به پیش‌نویس برگردانید یا لغو کنید.",
  CODE_ALREADY_EXISTS: "این کد یا شماره قبلاً ثبت شده است.",
  RECEIPT_EXCEEDS_RELEASE: "تعداد از آنچه QC آزاد کرده و هنوز دریافت نشده بیشتر است.",
  STOCK_NOT_AVAILABLE: "این تعداد کالای آزاد در انبار نیست: یا کمتر موجود است، یا برای ارسالی برداشت شده، یا منتظر تصمیم QC است.",
  LOCATION_NOT_EMPTY: "این محل هنوز کالا دارد؛ اول کالا را جابه‌جا کنید.",
  DISPOSITION_QTY_EXCEEDED: "بخش‌ها با تصمیم QC یکی نیست یا تعداد از تصمیم QC بیشتر است.",
  GOODS_NOT_RECEIVED: "کالای پیداشده اول باید با رسید دریافت شود؛ بعد مغایرت با «کالا پیدا شد» بسته می‌شود.",
  COUNT_EMPTY: "هیچ ردیفی شمرده نشده است؛ دست‌کم یک کالا را ثبت کنید (اگر چیزی نبود، صفر ثبت کنید).",
  COUNT_STALE: "موجودی این محل بعد از ثبت شمارش تغییر کرده است؛ شمارش را رد کنید و دوباره بشمارید.",
  COUNT_SURPLUS_NOT_RECEIVED: "تعداد اضافه هیچ‌وقت دریافت نشده است؛ شمارش را رد کنید، کالا را با رسید دریافت کنید و دوباره بشمارید.",
  PICK_INCOMPLETE: "جمع برداشت هر ردیف باید دقیقاً برابر مقدار همان ردیف باشد.",
  SHIPMENT_HAS_OPEN_RETURN: "این ارسال برگشت باز دارد؛ اول کالای برگشتی شمرده و برگشت بسته شود.",
  RECEIPT_QTY_MISMATCH: "جمع تحویل، پذیرفته‌نشده و گم‌شده با مقدار ارسال نمی‌خواند، یا کمتر از مقدار ثبت‌شده قبلی است. جمع‌ها تا امروز را وارد کنید، نه تفاوت را.",
  RETURN_EXCEEDS_DELIVERED: "تعداد از آنچه می‌تواند برگردد بیشتر است، یا برگشت‌های ثبت‌شده به این تعداد نیاز دارند.",
  RETURN_NOT_REINSPECTED: "QC هنوز درباره کالای برگشتی تصمیم نگرفته است.",
  RECEIPT_ALREADY_RETURNED: "این رسید قبلاً برگشت داده شده است.",
  INTERFACE_NOT_CONNECTED: "ارتباط با تولید یا کنترل کیفیت برقرار نیست؛ چیزی ثبت نشد.",
  QC_RELEASE_UNKNOWN: "تولید این آزادسازی QC را نمی‌شناسد.",
  WORK_ORDER_ON_HOLD: "دستور کار این کالا متوقف است.",
  WORK_ORDER_CLOSED: "دستور کار این کالا بسته شده است.",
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
/** Texts for pages 26 and 27; the shared text of the same code is more general. */
export const REASON9_HERE: Readonly<Record<string, string>> = {
  APPROVER_IS_MAKER: "کسی که ثبت یا شمارش را انجام داده نمی‌تواند این گام را هم انجام دهد؛ باید همکار دیگری آن را انجام دهد.",
  STATE_NOT_ALLOWED: "این اقدام در وضعیت فعلی این رکورد مجاز نیست؛ داده را دوباره بارگذاری کنید.",
};
export const reasonText = (code: string): string => REASON9_HERE[code] ?? REASON9[code] ?? `دلیل ${code}`;

/** Conditions of a departure, in the order of the panel «کنترل پیش از خروج», with the findings that break them. */
export const CONDITIONS: Readonly<Record<string, { label: string; broken_by: readonly string[] }>> = {
  QC_RELEASE: { label: "آزادسازی QC", broken_by: ["QC_RELEASE_NOT_ACTIVE", "QC_HOLD_ACTIVE"] },
  GRADE: { label: "گرید", broken_by: ["GRADE_NOT_ELIGIBLE"] },
  STOCK: { label: "موجودی", broken_by: ["STOCK_NOT_AVAILABLE"] },
  LOCATION: { label: "محل کالا", broken_by: ["LOCATION_IN_QUARANTINE"] },
  NET_SHIPPED: { label: "مانده سفارش", broken_by: ["SHIP_EXCEEDS_ORDER"] },
  RAHKARAN_RECEIPT: { label: "رسید راهکاران", broken_by: [] },
};
export const conditionLabel = (code: string): string => CONDITIONS[code]?.label ?? code;
/** These cannot be judged for goods that are not in the store. */
const OF_GOODS: readonly string[] = ["QC_RELEASE", "GRADE", "LOCATION", "RAHKARAN_RECEIPT"];

export type ConditionState = "ok" | "broken" | "warning" | "unknown";
export const CONDITION_TEXT: Readonly<Record<ConditionState, string>> = { ok: "درست است", broken: "درست نیست", warning: "هشدار دارد", unknown: "نامعلوم" };
/** `unknown` when the server did not check it, or when there are no goods to judge; never counted as right. */
export function conditionState(e: Eligibility, code: string): ConditionState {
  const found = new Set(e.findings.map((f) => f.reason));
  if (e.not_checked.includes(code) || found.has("STATE_NOT_ALLOWED")) return "unknown";
  if (CONDITIONS[code]?.broken_by.some((r) => found.has(r))) return "broken";
  if (code === "RAHKARAN_RECEIPT" && e.warnings.length > 0) return "warning";
  return OF_GOODS.includes(code) && found.has("STOCK_NOT_AVAILABLE") ? "unknown" : "ok";
}

export const SHIPMENT_WARNING: Readonly<Record<string, string>> = {
  RAHKARAN_RECEIPT_MISSING: "برای این کالا هنوز شماره رسید راهکاران ثبت نشده است. این هشدار است و مانع خروج نمی‌شود.",
};
export const warningText = (code: string): string => SHIPMENT_WARNING[code] ?? code;

// ------------------------------------------------------------------------------------------- returns and closing
export const RETURN_ORIGIN: Readonly<Record<ReturnOrigin, string>> = {
  REFUSED: "پذیرفته نشد (مشتری)",
  AFTER_ACCEPTANCE: "برگشت پس از تحویل",
  DISPATCH_ENTRY_ERROR: "خروج اشتباه ثبت شد",
  RECEIPT_ENTRY_ERROR: "رسید اشتباه ثبت شد",
  GRADE_ERROR: "گرید اشتباه بود",
};
export const RETURN_STATE: Readonly<Record<ReturnState, ToneLabel>> = {
  AUTHORIZED: { label: "در انتظار شمارش", tone: "warning" },
  RECEIVED_IN_QUARANTINE: { label: "در قرنطینه، منتظر QC", tone: "warning" },
  REINSPECTED: { label: "QC تصمیم گرفت", tone: "info" },
  CLOSED: { label: "بسته شد", tone: "success" },
  CANCELLED: { label: "لغو شد", tone: "neutral" },
};
const DECIDED: ToneLabel = { label: "QC تصمیم گرفت، منتظر ثبت", tone: "info" };
/** Where a return stands; a decision of QC is only in `decided_parts` until the store closes it. */
export const returnState = (r: DispatchReturn): ToneLabel => (r.state === "RECEIVED_IN_QUARANTINE" && r.decided_parts.length > 0 ? DECIDED : RETURN_STATE[r.state]);
export const DISPOSITION: Readonly<Record<Disposition9, string>> = { RELEASED: "سالم، به انبار", REWORK: "دوباره‌کاری", SCRAP: "ضایعات" };
/** The reason that the system writes itself for refused goods. */
export const returnReason = (text: string): string => (text === "REFUSED_BY_CUSTOMER" ? "مشتری در تحویل نپذیرفت (ثبت خودکار)" : text);
export const CLOSE_CAUSE: Readonly<Record<string, string>> = {
  DISPATCHED: "همه مقدار سفارش خارج شد",
  RETURN_OPENED: "برگشت ثبت شد",
  RETURN_CANCELLED: "برگشت لغو شد",
  RETURN_CLOSED: "برگشت شمرده شد",
  GOODS_REFUSED: "مشتری بخشی را نپذیرفت",
  GOODS_LOST: "بخشی گم شد",
  ORDER_QTY_CHANGED: "مقدار سفارش تغییر کرد",
  RESULT_CORRECTED: "نتیجه تحویل اصلاح شد",
};

// ------------------------------------------------------------------------------------------- the store
export const RECEIPT_STATE: Readonly<Record<ReceiptState, ToneLabel>> = {
  RECEIVED: { label: "در انتظار رسید راهکاران", tone: "info" },
  ERP_MATCHED: { label: "تطبیق شد", tone: "success" },
  DISCREPANCY: { label: "مغایرت باز", tone: "warning" },
  RETURNED: { label: "برگشت داده شد", tone: "neutral" },
};
export const RELEASE_STATE: Readonly<Record<string, ToneLabel>> = {
  ACTIVE: { label: "آزاد", tone: "success" },
  ON_HOLD: { label: "توقف کیفی", tone: "danger" },
  WITHDRAWN: { label: "پس گرفته شد", tone: "danger" },
};
export const RESOLUTION: Readonly<Record<string, string>> = {
  RECOUNTED: "دوباره شمرده شد و تعداد درست است",
  GOODS_FOUND: "کالا پیدا شد (اول با رسید دریافت شود)",
  CONFIRMED_MISSING: "کمبود تأیید شد",
  SPOILED_AFTER_RELEASE: "بعد از آزادسازی خراب شد",
  RECEIPT_RETURNED: "با برگشت رسید بسته شد (ثبت خودکار)",
};
export const COUNT_STATE: Readonly<Record<FgCount["state"], ToneLabel>> = {
  OPEN: { label: "در حال شمارش", tone: "info" },
  SUBMITTED: { label: "در انتظار تأیید", tone: "warning" },
  APPROVED: { label: "تأیید شد", tone: "success" },
  REJECTED: { label: "رد شد", tone: "danger" },
};
export const LEDGER_KIND9: Readonly<Record<string, string>> = {
  RECEIPT: "رسید از تولید",
  MOVE: "جابه‌جایی",
  RECEIPT_RETURN: "خروج برای برگشت رسید یا گرید",
  DISPATCH: "ارسال به مشتری",
  ISSUE_REWORK: "خروج برای دوباره‌کاری",
  ISSUE_SCRAP: "خروج برای ضایعات",
  RETURN_IN: "ورود کالای برگشتی به قرنطینه",
  RETURN_RELEASED: "برگشتی سالم به انبار",
  RETURN_REWORK: "برگشتی به دوباره‌کاری",
  RETURN_SCRAP: "برگشتی به ضایعات",
  COUNT_IN: "اضافه در شمارش",
  COUNT_OUT: "کسری در شمارش",
};
export const NOT_SHOWN = "به شمارنده نشان داده نمی‌شود";

export const DOCUMENT_WARNING: Readonly<Record<string, string>> = {
  SIMILAR_NUMBER: "حواله دیگری از همین مشتری شماره‌ای بسیار شبیه دارد (صفر اول یا سال متفاوت). مطمئن شوید این همان حواله نیست.",
  NUMBER_OF_CANCELLED_DOCUMENT: "حواله‌ای با همین شماره قبلاً لغو شده است.",
};

export const REPLAYED9 = "این درخواست قبلاً در سرور ثبت شده بود و این بار چیز تازه‌ای ثبت نشد. وضعیت فعلی را در فهرست ببینید؛ اگر باید دوباره ثبت شود، یک بار دیگر انجام دهید.";
export const CONFLICT_TITLE9 = "این شماره حواله قبلاً با محتوای دیگری ثبت شده است.";

export const MAX_NUMBER9 = 1_000_000;
/** A whole number `low` (1) .. 1,000,000 typed with Persian, Arabic or Latin digits; anything else is null (never rounded). */
export function wholeNumber(text: string, low = 1): number | null {
  const latin = text.trim().replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0)).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
  if (!/^[0-9]{1,7}$/.test(latin)) return null;
  const n = Number(latin);
  return n >= low && n <= MAX_NUMBER9 ? n : null;
}

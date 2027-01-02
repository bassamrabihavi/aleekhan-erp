// Persian labels of pages 24, 25 and 50 (08.5): inspections, their decisions, releases, returned goods and the compulsory case.
import { toLatinDigits } from "./jalali";
import { toneLabel, type ToneLabel } from "./labels";
import { LOT_KIND, LOT_STATUS } from "./labels06";

export const INSPECTION_STATUS: Readonly<Record<string, ToneLabel>> = {
  DRAFT: { tone: "info", label: "در حال بازرسی" },
  SUBMITTED: { tone: "warning", label: "در انتظار تصمیم" },
  DECIDED: { tone: "success", label: "تصمیم گرفته شد" },
  CANCELLED: { tone: "neutral", label: "لغو شد" },
};
export const DISPOSITION: Readonly<Record<string, ToneLabel>> = {
  RELEASE: { tone: "success", label: "آزادسازی" },
  KEEP_ON_HOLD: { tone: "warning", label: "ادامه توقف" },
  REJECT_LOT: { tone: "danger", label: "رد لات" },
};
export const SEVERITY: Readonly<Record<string, ToneLabel>> = {
  CRITICAL: { tone: "danger", label: "بحرانی" },
  MAJOR: { tone: "warning", label: "عمده" },
  MINOR: { tone: "neutral", label: "جزئی" },
};
export const JUDGEMENT: Readonly<Record<string, ToneLabel>> = {
  WITHIN: { tone: "success", label: "داخل حد" },
  OUTSIDE: { tone: "danger", label: "خارج از حد" },
  NOT_JUDGED: { tone: "neutral", label: "حدی تعیین نشده" },
};
export const VISUAL: Readonly<Record<string, string>> = { CONFORMING: "منطبق", NON_CONFORMING: "نامنطبق" };
export const CALIBRATION: Readonly<Record<string, string>> = {
  VALID: "کالیبراسیون معتبر",
  EXPIRED: "کالیبراسیون تمام‌شده",
  NEVER_CALIBRATED: "بدون کالیبراسیون",
  FAILED: "کالیبراسیون مردود",
  NOT_VERIFIED: "کالیبراسیون نامعلوم",
  NOT_REQUIRED: "ابزار لازم نیست",
};
export const NCR_STATE: Readonly<Record<string, ToneLabel>> = {
  OPEN: { tone: "danger", label: "باز" },
  CONTAINED: { tone: "warning", label: "مهارشده" },
  INVESTIGATED: { tone: "warning", label: "ریشه‌یابی‌شده" },
  ACTION_APPROVED: { tone: "info", label: "اقدام تأییدشده" },
  VERIFIED: { tone: "info", label: "راستی‌آزمایی‌شده" },
  CLOSED: { tone: "success", label: "بسته" },
};
export const WITHOUT_STANDARD = "بدون استاندارد";

/** Why Quality does not let a hold end: the second entry of `errors` at the field `hold` (api phase-08.yaml, hold_release_causes). */
const HOLD_CAUSE: Readonly<Record<string, string>> = {
  QUALITY_NOT_CONNECTED: "بخش کنترل کیفیت اکنون وصل نیست. به مدیر سیستم خبر دهید.",
  INSPECTION_WAITS: "یک بازرسی باز دارد. تصمیم در همان بازرسی ثبت می‌شود.",
  INSPECTION_MISSING: "هنوز بازرسی نشده است. بازرس باید بازرسی را ثبت کند.",
  INSPECTION_NOT_SUBMITTED: "بازرسی هنوز برای تصمیم ارسال نشده است.",
  INSPECTION_KEEPS_HOLD: "تصمیم آخرین بازرسی ادامه توقف است. برای آزادسازی بازرسی تازه لازم است.",
  INSPECTION_OUTDATED: "این توقف یا موجودی تازه بعد از آخرین بازرسی آمده است. بازرسی تازه لازم است.",
  RELEASED_BY_INSPECTOR: "شما روی بازرسی این لات کار کرده‌اید. مدیر کیفیت دیگری باید تصمیم بگیرد.",
  REJECTED_BY_INSPECTOR: "شما روی بازرسی این لات کار کرده‌اید. مدیر کیفیت دیگری باید تصمیم بگیرد.",
  CRITICAL_DEFECT: "عیب بحرانی ثبت شده است و لات آزاد نمی‌شود.",
  NCR_REQUIRED: "عیب بحرانی ثبت شده است و پرونده عدم انطباق باز ندارد. اول پرونده را باز کنید.",
  PARENT_STOPPED_LATER: "لات اصلی این باقیمانده بعد از بازرسی متوقف یا رد شده است. بازرسی تازه لازم است.",
  STANDARD_CAME_LATER: "برای این ماده بعد از بازرسی استاندارد تأیید شده است. بازرسی تازه با همان استاندارد لازم است.",
  STANDARD_ENDED: "استانداردی که بازرسی با آن انجام شد دیگر معتبر نیست. بازرسی تازه لازم است.",
  LOT_EMPTY: "این لات موجودی ندارد و چیزی برای آزادسازی نیست.",
  MEASUREMENTS_INCOMPLETE: "مقدار همه مشخصه‌های استاندارد ثبت نشده است.",
  MEASUREMENT_OUTSIDE_LIMITS: "یک اندازه‌گیری خارج از حد استاندارد است.",
};
/** What the hold page says for a refused release or rejection: first what did not happen, then why. */
export function holdSays(what: "RELEASE" | "REJECT_LOT" | null): Readonly<Record<string, string>> {
  return {
    ...Object.fromEntries(Object.entries(HOLD_CAUSE).map(([k, v]) => [`hold:${k}`, v])),
    "hold:LOT_INSPECTION_REQUIRED": what === "REJECT_LOT" ? "رد لات ثبت نشد." : what === "RELEASE" ? "لات آزاد نشد." : "توقف لات پایان نیافت.",
  };
}

/** Persian names of the fields that a refusal names. */
export const FIELDS: Readonly<Record<string, string>> = {
  characteristic_no: "مشخصه", sample_no: "شماره نمونه", value: "مقدار", visual_result: "نتیجه چشمی", instrument_id: "ابزار", uom: "واحد",
  defect_id: "نوع عیب", quantity: "تعداد", quantity_text: "مقدار", inspected_quantity: "مقدار بازرسی‌شده", inspected_quantity_text: "مقدار بازرسی‌شده",
  written_result: "نتیجه نوشته‌شده", note: "یادداشت", disposition: "تصمیم", quality_hold_id: "توقف", ncr_id: "پرونده عدم انطباق",
  without_standard_reason: "دلیل آزادسازی بدون استاندارد", inspection_id: "بازرسی", evidence_document_revision_ids: "فایل", material_lot_id: "لات",
  spec_revision_id: "استاندارد", qc_submission_id: "تحویل", lines: "تقسیم تعداد", parts: "تقسیم تعداد", replacements: "گریدهای درست", reason: "دلیل",
  release_record_id: "ترخیص", product_hold_id: "توقف محصول", disposition_id: "تصمیم", return_reinspection_id: "کالای برگشتی", sample_size: "تعداد نمونه",
  blocked_goods_disposition_id: "تصمیم کالای متوقف", kind: "تصمیم", scrap_confirmed: "تأیید ضایعات", grade_id: "گرید", deviation_permit_id: "مجوز ارسال",
  original_release_record_id: "ترخیص اصلی", file: "فایل", hold: "توقف", lot: "لات", grade_text: "گرید", severity: "شدت", title_fa: "عنوان", description_fa: "شرح", serial_id: "سریال",
};
/** The same for the rows of a list: «ردیف ۲، گرید». */
export function rowFields(list: string, labels: readonly string[]): Readonly<Record<string, string>> {
  const out: Record<string, string> = { ...FIELDS };
  labels.forEach((name, n) => {
    out[`${list}[${String(n)}]`] = name;
    for (const f of ["kind", "source", "quantity", "grade_id", "deviation_permit_id", "defect_id", "ncr_id", "note", "outcome", "original_release_record_id"]) out[`${list}[${String(n)}].${f}`] = `${name}، ${FIELDS[f] ?? "مقدار"}`;
  });
  return out;
}
/** Decimal text as the API takes it: Latin digits and a point. */
export const decimal = (v: string): string => toLatinDigits(v).trim().replace("٫", ".").replace("/", ".");
/** Counted pieces: a whole number from 1, or null. */
export function whole(v: string): number | null {
  const t = toLatinDigits(v).trim();
  return /^[1-9][0-9]{0,8}$/.test(t) ? Number(t) : null;
}

// ------------------------------------------------------------------------------------------- products (page 25)
export const QC_KIND: Readonly<Record<string, ToneLabel>> = {
  RELEASED: { tone: "success", label: "سالم" },
  REWORK: { tone: "warning", label: "بازکاری" },
  HOLD: { tone: "warning", label: "نگه‌داری" },
  SCRAP: { tone: "danger", label: "ضایعات" },
};
export const RELEASE_STATE: Readonly<Record<string, ToneLabel>> = {
  ACTIVE: { tone: "success", label: "ترخیص‌شده" },
  ON_HOLD: { tone: "danger", label: "متوقف" },
  WITHDRAWN: { tone: "neutral", label: "پس‌گرفته‌شده" },
};
export const PRODUCT_HOLD_STATE: Readonly<Record<string, ToneLabel>> = {
  ACTIVE: { tone: "danger", label: "فعال" },
  RELEASED: { tone: "success", label: "برداشته‌شده" },
  RECORD_WITHDRAWN: { tone: "neutral", label: "پایان با پس‌گرفتن ترخیص" },
};
export const BLOCKED_STATE: Readonly<Record<string, ToneLabel>> = {
  OPEN: { tone: "warning", label: "هنوز کامل خارج نشده" },
  ISSUED: { tone: "success", label: "کامل خارج شد" },
  ENDED: { tone: "neutral", label: "پایان‌یافته" },
};
export const RETURN_STATE: Readonly<Record<string, ToneLabel>> = {
  REQUESTED: { tone: "warning", label: "در انتظار بازرسی" },
  IN_INSPECTION: { tone: "info", label: "در حال بازرسی" },
  DECIDED: { tone: "success", label: "تصمیم گرفته شد" },
};
export const RETURN_ORIGIN: Readonly<Record<string, string>> = {
  REFUSED: "مشتری نپذیرفت",
  AFTER_ACCEPTANCE: "برگشت پس از پذیرش مشتری",
  DISPATCH_ENTRY_ERROR: "ثبت اشتباه ارسال",
  RECEIPT_ENTRY_ERROR: "ثبت اشتباه رسید",
  GRADE_ERROR: "گرید اشتباه",
};

// ------------------------------------------------------------------------------------------- cases and permits (page 50)
export const CAPA_STATE: Readonly<Record<string, ToneLabel>> = {
  PLANNED: { tone: "neutral", label: "برنامه‌ریزی‌شده" },
  APPROVED: { tone: "info", label: "تأییدشده، در انتظار اجرا" },
  DONE: { tone: "warning", label: "انجام شد، اثر بررسی نشده" },
  EFFECTIVE: { tone: "success", label: "اثربخش" },
  NOT_EFFECTIVE: { tone: "danger", label: "بی‌اثر" },
  CANCELLED: { tone: "neutral", label: "لغو شد" },
};
/** The states of a lot as page 24 says them: no English word. */
export const LOT_STATE: Record<string, ToneLabel> = { ...LOT_STATUS, ON_HOLD: { label: "توقف کیفی", tone: "warning" } };
export const LOT_FORM: Readonly<Record<string, string>> = { ...LOT_KIND, LOT: "لات", ROLL: "رول", REMNANT: "باقی‌مانده" };
export const CAPA_KIND: Readonly<Record<string, string>> = { CORRECTIVE: "اقدام اصلاحی", PREVENTIVE: "اقدام پیشگیرانه" };
export const PERMIT_STATE: Readonly<Record<string, ToneLabel>> = {
  DRAFT: { tone: "neutral", label: "پیش‌نویس" },
  SUBMITTED: { tone: "warning", label: "در انتظار تأیید" },
  APPROVED: { tone: "success", label: "معتبر" },
  REJECTED: { tone: "danger", label: "رد شد" },
  EXPIRED: { tone: "neutral", label: "مدت تمام شد" },
  REVOKED: { tone: "danger", label: "لغو شد" },
};
/** An approved permit counts only inside its time, whatever is stored (the server looks at the clock too). */
export function permitState(p: { state: string; valid_from: string; valid_to: string }, now: number): ToneLabel {
  if (p.state === "APPROVED" && Date.parse(p.valid_to) <= now) return PERMIT_STATE.EXPIRED as ToneLabel;
  if (p.state === "APPROVED" && Date.parse(p.valid_from) > now) return { tone: "info", label: "تأیید شد، هنوز شروع نشده" };
  return toneLabel(PERMIT_STATE, p.state);
}
export const PERMIT_KIND: Readonly<Record<string, string>> = {
  GRADE_DIFFERENCE: "ارسال گرید پایین‌تر از سفارش",
  MATERIAL_SUBSTITUTION: "جایگزینی ماده",
  APPEARANCE_CHANGE: "تغییر ظاهری",
  PROCESS_CHANGE: "تغییر فرایند",
};
export const CAPACITY: Readonly<Record<string, string>> = { QA: "مدیر کیفیت", COMMERCIAL: "مدیر بازرگانی", ENGINEERING: "مهندسی", PLANNING: "برنامه‌ریزی" };
/** Fields of a case, an action and a permit; «kind» and «state» mean something else here than in an inspection. */
export const FIELDS50: Readonly<Record<string, string>> = {
  ...FIELDS, kind: "نوع", state: "وضعیت", ncr_id: "پرونده", capa_action_id: "اقدام", defect_ids: "عیب‌ها", affected_quantity: "مقدار درگیر", affected_quantity_text: "مقدار درگیر",
  affected_uom: "واحد مقدار درگیر", subject_kind: "موضوع", containment_note: "شرح مهار", no_hold_reason: "دلیل نبود توقف", root_cause_fa: "علت ریشه‌ای",
  owner_user_id: "مسئول اقدام", due_at: "مهلت", supersedes_action_id: "اقدام قبلی", result: "نتیجه", verification_acknowledged: "تأیید راستی‌آزمایی",
  deviation_permit_id: "مجوز", required_grade_id: "گرید سفارش", accepted_grade_id: "گرید مجاز", valid_from: "شروع اعتبار", valid_to: "پایان اعتبار",
  justification_fa: "دلیل درخواست", customer_consent_document_revision_id: "رضایت کتبی مشتری", capacity: "سمت", technical_package_id: "بسته فنی",
};

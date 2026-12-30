// Persian labels of page 24 (08.5): inspection of a material lot, its decision and the compulsory case.
import type { ToneLabel } from "./labels";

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

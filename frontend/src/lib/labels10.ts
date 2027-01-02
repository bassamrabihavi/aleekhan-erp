// Persian labels of the PHASE_10 pages (PHASE_10_DISCOVERY §9) and the texts of its refusals. Machine values stay in
// the API. Money is always labelled (lib/currency10.ts); an unknown figure is a named text, a figure the reader may not see is
// «دسترسی محدود» - never 0 and never a sample number.
import { toFaDigits } from "./format";
import { GROUP_STANDARD_LABEL } from "../api/phase04";
import type { ToneLabel } from "./labels";
import type { CostComponent, HiddenReason, MetricState, PayCancellation, PayStage, PriceBasis, RateKind, WaitingFor } from "../api/phase10";

export const RESTRICTED = "دسترسی محدود";

/** What is still open and closes a part of the pages. The ids are the packet's temporary ones where no DEC exists. */
export const OPEN10 = {
  costing: { id: "DEC-021", text: "روش محاسبه بهای استاندارد" },
  skillLevels: { id: "P10-D6", text: "مقیاس سطح مهارت" },
  metrics: { id: "P10-D7", text: "شاخص‌های اول داشبورد و منبع آن‌ها" },
  performance: { id: "P10-D5", text: "نمایش عملکرد فردی" },
} as const;

/** Persian text of the PHASE_10 refusal reasons (errors[].code; costing, hr and analytics refusals.py). */
export const REASON10: Readonly<Record<string, string>> = {
  REQUIRED: "این مقدار لازم است.",
  INVALID: "مقدار پذیرفته نشد (قالب، بازه یا شناسه نادرست است).",
  RATE_PERIOD_OVERLAP: "شروع این نرخ با یک نسخه تصمیم‌گرفته هم‌پوشانی دارد؛ تاریخ شروع بعدی را وارد کنید.",
  PRICE_PERIOD_OVERLAP: "شروع این قیمت با یک نسخه تصمیم‌گرفته هم‌پوشانی دارد؛ تاریخ شروع بعدی را وارد کنید.",
  RATE_CLASS_MISMATCH: "گروه منبع با نوع کارت (دستمزد / ماشین) یکی نیست.",
  CERTIFICATE_DATES_INVALID: "تاریخ صدور یا پایان اعتبار گواهی درست نیست.",
  PAY_START_NOT_AFTER_LATEST: "تاریخ شروع باید بعد از آخرین سابقه و درخواست باز همین فرد باشد.",
  METRIC_DIMENSION_NOT_ALLOWED: "این تفکیک برای شاخص تعریف نشده است.",
  METRIC_SOURCE_NOT_ALLOWED: "این منبع برای شاخص مجاز نیست.",
  CARD_ALREADY_EXISTS: "برای این کد یا گروه منبع کارت نرخ وجود دارد؛ نسخه تازه همان کارت را پیشنهاد دهید.",
  PERIOD_ALREADY_USED: "یک برآورد پس از تاریخ شروع از نسخه قبلی استفاده کرده است؛ تاریخ شروع دیرتری وارد کنید.",
  ESTIMATE_INCOMPLETE: "برآورد ناقص است؛ تا همه ورودی‌ها کامل نشود بازبینی و صدور ممکن نیست.",
  ESTIMATE_OUTDATED: "پس از محاسبه برآورد عوض شده یا دیگر معتبر نیست.",
  ESTIMATE_NOT_REVIEWED: "برآورد این پیشنهاد هنوز بازبینی نشده است.",
  ESTIMATE_REVIEW_BY_OWNER: "بازبینی این برآورد با مالک است، نه مدیر مالی.",
  ESTIMATE_REVIEW_BY_FINANCE: "بازبینی این برآورد با مدیر مالی است، نه مالک.",
  QUOTE_EXPIRED: "اعتبار پیشنهاد پایان یافته است؛ برآورد تازه با تاریخ بعدی لازم است.",
  QUOTE_RENEWAL_USED: "پیشنهاد معتبر بدون برآورد تازه فقط یک بار تمدید می‌شود و این تمدید انجام شده است؛ تغییر قیمت فروش در این قاعده اثری ندارد. برای اعتبار طولانی‌تر، برآوردی لازم است که پس از همان تمدید محاسبه شده باشد.",
  QUOTE_ISSUED_IMMUTABLE: "پیشنهاد صادرشده تغییر نمی‌کند؛ نسخه تازه بسازید.",
  PAY_REQUEST_STAGE_ORDER: "درخواست در مرحله‌ای نیست که این اقدام را بپذیرد.",
  METRIC_NOT_PUBLISHED: "این شاخص تعریف منتشرشده ندارد.",
  COSTING_METHOD_NOT_APPROVED: "روش محاسبه بها هنوز تصویب نشده است (DEC-021).",
  SKILL_LEVEL_NOT_APPROVED: "مقیاس سطح مهارت هنوز تصویب نشده است (P10-D6).",
  METRIC_DIMENSION_NOT_LISTED: "فهرست تفکیک‌های مجاز شاخص‌ها هنوز تصویب نشده است (P10-D5).",
  METRIC_SOURCE_NOT_LISTED: "فهرست منبع‌های مجاز شاخص‌ها هنوز تصویب نشده است (P10-D7).",
  PAY_STAGE_ALREADY_DECIDED: "شما در یک مرحله همین درخواست تصمیم گرفته‌اید؛ مرحله بعد با شخص دیگری است.",
  OWN_RECORD: "هیچ‌کس پرونده خودش را ثبت یا تأیید نمی‌کند.",
  PAY_MEMBER_INACTIVE: "این فرد دیگر فعال نیست؛ حقوق فرد غیرفعال تغییر نمی‌کند.",
  PAY_DEPUTY_HOLDS_STAGE: "یک نفر نمی‌تواند هم جانشین تأیید حقوق باشد و هم یکی از سه مرحله تأیید حقوق (مدیر تولید، مدیر منابع انسانی، مالک) را بر عهده داشته باشد؛ وگرنه درخواستی که درباره آن تصمیم گرفته، در مرحله بعد بی‌تصمیم می‌ماند. چیزی ثبت نشد. شخص دیگری را برگزینید، یا اول نقش دیگر او را لغو کنید.",
  PAY_CANCEL_TOO_LATE: "تاریخ شروع این تغییر رسیده است؛ دیگر لغو نمی‌شود.",
  PAY_CANCEL_PENDING: "یک درخواست لغو برای همین تغییر منتظر تصمیم است.",
  LABOUR_GROUP_EMPTY: "در این روز هیچ فرد فعالی مهارت تأییدشده این گروه را ندارد.",
  LABOUR_PAY_MISSING: "برای یک یا چند عضو گروه در این روز حقوق ثبت‌شده‌ای نیست.",
  LABOUR_ASSIGNMENT_MISSING: "یک یا چند عضو گروه در این روز دقیقاً یک تخصیص شیفت ندارند.",
  LABOUR_CALENDAR_NOT_APPROVED: "تقویم کاری همه روزهای این سال شمسی تأیید نشده است.",
  LABOUR_SHORT_DAY: "تقویم کاری این سال روز کوتاهی دارد که ساعت آن نوشته نشده است.",
  LABOUR_NO_MINUTES: "یک یا چند عضو گروه در این سال شمسی هیچ دقیقه حضوری در تقویم ندارند.",
  LABOUR_DATA_PENDING: "اطلاعات این گروه برای این روز هنوز کامل پردازش نشده است.",
  LABOUR_RUN_BUSY: "محاسبه دیگری در حال انجام است.",
  LABOUR_DATA_CHANGED: "هنگام محاسبه، اطلاعات عوض شد.",
  LABOUR_RUN_TIME_LIMIT: "محاسبه بیش از زمان مجاز طول کشید و متوقف شد.",
};

/** What to do about each refusal of a labour rate run (10.3b): the system never fills a gap with a guess. */
export const LABOUR_FIX: Readonly<Record<string, string>> = {
  LABOUR_GROUP_EMPTY: "مهارت افراد گروه باید ثبت و تأیید شده باشد؛ گروه و تاریخ را هم بررسی کنید.",
  LABOUR_PAY_MISSING: "حقوق هر عضو را با درخواست بازنگری حقوق و تأیید سه مرحله ثبت کنید.",
  LABOUR_ASSIGNMENT_MISSING: "برنامه‌ریزی باید برای هر عضو فقط یک تخصیص شیفت در این روز ثبت کند.",
  LABOUR_CALENDAR_NOT_APPROVED: "تقویم باید از روز اول تا آخر سال شمسی تأیید شده باشد؛ نسخه‌ای که از میانه سال شروع شود کافی نیست.",
  LABOUR_SHORT_DAY: "ساعت شروع و پایان روز کوتاه را در تقویم کاری بنویسید و دوباره تأیید کنید.",
  LABOUR_NO_MINUTES: "تقویم و گروه شیفت این اعضا را بررسی کنید.",
  LABOUR_DATA_PENDING: "چند دقیقه بعد دوباره امتحان کنید. اگر باز هم همین پیام آمد، به واحد IT خبر دهید.",
  LABOUR_RUN_BUSY: "چیزی ثبت نشده است. چند ثانیه صبر کنید و دوباره «محاسبه» را بزنید.",
  LABOUR_DATA_CHANGED: "چیزی ثبت نشده است. دوباره «محاسبه» را بزنید تا با اطلاعات تازه انجام شود.",
  LABOUR_RUN_TIME_LIMIT: "چیزی ثبت نشده است. کمی بعد دوباره امتحان کنید. اگر باز هم همین پیام آمد، به واحد IT خبر دهید.",
};
/** Refusals that pass by themselves: the same run may be tried again. */
export const LABOUR_AGAIN: ReadonlySet<string> = new Set(["LABOUR_DATA_PENDING", "LABOUR_RUN_BUSY", "LABOUR_DATA_CHANGED", "LABOUR_RUN_TIME_LIMIT"]);
export const LABOUR_RUN_429 = "در هر دقیقه فقط چند محاسبه پذیرفته می‌شود و شما از این تعداد گذشته‌اید. محاسبه‌ای ثبت نشده است؛ حدود یک دقیقه صبر کنید و دوباره «محاسبه» را بزنید. گروه و تاریخ فرم می‌ماند.";
/** A LABOUR_* reason that this page does not know yet. */
export const LABOUR_UNKNOWN = { reason: "اطلاعات این گروه برای محاسبه در این روز آماده نیست.", fix: "گروه و تاریخ را بررسی کنید و دوباره امتحان کنید. اگر باز هم همین پیام آمد، به واحد IT خبر دهید." } as const;

/** P10-D8: the general reason only; the page never says who or how much. */
export const HIDDEN_REASON: Record<HiddenReason, string> = {
  SMALL_GROUP: "گروه کم‌نفر است و نرخ آن حقوق افراد را نشان می‌دهد",
  COMPARISON: "مقایسه آن با نرخ‌های دیدنی، حقوق کسی را نشان می‌دهد",
};
export const hiddenWhy = (r: string): string => (r in HIDDEN_REASON ? HIDDEN_REASON[r as HiddenReason] : "برای حفظ محرمانگی حقوق پنهان است");
/** The server's own mask of a free text beside a hidden rate. */
export const MASKED = "[REDACTED]";

/** P10-D9: what a pay value is, wherever one is typed or shown. */
export const PAY_MEANING = "هزینه کامل کارفرما برای یک سال کامل شمسی (ریال)، شامل مزایا، بیمه سهم کارفرما، عیدی و سنوات";
/** DEC-022: who decides each stage. */
export const STAGE_DECIDER: Partial<Record<PayStage, string>> = { PERFORMANCE_REVIEW: "مدیر تولید", HR_REVIEW: "مدیر منابع انسانی", MANAGEMENT_APPROVAL: "مالک" };
/** P10-D18 and P10-D11: who can decide now. `stage` is the one that decides: for an open cancellation the management stage. */
export function waitingText(w: WaitingFor | null | undefined, stage: PayStage): string | null {
  const who = STAGE_DECIDER[stage] ?? "تصمیم‌گیرنده این مرحله";
  switch (w) {
    case "STAGE_HOLDER": return `منتظر ${who}`;
    case "DEPUTY": return `درباره خود ${who} است؛ منتظر جانشین او`;
    case "DEPUTY_MISSING": return `درباره خود ${who} است و جانشینی که بتواند تصمیم بگیرد تعیین نشده؛ منتظر می‌ماند`;
    case "STAGE_HOLDER_MISSING": return `اکنون کسی با نقش ${who} نمی‌تواند درباره آن تصمیم بگیرد؛ منتظر می‌ماند`;
    default: return null;
  }
}
export const CANCELLATION: Record<PayCancellation["status"], ToneLabel> = {
  REQUESTED: { label: "لغو: منتظر تصمیم", tone: "warning" },
  APPROVED: { label: "لغو: تأیید شد", tone: "neutral" },
  REJECTED: { label: "لغو: رد شد", tone: "danger" },
  LAPSED: { label: "لغو: بی‌تصمیم ماند", tone: "neutral" },
};
/** What each state of a cancellation means for the change itself. */
export const CANCELLATION_EFFECT: Record<Exclude<PayCancellation["status"], "REQUESTED">, string> = {
  APPROVED: "تغییر لغو شده است و اجرا نمی‌شود.",
  REJECTED: "تغییر همچنان تأییدشده است.",
  LAPSED: "تا تاریخ شروع کسی تصمیم نگرفت و تغییر اجرا شد.",
};

export const COMPONENT_FA: Record<CostComponent, { label: string; basis: string }> = {
  MATERIAL: { label: "مواد اولیه", basis: "BOM × قیمت معتبر" },
  LABOUR: { label: "دستمزد", basis: "زمان OPC × نرخ گروه مهارت" },
  MACHINE: { label: "ماشین و انرژی", basis: "زمان ماشین × نرخ" },
  SETUP_LABOUR: { label: "راه‌اندازی — نفر", basis: "یک بار در سفارش × نرخ" },
  SETUP_MACHINE: { label: "راه‌اندازی — ماشین", basis: "یک بار در سفارش × نرخ" },
  TOOLING: { label: "ابزار", basis: "در این برآورد قاعده‌ای ندارد" },
  PACKAGING: { label: "بسته‌بندی", basis: "در این برآورد قاعده‌ای ندارد" },
  FIXED_ORDER: { label: "هزینه ثابت سفارش", basis: "در این برآورد قاعده‌ای ندارد" },
  OVERHEAD: { label: "سربار", basis: "دقیقه کار × نرخ سربار" },
  WAITING: { label: "انتظار", basis: "در این برآورد قاعده‌ای ندارد" },
};

/** `Estimate.in_overhead_rate`: paid with the overhead rate, so no line and no amount, also not zero. */
export const IN_OVERHEAD = "در نرخ سربار";
/** What Finance must put into the overhead rate: said where it is proposed and where it is approved (REV-1302). The server cannot check it. */
export const OVERHEAD_NOTICE = "این نرخ باید هزینه ابزار، بسته‌بندی، انتظار و هزینه ثابت سفارش را هم در خود داشته باشد؛ این چهار هزینه در برآورد جداگانه حساب نمی‌شوند و سامانه نمی‌تواند بررسی کند که در نرخ آمده‌اند. ماده بسته‌بندی که در BOM هست، دوباره در نرخ نیاید. برای نرخ هر دقیقه، سربار سالانه را بر همه دقیقه‌های کار سال، با دقیقه‌های راه‌اندازی، تقسیم کنید.";

/** Why a line has no amount: the short name shown in place of the number, the reason and who can fix it. */
export const PROBLEM_FA: Readonly<Record<string, { name: string; why: string }>> = {
  MATERIAL_PRICE_MISSING: { name: "قیمت ماده ثبت نشده", why: "برای یک یا چند ماده BOM قیمت تأییدشده وجود ندارد؛ تأمین باید قیمت را ثبت و مدیر تأمین تأیید کند." },
  MATERIAL_PRICE_EXPIRED: { name: "قیمت ماده منقضی", why: "اعتبار قیمت یک یا چند ماده گذشته است؛ تأمین باید قیمت تازه ثبت کند." },
  RATE_MISSING: { name: "نرخ ثبت نشده", why: "برای دستمزد، ماشین یا سربار نرخ تأییدشده‌ای در این تاریخ نیست. نرخ ماشین و سربار در صفحه نرخ‌ها پیشنهاد می‌شود؛ نرخ دستمزد از محاسبه منابع انسانی (صفحه ۳۸) پیشنهاد می‌شود." },
  UOM_CONVERSION_MISSING: { name: "تبدیل واحد ندارد", why: "واحد BOM و واحد قیمت یکی نیست و تبدیل تأییدشده‌ای ثبت نشده است." },
  TIME_STANDARD_MISSING: { name: "زمان استاندارد ندارد", why: "عملیات OPC زمان استاندارد منتشرشده ندارد؛ زمان از فایل یا حدس گرفته نمی‌شود." },
  BOM_INCOMPLETE: { name: "BOM ناقص", why: "ردیف حل‌نشده یا مقدار نامعلوم در BOM هست؛ مهندسی باید آن را کامل کند." },
  COMPONENT_POLICY_MISSING: { name: "قاعده‌ای برای این حالت نیست", why: "برای این حالت قاعده حساب‌کردن نیست: عملیات جایگزین یا اختیاری، چند گروه منبع در یک عملیات، دقیقه کار روی عملیات «انتظار»، یا چند قیمت معتبر برای یک ماده. مهندسی باید BOM یا OPC را روشن کند، یا تأمین قیمت را." },
};
export const problemName = (code: string | null | undefined, component?: CostComponent): string => (code === "RATE_MISSING" && component === "OVERHEAD" ? "نرخ سربار ثبت نشده" : code ? (PROBLEM_FA[code]?.name ?? "علت دیگر") : "نامشخص");
/** An estimate of an older rule has nothing `in_overhead_rate`: no BOM, OPC or price repairs it (REV-1270). */
export const OLD_RULE_WHY = "این برآورد با قاعده قدیمی‌تر محاسبه شده است و آن قاعده برای همه هزینه‌ها راهی نداشت. اصلاح BOM، OPC یا قیمت این برآورد را کامل نمی‌کند؛ برآورد تازه‌ای محاسبه کنید.";
/** The explanation of a reason; a code this page does not know yet is shown as it came. */
export const problemWhy = (code: string, oldRule = false): string => (oldRule && code === "COMPONENT_POLICY_MISSING" ? OLD_RULE_WHY : undefined) ?? PROBLEM_FA[code]?.why ?? `سرور این علت را با کد ${code} اعلام کرده است.`;

/** P10-D13: what a calculation today would take from elsewhere. RATE is any rate; the page never says which one. */
export const OUTDATED_FA: Readonly<Record<string, string>> = {
  STYLE_REVISION: "نسخه استایل",
  BOM: "نسخه BOM",
  OPC: "نسخه OPC",
  TIME_STANDARD: "زمان استاندارد",
  RATE: "نرخ",
  MATERIAL_PRICE: "قیمت مواد",
  UNIT_CONVERSION: "تبدیل واحد",
  CALCULATION_RULE: "قاعده محاسبه",
};
export const outdatedName = (kind: string): string => OUTDATED_FA[kind] ?? "ورودی دیگر";
export const outdatedNames = (kinds: readonly string[]): string => [...new Set(kinds.map(outdatedName))].join("، ");
/** Outdated for certain, as a list says it (REV-1374); without the mark an estimate can still be outdated. */
export const knownOld = (e: { status: string; known_outdated?: boolean }): boolean => e.known_outdated === true && (e.status === "CALCULATED" || e.status === "REVIEWED");
/** With one of these a calculation on the same basis would be outdated again. */
export const needsNewBasis = (kinds: readonly string[]): boolean => kinds.some((k) => k === "STYLE_REVISION" || k === "BOM" || k === "OPC");
/** The next step after a refusal that has its own answer wherever it appears on the PHASE_10 pages. */
export const NEXT10: Readonly<Record<string, string>> = {
  ESTIMATE_OUTDATED: "برآورد تازه‌ای محاسبه و بازبینی شود؛ پیشنهاد قیمت را روی برآورد تازه بسازید.",
  ESTIMATE_REVIEW_BY_OWNER: "چیزی ثبت نشد. از مالک بخواهید این برآورد را بازبینی کند.",
  ESTIMATE_REVIEW_BY_FINANCE: "چیزی ثبت نشد. از مدیر مالی بخواهید این برآورد را بازبینی کند.",
  QUOTE_RENEWAL_USED: "چیزی ثبت نشد. برآورد تازه‌ای محاسبه و بازبینی شود و پیشنهاد روی آن ساخته شود؛ یا آخرین روز اعتبار را دیرتر از پیشنهاد صادرشده قبلی همین مشتری برای همین استایل و همین تعداد نگذارید.",
  PAY_MEMBER_INACTIVE: "چیزی ثبت نشد. رد درخواست، یا پس‌گرفتن پیش‌نویس، همچنان ممکن است. اگر این فرد دوباره فعال شود، همین کار را از نو انجام دهید.",
  PAY_CANCEL_TOO_LATE: "چیزی ثبت نشد. لغو فقط تا روز پیش از تاریخ شروع ممکن است و این تغییر اجرا می‌شود. برای اصلاح، درخواست تازه‌ای با تاریخ شروع بعدی بسازید.",
  PAY_CANCEL_PENDING: "درخواست دیگری ثبت نشد. مالک، یا اگر تغییر درباره خود اوست جانشین او، درباره همان درخواست لغو تصمیم می‌گیرد.",
  MASTER_NOT_ACTIVE: "مشتری غیرفعال است و پیشنهاد قیمت برای او ساخته، بازبینی یا صادر نمی‌شود. مشتری دیگری انتخاب کنید یا فعال‌شدن او را از مسئول مشتریان بخواهید.",
};

/** DEC-011, item 7: a label, never a block. Nothing is said about measured times (false). */
export const TIME_KIND: { readonly estimated: ToneLabel & { why: string }; readonly unknown: ToneLabel & { why: string } } = {
  estimated: { label: "زمان تخمینی", tone: "warning", why: "دست‌کم یکی از زمان‌های استاندارد این برآورد تخمین مهندسی است، نه اندازه‌گیری. محاسبه، بازبینی و پیشنهاد قیمت بسته نمی‌شود؛ فقط هنگام تصمیم به آن توجه کنید." },
  unknown: { label: "نوع زمان ثبت نشده", tone: "neutral", why: "این برآورد پیش از آن محاسبه شده که سامانه تخمینی یا اندازه‌گیری‌بودن زمان را ثبت کند. اگر لازم است بدانید، برآورد تازه‌ای محاسبه کنید." },
};
export const timeKind = (v: boolean | null | undefined): (typeof TIME_KIND)["estimated"] | null => (v === true ? TIME_KIND.estimated : v === null ? TIME_KIND.unknown : null);

/** DEC-011, item 6: the time of a line is the published standard of another style. The same words as on the pages of time studies. */
export const GROUP_TIME = { label: GROUP_STANDARD_LABEL, why: "برای این عملیات در خود این استایل زمان منتشرشده‌ای نیست؛ زمان استاندارد استایل دیگری از همان گروه تأییدشده به کار رفته است. شناسه ستون «منبع» از همان استاندارد است." } as const;

export const ESTIMATE_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  CALCULATED: { label: "محاسبه‌شده", tone: "info" },
  REVIEWED: { label: "بازبینی‌شده", tone: "success" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const COMPLETENESS: Record<string, ToneLabel> = {
  COMPLETE: { label: "کامل", tone: "success" },
  INCOMPLETE: { label: "ناقص", tone: "warning" },
};
export const QUOTE_STATUS: Record<string, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "info" },
  REVIEWED: { label: "بازبینی‌شده", tone: "info" },
  ISSUED: { label: "صادرشده — ثابت", tone: "success" },
  EXPIRED: { label: "اعتبار تمام‌شده", tone: "warning" },
  REVISED: { label: "نسخه تازه دارد", tone: "neutral" },
  WITHDRAWN: { label: "پس‌گرفته‌شده", tone: "danger" },
};
export const PERIOD_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "منتظر تأیید", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  SUPERSEDED: { label: "جایگزین‌شده", tone: "neutral" },
};
export const RATE_KIND: Record<RateKind, string> = { LABOUR: "دستمزد", MACHINE: "ماشین", OVERHEAD: "سربار" };
/** What a rate is per; the unit of money stands before it. */
export const RATE_PER: Record<string, string> = {
  PER_PERSON_MINUTE: "نفر-دقیقه",
  PER_MACHINE_MINUTE: "ماشین-دقیقه",
  PER_OVERHEAD_DRIVER_UNIT: "دقیقه کار",
};
export const rateUnit = (per: string, money: string): string => (RATE_PER[per] ? `${money} / ${RATE_PER[per]}` : money);
export const PRICE_BASIS: Record<PriceBasis, string> = {
  LAST_PURCHASE: "آخرین خرید",
  SUPPLIER_QUOTATION: "پیش‌فاکتور تأمین‌کننده",
  AGREED_STANDARD: "قیمت استاندارد توافقی",
};
export const CERTIFICATE_STATUS: Record<string, ToneLabel> = {
  VALID: { label: "معتبر", tone: "success" },
  EXPIRED: { label: "منقضی", tone: "danger" },
  REVOKED: { label: "باطل‌شده", tone: "neutral" },
};
export const TRAINING_RESULT: Record<string, ToneLabel> = {
  IN_PROGRESS: { label: "در حال آموزش", tone: "info" },
  PASSED: { label: "گذرانده", tone: "success" },
  NOT_PASSED: { label: "نگذرانده", tone: "danger" },
};
export const PAY_STAGE: Record<PayStage, ToneLabel> = {
  DRAFT: { label: "پیش‌نویس", tone: "neutral" },
  PERFORMANCE_REVIEW: { label: "بررسی عملکرد", tone: "info" },
  HR_REVIEW: { label: "بررسی منابع انسانی", tone: "warning" },
  MANAGEMENT_APPROVAL: { label: "تأیید مدیریت", tone: "warning" },
  APPROVED: { label: "تأییدشده", tone: "success" },
  EFFECTIVE: { label: "اجراشده", tone: "success" },
  REJECTED: { label: "ردشده", tone: "danger" },
  WITHDRAWN: { label: "پس‌گرفته‌شده", tone: "neutral" },
  CANCELLED: { label: "لغوشده", tone: "neutral" },
};
export const METRIC_STATE: Record<MetricState, ToneLabel> = {
  OK: { label: "به‌روز و کامل", tone: "success" },
  STALE: { label: "کهنه", tone: "warning" },
  UNAVAILABLE: { label: "داده در دسترس نیست", tone: "neutral" },
  NOT_APPROVED: { label: "تعریف مصوب ندارد", tone: "neutral" },
};
export const METRIC_STATUS: Record<string, ToneLabel> = {
  PROPOSED: { label: "پیشنهادی", tone: "warning" },
  APPROVED: { label: "تأییدشده، منتشرنشده", tone: "info" },
  REJECTED: { label: "ردشده", tone: "danger" },
  PUBLISHED: { label: "منتشرشده", tone: "success" },
  RETIRED: { label: "بازنشسته", tone: "neutral" },
};

/** What the reader can do after a refusal, by HTTP status / code (shown under the server's own message). */
/** `write` carries an Idempotency-Key; `read` changes nothing; every repeat of a `logged-read` (pay) is a view of its own. */
export type RequestKind = "write" | "read" | "logged-read";
const NO_ANSWER: Readonly<Record<RequestKind, string>> = {
  write: "نتیجه معلوم نیست. دوباره بزنید: همان درخواست فرستاده می‌شود و مورد تکراری ساخته نمی‌شود.",
  read: "پاسخی نرسید و چیزی تغییر نکرده است؛ کمی بعد دوباره بزنید.",
  "logged-read": "پاسخی نرسید. اگر دوباره بزنید، ممکن است یک مشاهده دیگر هم با نام شما ثبت شود.",
};

export function nextStep(status: number | null, code: string | null, kind: RequestKind = "write"): string | null {
  if (code === "MFA_REQUIRED") return "برای این اقدام کد دومرحله‌ای تازه لازم است؛ دوباره بزنید و کد را وارد کنید.";
  if (code === "RULE_NOT_APPROVED") return null;
  if (code === "IDEMPOTENCY_IN_PROGRESS") return "همین درخواست هنوز در حال انجام است؛ چند ثانیه بعد دوباره بزنید. دوباره‌زدن مورد تکراری نمی‌سازد.";
  if (code === "IDEMPOTENCY_KEY_REUSED") return "فرم پس از ارسال قبلی تغییر کرده است؛ یک بار دیگر ثبت کنید.";
  if (code === "VERSION_CONFLICT") return null;
  if (status === null || status >= 500) return NO_ANSWER[kind];
  if (status === 409) return "وضعیت این مورد این اقدام را نمی‌پذیرد؛ داده تازه را ببینید و دوباره تصمیم بگیرید.";
  if (status === 412) return "مورد در این فاصله تغییر کرده است؛ داده تازه را ببینید و دوباره ثبت کنید.";
  if (status === 422 || status === 400) return "ورودی‌ها را اصلاح کنید و دوباره بفرستید؛ چیزی ثبت نشده است.";
  if (status === 429) return "تعداد درخواست‌ها از حد گذشته است؛ حدود یک دقیقه صبر کنید و دوباره بزنید. چیزی از فرم پاک نمی‌شود.";
  if (status === 404) return "این مورد پیدا نشد یا برای نقش شما قابل دیدن نیست.";
  return null;
}

export const faCount = (n: number | null | undefined, loading = false): string => (n === null || n === undefined ? (loading ? "…" : "—") : toFaDigits(n));

/** Beside the name of a person or group that is not active any more, wherever one is shown or chosen (REV-1373). */
export const offMark = (active: boolean): string => (active ? "" : " (غیرفعال)");

/** A record id typed by hand (the form the API takes). */
export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

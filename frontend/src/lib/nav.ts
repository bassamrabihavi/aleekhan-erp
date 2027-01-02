// Navigation catalogue (role-aware: an item is shown when any of its actions is granted - cosmetic only, the
// server re-checks every call) and the shared /version query.
import { useQuery } from "@tanstack/react-query";

import { DECIDE_PERMS, PERM } from "../api/phase02";
import { PERM3 } from "../api/phase03";
import { PERM4 } from "../api/phase04";
import { PERM5 } from "../api/phase05";
import { PERM6 } from "../api/phase06";
import { PERM7 } from "../api/phase07";
import { PERM8 } from "../api/phase08";
import { PERM9 } from "../api/phase09";
import type { IconName } from "../components/Icon";
import { fetchVersion } from "../api/platform";

export interface NavItem {
  path: string;
  label: string;
  /** Page number of the DRAFT catalog (UI_PAGE_PHASE_MAP.csv), if any. */
  page?: number;
  /** Shown when any of these actions is granted (cosmetic: the server re-checks every call). */
  anyOf?: readonly string[];
  /** Shown also when all of these actions are granted. */
  orAllOf?: readonly string[];
  /** Side-menu icon (DEC-061 icon rail). */
  icon: IconName;
}

export const NAV: readonly NavItem[] = [
  { path: "/", label: "پیشخوان", icon: "home" },
  {
    path: "/work",
    label: "کارها و تأییدها",
    icon: "tasks",
    page: 39,
    anyOf: ["platform.workflow.task.read", "platform.workflow.approval.read", ...DECIDE_PERMS],
  },
  // PHASE_02 (02.5)
  { path: "/serials", label: "مرکز کنترل سریال", icon: "serial", page: 1, anyOf: [PERM.serialRead] },
  { path: "/orders", label: "ثبت سفارش و کدگذاری", icon: "order", page: 29, anyOf: [PERM.orderRead] },
  // REV-0295: shortcut to the order wizard (page 29 «ثبت سفارش جدید»), only for users who may create orders
  { path: "/orders/new", label: "ثبت سفارش جدید", icon: "orderNew", page: 29, anyOf: [PERM.orderManage] },
  { path: "/changes", label: "تغییرات سفارش", icon: "change", page: 33, anyOf: [PERM.changeRead] },
  { path: "/products", label: "محصولات و استایل‌ها", icon: "product", page: 4, anyOf: [PERM.productRead] },
  { path: "/customers", label: "مشتریان و برندها", icon: "customers", anyOf: [PERM.customerRead] },
  { path: "/code-rules", label: "قاعده کد ۱۴رقمی", icon: "code", anyOf: [PERM.ruleRead] },
  // PHASE_03 (03.5)
  { path: "/engineering/dxf", label: "استخراج تیغه از DXF", icon: "layers", page: 7, anyOf: [PERM3.dxfRead] },
  { path: "/engineering/dies", label: "بانک تیغه‌ها", icon: "scissors", page: 8, anyOf: [PERM3.dieRead] },
  { path: "/supply/fabrication", label: "ساخت و تأمین ابزار", icon: "truck", page: 10, anyOf: [PERM3.supplyRead] },
  { path: "/engineering/cliches", label: "بانک کلیشه‌ها", icon: "image", page: 11, anyOf: [PERM3.clicheRead] },
  { path: "/engineering/jigs", label: "مقر و جیگ", icon: "cube", page: 13, anyOf: [PERM3.jigRead] },
  { path: "/engineering/skiving", label: "لیویس", icon: "needle", page: 14, anyOf: [PERM3.skivingRead] },
  { path: "/engineering/packages", label: "بسته فنی", icon: "clipboard", page: 17, anyOf: [PERM3.packageRead] },
  // PHASE_04 (04.5)
  { path: "/engineering/bom", label: "ساختار مواد (BOM)", icon: "chart", page: 15, anyOf: [PERM4.bomRead] },
  { path: "/engineering/opc", label: "مسیر عملیات (OPC)", icon: "history", page: 16, anyOf: [PERM4.opcRead] },
  { path: "/engineering/time-studies", label: "زمان‌سنجی", icon: "clock", anyOf: [PERM4.studyRead] },
  { path: "/engineering/materials", label: "مواد و واحدها", icon: "product", anyOf: [PERM4.materialRead] },
  { path: "/engineering/production-sheets", label: "برگه تولید و لیست برش", icon: "documents", page: 5, anyOf: [PERM4.sheetRead] },
  // PHASE_05 (05.5)
  { path: "/planning", label: "اتاق کنترل برنامه‌ریزی", icon: "chart", page: 3, anyOf: [PERM5.scheduleRead] },
  { path: "/planning/programs", label: "برنامه سفارش فصل/ماه/هفته", icon: "calendar", page: 30, anyOf: [PERM5.programRead] },
  { path: "/planning/schedule", label: "زمان‌بندی تفصیلی", icon: "clock", page: 31, anyOf: [PERM5.scheduleRead] },
  { path: "/planning/scenarios", label: "شبیه‌ساز ظرفیت", icon: "layers", page: 32, anyOf: [PERM5.scenarioRead] },
  { path: "/resources/calendars", label: "تقویم کاری و شیفت‌ها", icon: "calendar", anyOf: [PERM5.calendarRead] },
  { path: "/maintenance/machines", label: "نگهداری و کالیبراسیون", icon: "gear", page: 51, anyOf: [PERM5.machineRead, PERM7.repairRead, PERM7.instrumentRead] },
  // PHASE_06 (06.5)
  { path: "/warehouse/stock", label: "موجودی و شمارش", icon: "cube", page: 49, anyOf: [PERM6.stockRead] },
  { path: "/warehouse/separations", label: "جداسازی و رزرو مواد", icon: "inbox", page: 18, anyOf: [PERM6.reservationRead] },
  { path: "/warehouse/gaps", label: "کسری‌ها و پرونده GAP", icon: "alert", page: 19, anyOf: [PERM6.gapRead] },
  { path: "/supply/requirements", label: "نیازسنجی تجمیعی", icon: "truck", page: 20, anyOf: [PERM6.requirementRead] },
  { path: "/qa/materials", label: "QA مواد و قرنطینه", icon: "quality", page: 24, anyOf: [PERM6.holdRead] },
  // PHASE_08 (08.5)
  { path: "/qa/products", label: "کنترل کیفیت محصول (QC)", icon: "quality", page: 25, anyOf: [PERM8.inspectionRead] },
  { path: "/qa/nonconformity", label: "عدم انطباق و مجوز انحراف", icon: "quality", page: 50, anyOf: [PERM8.ncrRead, PERM8.deviationRead] },
  { path: "/integration/imports", label: "ورود اطلاعات راهکاران", icon: "source", page: 43, anyOf: [PERM6.importRead] },
  { path: "/integration/reconciliation", label: "مغایرت و تطبیق", icon: "check", page: 44, anyOf: [PERM6.reconRead] },
  // PHASE_07 (07.5)
  { path: "/production/lines", label: "اجرای خطوط تولید", icon: "source", page: 22, anyOf: [PERM7.batchRead] },
  { path: "/production/terminal", label: "ترمینال اپراتور", icon: "bolt", page: 23, anyOf: [PERM7.activityRecord] },
  { path: "/production/supervisor", label: "سرپرست خط و تحویل شیفت", icon: "user", page: 28, anyOf: [PERM7.shiftRead], orAllOf: [PERM7.performanceRead, PERM7.batchRead] },
  { path: "/production/hall-board", label: "تابلوی زنده سالن", icon: "chart", page: 48, anyOf: [PERM7.boardRead] },
  // PHASE_09
  { path: "/fg/store", label: "انبار محصول نهایی", icon: "inbox", page: 26, anyOf: [PERM9.stockRead] },
  { path: "/dispatch/shipments", label: "ارسال و حواله مشتری", icon: "truck", page: 27, anyOf: [PERM9.shipmentRead] },
  { path: "/documents", label: "اسناد", icon: "documents", page: 40, anyOf: ["platform.document.read"] },
  { path: "/org", label: "درخت سازمانی", icon: "org", anyOf: ["platform.org.read"] },
  {
    path: "/security",
    label: "امنیت و کاربران",
    icon: "security",
    page: 46,
    anyOf: [
      "platform.identity.user.read",
      "platform.identity.role.read",
      "platform.identity.assignment.read",
    ],
  },
  { path: "/parameters", label: "پارامترها", icon: "parameters", page: 42, anyOf: ["platform.config.parameter.read"] },
  {
    path: "/ops",
    label: "سلامت سامانه و Job",
    icon: "ops",
    page: 36,
    anyOf: ["platform.ops.health.read", "platform.ops.job.read", "platform.audit.integrity.read"],
  },
  { path: "/me/sessions", label: "جلسه‌های من", icon: "sessions" },
  { path: "/status", label: "وضعیت زیرساخت", icon: "status" },
];

/** The one page of the account of the hall screen (DEC-121): its menu has nothing else and every address leads there. */
export const DISPLAY_PAGE = "/production/hall-board";

export function navAllowed(n: NavItem, can: (action: string) => boolean): boolean {
  return !n.anyOf || n.anyOf.some(can) || (n.orAllOf?.every(can) ?? false);
}

export function useVersion() {
  return useQuery({ queryKey: ["platform", "version"], queryFn: ({ signal }) => fetchVersion(signal), staleTime: 300_000 });
}

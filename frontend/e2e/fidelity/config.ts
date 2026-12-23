// DEC-061 fidelity harness (PHASE_02 / 02.8 rework, REV-0295 measurement; PHASE_03 / 03.5 region maps of pages
// 7-14, 17): constants and the mockup region map.
//
// The ONE place for the acceptance threshold, the score weights and the widths. The region map below names, per
// page, which mockup element is which region (CSS selector inside the rendered mockup) and which labels are its
// required children. Boxes, children texts, item counts and style references are then EXTRACTED automatically
// from the rendered mockup (fidelity.spec.ts, FIDELITY_EXTRACT=1) into specs/page-XX.json. Pages 1 and 2 have no
// HTML mockup (only the concept PNGs in 01_02_concepts): their specs are hand-authored (README.md).
import path from "node:path";
import { fileURLToPath } from "node:url";

/** DEC-061: a page is accepted only at >= 95 % at every width. */
export const THRESHOLD = 0.95;
/**
 * Score per width = 0.30 x presence + 0.25 x layout + 0.30 x form + 0.15 x style, where form = 0.20 x form checks
 * + 0.10 x structure (blurred-grayscale SSIM). Tightened 2026-11-18 (orchestrator, DEC-061: visual similarity, not
 * only "a region exists in the right box"); README.md "Score".
 */
export const WEIGHTS = { presence: 0.3, layout: 0.25, form_checks: 0.2, structure: 0.1, style: 0.15 } as const;
/**
 * Form checks (README.md "Form"): count features must reach (1 - count) x the mockup count (at least 1); dots, pills
 * and bars must also stay at most (1 + countUpper) x the mockup count + countUpperSlack; the big number at least
 * bigRatio x the mockup's (when the mockup's is >= bigMinPx); the image slot at least imageRatio x the mockup's
 * width and height; buttons count only when styled as buttons (border or background) and >= buttonMinPx high.
 */
export const FORM_TOL = { count: 0.25, countUpper: 0.5, countUpperSlack: 2, bigRatio: 0.8, bigMinPx: 16, imageRatio: 0.6, buttonMinPx: 28 } as const;
/**
 * Structure similarity (structure.ts): each region crop is drawn at oversample x a grid gridW wide (height from the
 * mockup box aspect, clamped), area-averaged to the grid, blurred (Gaussian, blurSigma grid px), contrast-normalised
 * and compared with SSIM (window x window). SSIM >= full scores 1, below that linearly.
 */
export const STRUCTURE = { gridW: 64, gridMinH: 6, gridMaxH: 192, oversample: 4, blurSigma: 1.5, window: 7, full: 0.6, maxShotH: 6000 } as const;
/** A region is "in place" when the IoU of its normalised box with the mockup box is at least this. */
export const IOU_MIN = 0.5;
/** A child label counts as present when at least this share of its words occurs in the region text. */
export const LABEL_TOKEN_SHARE = 0.6;
/** Style tolerances. */
export const TOL = { radiusPx: 4, headingRatio: 0.25, paddingPx: 8 } as const;
/**
 * DEC-061 amendment (2026-11-18): a built section that is not a mockup region is allowed only below all mockup
 * content (or in a dialog / a tab that is not the default view). Each visible extra section whose top edge lies above
 * the bottom edge of the lowest mockup region present on the built page costs this share of the TOTAL score, taken
 * from the layout part (layout -= EXTRA_PENALTY / WEIGHTS.layout per section, floored at 0: the cap is the whole
 * layout weight). Reported per width as `extra_above`.
 */
export const EXTRA_PENALTY = 0.05;
/** What counts as a "section / panel" when the built page content is scanned for extra sections (README.md). */
export const EXTRA_SECTION_SELECTOR = "section, aside, article, form, table, .panel, .card, [role=region], [role=tabpanel]";
/** Elements that are never extra sections (a dialog is not the default view; fixed overlays are not page content). */
export const EXTRA_IGNORE_SELECTOR = "dialog, [role=dialog], [role=alertdialog], [aria-modal=true], .dialog-backdrop";
/** Honest placeholder text of a later-phase region (DEC-027 / DEC-061: never mock numbers). */
export const LATER_TEXT = "در دست ساخت";

export const WIDTHS = [1440, 1180, 768, 390] as const;
export type Width = (typeof WIDTHS)[number];
export const HEIGHTS: Record<Width, number> = { 1440: 900, 1180: 820, 768: 1024, 390: 844 };
/** Side-by-side screenshots are saved at these widths only. */
export const SHOT_WIDTHS: readonly Width[] = [1440, 390];

const here = path.dirname(fileURLToPath(import.meta.url));
export const REPO = path.resolve(here, "../../..");
export const SPEC_DIR = path.join(here, "specs");
export const CATALOG = "handoff/08_UI_AND_UX/DESIGN_CATALOG_52";
/** Output (baseline.json, BASELINE.md, shots/) of the current UI step (04.8: all pages, PHASE_02 + PHASE_03 +
 * PHASE_04; 03.5 wrote reports/phase-03/step-5/fidelity). Override with FIDELITY_OUT. */
export const OUT_DIR = process.env.FIDELITY_OUT
  ? path.resolve(process.env.FIDELITY_OUT)
  : path.join(REPO, "reports/phase-04/step-8/fidelity");

export type RegionKind =
  | "header"
  | "actions"
  | "kpis"
  | "filters"
  | "panel"
  | "table"
  | "side-panel"
  | "events"
  | "chart"
  | "tabs"
  | "side-menu"
  | "topbar"
  | "topbar-search"
  | "topbar-date"
  | "topbar-user"
  | "menu-toggle"
  | "bottom-nav";

/** Boxes of "content" regions are relative to the content area (<main>), of "viewport" regions to the page. */
export type Frame = "content" | "viewport";

/** Panel-like kinds whose radius / border / shadow are compared. */
export const PANEL_KINDS: readonly RegionKind[] = ["kpis", "filters", "panel", "table", "side-panel", "events", "chart"];

export interface RegionDef {
  id: string;
  label_fa: string;
  kind: RegionKind;
  frame: Frame;
  /** CSS selector of the region inside the rendered mockup. */
  selector: string;
  /** Selectors (inside the region) whose texts are the required child labels. `sel::own` = own text nodes only. */
  children?: string[];
  /** Child labels added by hand (e.g. a heading that sits just outside the selected element). */
  extra_children?: string[];
  /** Selector of the repeated items (KPI cards, nav links) whose count is required. */
  items?: string;
  /** Data owned by a later phase: an honest «در دست ساخت» / empty state in place is enough. */
  later_phase?: string;
  /**
   * The region repeats DATA rows (demo records in the mockup): per-row form counts (dots, pills, cards, icons ...) are
   * only required to exist (>= 1), never to match the demo record count. Kinds "table" and "events" always are.
   */
  data_rows?: boolean;
  /** Form features NOT checked for this region, each with its reason in config (e.g. counted by a nested region). */
  form_skip?: string[];
}

/** Kinds whose per-row form counts follow the data, not the mockup's demo records. */
export const DATA_ROW_KINDS: readonly RegionKind[] = ["table", "events"];

/**
 * Pages 1 / 2 (hand specs): where the regions sit in the concept PNGs, in PNG pixels (README.md). Content boxes map
 * as x = content.x + box.x * content.w, y = content.y + box.y * content.w; viewport boxes as box * page_w. A width
 * class without a viewport mapping has no structure image for its viewport (shell) regions.
 */
export const HAND_FRAMES = {
  desktop: { file: "داشبورد_مدیریت_تولید_سریال_۲۴۵۱.png", content: { x: 20, y: 90, w: 1490 }, page_w: 1586 as number | null },
  mobile: { file: "داشبورد_کنترل_سریال_درسا.png", content: { x: 90, y: 150, w: 760 }, page_w: null as number | null },
} as const;

export interface MockupDef {
  page: string;
  title_fa: string;
  /** Built route (hash); {placeholders} are filled from the fidelity seed. */
  route: string;
  /** Optional UI step after loading the built route (page 2: open the «سفارش» tab; page 6: open the listGH tab). */
  after_load?: "open-order-tab" | "open-cut-tab";
  /** Optional click in the rendered mockup before measuring (page 6: the listGH tab of 05_06_prd_listgh). */
  mockup_click?: string;
  /** Test id that must be visible on the built page before measuring. */
  ready_testid: string;
  html: string;
  query?: string;
  /** Files whose sha256 is recorded (html + its assets + preview PNGs). */
  files: string[];
  content_selector: string;
  /** Mockup parts deliberately NOT regions (catalogue navigation, demo captions). */
  excluded: string[];
  regions: RegionDef[];
}

const SHELL_04: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: "a.navitem" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.toolbar" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.toolbar .topsearch" },
  { id: "topbar-date", label_fa: "تاریخ امروز", kind: "topbar-date", frame: "viewport", selector: "header.toolbar .date" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.toolbar .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "#mobileToggle" },
];

const SHELL_29_36: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: "#sidenav a" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.topbar" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.topbar .globalsearch" },
  { id: "topbar-date", label_fa: "تاریخ امروز", kind: "topbar-date", frame: "viewport", selector: "header.topbar .date" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.topbar .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "#mobileMenu" },
];

const INTRO_29_36: RegionDef[] = [
  { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "section.pageintro > div:first-child", children: ["h1"] },
  { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "section.pageintro .actionbar", children: ["button"] },
  { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#dashboard > .kpis", items: ".kpi", children: [".kpi > span"] },
];

const P29_36_FILES = ["index.html", "assets/styles.css", "assets/app.js"].map((f) => `${CATALOG}/29_36_commercial_planning_admin/${f}`);
const P29_36_EXCLUDED = [
  "nav.pagechips (catalogue navigation between mockup pages 29-36, not a page element)",
  ".captionline / footer / .demo badge (catalogue captions: «داده نمایشی»)",
  "#modal / .toast (demo dialogs)",
];

export const MOCKUPS: MockupDef[] = [
  {
    page: "04",
    title_fa: "ردیابی محصولات و استایل‌ها",
    route: "/products/{product_id}/{style_id}",
    ready_testid: "style-detail",
    html: `${CATALOG}/04_product_style/product_style_360.html`,
    files: ["product_style_360.html", "desktop.png", "laptop.png", "tablet.png", "mobile.png"].map((f) => `${CATALOG}/04_product_style/${f}`),
    content_selector: "main.content",
    excluded: ["p.footnote (prototype caption)", "#sel selected-serial hint (interaction demo)", "#mobileRows (mobile duplicate of the serial table, measured through the table region)"],
    regions: [
      ...SHELL_04,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "section.heading > div:first-child", children: ["h2"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "section.heading .actions", children: ["button"] },
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "section.metrics", items: ".metric", children: [".metric > span"] },
      { id: "filters", label_fa: "نوار فیلتر", kind: "filters", frame: "content", selector: "section.filters", children: ["label"] },
      { id: "product-card", label_fa: "شناسنامه محصول", kind: "panel", frame: "content", selector: ".layout > section.card:nth-of-type(1)", children: [":scope > .cardhd::own", ".info small"], form_skip: ["buttons"] /* the style chips (demo styles) are the nested data-row region product-styles */ },
      { id: "product-styles", label_fa: "استایل‌های این محصول", kind: "panel", frame: "content", selector: "#styles", extra_children: ["استایل‌های این محصول"], data_rows: true },
      { id: "serial-table", label_fa: "جدول سریال‌های مرتبط", kind: "table", frame: "content", selector: ".layout > section.card:nth-of-type(2)", children: [":scope > .cardhd::own", "th"] },
      { id: "stage-distribution", label_fa: "نمودار توزیع سریال‌ها در چرخه تولید", kind: "chart", frame: "content", selector: ".lower > section.card:nth-of-type(1)", children: [":scope > .cardhd::own", ".barrow label"], later_phase: "PHASE_07" },
      { id: "events", label_fa: "آخرین رخدادهای مرتبط", kind: "events", frame: "content", selector: ".lower > section.card:nth-of-type(2)", children: [":scope > .cardhd::own"], later_phase: "PHASE_07" },
    ],
  },
  {
    page: "29",
    title_fa: "ثبت سفارش و کدگذاری",
    route: "/orders/new",
    ready_testid: "order-wizard",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=29",
    files: [...P29_36_FILES, ...["desktop", "laptop", "tablet", "mobile"].map((w) => `${CATALOG}/29_36_commercial_planning_admin/previews/page29_${w}.png`)],
    content_selector: "main.content",
    excluded: P29_36_EXCLUDED,
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "order-wizard", label_fa: "فرم مرحله‌ای ثبت سفارش", kind: "panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", "label.field > span", ".rowbuttons button"] },
      { id: "wizard-steps", label_fa: "مراحل فرم", kind: "tabs", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1) .steps", items: "button.step" },
      { id: "coding-validation", label_fa: "کدگذاری راهکاران و اعتبارسنجی", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", "th"] },
      { id: "similar-styles", label_fa: "بررسی استایل‌های موجود", kind: "table", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", "th"] },
      { id: "pre-checks", label_fa: "کنترل‌های داده پیش از ثبت", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".bullet strong"] },
    ],
  },
  {
    page: "33",
    title_fa: "تغییرات سفارش",
    route: "/changes",
    ready_testid: "changes-table",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=33",
    files: [...P29_36_FILES, ...["desktop", "laptop", "tablet", "mobile"].map((w) => `${CATALOG}/29_36_commercial_planning_admin/previews/page33_${w}.png`)],
    content_selector: "main.content",
    excluded: [...P29_36_EXCLUDED, "request rows of the list (demo records: CR-2451-03 ...) - only the panel heading is required"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "change-list", label_fa: "فهرست درخواست‌ها", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2"] },
      { id: "change-compare", label_fa: "مقایسه قبل و بعد و گیت‌های تأیید", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".tile h3", ".parttitle", ".bullet strong"] },
      { id: "revision-effectivity", label_fa: "قاعده اثرپذیری Revision بر مقدار", kind: "panel", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2"], later_phase: "PHASE_04 / PHASE_05" },
    ],
  },
];

// ------------------------------------------------------------------------------------------------ PHASE_03 (03.5)
// Mockups approved 2026-12-03 (docs/ui/MOCKUP_SIGNOFF.md rows 7-12; MOCK_UI_BINDING §8). Three catalogue families,
// three shells. Not regions: the catalogue's own labels («نمونه طراحی», «محیط آزمایشی طراحی UI», demo tags), the
// prototype captions (p.foot) and the phone page-switch bars between two mockup pages (09_10 .mobileActions, 11_12
// .mobileFooter: catalogue navigation like 29_36's nav.pagechips; the built pages link to each other in place).
const SHELL_07_08: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: ".navitem" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.topbar" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.topbar .topsearch" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.topbar .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "header.topbar .mobile-menu" },
];
const SHELL_09_10: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: "a.navItem" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.top" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.top .headerSearch" },
  { id: "topbar-date", label_fa: "تاریخ امروز", kind: "topbar-date", frame: "viewport", selector: "header.top .topPill" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.top .user .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "#mobileMenu" },
];
const SHELL_11_12: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: ":scope > a" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.top" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.top .searchTop" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.top .headUser i" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "#mobileMenu" },
];
const P07_08 = `${CATALOG}/07_08_die_extract_registry`;
const P07_08_FILES = ["index.html", "extract_desktop.png", "extract_mobile.png", "registry_desktop.png", "registry_mobile.png"].map((f) => `${P07_08}/${f}`);
const P07_08_EXCLUDED = [
  ".head .badge (breadcrumb chip of the catalogue) and p.foot (prototype caption)",
  ".badge.orange «محیط آزمایشی طراحی UI» / .badge.gray «نمونه مرجع» (prototype labels; MOCK_UI_BINDING §8 REJECTED)",
  "#toast (demo notice)",
];
const HEAD_07_08: RegionDef[] = [
  { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "main.content > .head > div:first-child", children: ["h1"] },
  { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "main.content > .head .actions", children: ["button"] },
  { id: "page-tabs", label_fa: "زبانه‌های مدیریت تیغه", kind: "tabs", frame: "content", selector: "main.content > .top-tabs", items: "button.tab", children: ["button.tab"] },
];
const P09_10 = `${CATALOG}/09_10_die_detail_supply`;
const P09_10_FILES = ["index.html", ...["die", "supply"].flatMap((p) => ["desktop", "laptop", "tablet", "mobile", "sidebar_open"].map((w) => `${p}_${w}.png`))].map((f) => `${P09_10}/${f}`);
const P09_10_EXCLUDED = [
  ".crumb (catalogue breadcrumb line; the built pages carry the breadcrumb in the top bar)",
  ".titlebar .tag (prototype labels «کد نمونه از فایل پیگیری تیغه», «نمونه طراحی — فاقد تراکنش واقعی»)",
  ".mobileActions (phone page switch between mockup pages 9 and 10: catalogue navigation)",
  "#toast (demo notice)",
];
const P11_12 = `${CATALOG}/11_12_cliche`;
const P11_12_FILES = ["index.html", ...["registry", "detail"].flatMap((p) => ["desktop", "laptop", "tablet", "mobile", "sidebar_open"].map((w) => `${p}_${w}.png`))].map((f) => `${P11_12}/${f}`);
const P11_12_EXCLUDED = [
  ".crumb (catalogue breadcrumb line; the built pages carry the breadcrumb in the top bar)",
  ".mobileFooter (phone page switch between mockup pages 11 and 12: catalogue navigation)",
  "#toast / #modal (demo dialogs)",
];

export const MOCKUPS_P03: MockupDef[] = [
  {
    page: "07",
    title_fa: "استخراج و شناسایی تیغه از DXF",
    route: "/engineering/dxf/{dxf_artifact_id}",
    ready_testid: "dxf-extract",
    html: `${P07_08}/index.html`,
    files: P07_08_FILES,
    content_selector: "main.content",
    excluded: [...P07_08_EXCLUDED, "§5 «وضعیت پیاده‌سازی این قابلیت» text (describes the prototype script; MOCK_UI_BINDING 8.1 REJECTED as content): its box is the run warnings / coverage region, no mockup label required"],
    regions: [
      ...SHELL_07_08,
      ...HEAD_07_08,
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#extractPage > .kpis", items: ".kpi", children: [".kpi .label"] },
      { id: "source-settings", label_fa: "۱. منبع فایل و تنظیمات استخراج", kind: "panel", frame: "content", selector: "#extractPage > .grid-main > .box.pad", children: [".section-title h2", ".field label", ".toolrow button"] },
      { id: "geometry-preview", label_fa: "۲. پیش‌نمایش هندسه DXF", kind: "panel", frame: "content", selector: "#extractPage > .grid-main > .box.preview", children: [".section-title h2"] },
      { id: "candidates", label_fa: "۳. موارد شناسایی‌شده برای بررسی مهندسی", kind: "table", frame: "content", selector: "#extractPage > .box", children: [".tblhead h2", "th", ".btnrow button"] },
      { id: "control-steps", label_fa: "۴. مراحل کنترل قبل از ثبت تیغه", kind: "panel", frame: "content", selector: "#extractPage > .bottom-grid > .box:nth-of-type(1)", children: [".section-title h2", ".step b"] },
      { id: "run-warnings", label_fa: "هشدارها و پوشش اجرای استخراج (جای §5)", kind: "panel", frame: "content", selector: "#extractPage > .bottom-grid > .box:nth-of-type(2)" },
    ],
  },
  {
    page: "08",
    title_fa: "بانک تیغه‌ها و کدگذاری راهکاران",
    route: "/engineering/dies",
    ready_testid: "die-registry",
    html: `${P07_08}/index.html`,
    query: "?page=registry",
    files: P07_08_FILES,
    content_selector: "main.content",
    excluded: [...P07_08_EXCLUDED, "rows of the die list (demo records 05020121450110 ...) - only the headings are required"],
    regions: [
      ...SHELL_07_08,
      ...HEAD_07_08,
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#registryPage > .kpis", items: ".kpi", children: [".kpi .label"] },
      { id: "die-list", label_fa: "۱. فهرست و کدگذاری تیغه‌ها", kind: "table", frame: "content", selector: "#registryPage > .registry-layout > .box:not(.detail)", children: [".tblhead h2", "th", ".tblhead button"] },
      { id: "selected-die", label_fa: "۲. پرونده تیغه انتخاب‌شده", kind: "side-panel", frame: "content", selector: "#registryPage > .registry-layout > .box.detail", children: [".section-title h2", ".kv > span", ".btnrow button"] },
      { id: "coding-steps", label_fa: "۳. مراحل ایجاد و اختصاص کد", kind: "panel", frame: "content", selector: "#registryPage > .info-grid > .box:nth-of-type(1)", children: [".section-title h2"] },
      { id: "responsibilities", label_fa: "۴. مسئولیت واحدها", kind: "panel", frame: "content", selector: "#registryPage > .info-grid > .box:nth-of-type(2)", children: [".section-title h2"] },
    ],
  },
  {
    page: "09",
    title_fa: "پرونده فنی و سوابق تیغه",
    route: "/engineering/dies/{die_id}",
    ready_testid: "die-detail",
    html: `${P09_10}/index.html`,
    query: "?page=die",
    files: P09_10_FILES,
    content_selector: "main.layout",
    excluded: [...P09_10_EXCLUDED, "the schematic die drawing of .dieHero (sign-off row 9: geometry from the real DXF, never the schematic)"],
    regions: [
      ...SHELL_09_10,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "#page-die > .titlebar > div:first-child", children: ["h1"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "#page-die > .titlebar .buttonRow", children: ["button"] },
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#page-die > .kpis", items: ".kpi", children: [".kpi .cap"] },
      { id: "technical-view", label_fa: "نمای فنی و فایل‌های تیغه", kind: "panel", frame: "content", selector: "#page-die > .main2 > .card:nth-of-type(1)", children: [".cardHead h2", ".thumbs button, .thumbs .thumb"] },
      { id: "identity-card", label_fa: "شناسنامه فنی و تطبیق کد راهکاران", kind: "panel", frame: "content", selector: "#page-die > .main2 > .card:nth-of-type(2)", children: [".cardHead h2", ".gridInfo .field > label", ".highlightBlock .sectionTitle"] },
      { id: "relations", label_fa: "ارتباط تیغه با محصولات، استایل‌ها و سریال‌ها", kind: "table", frame: "content", selector: "#page-die > .sectionGrid > .card:nth-of-type(1)", children: [".cardHead h2", "th"] },
      { id: "physical-copies", label_fa: "نسخه‌های فیزیکی و نگهداری در انبارک", kind: "panel", frame: "content", selector: "#page-die > .sectionGrid > .card:nth-of-type(2)", children: [".cardHead h2", ".gridInfo .field > label"] },
      { id: "history", label_fa: "Revision، سوابق تصمیم و رخدادها", kind: "events", frame: "content", selector: "#page-die > .card", children: [".cardHead h2", ".tabbar button"] },
    ],
  },
  {
    page: "10",
    title_fa: "درخواست ساخت و پیگیری تأمین تیغه",
    route: "/supply/fabrication/{fabrication_request_id}",
    ready_testid: "fabrication-page",
    html: `${P09_10}/index.html`,
    query: "?page=supply",
    files: P09_10_FILES,
    content_selector: "main.layout",
    excluded: [...P09_10_EXCLUDED, "request rows (REQ-DEMO-01 ...) and the demo promise date - only the headings are required"],
    regions: [
      ...SHELL_09_10,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "#page-supply > .titlebar > div:first-child", children: ["h1"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "#page-supply > .titlebar .buttonRow", children: ["button"] },
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#page-supply > .kpis", items: ".kpi", children: [".kpi .cap"] },
      { id: "stage-flow", label_fa: "جریان شش‌مرحله‌ای ساخت تیغه", kind: "chart", frame: "content", selector: "#page-supply > .card", items: ".step", children: [".cardHead h2", ".step strong"] },
      { id: "requests", label_fa: "لیست درخواست‌های ساخت و تعمیر", kind: "table", frame: "content", selector: "#page-supply > .splitSupply > div:first-child > .card:nth-of-type(1)", children: [".cardHead h2", "th", ".supplyFilters button"] },
      { id: "rahkaran-docs", label_fa: "تطبیق با اسناد رسمی راهکاران", kind: "panel", frame: "content", selector: "#page-supply > .splitSupply > div:first-child > .card:nth-of-type(2)", children: [".cardHead h2"], later_phase: "PHASE_06" },
      { id: "request-detail", label_fa: "جزئیات درخواست انتخاب‌شده و ثبت پیگیری", kind: "side-panel", frame: "content", selector: "#page-supply > .splitSupply > .rightPanel > .card:nth-of-type(1)", children: [".cardHead h2", ".sectionTitle", ".gridInfo .field > label", ".formGroup > label"] },
      { id: "promise-history", label_fa: "تاریخچه وعده و تحویل", kind: "events", frame: "content", selector: "#page-supply > .splitSupply > .rightPanel > .card:nth-of-type(2)", children: [".cardHead h2"] },
    ],
  },
  {
    page: "11",
    title_fa: "بانک کلیشه‌ها و کنترل مشخصات",
    route: "/engineering/cliches",
    ready_testid: "cliche-registry",
    html: `${P11_12}/index.html`,
    query: "?page=registry",
    files: P11_12_FILES,
    content_selector: "main.layout",
    excluded: [...P11_12_EXCLUDED, "KPI cards 3 and 4 «رکوردهای برند درسا / بازلی» (per-brand cards REJECTED, C-97: their places hold generic counts; the card count and form are still required)", "cliche rows (demo records from the reference sheet) and the brand options of the filter"],
    regions: [
      ...SHELL_11_12,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "#page-registry > .heading > div:first-child", children: ["h1"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "#page-registry > .heading .actions", children: ["button"] },
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "#page-registry > .kpis", items: ".kpi", children: [".kpi:nth-child(-n+2) .label"] },
      { id: "cliche-list", label_fa: "فهرست کلیشه‌ها", kind: "table", frame: "content", selector: "#page-registry > .split > .card", children: [".cardHead h2", "th"] },
      { id: "conflict-centre", label_fa: "مرکز مغایرت داده", kind: "side-panel", frame: "content", selector: "#page-registry > .split > .smallStack > .card:nth-of-type(1)", children: [".cardHead h2"], data_rows: true },
      { id: "process-relations", label_fa: "ارتباط با فرآیندها", kind: "side-panel", frame: "content", selector: "#page-registry > .split > .smallStack > .card:nth-of-type(2)", children: [".cardHead h2", ".listLine > span:first-child"] },
    ],
  },
  {
    page: "12",
    title_fa: "پرونده فنی و گردش تأیید کلیشه",
    route: "/engineering/cliches/{cliche_id}",
    ready_testid: "cliche-detail",
    html: `${P11_12}/index.html`,
    query: "?page=detail",
    files: P11_12_FILES,
    content_selector: "main.layout",
    excluded: [...P11_12_EXCLUDED, "the schematic «NOT TO SCALE» drawing (real artwork image only)"],
    regions: [
      ...SHELL_11_12,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "#page-detail > .heading > div:first-child", children: ["h1::own"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "#page-detail > .heading .actions", children: ["button"] },
      { id: "approval-flow", label_fa: "نوار هویت و گردش شش‌مرحله‌ای", kind: "chart", frame: "content", selector: "#page-detail > .card", items: ".process .step", children: [".process .step::own"] },
      { id: "preview", label_fa: "نمای کلیشه و فایل فنی", kind: "panel", frame: "content", selector: "#page-detail > .detailGrid > .card:nth-of-type(1)", children: [".cardHead h2", ".formRow .field > label", ".cardBody > div > button"] },
      { id: "specs", label_fa: "مشخصات اصلی و کد کلیشه", kind: "panel", frame: "content", selector: "#page-detail > .detailGrid > .card:nth-of-type(2)", children: [".cardHead h2", ".formRow .field > label"] },
      { id: "checklist", label_fa: "الزامات فنی و کنترل تأیید", kind: "side-panel", frame: "content", selector: "#page-detail > .detailGrid > .card:nth-of-type(3)", children: [".cardHead h2", ".listLine b"] },
      { id: "history", label_fa: "سوابق و تأییدهای کلیشه", kind: "events", frame: "content", selector: "#page-detail > .detailBottom > .card:nth-of-type(1)", children: [".cardHead h2", ".horizontalTabs button"] },
      { id: "physical-copies", label_fa: "نسخه‌های فیزیکی در انبارک", kind: "panel", frame: "content", selector: "#page-detail > .detailBottom > .card:nth-of-type(2)", children: [".cardHead h2", ".inventoryRow b", ".cardBody > button"] },
    ],
  },
];
MOCKUPS.push(...MOCKUPS_P03);

// ------------------------------------------------------------------------------------------------ PHASE_04 (04.8)
// Pages 5 / 6 (docs/ui/MOCKUP_SIGNOFF.md rows 5 and 6, approved 2026-12-08): one HTML mockup with view tabs
// (05_06_prd_listgh/production_sheet.html; the «لیست قطعات برش (listGH)» view is opened by clicking its tab). Built:
// /engineering/production-sheets/{id} of the seeded issued sheet (page 6 = its listGH tab). Not regions: the prototype
// labels and captions, the demo actions «خروجی JSON نمونه» / «ثبت نسخه پیشنهادی» (prototype export / save of an
// editable sheet; the built sheet is generated read-only, DEC-079 (a), C-106: edits happen in BOM page 15), the
// add / move / remove row controls of the demo tables (same reason) and the views WH / die of the other two tabs.
const P05_06 = `${CATALOG}/05_06_prd_listgh`;
const P05_06_FILES = ["production_sheet.html", "desktop.png", "laptop.png", "tablet.png", "mobile.png", "listGH_desktop.png"].map((f) => `${P05_06}/${f}`);
const SHELL_05_06: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#side", items: ".item" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.top" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.top .topsearch" },
  { id: "topbar-date", label_fa: "تاریخ امروز", kind: "topbar-date", frame: "viewport", selector: "header.top > .chip.hide-sm" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.top .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "header.top .navtoggle" },
];
const HEAD_05_06: RegionDef[] = [
  { id: "page-header", label_fa: "سربرگ و عنوان برگه", kind: "header", frame: "content", selector: "main.page > section.head > div:first-child", extra_children: ["برگه تولید سریال"] },
  // only the two actions of a generated read-only sheet are required labels; all four buttons stay the form target
  { id: "header-actions", label_fa: "دکمه‌های اقدام برگه", kind: "actions", frame: "content", selector: "main.page > section.head .actions", children: ["button:nth-child(-n+2)"] },
  { id: "sheet-tabs", label_fa: "زبانه‌های برگه (Prd.Form، listGH، WH، تیغه‌ها)", kind: "tabs", frame: "content", selector: "main.page > .tabs", items: "button.tab", children: ["button.tab"] },
];
const P05_06_EXCLUDED = [
  ".breadcrumb (the built pages carry the breadcrumb in the top bar) and the h1 badge «نمونه طراحی» (prototype label)",
  ".smallnote (prototype caption about the demo rows «۵ خرجکار + ۲ آستر»; MOCK_UI_BINDING §8 REJECTED as content)",
  "buttons «خروجی JSON نمونه» / «ثبت نسخه پیشنهادی» (prototype export / save: the sheet is generated read-only, DEC-079 (a), C-106) - not required labels",
  "the add / move / remove row controls and the input cells of the demo tables (read-only sheet: edits in BOM page 15, C-106) and their demo rows",
  ".foot / p.hint captions of the demo tables, #toast",
];

export const MOCKUPS_P04: MockupDef[] = [
  {
    page: "05",
    title_fa: "برگه تولید پویا PRD.Form",
    route: "/engineering/production-sheets/{production_sheet_id}",
    ready_testid: "sheet-materials",
    html: `${P05_06}/production_sheet.html`,
    files: P05_06_FILES,
    content_selector: "main.page",
    excluded: P05_06_EXCLUDED,
    regions: [
      ...SHELL_05_06,
      ...HEAD_05_06,
      { id: "print-header", label_fa: "سربرگ چاپی برگه تولید", kind: "panel", frame: "content", selector: "#prd > .printhead", children: [".printhead-top strong", ".printmeta b"] },
      { id: "order-card", label_fa: "مشخصات سفارش و شناسنامه تولید", kind: "panel", frame: "content", selector: "#prd > .grid > section.card:nth-of-type(1)", children: ["h3::own", ".field .lab"], form_skip: ["pills"] /* the «بر اساس Prd.Form» demo badge */ },
      { id: "review-card", label_fa: "وضعیت بازبینی و چاپ", kind: "side-panel", frame: "content", selector: "#prd > .grid > section.card:nth-of-type(2)", children: ["h3::own", ".field .lab"] },
      { id: "materials-head", label_fa: "عنوان جدول متریال‌ها", kind: "header", frame: "content", selector: "#prd > .sectionbar", children: ["h2"], form_skip: ["buttons", "row_controls"] /* add-row demo actions: read-only sheet (C-106) */ },
      { id: "materials-summary", label_fa: "خلاصه نقش‌های متریال", kind: "kpis", frame: "content", selector: "#prd > .summary", items: ".chip" },
      { id: "materials", label_fa: "جدول متریال‌ها", kind: "table", frame: "content", selector: "#prd > .table-wrap", children: ["th:not(:last-child)"], form_skip: ["buttons", "icons", "icon_cards"] /* the ↑ ↓ ✕ row controls of the demo rows: read-only sheet, rows change in BOM page 15 (C-106) */ },
    ],
  },
  {
    page: "06",
    title_fa: "فهرست قطعات برش listGH",
    route: "/engineering/production-sheets/{production_sheet_id}",
    after_load: "open-cut-tab",
    mockup_click: "main.page > .tabs button.tab[data-tab=gh]",
    ready_testid: "sheet-cut",
    html: `${P05_06}/production_sheet.html`,
    files: P05_06_FILES,
    content_selector: "main.page",
    excluded: P05_06_EXCLUDED,
    regions: [
      ...SHELL_05_06,
      ...HEAD_05_06,
      { id: "print-header", label_fa: "سربرگ چاپی فهرست قطعات برش", kind: "panel", frame: "content", selector: "#gh > .printhead", children: [".printhead-top strong", ".printmeta b"] },
      { id: "cut-head", label_fa: "عنوان ردیف‌های قطعات و عملیات برش", kind: "header", frame: "content", selector: "#gh > .sectionbar", children: ["h2"], form_skip: ["buttons", "row_controls"] /* add-row demo action: read-only sheet (C-106) */ },
      { id: "cut-list", label_fa: "جدول قطعات برش (ستون‌های listGH)", kind: "table", frame: "content", selector: "#gh > .table-wrap", children: ["th:not(:last-child)"], form_skip: ["buttons", "icons", "icon_cards"] /* the row remove controls of the demo rows: read-only sheet (C-106) */ },
    ],
  },
];
MOCKUPS.push(...MOCKUPS_P04);

// ------------------------------------------------------------------------------------------------ PHASE_05 (05.5)
// Pages 3, 30, 31, 32, 51 (MOCK_UI_BINDING §10). Pages 30-32 use the 29_36 catalogue shell; page 51 (45_52 catalogue)
// has the same shell markup and helpers (index.html identical except the title / footer). Page 3 has its own shell
// (03_planning/planning_control_tower.html: a full-width top bar, the icon rail below it, a phone bottom nav).
// Not regions: the catalogue captions / demo badges / page chips (P29_36_EXCLUDED), the demo records of every table and
// list (only headings and labels are required, never the mockup numbers), and on page 3 the «داده نمایشی» pill and
// the «آخرین محاسبه نمایشی» note (prototype labels, MOCK_UI_BINDING §10.0 REJECTED).
const P45_52 = `${CATALOG}/45_52_ai_security_pilot`;
const P45_52_FILES = ["index.html", "assets/styles.css", "assets/app.js"].map((f) => `${P45_52}/${f}`);
const P03_FILES = ["planning_control_tower.html", "planning_desktop.png", "planning_laptop.png", "planning_tablet.png", "planning_mobile.png"].map((f) => `${CATALOG}/03_planning/${f}`);
const SHELL_03: RegionDef[] = [
  { id: "side-menu", label_fa: "منوی کناری (آیکون‌دار)", kind: "side-menu", frame: "viewport", selector: "aside#sidebar", items: ".side-item" },
  { id: "topbar", label_fa: "نوار بالا", kind: "topbar", frame: "viewport", selector: "header.app-top" },
  { id: "topbar-search", label_fa: "جستجوی سراسری", kind: "topbar-search", frame: "viewport", selector: "header.app-top .search" },
  { id: "topbar-date", label_fa: "تاریخ امروز", kind: "topbar-date", frame: "viewport", selector: "header.app-top .head-right > span.hide-mob" },
  { id: "topbar-user", label_fa: "کاربر", kind: "topbar-user", frame: "viewport", selector: "header.app-top .avatar" },
  { id: "menu-toggle", label_fa: "دکمه باز کردن منو (موبایل)", kind: "menu-toggle", frame: "viewport", selector: "header.app-top #hamb" },
];
const pv = (page: string) => ["desktop", "laptop", "tablet", "mobile"].map((w) => `${CATALOG}/29_36_commercial_planning_admin/previews/page${page}_${w}.png`);

export const MOCKUPS_P05: MockupDef[] = [
  {
    page: "03",
    title_fa: "اتاق کنترل برنامه‌ریزی",
    route: "/planning",
    ready_testid: "tower-page",
    html: `${CATALOG}/03_planning/planning_control_tower.html`,
    files: P03_FILES,
    content_selector: "main",
    excluded: [
      ".pill-demo «داده نمایشی», the role caption «مدیر برنامه‌ریزی» and the «آخرین محاسبه نمایشی» note (prototype labels; MOCK_UI_BINDING §10.0 REJECTED)",
      "demo records of the Gantt, the line bars, the bottlenecks, the risk table and the decisions (only headings / labels are required)",
      ".mobile-nav (phone bottom navigation: shell navigation of PHASE_01, not a page region), #modalback / #toast (demo dialogs)",
    ],
    regions: [
      ...SHELL_03,
      { id: "page-header", label_fa: "سربرگ و عنوان صفحه", kind: "header", frame: "content", selector: "main > .page-heading > div:first-child", children: ["h1"] },
      { id: "header-actions", label_fa: "دکمه‌های اقدام صفحه", kind: "actions", frame: "content", selector: "main > .page-heading .toolbar-actions", children: ["button"] },
      { id: "filters", label_fa: "نوار بازه و فیلترها", kind: "filters", frame: "content", selector: "main > section.filters", children: [".seg button", ".filter label"] },
      { id: "kpis", label_fa: "کارت‌های شاخص (KPI)", kind: "kpis", frame: "content", selector: "main > section.kpis", items: ".kpi", children: [".kpi-head::own"] },
      { id: "gantt", label_fa: "برنامه زمان‌بندی خطوط و ایستگاه‌ها (Gantt)", kind: "chart", frame: "content", selector: ".main-stack > section.card:nth-of-type(1)", children: ["h2", ".small-actions button", ".legend span"], data_rows: true },
      { id: "line-load", label_fa: "بار و ظرفیت خطوط", kind: "panel", frame: "content", selector: ".two-panels > section.card:nth-of-type(1)", children: ["h2", ".section-head small"], data_rows: true },
      { id: "bottlenecks", label_fa: "گلوگاه‌ها و محدودیت‌ها", kind: "panel", frame: "content", selector: ".two-panels > section.card:nth-of-type(2)", children: ["h2"], data_rows: true },
      { id: "risk-serials", label_fa: "سریال‌های در معرض خطر", kind: "table", frame: "content", selector: ".main-stack > section.card:nth-of-type(2)", children: ["h2", "th"] },
      { id: "decisions", label_fa: "تصمیم‌های لازم", kind: "side-panel", frame: "content", selector: ".rail > section.card:nth-of-type(1)", children: ["h2"], data_rows: true },
      { id: "commitments", label_fa: "وضعیت تعهدها", kind: "side-panel", frame: "content", selector: ".rail > section.card:nth-of-type(2)", children: ["h2", ".sum-row span"] },
    ],
  },
  {
    page: "30",
    title_fa: "برنامه سفارش‌های فصلی، ماهانه و هفتگی",
    route: "/planning/programs/{program_id}",
    ready_testid: "program-structure",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=30",
    files: [...P29_36_FILES, ...pv("30")],
    content_selector: "main.content",
    excluded: [...P29_36_EXCLUDED, "demo program names / periods / quantities of the KPI cards, the program toggles and the tables (only headings and labels are required)"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "program-structure", label_fa: "ساختار برنامه مشتری و تقاضای تجمیعی", kind: "panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".parttitle", "th"], data_rows: true },
      { id: "double-count", label_fa: "جلوگیری از دوباره‌شماری", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".analysiscard h3", ".list-row span"] },
      { id: "bom-aggregate", label_fa: "BOM تجمیعی", kind: "table", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: ["th"], extra_children: ["BOM تجمیعی"], later_phase: "PHASE_06" },
      { id: "coverage", label_fa: "کنترل پوشش داده و Grade", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".bullet strong"] },
    ],
  },
  {
    page: "31",
    title_fa: "زمان‌بندی تفصیلی و صف عملیات",
    route: "/planning/schedule",
    ready_testid: "schedule-gantt",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=31",
    files: [...P29_36_FILES, ...pv("31")],
    content_selector: "main.content",
    excluded: [...P29_36_EXCLUDED, "demo lanes / bars / serials of the Gantt and the demo rows of the risk table (only headings and labels are required)", "the «برنامه نمایشی» tag of the Gantt panel (prototype label)"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "gantt", label_fa: "زمان‌بندی محدود به ظرفیت — Gantt", kind: "chart", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2", ".togglebar button", ".linekey span"], data_rows: true },
      { id: "risk-commitments", label_fa: "ریسک و تعهدها", kind: "table", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", "th"] },
      { id: "replanning-rules", label_fa: "قواعد Replanning و Fast Track", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".bullet strong"] },
    ],
  },
  {
    page: "32",
    title_fa: "شبیه‌ساز ظرفیت و تخصیص منابع",
    route: "/planning/scenarios/{scenario_id}",
    ready_testid: "scenario-transfer",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=32",
    files: [...P29_36_FILES, ...pv("32")],
    content_selector: "main.content",
    excluded: [
      ...P29_36_EXCLUDED,
      "the staff-count slider and its 0 / 5 captions (REJECTED, C-155: a transfer names its people / machines)",
      "every SWU figure (DEC-012 open: minutes only) and the demo rows of the tables",
    ],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "transfer-form", label_fa: "آزمایش سناریوی انتقال منابع", kind: "panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", "label.field > span", ".rowbuttons button"], form_skip: ["bars"] /* the rejected staff slider (C-155) */ },
      { id: "net-effect", label_fa: "اثر خالص سناریو", kind: "panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".tile h3", ".parttitle", "th"] },
      { id: "resources", label_fa: "منابع و محدودیت‌های برنامه", kind: "table", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2", "th"] },
    ],
  },
  {
    page: "51",
    title_fa: "نگهداری ماشین‌ها و کالیبراسیون",
    route: "/maintenance/machines",
    ready_testid: "machines-table",
    html: `${P45_52}/index.html`,
    query: "?page=51",
    files: P45_52_FILES,
    content_selector: "main.content",
    excluded: [
      "nav.pagechips (catalogue navigation between mockup pages 45-52), .captionline / footer / .demo badge, #modal / .toast",
      "demo machines / requests of the tables and their dates (only headings and labels are required)",
    ],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "machines", label_fa: "ماشین‌آلات و وضعیت عملیات", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", "th"] },
      { id: "maintenance", label_fa: "تعمیرات، قطعات و آموزش", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", "th", ".bullet strong"] },
      { id: "service-flow", label_fa: "گردش سرویس", kind: "chart", frame: "content", selector: "#dashboard > section.panel", items: ".step", children: [".panelhead h2", ".step"] },
    ],
  },
];
MOCKUPS.push(...MOCKUPS_P05);

// ------------------------------------------------------------------------------------------------ PHASE_06 (06.5)
// Pages 43, 44 (37_44 catalogue) and 49 (45_52 catalogue): the same shell markup and helpers as 29_36 / page 51
// (MOCK_UI_BINDING §11). Pages 18 / 19 / 20 / 24 are hand pages (HAND_PAGES; tools/p06_hand_specs.py). Not regions:
// the catalogue captions / page chips / demo badges, the demo rows of every table and the demo numbers of the KPI
// cards (only headings and labels are required).
const P37_44 = `${CATALOG}/37_44_hr_workflow_docs_data`;
const P37_44_FILES = ["index.html", "assets/styles.css", "assets/app.js"].map((f) => `${P37_44}/${f}`);
const pv6 = (dir: string, page: string) => ["desktop", "laptop", "tablet", "mobile"].map((w) => `${dir}/previews/page${page}_${w}.png`);
const P6_EXCLUDED = [
  "nav.pagechips (catalogue navigation between mockup pages), .captionline / footer / .demo badge, #modal / .toast",
  "demo records of every table / list and the demo numbers of the KPI cards (only headings and labels are required)",
];

export const MOCKUPS_P06: MockupDef[] = [
  {
    page: "43",
    title_fa: "مرکز ورود فایل‌های راهکاران",
    route: "/integration/imports",
    ready_testid: "mapping-table",
    html: `${P37_44}/index.html`,
    query: "?page=43",
    files: [...P37_44_FILES, ...pv6(P37_44, "43")],
    content_selector: "main.content",
    excluded: [...P6_EXCLUDED, "the demo button «شبیه‌سازی خواندن فایل» (prototype action) and the demo profile names of the select"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "wizard", label_fa: "جادوگر ورود Excel به Staging", kind: "panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".step", "label.field > span"] },
      { id: "mapping", label_fa: "نگاشت هدرهای راهکاران", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", "th"] },
      { id: "load-control", label_fa: "کنترل بارگذاری و تکرار", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".bullet strong"] },
      { id: "data-flow", label_fa: "منبع حقیقت و گردش داده", kind: "chart", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", items: ".step", children: [".panelhead h2", ".step"] },
    ],
  },
  {
    page: "44",
    title_fa: "مرکز مغایرت و تطبیق اطلاعات",
    route: "/integration/reconciliation",
    ready_testid: "control-table",
    html: `${P37_44}/index.html`,
    query: "?page=44",
    files: [...P37_44_FILES, ...pv6(P37_44, "44")],
    content_selector: "main.content",
    excluded: P6_EXCLUDED,
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "findings", label_fa: "فهرست مغایرت و منبع داده", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".togglebar button", "th"] },
      { id: "control", label_fa: "کنترل مجموع و امضای ورود داده", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", "th"] },
      { id: "authority", label_fa: "مرجع رسمی و حدود اختیار", kind: "panel", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2", ".bullet strong"] },
    ],
  },
  {
    page: "49",
    title_fa: "موجودی، شمارش دوره‌ای و مرجوعی مواد",
    route: "/warehouse/stock",
    ready_testid: "stock-table",
    html: `${P45_52}/index.html`,
    query: "?page=49",
    files: [...P45_52_FILES, ...pv6(P45_52, "49")],
    content_selector: "main.content",
    excluded: P6_EXCLUDED,
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "stock", label_fa: "موجودی فیزیکی با مکان و کیفیت", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".togglebar button", "th"] },
      { id: "counts", label_fa: "شمارش، بازگشت و Remnant چرم", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", "th", ".bullet strong"] },
      { id: "flow", label_fa: "گردش رزرو و مکان انبار", kind: "chart", frame: "content", selector: "#dashboard > section.panel", items: ".step", children: [".panelhead h2", ".step"] },
    ],
  },
];
MOCKUPS.push(...MOCKUPS_P06);

// ------------------------------------------------------------------------------------------------ PHASE_10 (10.5)
// Pages 34, 35 (29_36 catalogue) and 37, 38 (37_44 catalogue): the same shell markup and helpers as above
// (PHASE_10_DISCOVERY §9). Not regions: the catalogue captions / page chips / demo badges, the demo rows and numbers
// of every table, chart and KPI card (only headings and labels are required), and the prototype-only demo actions.
export const MOCKUPS_P10: MockupDef[] = [
  {
    page: "34",
    title_fa: "بهای تمام‌شده و پیشنهاد قیمت",
    route: "/pricing",
    ready_testid: "versions-table",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=34",
    files: [...P29_36_FILES, ...pv("34")],
    content_selector: "main.content",
    excluded: [...P29_36_EXCLUDED, "demo amounts / quantities / dates of the KPI cards, the cost table, the chart and the version table", "the demo button «محاسبه نمایشی» (prototype label; the real button is «محاسبه»)"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "calculator", label_fa: "محاسبه و منحنی مقدار سفارش", kind: "panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", "label.field > span", ".parttitle", "th"], data_rows: true },
      { id: "curve", label_fa: "مقایسه هزینه واحد بر اساس تیراژ", kind: "chart", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".parttitle", ".bullet strong"], data_rows: true },
      { id: "versions", label_fa: "مقایسه نسخه هزینه و قیمت پیشنهادی", kind: "table", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2", "th"] },
    ],
  },
  {
    page: "35",
    title_fa: "گزارش‌ها و داشبورد مدیریتی",
    route: "/reports/management",
    ready_testid: "metric-dictionary",
    html: `${CATALOG}/29_36_commercial_planning_admin/index.html`,
    query: "?page=35",
    files: [...P29_36_FILES, ...pv("35")],
    content_selector: "main.content",
    excluded: [...P29_36_EXCLUDED, "demo figures of the KPI cards, the trend chart and the progress rows"],
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "trend", label_fa: "روند خروجی استاندارد و برنامه", kind: "chart", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".togglebar button", ".linekey span"], data_rows: true },
      { id: "quality", label_fa: "کیفیت / تحویل / منابع", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".minirow label", ".parttitle", ".bullet strong"] },
      { id: "reports", label_fa: "گزارش‌های قابل انتخاب", kind: "panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", "button"] },
      { id: "definitions", label_fa: "شفافیت تعریف شاخص‌ها", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".bullet strong"] },
    ],
  },
  {
    page: "37",
    title_fa: "عملکرد کارکنان و خطوط",
    route: "/hr/performance",
    ready_testid: "performance-table",
    html: `${P37_44}/index.html`,
    query: "?page=37",
    files: [...P37_44_FILES, ...pv6(P37_44, "37")],
    content_selector: "main.content",
    excluded: P6_EXCLUDED,
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "individual", label_fa: "عملکرد فردی و هدف نسخه‌دار", kind: "table", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".togglebar button", "th"], later_phase: "PHASE_07" },
      { id: "time-quality", label_fa: "توزیع زمان و کیفیت کار", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".minirow label"], later_phase: "PHASE_07" },
      { id: "deviation", label_fa: "دلیل انحراف از برنامه", kind: "panel", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(1)", children: [".panelhead h2", ".bullet strong"], later_phase: "PHASE_07" },
      { id: "line-trend", label_fa: "روند خروجی خطوط", kind: "chart", frame: "content", selector: "#dashboard > .grid.g22 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".linekey span"], data_rows: true, later_phase: "PHASE_07" },
    ],
  },
  {
    page: "38",
    title_fa: "مهارت‌ها، آموزش و درخواست تغییر حقوق",
    route: "/hr/skills",
    ready_testid: "skills-table",
    html: `${P37_44}/index.html`,
    query: "?page=38",
    files: [...P37_44_FILES, ...pv6(P37_44, "38")],
    content_selector: "main.content",
    excluded: P6_EXCLUDED,
    regions: [
      ...SHELL_29_36,
      ...INTRO_29_36,
      { id: "skill-file", label_fa: "پرونده مهارت و صلاحیت فرد", kind: "panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(1)", children: [".panelhead h2", "label.field > span", ".parttitle", "th"] },
      { id: "pay-effect", label_fa: "عملکرد، آموزش و تأثیر بر حقوق", kind: "side-panel", frame: "content", selector: "#dashboard > .grid.g2 > section.panel:nth-of-type(2)", children: [".panelhead h2", ".bullet strong"] },
      { id: "requests", label_fa: "درخواست‌های تأیید و تغییرات نسخه‌دار", kind: "table", frame: "content", selector: "#dashboard > section.panel", children: [".panelhead h2", "th"] },
    ],
  },
];
MOCKUPS.push(...MOCKUPS_P10);

/** Hand-authored pages (concept PNGs / contact sheets only). Their spec files are never overwritten by the extractor. */
export const HAND_PAGES = [
  { page: "01", title_fa: "مرکز کنترل سریال — نمای خلاصه", route: "/serials/{serial_id}", ready_testid: "serial-summary" },
  { page: "02", title_fa: "مرکز کنترل سریال — تب سفارش", route: "/serials/{serial_id}", ready_testid: "serial-order", after_load: "open-order-tab" as const },
  // PHASE_03 (03.5): 13_20_engineering_supply/index.html has no assets/ in the handoff (it does not render); the
  // contact-sheet previews are the approved targets (docs/ui/MOCKUP_SIGNOFF.md rows 13, 14, 17)
  { page: "13", title_fa: "مدیریت مقر و جیگ", route: "/engineering/jigs", ready_testid: "jig-page" },
  { page: "14", title_fa: "نقشه و عملیات لیویس", route: "/engineering/skiving/{skiving_plan_id}", ready_testid: "skiving-page" },
  { page: "17", title_fa: "بسته فنی و آزادسازی مهندسی", route: "/engineering/packages/{technical_package_id}", ready_testid: "package-page" },
  // PHASE_04 (04.8): the bottom row of the same contact sheet (docs/ui/MOCKUP_SIGNOFF.md rows 15, 16;
  // tools/p04_hand_specs.py)
  { page: "15", title_fa: "ویرایشگر BOM و کنترل معنایی", route: "/engineering/bom/{bom_revision_id}", ready_testid: "bom-page" },
  { page: "16", title_fa: "مسیر عملیات و OPC", route: "/engineering/opc/{opc_revision_id}", ready_testid: "opc-page" },
  // PHASE_06 (06.5): 18 / 19 / 20 of the same 13_20 contact sheet as 17; 24 of 21_28 (no assets/ either)
  // (tools/p06_hand_specs.py)
  { page: "18", title_fa: "جداسازی و رزرو مواد", route: "/warehouse/separations/{separation_id}", ready_testid: "separation-page" },
  { page: "19", title_fa: "کسری‌ها و پرونده GAP", route: "/warehouse/gaps/{gap_case_id}", ready_testid: "gap-page" },
  { page: "20", title_fa: "نیازسنجی و تأمین تجمیعی", route: "/supply/requirements", ready_testid: "requirements-page" },
  { page: "24", title_fa: "تضمین کیفیت مواد و قرنطینه (QA)", route: "/qa/materials", ready_testid: "qa-page" },
] as const;

/**
 * PHASE_03 hand pages 13 / 14 / 17 (README.md "PHASE_03 hand pages"): where the page sits in its contact sheet, in
 * sheet pixels. The sheet shows one desktop render per page (rendered at 1440 CSS px, scaled down). Content boxes map
 * as x = content.x + box.x * content.w, y = content.y + box.y * content.w; viewport boxes as origin + box * page_w.
 * The same desktop picture is the structure image at every width (no tablet / phone render exists): a region is
 * cropped from its 1440 box.
 */
export interface SheetFrame {
  file: string;
  content: { x: number; y: number; w: number };
  origin: { x: number; y: number };
  page_w: number;
}
const SHEETS = `${CATALOG}/13_20_engineering_supply/previews`;
export const SHEET_FRAMES: Record<string, SheetFrame> = {
  "13": { file: `${SHEETS}/contact_engineering.jpg`, content: { x: 50, y: 200, w: 990 }, origin: { x: 50, y: 152 }, page_w: 1035 },
  "14": { file: `${SHEETS}/contact_engineering.jpg`, content: { x: 1300, y: 200, w: 990 }, origin: { x: 1300, y: 152 }, page_w: 1035 },
  "17": { file: `${SHEETS}/contact_release_warehouse_supply.jpg`, content: { x: 52, y: 193, w: 878 }, origin: { x: 52, y: 152 }, page_w: 918 },
  // PHASE_04 (04.8): bottom-left (15) and bottom-right (16) of contact_engineering.jpg (tools/p04_hand_specs.py)
  "15": { file: `${SHEETS}/contact_engineering.jpg`, content: { x: 50, y: 1247, w: 977 }, origin: { x: 50, y: 1203 }, page_w: 993 },
  "16": { file: `${SHEETS}/contact_engineering.jpg`, content: { x: 1293, y: 1244, w: 877 }, origin: { x: 1293, y: 1193 }, page_w: 917 },
  // PHASE_06 (06.5): 18 top-right, 19 bottom-left, 20 bottom-right of contact_release_warehouse_supply.jpg; 24 the
  // bottom-right render of 21_28's contact_21_24.jpg (tools/p06_hand_specs.py)
  "18": { file: `${SHEETS}/contact_release_warehouse_supply.jpg`, content: { x: 1294, y: 197, w: 974 }, origin: { x: 1294, y: 152 }, page_w: 1019 },
  "19": { file: `${SHEETS}/contact_release_warehouse_supply.jpg`, content: { x: 53, y: 1250, w: 984 }, origin: { x: 53, y: 1193 }, page_w: 1032 },
  "20": { file: `${SHEETS}/contact_release_warehouse_supply.jpg`, content: { x: 1293, y: 1248, w: 984 }, origin: { x: 1293, y: 1193 }, page_w: 1032 },
  "24": { file: `${CATALOG}/21_28_production_quality/previews/contact_21_24.jpg`, content: { x: 866, y: 621, w: 557.5 }, origin: { x: 866, y: 601 }, page_w: 578 },
};

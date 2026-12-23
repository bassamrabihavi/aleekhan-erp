import { useEffect, useRef } from "react";

import { AuthProvider } from "./auth/AuthContext";
import { PERM10 } from "./api/phase10";
import { useAuth } from "./auth/context";
import { BootErrorScreen, LoginScreen, MfaEnrolmentScreen, MfaScreen, PasswordChangeScreen } from "./auth/AuthScreens";
import { AppShell } from "./components/AppShell";
import { PageErrorBoundary } from "./components/ErrorBoundary";
import { LoadingState } from "./components/States";
import { ChangesPage } from "./pages/ChangesPage";
import { CodeRulesPage } from "./pages/CodeRulesPage";
import { CustomersPage } from "./pages/CustomersPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { HomePage, MySessionsPage } from "./pages/HomePage";
import { OpsPage } from "./pages/OpsPage";
import { OrdersPage } from "./pages/OrdersPage";
import { OrgPage } from "./pages/OrgPage";
import { ParametersPage } from "./pages/ParametersPage";
import { ProductsPage } from "./pages/ProductsPage";
import { SecurityPage } from "./pages/SecurityPage";
import { SerialCenterPage } from "./pages/SerialCenterPage";
import { SystemStatusPage } from "./pages/SystemStatusPage";
import { useSystemStatus } from "./pages/useSystemStatus";
import { WorkPage } from "./pages/WorkPage";
import { EngineeringRoute } from "./pages/EngineeringRoute";
import { CalendarsPage } from "./pages/CalendarsPage";
import { MachinesPage } from "./pages/MachinesPage";
import { PlanningTowerPage } from "./pages/PlanningTowerPage";
import { ProgramsPage } from "./pages/ProgramsPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { SchedulePage } from "./pages/SchedulePage";
import { GapPage } from "./pages/GapPage";
import { ImportsPage } from "./pages/ImportsPage";
import { MaterialQaPage } from "./pages/MaterialQaPage";
import { HrSkillsPage } from "./pages/HrSkillsPage";
import { ManagementReportPage } from "./pages/ManagementReportPage";
import { MaterialPricesPage } from "./pages/MaterialPricesPage";
import { PerformancePage } from "./pages/PerformancePage";
import { PricingPage } from "./pages/PricingPage";
import { RatesPage } from "./pages/RatesPage";
import { ReconciliationPage } from "./pages/ReconciliationPage";
import { RequirementsPage } from "./pages/RequirementsPage";
import { SeparationPage } from "./pages/SeparationPage";
import { StockPage } from "./pages/StockPage";
import { useRoute } from "./lib/router";

/** PHASE_00 public smoke page (public probes only; no login needed). */
function StatusRoute() {
  const status = useSystemStatus();
  return <SystemStatusPage status={status} />;
}

const TITLES: Record<string, string> = {
  "/": "پیشخوان",
  "/work": "کارها و تأییدها",
  "/documents": "اسناد",
  "/org": "درخت سازمانی",
  "/security": "امنیت و کاربران",
  "/parameters": "پارامترها",
  "/ops": "سلامت سامانه و Job",
  "/me/sessions": "جلسه‌های من",
  "/status": "وضعیت سامانه",
  "/serials": "مرکز کنترل سریال",
  "/orders": "ثبت سفارش و کدگذاری",
  "/changes": "تغییرات سفارش",
  "/products": "ردیابی محصولات و استایل‌ها",
  "/customers": "مشتریان و برندها",
  "/code-rules": "قاعده کد ۱۴رقمی",
  "/engineering": "مهندسی ابزار و محصول",
  "/engineering/bom": "ویرایشگر BOM",
  "/engineering/opc": "مسیر عملیات و OPC",
  "/engineering/time-studies": "زمان‌سنجی",
  "/engineering/materials": "مواد و واحدها",
  "/engineering/production-sheets": "برگه تولید و لیست برش",
  "/supply": "ساخت و تأمین ابزار",
  "/planning": "اتاق کنترل برنامه‌ریزی",
  "/planning/programs": "برنامه سفارش فصل/ماه/هفته",
  "/planning/schedule": "زمان‌بندی تفصیلی",
  "/planning/scenarios": "شبیه‌ساز ظرفیت",
  "/resources/calendars": "تقویم کاری و شیفت‌ها",
  "/maintenance/machines": "نگهداری ماشین‌ها",
  "/warehouse": "انبار مواد",
  "/warehouse/stock": "موجودی و شمارش",
  "/warehouse/separations": "جداسازی و رزرو مواد",
  "/warehouse/gaps": "کسری‌ها و پرونده GAP",
  "/supply/requirements": "نیازسنجی و تأمین تجمیعی",
  "/qa": "کیفیت مواد",
  "/qa/materials": "تضمین کیفیت مواد و قرنطینه",
  "/integration": "یکپارچگی داده راهکاران",
  "/integration/imports": "ورود اطلاعات راهکاران",
  "/integration/reconciliation": "مغایرت و تطبیق",
  "/pricing": "بهای تمام‌شده و پیشنهاد قیمت",
  "/pricing/rates": "نرخ دستمزد، ماشین و سربار",
  "/pricing/material-prices": "قیمت مواد",
  "/reports": "گزارش‌ها و داشبورد مدیریتی",
  "/hr": "منابع انسانی",
  "/hr/performance": "عملکرد کارکنان و خطوط",
  "/hr/skills": "مهارت‌ها، آموزش و درخواست تغییر حقوق",
};

/** PHASE_05 pages under /planning, /resources and /maintenance. */
function Phase05Route({ route }: { route: string }) {
  if (route === "/planning" || route === "/planning/") return <PlanningTowerPage />;
  if (route.startsWith("/planning/programs")) return <ProgramsPage />;
  if (route.startsWith("/planning/schedule")) return <SchedulePage />;
  if (route.startsWith("/planning/scenarios")) return <ScenariosPage />;
  if (route.startsWith("/resources/calendars")) return <CalendarsPage />;
  if (route.startsWith("/maintenance/machines")) return <MachinesPage />;
  return (
    <div className="page" data-testid="page-not-found">
      <h1>صفحه پیدا نشد</h1>
      <p>
        <a href="#/planning">بازگشت به اتاق کنترل برنامه‌ریزی</a>
      </p>
    </div>
  );
}

/** The record id after a PHASE_06 page path (`/warehouse/gaps/{id}`), or null. */
function idAfter(route: string, prefix: string): string | null {
  const rest = route.slice(prefix.length).split("/").filter(Boolean)[0];
  return rest && /^[0-9a-f-]{36}$/i.test(rest) ? rest : null;
}

/** PHASE_06 pages under /warehouse, /qa, /integration and /supply/requirements. */
function Phase06Route({ route }: { route: string }) {
  if (route === "/warehouse" || route.startsWith("/warehouse/stock")) return <StockPage />;
  if (route.startsWith("/warehouse/separations")) return <SeparationPage separationId={idAfter(route, "/warehouse/separations")} />;
  if (route.startsWith("/warehouse/gaps")) return <GapPage gapId={idAfter(route, "/warehouse/gaps")} />;
  if (route.startsWith("/supply/requirements")) return <RequirementsPage runId={idAfter(route, "/supply/requirements")} />;
  if (route === "/qa" || route.startsWith("/qa/materials")) return <MaterialQaPage />;
  if (route === "/integration" || route.startsWith("/integration/imports")) return <ImportsPage batchId={idAfter(route, "/integration/imports")} />;
  if (route.startsWith("/integration/reconciliation")) return <ReconciliationPage reconId={idAfter(route, "/integration/reconciliation")} />;
  return (
    <div className="page" data-testid="page-not-found">
      <h1>صفحه پیدا نشد</h1>
      <p>
        <a href="#/warehouse/stock">بازگشت به موجودی و شمارش</a>
      </p>
    </div>
  );
}

/** PHASE_10 pages under /pricing, /reports and /hr. */
function Phase10Route({ route }: { route: string }) {
  const { can, canAny } = useAuth();
  if (route === "/pricing" || route === "/pricing/") {
    // the first page of the group the role may read (supply has only the material prices)
    if (!canAny([PERM10.estimateRead, PERM10.quoteRead])) {
      if (can(PERM10.rateRead)) return <RatesPage cardId={null} />;
      if (can(PERM10.priceRead)) return <MaterialPricesPage />;
    }
    return <PricingPage estimateId={null} />;
  }
  if (route.startsWith("/pricing/estimates")) return <PricingPage estimateId={idAfter(route, "/pricing/estimates")} />;
  if (route.startsWith("/pricing/rates")) return <RatesPage cardId={idAfter(route, "/pricing/rates")} />;
  if (route.startsWith("/pricing/material-prices")) return <MaterialPricesPage />;
  if (route === "/reports" || route.startsWith("/reports/management")) return <ManagementReportPage />;
  if (route.startsWith("/hr/performance")) return <PerformancePage />;
  if (route === "/hr" || route.startsWith("/hr/skills")) return <HrSkillsPage />;
  return (
    <div className="page" data-testid="page-not-found">
      <h1>صفحه پیدا نشد</h1>
      <p>
        <a href="#/">بازگشت به پیشخوان</a>
      </p>
    </div>
  );
}

function Page({ route }: { route: string }) {
  const base = `/${route.split("/")[1] ?? ""}`;
  if (route === "/me/sessions") return <MySessionsPage />;
  if (route.startsWith("/supply/requirements")) return <Phase06Route route={route} />;
  switch (base) {
    case "/work":
      return <WorkPage />;
    case "/documents":
      return <DocumentsPage />;
    case "/org":
      return <OrgPage />;
    case "/security":
      return <SecurityPage />;
    case "/parameters":
      return <ParametersPage />;
    case "/ops":
      return <OpsPage />;
    case "/serials":
      return <SerialCenterPage />;
    case "/orders":
      return <OrdersPage />;
    case "/changes":
      return <ChangesPage />;
    case "/products":
      return <ProductsPage />;
    case "/customers":
      return <CustomersPage />;
    case "/code-rules":
      return <CodeRulesPage />;
    case "/engineering":
    case "/supply":
      return <EngineeringRoute route={route} />;
    case "/planning":
    case "/resources":
    case "/maintenance":
      return <Phase05Route route={route} />;
    case "/warehouse":
    case "/qa":
    case "/integration":
      return <Phase06Route route={route} />;
    case "/pricing":
    case "/reports":
    case "/hr":
      return <Phase10Route route={route} />;
    case "/":
      return <HomePage />;
    default:
      return (
        <div className="page" data-testid="page-not-found">
          <h1>صفحه پیدا نشد</h1>
          <p>
            <a href="#/">بازگشت به پیشخوان</a>
          </p>
        </div>
      );
  }
}

function Routed() {
  const route = useRoute();
  const { status } = useAuth();
  const mainRef = useRef(route);
  useEffect(() => {
    const base = `/${route.split("/")[1] ?? ""}`;
    const two = `/${route.split("/").slice(1, 3).join("/")}`;
    document.title = `${TITLES[route] ?? TITLES[two] ?? TITLES[base] ?? "سامانه"} — سراجی سنتی عالیخان`;
    if (mainRef.current !== route) {
      mainRef.current = route;
      document.getElementById("main")?.focus(); // keyboard / screen reader users land on the new page
    }
  }, [route]);

  if (route === "/status") {
    return (
      <AppShell authenticated={status === "ready"}>
        <StatusRoute />
      </AppShell>
    );
  }
  let body;
  switch (status) {
    case "loading":
      body = <LoadingState label="در حال بررسی جلسه…" />;
      break;
    case "anonymous":
      body = <LoginScreen />;
      break;
    case "mfa_pending":
      body = <MfaScreen />;
      break;
    case "password_change":
      body = <PasswordChangeScreen />;
      break;
    case "mfa_enrolment":
      body = <MfaEnrolmentScreen />;
      break;
    case "boot_error":
      body = <BootErrorScreen />;
      break;
    default:
      body = (
        <PageErrorBoundary key={route}>
          <Page route={route} />
        </PageErrorBoundary>
      );
  }
  return <AppShell>{body}</AppShell>;
}

export function App() {
  return (
    <AuthProvider>
      <Routed />
    </AuthProvider>
  );
}

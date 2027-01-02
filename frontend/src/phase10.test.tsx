// PHASE_10 / 10.5 UI unit tests (pages 34 / 35 / 37 / 38). The page flows run in e2e/phase10.spec.ts against the real
// stack. Every value is SYNTHETIC. Covered: money and quantity as decimal text (never a float, never a made-up zero),
// one row per cost component with a named gap, comparison only of calculated quantities, the idempotency key over a
// retry, one request for a double click, the pay view (not cached / stored / titled, dropped or masked in time, late
// answers thrown away), «دسترسی محدود», the 403 of a pick list, honest empty pages, menu items by permission.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./api/client";
import { AUTH_LOST_EVENT } from "./api/http";
import { COMPONENTS, PERM10, type Estimate, type EstimateLine } from "./api/phase10";
import { AuthCtx, type AuthState, type AuthStatus } from "./auth/context";
import { outcomeUnknown, useAction10 } from "./lib/action10";
import { COMPONENT_FA, IN_OVERHEAD, LABOUR_AGAIN, LABOUR_FIX, LABOUR_RUN_429, LABOUR_UNKNOWN, NEXT10, nextStep, OLD_RULE_WHY, OPEN10, OUTDATED_FA, PROBLEM_FA, problemWhy, REASON10, RESTRICTED, TIME_KIND, waitingText } from "./lib/labels10";
import { bothUnits, CURRENCY_KEY, moneyText, setCurrency } from "./lib/currency10";
import { todayTehranIso } from "./lib/jalali";
import { barShare, comparison, componentRows, faNumber, moneyInput, perUnit, quantityInput, rial, scaled, tomanOf } from "./lib/money10";
import { NAV } from "./lib/nav";
import { PAY_VISIBLE_MS } from "./lib/payReveal";
import { periodOf } from "./lib/period10";
import { StepUpDialog } from "./auth/StepUpDialog";
import { closeAmounts } from "./lib/amounts10";
import { PayBox } from "./pages/HrPay";
import { HrSkillsPage } from "./pages/HrSkillsPage";
import { ManagementReportPage } from "./pages/ManagementReportPage";
import { PerformancePage } from "./pages/PerformancePage";
import { ActionError10, Money, RefField } from "./pages/phase10Shared";
import { PricingPage } from "./pages/PricingPage";
import { QuoteDialog } from "./pages/PricingQuotes";
import { RatesPage } from "./pages/RatesPage";
import { HR_MEMBERS, SKILL_GROUPS } from "./lib/pickers10";
import { json, problem, stubFetch } from "./test/fetchStub";

const id = (n: number): string => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const line = (component: EstimateLine["component"], amount: string | null, why: string | null = null): EstimateLine => ({
  component, source_kind: "SYN", source_id: null, source_revision_no: null, opc_operation_id: null, input_qty: "1", input_unit: "SYN", price_revision_id: null, rate_revision_id: null, amount_rial: amount, problem: why,
});
const est = (n: number, quantity: string, over: Partial<Estimate> = {}): Estimate => ({
  id: id(n), row_version: 1, estimate_no: `ES-SYN-${String(n)}`, style_revision_id: id(901), bom_revision_id: id(902), opc_revision_id: id(903), quantity, as_of: "2026-01-01", status: "CALCULATED", completeness: "COMPLETE", input_hash: null, rule_version: null, problem_count: 0, in_overhead_rate: [], ...over,
});

/** The server's window of a fresh MFA in these tests (DEC-051: 15 minutes). The page does not know it. */
const MFA_WINDOW_MS = 15 * 60_000;
/** GET /auth/session with the last MFA at this moment, `ahead` ms before the clock of this computer. */
const session = (mfaAt: number, window = MFA_WINDOW_MS, ahead = 0) => {
  const now = Date.now() - ahead;
  return { session_handle: id(7), state: "ACTIVE", user_id: id(6), created_at: "2026-01-01T00:00:00Z", last_seen_at: new Date(now).toISOString(), expires_at: "2099-01-01T00:00:00Z", mfa_verified_at: new Date(mfaAt).toISOString(), mfa_fresh_until: mfaAt + window >= now ? new Date(mfaAt + window).toISOString() : null, network_zone: "INTERNAL" };
};

function auth(perms: readonly string[], over: Partial<AuthState> = {}): AuthState {
  const permissions = new Set(perms);
  return {
    status: "ready", me: null, permissions, notice: null, bootError: null, can: (a) => permissions.has(a), canAny: (as) => as.some((a) => permissions.has(a)), rolesFor: () => new Set(),
    refresh: () => Promise.resolve(), logout: () => Promise.resolve(), requireStepUp: () => Promise.resolve(), ...over,
  };
}
function Shell({ perms, qc, over, children }: { perms: readonly string[]; qc: QueryClient; over?: Partial<AuthState>; children: ReactNode }) {
  return <QueryClientProvider client={qc}><AuthCtx.Provider value={auth(perms, over)}>{children}</AuthCtx.Provider></QueryClientProvider>;
}
const client = (): QueryClient => new QueryClient({ defaultOptions: { queries: { retry: false } } });
/** Every address asked so far. */
const asked = (): string => vi.mocked(fetch).mock.calls.map((c) => (typeof c[0] === "string" ? c[0] : "")).join(" ");
const page = (items: unknown[]) => () => json({ items, page: { page_size: 100, next_cursor: null } });

beforeEach(() => {
  vi.spyOn(document, "hasFocus").mockReturnValue(true);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  setCurrency("IRR");
  localStorage.clear();
  sessionStorage.clear();
});

describe("money and quantities are decimal text", () => {
  it("keeps every digit of a value no JS number can hold", () => {
    expect(rial("9007199254740993.0001")).toBe("۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳٫۰۰۰۱ ریال");
    expect(scaled("0.0001")).toBe(1n);
    expect(scaled("1e5")).toBeNull();
    expect(faNumber("-1250.5000")).toBe("−۱٬۲۵۰٫۵");
    expect(faNumber("not a number")).toBe("not a number");
  });
  it("per unit: rounded half up and marked as rounded; no unit without a quantity", () => {
    expect(perUnit(30_000n, "3")).toEqual({ text: "1", exact: true });
    expect(perUnit(20_000n, "3")).toEqual({ text: "1", exact: false });
    expect(perUnit(10_000n, "3")).toEqual({ text: "0", exact: false });
    expect(perUnit(10_000n, "0")).toBeNull();
  });
  it("takes Persian digits and separators, refuses everything unclear", () => {
    expect(moneyInput("۱٬۲۳۴٬۵۶۷٫۵")).toBe("1234567.5");
    expect(moneyInput("12 تومان")).toBeNull();
    expect(moneyInput("-5")).toBeNull();
    expect(moneyInput("1.23456")).toBeNull();
    expect(quantityInput("۵۰۰")).toBe("500");
    for (const bad of ["0", "1.5", "10000001", "", "abc"]) expect(quantityInput(bad), bad).toBeNull();
  });
});

describe("estimate: one row per component, a gap has a name", () => {
  it("a component with one missing line has no figure at all (no partial sum), the reason once", () => {
    const rows = componentRows({ quantity: "10", lines: [line("MATERIAL", "100"), line("MATERIAL", null, "MATERIAL_PRICE_MISSING"), line("MATERIAL", null, "MATERIAL_PRICE_MISSING"), line("LABOUR", "50")] });
    expect(rows.map((r) => r.component)).toEqual([...COMPONENTS]);
    expect(rows[0]).toMatchObject({ unit: null, problems: ["MATERIAL_PRICE_MISSING"], missing: 2 });
    expect(rows[1]?.unit).toEqual({ text: "5", exact: true });
    expect(rows[2]).toMatchObject({ lines: [], unit: null }); // no line is not a zero
  });
  it("every component and problem of the contract has a Persian text; no text says that a decided rule is open", () => {
    for (const c of COMPONENTS) expect(COMPONENT_FA[c].label).toMatch(/[آ-ی]/);
    for (const p of ["MATERIAL_PRICE_MISSING", "MATERIAL_PRICE_EXPIRED", "RATE_MISSING", "UOM_CONVERSION_MISSING", "TIME_STANDARD_MISSING", "BOM_INCOMPLETE", "COMPONENT_POLICY_MISSING"]) expect(PROBLEM_FA[p]?.name, p).toMatch(/[آ-ی]/);
    expect(PROBLEM_FA.RATE_MISSING?.why).toMatch(/دستمزد، ماشین یا سربار/);
    expect(JSON.stringify([PROBLEM_FA, OPEN10, COMPONENT_FA])).not.toMatch(/فعال نشده|محرک سربار|تأییدکنندگان|قاعده مصوب ندارد|هنوز تصمیم نگرفته/); // closed by 10.3b and 10.3c
    expect(COMPONENT_FA.OVERHEAD.basis).toContain("دقیقه کار");
  });
  it("Money: value with its unit, «دسترسی محدود» when absent, the named gap when null", () => {
    const { rerender, container } = render(<Money value="1200" />);
    expect(container).toHaveTextContent("۱٬۲۰۰ ریال");
    rerender(<Money value={undefined} />);
    expect(container).toHaveTextContent(RESTRICTED);
    rerender(<Money value={null} problem="RATE_MISSING" />);
    expect(container).toHaveTextContent("نرخ ثبت نشده");
    expect(container).not.toHaveTextContent("۰");
  });
  it("compares only calculated quantities of the same basis, the selected estimate for its own quantity", () => {
    const sel = est(1, "500", { unit_cost_rial: "10" });
    const list = [sel, est(2, "500"), est(3, "100"), est(4, "2000"), est(5, "250", { bom_revision_id: id(999) }), est(6, "1000", { status: "SUPERSEDED" })];
    expect(comparison(list, sel).map((e) => [e.id, e.quantity])).toEqual([[id(3), "100"], [id(1), "500"], [id(4), "2000"]]);
  });
  it("a bar exists only for a known figure", () => {
    expect(barShare("50", ["50", "100"])).toBe(50);
    expect(barShare(null, ["50", null])).toBeNull();
    expect(barShare(undefined, [])).toBeNull();
  });
});

describe("page 34", () => {
  const routes = (one: Estimate) => ({
    "/api/v1/costing/estimates": page([one]),
    [`/api/v1/costing/estimates/${one.id}`]: () => json(one, 200, { ETag: '"1"' }),
    "/api/v1/costing/quotes": page([]),
  });
  it("INCOMPLETE: no total, the reasons in Persian, the component named instead of a number", async () => {
    const e = est(1, "10", { completeness: "INCOMPLETE", problem_count: 2, total_amount_rial: null, unit_cost_rial: null, in_overhead_rate: ["TOOLING"], lines: [line("MATERIAL", "920"), line("OVERHEAD", null, "COMPONENT_POLICY_MISSING"), line("LABOUR", null, "RATE_MISSING")] });
    stubFetch(routes(e));
    render(<Shell perms={[PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    expect(await screen.findByTestId("why-incomplete")).toHaveTextContent("عدد کل ندارد");
    expect(screen.getByTestId("why-COMPONENT_POLICY_MISSING")).toHaveTextContent("عملیات جایگزین");
    expect(screen.getByTestId("component-OVERHEAD")).toHaveTextContent("قاعده‌ای برای این حالت نیست");
    expect(screen.getByTestId("component-MATERIAL")).toHaveTextContent("۹۲ ریال");
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("ناقص");
    expect(screen.getByTestId("breakdown-table")).not.toHaveTextContent("۰ ریال");
    expect(screen.getByTestId("curve-bar")).toHaveAttribute("data-known", "false");
  });
  const reasons = ["COMPONENT_POLICY_MISSING", "RATE_MISSING", "MATERIAL_PRICE_MISSING", "UOM_CONVERSION_MISSING", "SYN_LATER_REASON"];
  it("REV-1221: the reasons are one closed line for any number of them, all of them in it, also an unknown code", async () => {
    for (const n of [1, reasons.length]) {
      const e = est(1, "10", { completeness: "INCOMPLETE", problem_count: n, total_amount_rial: null, unit_cost_rial: null, lines: reasons.slice(0, n).map((p) => line("LABOUR", null, p)) });
      stubFetch(routes(e));
      const { unmount } = render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
      const box = await screen.findByTestId("why-incomplete");
      expect(box.tagName).toBe("DETAILS"); // native: Enter / Space and the screen reader state come with it
      expect(box).not.toHaveAttribute("open");
      expect(box.firstElementChild).toBe(screen.getByTestId("why-summary"));
      expect(screen.getByTestId("why-summary")).toHaveTextContent(`${n === 1 ? "۱" : "۵"} علت`);
      fireEvent.click(screen.getByTestId("why-summary"));
      expect(within(box).getAllByRole("listitem")).toHaveLength(n);
      if (n > 1) expect(screen.getByTestId("why-SYN_LATER_REASON")).toHaveTextContent(/علت دیگر.*SYN_LATER_REASON/);
      unmount();
    }
  });
  it("REV-1224: an incomplete BOM does not make the prices «معتبر»", async () => {
    const show = async (lines: EstimateLine[]) => {
      const e = est(1, "10", { completeness: "INCOMPLETE", problem_count: 1, total_amount_rial: null, unit_cost_rial: null, lines });
      stubFetch(routes(e));
      const { unmount } = render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
      await screen.findByTestId("why-incomplete");
      const text = screen.getByTestId("kpi-prices").textContent;
      unmount();
      return text;
    };
    expect(await show([line("MATERIAL", "5"), line("MATERIAL", null, "BOM_INCOMPLETE")])).toContain("نیازمند تکمیل");
    expect(await show([line("MATERIAL", "5"), line("LABOUR", null, "RATE_MISSING")])).toContain("معتبر");
  });
  it("without costing.breakdown.read the figures are «دسترسی محدود», not zero and not «ناقص»", async () => {
    const e = est(1, "10");
    stubFetch(routes(e));
    render(<Shell perms={[PERM10.estimateRead, PERM10.quoteRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    expect(await screen.findByTestId("breakdown-restricted")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-total")).toHaveTextContent(RESTRICTED);
    expect(screen.getByTestId("calc-submit")).toBeDisabled();
  });
  it("without a permission the page asks the server for nothing", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<Shell perms={[]} qc={client()}><PricingPage estimateId={null} /></Shell>);
    expect(screen.getByTestId("page-pricing-denied")).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("10.5b labour rates and overhead (rates page)", () => {
  const RATE = "734512";
  const RUN = { id: id(41), resource_class_id: id(40), as_of: "2026-01-01", hidden: false, hidden_reason: null };
  const card = (kind: string, over = {}) => ({ id: id(30), row_version: 1, code: "SYN-CARD", name_fa: "کارت ساختگی", kind, resource_class_id: kind === "OVERHEAD" ? null : id(40), rate_unit: kind === "OVERHEAD" ? "PER_OVERHEAD_DRIVER_UNIT" : "PER_PERSON_MINUTE", overhead_driver: kind === "OVERHEAD" ? "LABOUR_MINUTE" : null, ...over });
  const rev = (over = {}) => ({ id: id(31), row_version: 1, card_id: id(30), revision_no: 1, effective_from: "2026-01-01", effective_to: null, status: "PROPOSED", reason: "دلیل", proposed_by: id(5), decided_by: null, decided_at: null, labour_rate_run_id: id(41), small_group: false, hidden_reason: null, ...over });
  const show = (kind: string, revs: unknown[], runs: unknown[], perms = [PERM10.rateRead, PERM10.ratePropose, PERM10.rateApprove]) => {
    const qc = client();
    const sent: unknown[] = [];
    const asked: string[] = [];
    stubFetch({
      "/api/v1/costing/rate-cards": (_u: string, init?: RequestInit) => { if (init?.method === "POST") { sent.push(JSON.parse(typeof init.body === "string" ? init.body : "null")); return json(card("OVERHEAD"), 201); } return page([card(kind)])(); },
      [`/api/v1/costing/rate-cards/${id(30)}/revisions`]: (_u: string, init?: RequestInit) => { if (init?.method === "POST") { sent.push(JSON.parse(typeof init.body === "string" ? init.body : "null")); return json(rev(), 201); } return page(revs)(); },
      "/api/v1/costing/labour-rate-runs": (url: string) => { asked.push(url); return page(runs)(); },
    });
    render(<Shell perms={perms} qc={qc}><RatesPage cardId={null} /></Shell>);
    return { qc, sent, asked };
  };
  it("a labour proposal names a run of the group, has no amount field and says that the amount is computed", async () => {
    const { sent, asked } = show("LABOUR", [], [RUN, { ...RUN, id: id(42), as_of: "2026-02-01", hidden: true, hidden_reason: "COMPARISON" }]);
    fireEvent.click(await screen.findByTestId("rate-propose"));
    const select = await screen.findByTestId("rate-run");
    expect(asked[0]).toContain(id(40));
    expect(screen.queryByTestId("rate-amount")).toBeNull();
    expect(screen.getByTestId("rate-computed")).toHaveTextContent("کسی آن را وارد نمی‌کند");
    expect(screen.getByTestId("rate-computed")).not.toHaveTextContent("بدون دیدن مبلغ");
    fireEvent.change(select, { target: { value: id(42) } });
    expect(screen.getByTestId("rate-computed")).toHaveTextContent(/مقایسه.*بدون دیدن مبلغ/);
    fireEvent.change(screen.getByTestId("rate-reason"), { target: { value: "دلیل ساختگی" } });
    fireEvent.click(screen.getByTestId("rate-submit"));
    await waitFor(() => { expect(sent).toHaveLength(1); });
    expect(sent[0]).toMatchObject({ labour_rate_run_id: id(42) });
    expect(sent[0]).not.toHaveProperty("amount_rial");
  });
  it("without a run the dialog says who has to start one", async () => {
    show("LABOUR", [], []);
    fireEvent.click(await screen.findByTestId("rate-propose"));
    expect(await screen.findByTestId("rate-no-run")).toHaveTextContent(/منابع انسانی.*صفحه ۳۸/);
    expect(screen.getByTestId("rate-submit")).toBeDisabled();
  });
  it.each([["SMALL_GROUP", /کم‌نفر/], ["COMPARISON", /مقایسه/]])("a hidden rate (%s): «پنهان» with the reason; an amount that is sent anyway is dropped before the cache", async (why, text) => {
    const { qc } = show("LABOUR", [rev({ hidden_reason: why, amount_rial: RATE, reason: `مبلغ ${RATE}` })], []);
    expect(await screen.findByTestId("rate-hidden")).toHaveTextContent(text);
    expect(screen.getByTestId("rate-hidden")).toHaveTextContent("پنهان");
    fireEvent.click(screen.getByTestId("rate-decide"));
    expect(screen.getByTestId("decide-computed")).toHaveTextContent(/کسی آن را وارد نکرده است.*بدون دیدن مبلغ/);
    expect(screen.getByTestId("decision-dialog")).toHaveTextContent("مبلغ یا نام افراد ننویسید");
    expect(screen.queryByTestId("overhead-notice")).toBeNull();
    expect(document.body.innerHTML + JSON.stringify(qc.getQueryCache().getAll().map((q) => q.state.data))).not.toMatch(new RegExp(`${RATE}|۷۳۴٬۵۱۲`));
  });
  it("a visible labour rate shows its amount; the decision still says that it is computed", async () => {
    show("LABOUR", [rev({ amount_rial: "125" })], []);
    fireEvent.click(await screen.findByTestId("rate-decide"));
    expect(screen.getByTestId("rate-row")).toHaveTextContent("۱۲۵ ریال");
    expect(screen.getByTestId("decide-computed")).not.toHaveTextContent("بدون دیدن مبلغ");
  });
  it("REV-1302: what the overhead rate must include is said where it is proposed AND where it is approved, and nowhere for other rates", async () => {
    const says = (): void => {
      const box = screen.getByTestId("overhead-notice");
      for (const t of ["ابزار", "بسته‌بندی", "انتظار", "هزینه ثابت سفارش", "همه دقیقه‌های کار", "راه‌اندازی"]) expect(box).toHaveTextContent(t);
    };
    show("OVERHEAD", [rev({ amount_rial: "125", labour_rate_run_id: null })], []);
    fireEvent.click(await screen.findByTestId("rate-propose"));
    expect(within(screen.getByTestId("rate-dialog")).getByTestId("overhead-notice")).toBeInTheDocument();
    says();
    fireEvent.keyDown(screen.getByTestId("rate-dialog"), { key: "Escape" });
    fireEvent.click(await screen.findByTestId("rate-decide"));
    expect(within(screen.getByTestId("decision-dialog")).getByTestId("overhead-notice")).toBeInTheDocument();
    says();
  });
  it("overhead: a normal amount per labour minute; the driver of a new card is fixed", async () => {
    const { sent } = show("OVERHEAD", [], []);
    expect(await screen.findByTestId("rate-how")).toHaveTextContent("هر دقیقه کار");
    fireEvent.click(screen.getByTestId("rate-propose"));
    fireEvent.change(screen.getByTestId("rate-amount"), { target: { value: "۱۵۰۰" } });
    fireEvent.change(screen.getByTestId("rate-reason"), { target: { value: "دلیل ساختگی" } });
    fireEvent.click(screen.getByTestId("rate-submit"));
    await waitFor(() => { expect(sent[0]).toMatchObject({ amount_rial: "1500" }); });
    fireEvent.click(screen.getByTestId("card-new"));
    fireEvent.change(screen.getByTestId("card-kind"), { target: { value: "OVERHEAD" } });
    expect(screen.getByTestId("card-driver")).toHaveTextContent("دقیقه کار");
    expect(within(screen.getByTestId("card-driver")).queryByRole("textbox")).toBeNull();
    fireEvent.change(screen.getByTestId("card-code"), { target: { value: "OVH-1" } });
    fireEvent.change(screen.getByTestId("card-name"), { target: { value: "سربار" } });
    fireEvent.click(screen.getByTestId("card-submit"));
    await waitFor(() => { expect(sent[1]).toMatchObject({ kind: "OVERHEAD", overhead_driver: "LABOUR_MINUTE" }); });
  });
});

describe("10.5b labour rate run (page 38)", () => {
  const start = (answer: () => Response, perms: string[] = [PERM10.labourRun]) => {
    const post = vi.fn(answer);
    stubFetch({ "/api/v1/hr/labour-rate-runs": post });
    render(<Shell perms={perms} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.change(screen.getByTestId("run-class-id"), { target: { value: id(40) } });
    fireEvent.click(screen.getByTestId("run-submit"));
    return post;
  };
  const refusal = (code: string, field = "as_of", detail = "") => () => problem({ code: "VALIDATION_FAILED", message_fa: "ورودی پذیرفته نشد.", request_id: id(9), errors: [{ field, code }], ...(detail ? { detail } : {}) }, 400);
  it("hr.labour_rate.run alone opens the form; the skill group is typed; the calendar rule is said before", async () => {
    const post = start(() => json({ id: id(50), resource_class_id: id(40), as_of: "2026-01-01", member_count: 2, small_group: true, hidden_reason: "SMALL_GROUP", rule_version: "syn" }, 201));
    expect(screen.getByTestId("run-calendar")).toHaveTextContent("همه روزهای همان سال شمسی");
    expect(screen.getByTestId("run-class-fallback")).toHaveTextContent("engineering.opc.read");
    expect(await screen.findByTestId("run-done")).toHaveTextContent(id(50));
    expect(screen.getByTestId("run-hidden")).toHaveTextContent(/پنهان.*کم‌نفر/);
    expect(screen.getByTestId("run-submit")).toBeDisabled(); // the same run is not started twice
    expect(post).toHaveBeenCalledTimes(1);
  });
  it.each(["LABOUR_GROUP_EMPTY", "LABOUR_PAY_MISSING", "LABOUR_ASSIGNMENT_MISSING", "LABOUR_CALENDAR_NOT_APPROVED", "LABOUR_SHORT_DAY", "LABOUR_NO_MINUTES", "LABOUR_DATA_PENDING"])("%s is a clear Persian text with what to do", async (code) => {
    start(refusal(code));
    const box = await screen.findByTestId("run-refused");
    expect(box).toHaveTextContent(REASON10[code] ?? "-");
    expect(box).toHaveTextContent(LABOUR_FIX[code] ?? "-");
    expect(box).not.toHaveTextContent(/LABOUR_/);
    expect(screen.queryByTestId("run-members")).toBeNull();
    if (code === "LABOUR_GROUP_EMPTY" || code === "LABOUR_DATA_PENDING") expect(screen.queryByTestId("run-no-names")).toBeNull();
    else expect(screen.getByTestId("run-no-names")).toBeInTheDocument();
  });
  it("LABOUR_DATA_PENDING has the agreed words and nothing about what is pending", async () => {
    start(refusal("LABOUR_DATA_PENDING"));
    const box = await screen.findByTestId("run-refused");
    expect(box).toHaveTextContent("اطلاعات این گروه برای این روز هنوز کامل پردازش نشده است.");
    expect(box).toHaveTextContent("چند دقیقه بعد دوباره امتحان کنید. اگر باز هم همین پیام آمد، به واحد IT خبر دهید.");
    expect(box).not.toHaveTextContent(/حقوق|حدس|نام افراد/);
    expect(screen.getByTestId("run-submit")).toBeEnabled(); // try again
  });
  it.each(["LABOUR_RUN_BUSY", "LABOUR_DATA_CHANGED", "LABOUR_RUN_TIME_LIMIT"])("%s: nothing was stored, try again; no word about missing data, pay or names", async (code) => {
    expect(LABOUR_AGAIN.has(code)).toBe(true);
    const post = start(() => problem({ code: "STATE_TRANSITION_NOT_ALLOWED", message_fa: "وضعیت مجاز نیست.", request_id: id(9), errors: [{ field: "as_of", code }] }, 409), [PERM10.labourRun, PERM10.payRead]);
    const box = await screen.findByTestId("run-refused");
    expect(box).toHaveTextContent(REASON10[code] ?? "-");
    expect(box).toHaveTextContent(LABOUR_FIX[code] ?? "-");
    expect(box).toHaveTextContent(/چیزی ثبت نشده است.*دوباره/);
    expect(box).not.toHaveTextContent(/LABOUR_|حقوق|حدس|نام افراد/);
    fireEvent.click(screen.getByTestId("run-submit"));
    await waitFor(() => { expect(post).toHaveBeenCalledTimes(2); });
  });
  it("the 429 of the run says to wait and that the form stays", async () => {
    start(() => problem({ code: "RATE_LIMITED", message_fa: "درخواست زیاد است.", request_id: id(9) }, 429));
    expect(await screen.findByTestId("action-next")).toHaveTextContent(LABOUR_RUN_429);
    expect(screen.getByTestId("run-submit")).toBeEnabled();
  });
  it("a LABOUR_* reason that is not known yet gets a clear general text", async () => {
    start(refusal("LABOUR_SYN_LATER"));
    const box = await screen.findByTestId("run-refused");
    expect(box).toHaveTextContent(LABOUR_UNKNOWN.reason);
    expect(box).toHaveTextContent(LABOUR_UNKNOWN.fix);
    expect(box).not.toHaveTextContent(/LABOUR_/);
  });
  it("REV-1264: the lead says that Finance sees the rate unless it is hidden", () => {
    stubFetch({});
    render(<Shell perms={[PERM10.labourRun]} qc={client()}><HrSkillsPage /></Shell>);
    expect(screen.getByTestId("labour-run")).toHaveTextContent(/اینجا نشان داده نمی‌شود؛ مالی نرخ هر دقیقه را می‌بیند، مگر/);
    expect(screen.getByTestId("labour-run")).not.toHaveTextContent("به کسی نشان داده نمی‌شود");
  });
  it("the first day without a calendar is a Jalali date; members appear when the server names them", async () => {
    start(refusal("LABOUR_CALENDAR_NOT_APPROVED", `member:${id(77)}`, "the whole Jalali year needs an approved calendar; first day without: 2026-03-21"), [PERM10.labourRun, PERM10.payRead]);
    expect(await screen.findByTestId("run-first-day")).toHaveTextContent("۱ فروردین ۱۴۰۵");
    expect(within(screen.getByTestId("run-members")).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByTestId("run-no-names")).toBeNull();
  });
});

describe("10.5b approval path of a pay change", () => {
  const row = { id: id(60), row_version: 1, request_no: "PR-SYN", member_id: id(1), stage: "PERFORMANCE_REVIEW", effective_from: "2099-01-01", member_name: "فرد ساختگی یک" };
  const PM = [PERM10.payRequestRead, PERM10.payRequestDecide, PERM10.payPerformanceDecide];
  const open = async (perms: string[], more: Parameters<typeof stubFetch>[0] = {}, rows: unknown[] = [row]) => {
    const list = vi.fn(page(rows));
    stubFetch({ "/api/v1/hr/pay-change-requests": list, ...more });
    render(<Shell perms={perms} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.click(screen.getByTestId("pay-list-load"));
    await screen.findAllByTestId("pay-request-row");
    return list;
  };
  it("the production manager reaches page 38 with the request permission only and sees nothing else of it", async () => {
    await open(PM);
    expect(screen.getByTestId("pay-restricted")).toHaveTextContent(RESTRICTED);
    expect(screen.getByTestId("skills-restricted")).toBeInTheDocument();
    expect(screen.queryByTestId("labour-run")).toBeNull();
    expect(screen.getByTestId("pay-approvers")).toHaveTextContent("در مرحله شما");
    expect(screen.getByTestId("pay-request-row")).toHaveTextContent("[مدیر تولید] ← مدیر منابع انسانی ← مالک");
    expect(screen.getByTestId("pay-request-decide")).toBeInTheDocument();
  });
  it.each([
    [PERM10.payPerformanceDecide, "PERFORMANCE_REVIEW"], [PERM10.payHrDecide, "HR_REVIEW"], [PERM10.payManagementDecide, "MANAGEMENT_APPROVAL"],
  ])("%s decides %s and no other stage", async (perm, stage) => {
    const stages = ["PERFORMANCE_REVIEW", "HR_REVIEW", "MANAGEMENT_APPROVAL"];
    await open([PERM10.payRequestRead, PERM10.payRequestDecide, perm], {}, stages.map((s, i) => ({ ...row, id: id(60 + i), stage: s })));
    expect(screen.getAllByTestId("pay-request-decide").map((b) => b.closest("tr")?.getAttribute("data-stage"))).toEqual([stage]);
  });
  const decide = () => {
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    fireEvent.change(screen.getByTestId("decision-note"), { target: { value: "یادداشت" } });
    fireEvent.click(screen.getByTestId("decision-submit"));
  };
  it("OWN_RECORD and the 404 after somebody decided are explained; the 404 reads the list again", async () => {
    let answer = () => problem({ code: "SELF_APPROVAL_FORBIDDEN", message_fa: "مجاز نیست.", request_id: id(9), errors: [{ field: "", code: "OWN_RECORD" }] }, 403);
    const list = await open(PM, { [`/api/v1/hr/pay-change-requests/${id(60)}/decide`]: () => answer() });
    decide();
    expect(await screen.findByTestId("action-next")).toHaveTextContent(/درباره خود شماست.*شخص دیگری با همین نقش/);
    expect(list).toHaveBeenCalledTimes(1);
    answer = () => problem({ code: "NOT_FOUND", message_fa: "پیدا نشد.", request_id: id(9) }, 404);
    fireEvent.click(screen.getByTestId("decision-submit"));
    await waitFor(() => { expect(screen.getByTestId("action-next")).toHaveTextContent("دیگر در مرحله شما نیست"); });
    await waitFor(() => { expect(list).toHaveBeenCalledTimes(2); });
  });
  it("REV-1261 / 1262: the person's name stands in the list, the view and the decision dialog, without any other permission", async () => {
    await open(PM);
    expect(screen.getByTestId("pay-request-row")).toHaveTextContent("فرد ساختگی یک");
    fireEvent.click(screen.getByTestId("pay-request-view"));
    expect(screen.getByTestId("pay-request-dialog")).toHaveTextContent("فرد ساختگی یک");
    fireEvent.keyDown(screen.getByTestId("pay-request-dialog"), { key: "Escape" });
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    expect(screen.getByTestId("decide-person")).toHaveTextContent("فرد ساختگی یک");
    expect(screen.queryByTestId("decide-no-name")).toBeNull();
  });
  it("without a name in the row the workforce list gives it, asked for with resource.workforce.read alone", async () => {
    const people = vi.fn(page([{ member_id: id(1), display_label: "نام از فهرست نیرو", status: "ACTIVE", user_id: null, home_line_id: null, crew_code: null, row_version: 1 }]));
    const nameless = { ...row, member_name: undefined };
    await open([...PM, "resource.workforce.read"], { "/api/v1/resources/workforce": people }, [nameless]);
    await waitFor(() => { expect(screen.getByTestId("pay-request-row")).toHaveTextContent("نام از فهرست نیرو"); });
    expect(people).toHaveBeenCalled();
    expect(screen.getByTestId("kpi-active")).not.toHaveTextContent("برای شما باز نیست");
    expect(asked()).not.toContain("/hr/members"); // the own module's list stays the source
  });
  it("nobody decides on an id alone: without a name the dialog says so and cannot be sent", async () => {
    await open(PM, {}, [{ ...row, member_name: " " }]);
    expect(screen.getByTestId("pay-no-name")).toHaveTextContent("نام در دسترس نیست");
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    expect(screen.getByTestId("decide-no-name")).toHaveTextContent("با شناسه تنها");
    fireEvent.change(screen.getByTestId("decision-note"), { target: { value: "یادداشت" } });
    expect(screen.getByTestId("decision-submit")).toBeDisabled();
  });
  it("REV-1265: the note is not said to be in the audit, and the approver is asked to leave amounts out", async () => {
    await open(PM);
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    const dialog = screen.getByTestId("pay-decision-dialog");
    expect(dialog).toHaveTextContent("در سابقه همین تصمیم می‌ماند");
    expect(dialog).toHaveTextContent("مبلغ یا نام افراد ننویسید");
    expect(dialog).not.toHaveTextContent("ممیزی");
  });
  it("the form of a new request says what the value is", () => {
    stubFetch({});
    render(<Shell perms={[PERM10.payRead, PERM10.payRequestCreate]} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.click(screen.getByTestId("pay-new"));
    expect(screen.getByTestId("pay-new-dialog")).toHaveTextContent("هزینه کامل کارفرما برای یک سال کامل شمسی (ریال)، شامل مزایا، بیمه سهم کارفرما، عیدی و سنوات");
  });
});

describe("10.5b estimate", () => {
  const show = async (e: Estimate): Promise<void> => {
    stubFetch({ "/api/v1/costing/estimates": page([e]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]) });
    render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("component-OVERHEAD");
  };
  it("an overhead line without a rate says «نرخ سربار ثبت نشده», with one it shows the amount", async () => {
    await show(est(1, "10", { completeness: "INCOMPLETE", problem_count: 1, total_amount_rial: null, unit_cost_rial: null, lines: [line("OVERHEAD", null, "RATE_MISSING")] }));
    expect(screen.getByTestId("component-OVERHEAD")).toHaveTextContent(/سربار.*نرخ سربار ثبت نشده.*دقیقه کار × نرخ سربار/);
    expect(screen.getByTestId("why-RATE_MISSING")).toHaveTextContent("سربار");
  });
  it("Finance is told that every amount of this estimate is hidden, without a reason (P10-D16)", async () => {
    await show(est(1, "10"));
    expect(screen.getByTestId("breakdown-restricted")).toHaveTextContent("مبلغ‌های این برآورد برای نقش شما پنهان‌اند");
    expect(document.querySelector(".page")?.textContent).not.toMatch(/دستمزد پنهان|محرمانگی|حقوق/);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent(RESTRICTED);
    for (const k of ["kpi-total", "kpi-unit", "kpi-prices"]) { // REV-1263: not «closed to your role»
      expect(screen.getByTestId(k)).toHaveTextContent("در این برآورد پنهان است");
      expect(screen.getByTestId(k)).not.toHaveTextContent("برای نقش شما بسته است");
    }
  });
  it("COMPLETE: «در نرخ سربار» for the four components, no zero, set-up once per order", async () => {
    const four = ["WAITING", "TOOLING", "PACKAGING", "FIXED_ORDER"] as const;
    await show(est(1, "10", { total_amount_rial: "500", unit_cost_rial: "50", in_overhead_rate: [...four], lines: [line("MATERIAL", "300"), line("SETUP_LABOUR", "100"), line("OVERHEAD", "100")] }));
    expect(screen.getAllByTestId("in-overhead")).toHaveLength(4);
    for (const c of four) {
      expect(screen.getByTestId(`component-${c}`)).toHaveTextContent(IN_OVERHEAD);
      expect(screen.getByTestId(`component-${c}`)).not.toHaveTextContent(/ریال|قاعده/);
    }
    expect(screen.getByTestId("component-SETUP_LABOUR")).toHaveTextContent(/۱۰ ریال.*یک بار در سفارش/);
    expect(screen.getByTestId("component-SETUP_MACHINE")).toHaveTextContent("در این برآورد ردیفی ندارد");
    expect(screen.queryByTestId("why-incomplete")).toBeNull();
  });
  it("an estimate of an older rule does not claim that these costs are in the overhead rate", async () => {
    await show(est(1, "10", { completeness: "INCOMPLETE", problem_count: 1, total_amount_rial: null, unit_cost_rial: null, lines: [line("OVERHEAD", "1"), line("TOOLING", null, "COMPONENT_POLICY_MISSING")] }));
    expect(screen.queryByTestId("in-overhead")).toBeNull();
    expect(screen.getByTestId("component-TOOLING")).toHaveTextContent("قاعده‌ای برای این حالت نیست");
    expect(screen.getByTestId("why-COMPONENT_POLICY_MISSING")).toHaveTextContent(OLD_RULE_WHY); // REV-1270: a new calculation, not BOM or OPC
  });
  it("REV-1270: under the present rule the same reason still names BOM, OPC and prices", () => {
    expect(problemWhy("COMPONENT_POLICY_MISSING")).toBe(PROBLEM_FA.COMPONENT_POLICY_MISSING?.why);
    expect(problemWhy("RATE_MISSING", true)).toBe(PROBLEM_FA.RATE_MISSING?.why);
  });
});

describe("10.5c outdated estimates (P10-D13)", () => {
  const ALL = ["STYLE_REVISION", "BOM", "OPC", "TIME_STANDARD", "RATE", "MATERIAL_PRICE", "UNIT_CONVERSION", "CALCULATION_RULE"];
  const COST = [PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead, PERM10.estimateReview];
  const show = async (e: Estimate, perms: readonly string[] = COST, more: Parameters<typeof stubFetch>[0] = {}) => {
    stubFetch({ "/api/v1/costing/estimates": page([{ ...e, outdated_kinds: undefined }]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]), ...more });
    render(<Shell perms={perms} qc={client()} over={{ rolesFor: () => new Set(["finance_manager"]) }}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("breakdown-table");
  };
  const full = (kinds: string[] | undefined, over: Partial<Estimate> = {}) => est(1, "300", { review_by: "FINANCE", may_review: true, total_amount_rial: "900", unit_cost_rial: "3", lines: [line("MATERIAL", "900")], ...(kinds ? { outdated_kinds: kinds } : {}), ...over });

  it("every kind has a Persian name; «نرخ» is any rate", () => {
    for (const k of ALL) expect(OUTDATED_FA[k], k).toMatch(/[آ-ی]/);
    expect(OUTDATED_FA.RATE).toBe("نرخ");
    expect(JSON.stringify([OUTDATED_FA, NEXT10, REASON10.ESTIMATE_OUTDATED])).not.toMatch(/دستمزد|پنهان|حقوق/);
  });
  it("empty or absent: no warning, the review is open", async () => {
    await show(full([]));
    expect(screen.queryByTestId("outdated")).toBeNull();
    expect(screen.getByTestId("estimate-review")).toBeEnabled();
    expect(screen.getByTestId("kpi-prices")).toHaveTextContent("معتبر");
  });
  it("names what has changed, closes the review with the reason, and does not call the price valid", async () => {
    await show(full(["RATE", "MATERIAL_PRICE", "SOMETHING_NEW"]));
    expect(screen.getByTestId("outdated-kinds")).toHaveTextContent("نرخ، قیمت مواد، ورودی دیگر");
    expect(screen.getByTestId("outdated")).not.toHaveTextContent(/دستمزد|پنهان|[A-Z]{3,}/);
    expect(screen.queryByTestId("estimate-review")).toBeNull();
    expect(screen.getByTestId("estimate-review-disabled")).toBeDisabled();
    expect(screen.getByTestId("estimate-review-disabled")).toHaveAttribute("title", expect.stringMatching(/قدیمی.*نرخ، قیمت مواد/));
    expect(screen.getByTestId("kpi-prices")).toHaveTextContent("قدیمی");
    expect(screen.getByTestId("curve")).not.toHaveTextContent("همه ورودی‌های این برآورد کامل است");
  });
  it("one button: the same basis and quantity with the day of today; an edited form is a normal calculation", async () => {
    const e = full(["RATE"]);
    const bodies: unknown[] = [];
    await show(e, COST, { "/api/v1/costing/estimates": (_u: string, init?: RequestInit) => { if (init?.method === "POST") { bodies.push(JSON.parse(init.body as string)); return problem({ code: "SERVICE_UNAVAILABLE" }, 503); } return json({ items: [e], page: { page_size: 100, next_cursor: null } }); } });
    const button = screen.getByTestId("calc-submit");
    expect(button).toHaveTextContent("محاسبه دوباره با همین مبنا و تعداد");
    fireEvent.change(screen.getByTestId("calc-quantity"), { target: { value: "777" } });
    expect(button).toHaveTextContent(/^محاسبه$/);
    fireEvent.change(screen.getByTestId("calc-quantity"), { target: { value: "300" } });
    fireEvent.click(button);
    fireEvent.click(button);
    await screen.findByTestId("action-error");
    expect(bodies).toEqual([{ style_revision_id: id(901), bom_revision_id: id(902), opc_revision_id: id(903), quantity: "300", as_of: todayTehranIso() }]);
  });
  it("an estimate of a future day is calculated again for that day", async () => {
    await show(full(["RATE"], { as_of: "2099-01-01" }));
    expect(screen.getByTestId("calc-asof")).toHaveValue("1477/10/12");
  });
  it("a role that cannot calculate is told who can", async () => {
    await show(full(["MATERIAL_PRICE"]), [PERM10.estimateRead, PERM10.breakdownRead, PERM10.estimateReview]);
    expect(screen.getByTestId("outdated")).toBeInTheDocument();
    expect(screen.getByTestId("calc-submit")).toBeDisabled();
    expect(screen.getByTestId("calc-why")).toHaveTextContent("کارشناس بهای تمام‌شده");
  });
  it("a replaced estimate is not warned about", async () => {
    await show(full(["RATE"], { status: "SUPERSEDED" }));
    expect(screen.queryByTestId("outdated")).toBeNull();
  });
  it("the refusal names each kind in Persian and the next step; an inactive customer has its own", () => {
    const refusal = (errors: { field: string; code: string }[]) => new ApiError({ kind: "problem", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", fieldErrors: errors });
    const { rerender } = render(<Shell perms={[]} qc={client()}><ActionError10 error={refusal([{ field: "outdated:RATE", code: "ESTIMATE_OUTDATED" }, { field: "outdated:BOM", code: "ESTIMATE_OUTDATED" }])} /></Shell>);
    const items = within(screen.getByTestId("action-error")).getAllByRole("listitem").map((x) => x.textContent);
    expect(items).toEqual([expect.stringMatching(/^نرخ: /), expect.stringMatching(/^نسخه BOM: /)]);
    expect(screen.getByTestId("action-error")).not.toHaveTextContent("outdated:");
    expect(screen.getByTestId("action-next")).toHaveTextContent("برآورد تازه‌ای");
    rerender(<Shell perms={[]} qc={client()}><ActionError10 error={refusal([{ field: "customer_id", code: "MASTER_NOT_ACTIVE" }])} /></Shell>);
    expect(screen.getByTestId("action-next")).toHaveTextContent("مشتری غیرفعال است");
  });
  it("the offer dialog opens the chosen estimate and warns; without costing.estimate.read it asks nothing", async () => {
    const e = full(["TIME_STANDARD"]);
    const QUOTE = [PERM10.quoteRead, PERM10.quoteManage];
    await show(e, [PERM10.estimateRead, ...QUOTE]);
    fireEvent.click(screen.getByTestId("quote-new"));
    expect(await screen.findByTestId("offer-outdated")).toHaveTextContent("زمان استاندارد");
    cleanup();
    const rev = { id: id(51), row_version: 1, quote_id: id(50), revision_no: 1, estimate_id: e.id, unit_price_rial: "5", valid_until: null, status: "DRAFT", created_by: id(77), created_at: "2026-01-01T00:00:00Z" };
    stubFetch({ [`/api/v1/costing/quotes/${id(50)}`]: () => json({ id: id(50), row_version: 1, quote_no: "QT-SYN", customer_id: id(60), revisions: [rev] }, 200, { ETag: '"1"' }), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }) });
    render(<Shell perms={QUOTE} qc={client()}><QuoteDialog quoteId={id(50)} estimates={[]} onClose={() => undefined} /></Shell>);
    fireEvent.click(await screen.findByTestId("quote-review"));
    expect(screen.getByTestId("quote-review-form")).toBeInTheDocument();
    expect(screen.queryByTestId("offer-outdated")).toBeNull();
    const asked = vi.mocked(fetch).mock.calls.map(([u]) => (typeof u === "string" ? u : ""));
    expect(asked.some((u) => u.includes("/costing/quotes/"))).toBe(true);
    expect(asked.some((u) => u.includes("/costing/estimates"))).toBe(false);
  });
});

describe("quote margin (REV-1222)", () => {
  const show = async (margin: Record<string, unknown>): Promise<string | null> => {
    const revision = { id: id(21), row_version: 1, quote_id: id(20), revision_no: 1, estimate_id: id(1), currency: "IRR", unit_price_rial: "100", valid_until: null, status: "DRAFT", created_by: id(5), reviewed_by: null, reviewed_at: null, review_note: null, issued_by: null, issued_at: null, issue_note: null, withdrawn_by: null, withdrawn_at: null, withdraw_reason: null, ...margin };
    stubFetch({ [`/api/v1/costing/quotes/${id(20)}`]: () => json({ id: id(20), row_version: 1, quote_no: "Q-SYN-1", customer_id: id(6), commercial_request_id: null, revisions: [revision] }) });
    const { unmount } = render(<Shell perms={[PERM10.quoteRead]} qc={client()}><QuoteDialog quoteId={id(20)} estimates={[]} onClose={vi.fn()} /></Shell>);
    const text = (await screen.findByTestId("quote-margin")).textContent;
    unmount();
    return text;
  };
  it("basis without an amount is «ناقص»; neither is «دسترسی محدود»; an amount is shown", async () => {
    expect(await show({ margin_basis: "مبنای ساختگی" })).toMatch(/ناقص/);
    expect(await show({})).toBe(RESTRICTED);
    expect(await show({ margin_basis: "مبنای ساختگی", margin_amount_rial: "7" })).toContain("۷ ریال");
  });
});

describe("actions: the same request keeps its key while the outcome is unknown", () => {
  const err = (status: number | null, code: string) => new ApiError({ kind: status === null ? "network" : "problem", status, code });
  function Button({ send, signature }: { send: (key: string) => Promise<unknown>; signature: string }) {
    const a = useAction10();
    return <><button type="button" onClick={() => void a.run(send, [], signature)}>go</button><ActionError10 error={a.error} /></>;
  }
  const click = async (): Promise<void> => {
    fireEvent.click(screen.getByText("go"));
    await act(() => Promise.resolve());
  };
  it("which answers leave the outcome open", () => {
    for (const e of [err(null, "x"), err(503, "x"), err(429, "RATE_LIMITED"), err(403, "MFA_REQUIRED"), err(409, "IDEMPOTENCY_IN_PROGRESS"), new Error("x")]) expect(outcomeUnknown(e)).toBe(true);
    for (const e of [err(409, "CONFLICT"), err(412, "VERSION_CONFLICT"), err(422, "VALIDATION_FAILED"), err(403, "PERMISSION_DENIED")]) expect(outcomeUnknown(e)).toBe(false);
  });
  it("503 and 429 keep the key, 422 and a changed form end it, MFA repeats the same request", async () => {
    const keys: string[] = [];
    const todo: (ApiError | null)[] = [err(503, "X"), err(429, "X"), err(422, "X"), err(503, "X"), null, err(403, "MFA_REQUIRED"), null];
    const send = (key: string) => { keys.push(key); const e = todo[keys.length - 1]; return e ? Promise.reject(e) : Promise.resolve(1); };
    const qc = client();
    const ui = (signature: string) => <Shell perms={[]} qc={qc}><Button send={send} signature={signature} /></Shell>;
    const { rerender } = render(ui("a"));
    for (let i = 0; i < 4; i++) await click();
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).toBe(keys[1]);
    expect(keys[3]).not.toBe(keys[2]);
    rerender(ui("b"));
    await click();
    expect(keys[4]).not.toBe(keys[3]);
    await click();
    expect(keys).toHaveLength(7);
    expect(keys[6]).toBe(keys[5]);
    expect(new Set(keys).size).toBe(4);
  });
  it("a double click is one request", async () => {
    let done: (v: number) => void = () => undefined;
    const send = vi.fn(() => new Promise<number>((ok) => { done = ok; }));
    render(<Shell perms={[]} qc={client()}><Button send={send} signature="a" /></Shell>);
    fireEvent.click(screen.getByText("go"));
    fireEvent.click(screen.getByText("go"));
    expect(send).toHaveBeenCalledTimes(1);
    await act(() => { done(1); return Promise.resolve(); });
  });
  it("REV-1223: only a write promises «the same request, no duplicate»", () => {
    for (const status of [null, 500, 503]) {
      expect(nextStep(status, null)).toContain("تکراری ساخته نمی‌شود");
      for (const kind of ["read", "logged-read"] as const) expect(nextStep(status, null, kind)).not.toMatch(/همان درخواست|تکراری/);
    }
  });
  it("409 / 412 / 422 / 429 / no answer: different next steps", () => {
    const texts = [nextStep(409, "CONFLICT"), nextStep(412, "PRECONDITION"), nextStep(422, "VALIDATION_FAILED"), nextStep(429, "RATE_LIMITED"), nextStep(null, null)];
    for (const t of texts) expect(t).toMatch(/[آ-ی]/);
    expect(new Set(texts).size).toBe(5);
  });
});

describe("pick list of another module", () => {
  const field = (perms: string[], fetchPage = () => Promise.reject(new ApiError({ kind: "problem", status: 403, code: "PERMISSION_DENIED" })), onChange = vi.fn()) => (
    <Shell perms={perms} qc={client()}><RefField label="مشتری" noun="مشتری" testId="ref" value="" onChange={onChange} permission="identity.customer.read" queryKey={["t"]} fetchPage={fetchPage} known={[{ id: id(7), label: "شناخته‌شده" }]} /></Shell>
  );
  it("without the permission: the text names it, a known record or a typed id is possible, no request", () => {
    const load = vi.fn(() => Promise.reject(new Error("never")));
    const onChange = vi.fn();
    render(field([], load, onChange));
    expect(screen.getByTestId("ref-fallback")).toHaveTextContent("identity.customer.read");
    fireEvent.change(screen.getByTestId("ref-known"), { target: { value: id(7) } });
    fireEvent.change(screen.getByTestId("ref-id"), { target: { value: ` ${id(8)} ` } });
    expect(onChange.mock.calls).toEqual([[id(7)], [id(8)]]);
    expect(load).not.toHaveBeenCalled();
  });
  it("a 403 of the list itself leads to the same fallback", async () => {
    render(field(["identity.customer.read"]));
    expect(await screen.findByTestId("ref-fallback")).toBeInTheDocument();
  });
});

describe("pay view", () => {
  const VALUE = "918273645";
  const SHOWN = "۹۱۸٬۲۷۳٬۶۴۵";
  const answer = { member_id: id(1), access_log_id: id(2), records: [{ id: id(3), member_id: id(1), salary_value: VALUE, effective_from: "2020-01-01", effective_to: null, source_request_id: id(4) }] };
  const PATH = `/api/v1/hr/members/${id(1)}/pay/view`;
  const setup = (over?: Partial<AuthState>, handler = () => Promise.resolve(json(answer))) => {
    const qc = client();
    const calls = vi.fn(handler);
    stubFetch({ [PATH]: calls });
    const ui = (o?: Partial<AuthState>) => <Shell perms={[PERM10.payRead]} qc={qc} {...(o ? { over: o } : {})}><PayBox memberId={id(1)} memberLabel={null} /></Shell>;
    const r = render(ui(over));
    return { qc, calls, ...r, again: (o: Partial<AuthState>) => { r.rerender(ui(o)); } };
  };
  const ask = (): void => {
    if (screen.queryByTestId("pay-open")) fireEvent.click(screen.getByTestId("pay-open"));
    fireEvent.change(screen.getByTestId("pay-purpose"), { target: { value: "هدف ساختگی" } });
    fireEvent.click(screen.getByTestId("pay-show"));
  };
  const nowhere = (qc: QueryClient): void => {
    const kept = JSON.stringify([document.body.innerHTML, document.title, location.href, Object.entries(localStorage), Object.entries(sessionStorage), history.state, qc.getQueryCache().getAll().map((q) => [q.queryKey, q.state.data]), qc.getMutationCache().getAll().map((m) => m.state)]);
    expect(kept).not.toContain(VALUE);
    expect(kept).not.toContain(SHOWN);
  };

  it("without the permission: only «دسترسی محدود», no button and no request", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<Shell perms={[PERM10.skillRead]} qc={client()}><PayBox memberId={id(1)} memberLabel={null} /></Shell>);
    expect(screen.getByTestId("pay-restricted")).toHaveTextContent(/^دسترسی محدود$/);
    expect(screen.queryByRole("button")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });
  it("needs a purpose, is not prefetched, is in no cache or store, and says that it is logged", async () => {
    const { qc, calls } = setup();
    expect(calls).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("pay-open"));
    expect(screen.getByTestId("pay-ask")).toHaveTextContent("ثبت می‌شود");
    expect(screen.getByTestId("pay-show")).toBeDisabled();
    ask();
    fireEvent.click(screen.getByTestId("pay-show")); // a second click is not a second logged view
    expect(await screen.findByTestId("pay-value")).toHaveTextContent(`${SHOWN} ریال`);
    expect(calls).toHaveBeenCalledTimes(1);
    expect(qc.getQueryCache().getAll()).toHaveLength(0);
    expect(qc.getMutationCache().getAll()).toHaveLength(0);
    fireEvent.click(screen.getByTestId("pay-hide"));
    nowhere(qc);
  });
  const leaving: [string, () => void][] = [
    ["route change", () => window.dispatchEvent(new HashChangeEvent("hashchange"))],
    ["page hide", () => window.dispatchEvent(new Event("pagehide"))],
    ["print", () => window.dispatchEvent(new Event("beforeprint"))],
    ["session lost", () => window.dispatchEvent(new CustomEvent(AUTH_LOST_EVENT, { detail: "x" }))],
    ["hidden tab or locked screen", () => { const v = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden"); document.dispatchEvent(new Event("visibilitychange")); v.mockRestore(); }],
  ];
  it.each(leaving)("is gone after: %s", async (_name, leave) => {
    const { qc } = setup();
    ask();
    await screen.findByTestId("pay-value");
    act(leave);
    expect(screen.queryByTestId("pay-values")).toBeNull();
    act(() => { window.dispatchEvent(new Event("focus")); });
    expect(screen.queryByTestId("pay-values")).toBeNull();
    nowhere(qc);
  });
  it("is gone when the session is not ready any more and after unmount", async () => {
    const { qc, again, unmount } = setup();
    ask();
    await screen.findByTestId("pay-value");
    again({ status: "anonymous" satisfies AuthStatus });
    nowhere(qc);
    unmount();
    nowhere(qc);
  });
  it("disappears by itself after the short time", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { qc } = setup();
    ask();
    await screen.findByTestId("pay-value");
    await act(async () => { await Promise.resolve(); }); // the countdown is registered in an effect: flush it before moving the clock
    act(() => { vi.advanceTimersByTime(PAY_VISIBLE_MS - 2000); });
    expect(screen.getByTestId("pay-value")).toBeInTheDocument();
    act(() => { vi.advanceTimersByTime(3000); });
    expect(screen.queryByTestId("pay-values")).toBeNull();
    expect(screen.getByTestId("pay-hidden")).toHaveTextContent("ثانیه");
    nowhere(qc);
  });
  it("a window without focus shows nothing; coming back needs no second logged view; the time goes on", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { qc, calls } = setup();
    ask();
    await screen.findByTestId("pay-value");
    await act(async () => { await Promise.resolve(); }); // the countdown is registered in an effect: flush it before moving the clock
    act(() => { window.dispatchEvent(new Event("blur")); });
    nowhere(qc);
    expect(screen.getByTestId("pay-away")).toBeInTheDocument();
    act(() => { window.dispatchEvent(new Event("focus")); });
    expect(screen.getByTestId("pay-value")).toBeInTheDocument();
    act(() => { window.dispatchEvent(new Event("blur")); });
    act(() => { vi.advanceTimersByTime(PAY_VISIBLE_MS + 1000); });
    act(() => { window.dispatchEvent(new Event("focus")); });
    expect(screen.queryByTestId("pay-values")).toBeNull();
    expect(calls).toHaveBeenCalledTimes(1);
  });
  it("the blur of a native MFA dialog while the view is asked for does not lose it or ask twice", async () => {
    let n = 0;
    const step = vi.fn(() => { window.dispatchEvent(new Event("blur")); window.dispatchEvent(new Event("focus")); return Promise.resolve(); });
    const { calls } = setup({ requireStepUp: step }, () => Promise.resolve(++n === 1 ? problem({ code: "MFA_REQUIRED", message_fa: "کد لازم است.", request_id: id(9) }, 403) : json(answer)));
    ask();
    expect(await screen.findByTestId("pay-value")).toHaveTextContent(SHOWN);
    expect(step).toHaveBeenCalledTimes(1);
    expect(calls).toHaveBeenCalledTimes(2); // the refused call logs no view
  });
  it("an answer that arrives after a route change is thrown away", async () => {
    let done: (r: Response) => void = () => undefined;
    const { qc } = setup(undefined, () => new Promise<Response>((ok) => { done = ok; }));
    ask();
    act(() => { window.dispatchEvent(new HashChangeEvent("hashchange")); });
    await act(async () => { done(json(answer)); await new Promise((ok) => setTimeout(ok, 20)); });
    expect(screen.queryByTestId("pay-values")).toBeNull();
    nowhere(qc);
  });
  it("REV-1223: 503: a repeat may be one more logged view, and the text says so", async () => {
    const { calls } = setup(undefined, () => Promise.resolve(problem({ code: "INTERNAL", message_fa: "خطای سرور.", request_id: id(9) }, 503)));
    ask();
    expect(await screen.findByText(/یک مشاهده دیگر هم با نام شما ثبت شود/)).toBeInTheDocument();
    expect(screen.queryByText(/همان درخواست/)).toBeNull();
    expect(calls).toHaveBeenCalledTimes(1);
  });
  it("an unusable answer: the error text and the console carry no value", async () => {
    const log = [vi.spyOn(console, "error"), vi.spyOn(console, "warn"), vi.spyOn(console, "log")];
    const { qc } = setup(undefined, () => Promise.resolve(json({ ...answer, records: [{ salary_value: Number(VALUE) }] })));
    ask();
    await waitFor(() => { expect(screen.getByTestId("action-error")).toBeInTheDocument(); });
    nowhere(qc);
    expect(JSON.stringify(log.map((l) => l.mock.calls))).not.toContain(VALUE);
  });
});

describe("pages 35, 37, 38 without data or permission", () => {
  it("page 35: no metric -> no figure; a card without a source is UNAVAILABLE", async () => {
    stubFetch({ "/api/v1/analytics/metrics": page([]) });
    render(<Shell perms={[PERM10.metricRead]} qc={client()}><ManagementReportPage /></Shell>);
    expect(await screen.findByText("هنوز شاخصی تعریف نشده است.")).toBeInTheDocument();
    expect(screen.getByTestId("kpi-sales")).toHaveTextContent("UNAVAILABLE");
    for (const k of ["kpi-serials", "kpi-output", "kpi-commitments", "kpi-sales"]) expect(screen.getByTestId(k).textContent).not.toMatch(/[0-9۰-۹]/);
  });
  it("REV-1227: STALE says that a source was already stale when the value was calculated", async () => {
    const metric = { id: id(1), metric_id: id(2), metric_code: "syn_metric", revision_no: 1, name_fa: "شاخص ساختگی", formula_key: "syn", formula_text: "ساختگی", unit: "عدد", required_sources: ["syn_source"], allowed_dimensions: [], owner_unit: "ساختگی", status: "PUBLISHED", row_version: 1, proposed_by: id(3), decided_by: null, decided_at: null, published_at: null };
    const value = { snapshot_id: id(4), metric_code: "syn_metric", metric_revision_no: 1, state: "STALE", period_from: "2026-01-01", period_to: "2026-01-01", computed_at: "2026-01-02T08:00:00Z", coverage_known: 1, coverage_total: 1, source_watermarks: [{ source: "syn_source", as_of: "2026-01-01T07:00:00Z", stale: true }], points: [{ dimension_values: [], value: null }], lineage_count: 0 };
    stubFetch({ "/api/v1/analytics/metrics": page([metric]), "/api/v1/analytics/query": () => json({ items: [value] }) });
    render(<Shell perms={[PERM10.metricRead]} qc={client()}><ManagementReportPage /></Shell>);
    const box = await screen.findByTestId("metric-value");
    expect(box).toHaveTextContent("هنگام محاسبه کهنه بوده است");
    expect(box).not.toHaveTextContent("پس از محاسبه");
  });
  it("page 35: a failed list is an error, never an empty dictionary", async () => {
    stubFetch({ "/api/v1/analytics/metrics": () => problem({ code: "INTERNAL", message_fa: "خطا", request_id: id(9) }, 500) });
    render(<Shell perms={[PERM10.metricRead]} qc={client()}><ManagementReportPage /></Shell>);
    expect(await screen.findByTestId("state-error")).toBeInTheDocument();
    expect(screen.queryByText("هنوز شاخصی تعریف نشده است.")).toBeNull();
    expect(screen.getByTestId("report-state")).toHaveTextContent("دریافت نشد");
  });
  it("page 37: PHASE_07 in every section, no figure, no request", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<Shell perms={[PERM10.skillRead]} qc={client()}><PerformancePage /></Shell>);
    expect(screen.getAllByTestId("later-note")).toHaveLength(4);
    for (const k of screen.getAllByTestId("kpi-later")) expect(k).toHaveTextContent("—");
    expect(fetch).not.toHaveBeenCalled();
  });
  it("page 38: the request list is not read by itself; a pay-only role sees no skill and reads none", async () => {
    const list = vi.fn(page([]));
    const skills = vi.fn(page([]));
    stubFetch({ "/api/v1/hr/pay-change-requests": list, "/api/v1/hr/skill-assessments": skills, "/api/v1/hr/certificates": page([]), "/api/v1/hr/training-records": page([]) });
    const { unmount } = render(<Shell perms={[PERM10.skillRead, PERM10.payRequestRead]} qc={client()}><HrSkillsPage /></Shell>);
    expect(await screen.findByText(/هنوز سطح مهارتی ثبت نشده است/)).toBeInTheDocument();
    expect(list).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("pay-list-load"));
    await waitFor(() => { expect(list).toHaveBeenCalledTimes(1); });
    unmount();
    skills.mockClear();
    render(<Shell perms={[PERM10.payRead]} qc={client()}><HrSkillsPage /></Shell>);
    expect(screen.getByTestId("skills-restricted")).toBeInTheDocument();
    expect(screen.getByTestId("pay-requests-restricted")).toHaveTextContent(RESTRICTED);
    expect(skills).not.toHaveBeenCalled();
  });
});

describe("menu and periods", () => {
  it("the four entries follow the PHASE_10 permissions", () => {
    const open = (perm: string) => NAV.filter((n) => [34, 35, 37, 38].includes(n.page ?? 0) && (n.anyOf ?? []).includes(perm)).map((n) => n.page);
    expect(open(PERM10.priceRead)).toEqual([34]);
    expect(open(PERM10.metricRead)).toEqual([35]);
    expect(open(PERM10.skillRead)).toEqual([37, 38]);
    expect(open(PERM10.payRead)).toEqual([38]);
  });
  it("day, week from Saturday, Jalali month", () => {
    expect(periodOf("day", "2026-12-23")).toEqual({ from: "2026-12-23", to: "2026-12-23" });
    expect(periodOf("week", "2026-12-23")).toEqual({ from: "2026-12-19", to: "2026-12-25" });
    expect(periodOf("month", "2026-12-23")).toEqual({ from: "2026-12-22", to: "2027-01-20" });
  });
});

describe("10.5d names for HR and the cost officer (P10-D14)", () => {
  const skill = (n: number, g: number) => ({ skill_validity_id: id(n), resource_class_id: id(g) });
  const people = [
    { id: id(1), member_name: "ی فرد ساختگی", active: true, skills: [skill(21, 40)] },
    { id: id(2), member_name: "الف فرد ساختگی", active: false, skills: [skill(22, 41)] },
  ];
  const groups = [{ id: id(40), code: "SYN_A", name_fa: "گروه دوخت ساختگی", active: true }, { id: id(41), code: "SYN_B", name_fa: "گروه برش ساختگی", active: false }];
  const cert = { id: id(70), row_version: 1, member_id: id(1), resource_class_id: id(40), title: "گواهی", issued_on: "2026-01-01", valid_until: null, status: "VALID" };
  const HR = [PERM10.skillRead, PERM10.skillManage, PERM10.labourRun, PERM10.payRead, PERM10.payRequestCreate];
  const hr = (over: Parameters<typeof stubFetch>[0] = {}, perms = HR): void => {
    stubFetch({
      "/api/v1/hr/skill-assessments": page([{ id: id(80), row_version: 1, member_id: id(1), skill_validity_id: id(21), level: 3, assessed_on: "2026-01-01", review_due: null, status: "APPROVED", proposed_by: id(5), decided_by: null, decided_at: null, schedulable: true }]),
      "/api/v1/hr/certificates": page([cert]), "/api/v1/hr/training-records": page([]), "/api/v1/hr/members": page(people), "/api/v1/hr/skill-groups": page(groups), ...over,
    });
    render(<Shell perms={perms} qc={client()}><HrSkillsPage /></Shell>);
  };
  const options = (testId: string): (string | null)[] => within(screen.getByTestId(testId)).getAllByRole("option").map((o) => o.textContent);
  it("page 38 shows names from /hr/members and /hr/skill-groups and never asks the closed lists", async () => {
    hr();
    await waitFor(() => { expect(screen.getByTestId("skill-row")).toHaveTextContent(/گروه دوخت ساختگی.*ی فرد ساختگی/); });
    expect(screen.getByTestId("cert-row")).toHaveTextContent(/ی فرد ساختگی.*گروه دوخت ساختگی/);
    expect(screen.getByTestId("kpi-active")).toHaveTextContent("۱"); // one of the two is active
    expect(screen.queryByTestId("members-closed")).toBeNull();
    expect(asked()).not.toMatch(/resources\/workforce|resource-classes|costing/);
  });
  it("people and skill groups are chosen by name, sorted, an inactive one marked; a machine group still by its id", async () => {
    hr();
    fireEvent.click(await screen.findByTestId("cert-new"));
    await waitFor(() => { expect(options("cert-member")).toEqual(["— انتخاب —", "الف فرد ساختگی (غیرفعال)", "ی فرد ساختگی"]); });
    await waitFor(() => { expect(options("cert-class")).toEqual(["— انتخاب —", "گروه برش ساختگی · SYN_B (غیرفعال)", "گروه دوخت ساختگی · SYN_A"]); });
    fireEvent.change(screen.getByTestId("cert-class"), { target: { value: id(40) } });
    fireEvent.click(screen.getByTestId("cert-class-swap"));
    expect(screen.getByTestId("cert-class-id")).toHaveValue(""); // the other kind of group starts empty
    expect(screen.getByTestId("cert-class-fallback")).toHaveTextContent("گروه ماشین");
    fireEvent.click(screen.getByTestId("cert-class-swap"));
    expect(await screen.findByTestId("cert-class")).toHaveValue("");
  });
  it("the skill of a proposal is chosen by person and group", async () => {
    hr();
    await waitFor(() => { expect(screen.getByTestId("skill-row")).toHaveTextContent("گروه دوخت ساختگی"); });
    fireEvent.click(screen.getByTestId("skill-new"));
    expect(options("skill-known").slice(1)).toEqual(["الف فرد ساختگی (غیرفعال) — گروه برش ساختگی", "ی فرد ساختگی — گروه دوخت ساختگی"]);
    fireEvent.change(screen.getByTestId("skill-known"), { target: { value: id(22) } });
    expect(screen.getByTestId("skill-id")).toHaveValue(id(22));
  });
  it("the run and the pay request have the pickers too; the machine switch is only at the certificate", async () => {
    hr();
    await waitFor(() => { expect(options("run-class")).toHaveLength(3); });
    expect(screen.queryByTestId("run-class-swap")).toBeNull();
    fireEvent.click(screen.getByTestId("pay-new"));
    await waitFor(() => { expect(options("pay-new-member")).toHaveLength(3); });
  });
  it("a closed names list (403) leaves short ids and the typed id", async () => {
    const no = () => problem({ code: "PERMISSION_DENIED", message_fa: "مجاز نیست.", request_id: id(9) }, 403);
    hr({ "/api/v1/hr/members": no, "/api/v1/hr/skill-groups": no });
    expect(await screen.findByTestId("members-closed")).toHaveTextContent("شناسه کوتاه");
    expect(await screen.findByTestId("run-class-id")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("training-new"));
    expect(await screen.findByTestId("training-member-id")).toBeInTheDocument();
  });
  it("the cost officer names the group of a labour card from /costing/skill-groups; a machine card stays by id", async () => {
    stubFetch({ "/api/v1/costing/rate-cards": page([]), "/api/v1/costing/skill-groups": page(groups) });
    render(<Shell perms={[PERM10.rateRead, PERM10.ratePropose]} qc={client()}><RatesPage cardId={null} /></Shell>);
    fireEvent.click(await screen.findByTestId("card-new"));
    expect(screen.getByTestId("card-class-fallback")).toHaveTextContent("engineering.opc.read");
    fireEvent.change(screen.getByTestId("card-kind"), { target: { value: "LABOUR" } });
    await waitFor(() => { expect(options("card-class")).toHaveLength(3); });
    expect(asked()).not.toMatch(/resource-classes|\/hr\//);
  });
  it("each source is bound to its own permission", () => {
    expect([HR_MEMBERS, ...SKILL_GROUPS].map((x) => x.permission)).toEqual([PERM10.skillRead, PERM10.skillRead, PERM10.ratePropose]);
  });
});

describe("10.5e toman for reading (P10-D2)", () => {
  it("the decimal point moves by text: big amounts, decimals, less than one toman, negative; never rounded", () => {
    for (const [rialText, toman] of [
      ["9007199254740993.0001", "900719925474099.30001"], ["999999999999999999", "99999999999999999.9"], ["1200", "120.0"], ["12", "1.2"], ["7", "0.7"], ["0", "0.0"], ["0.0001", "0.00001"], ["-15", "-1.5"], ["-7.25", "-0.725"],
    ] as const) expect(tomanOf(rialText)).toBe(toman);
    expect(tomanOf("1e5")).toBeNull();
    expect(moneyText("9007199254740993.0001", "IRT")).toBe("۹۰۰٬۷۱۹٬۹۲۵٬۴۷۴٬۰۹۹٫۳۰۰۰۱ تومان");
    expect(moneyText("-1250", "IRT")).toBe("−۱۲۵ تومان");
    expect(moneyText("-1250", "IRR")).toBe("−۱٬۲۵۰ ریال");
    expect(moneyText("not a number", "IRT")).toBe("not a number ریال"); // unknown text is never passed off as toman
    expect(bothUnits("210000")).toBe("۲۱۰٬۰۰۰ ریال (۲۱٬۰۰۰ تومان)");
  });
  const revision = (status: string) => ({ id: id(21), row_version: 1, quote_id: id(20), revision_no: 1, estimate_id: id(1), currency: "IRR", unit_price_rial: "1000", margin_basis: "مبنا", margin_amount_rial: "-15", valid_until: null, status, created_by: id(5), reviewed_by: null, reviewed_at: null, review_note: null, issued_by: null, issued_at: null, issue_note: null, withdrawn_by: null, withdrawn_at: null, withdraw_reason: null });
  const quote = (status: string) => ({ id: id(20), row_version: 1, quote_no: "Q-SYN-1", customer_id: id(6), commercial_request_id: null, revisions: [revision(status)] });
  const open = async (status = "DRAFT") => {
    const e = est(1, "10", { total_amount_rial: "925", unit_cost_rial: "92.5", lines: [line("MATERIAL", "920"), line("LABOUR", "5")] });
    const post = vi.fn(() => json(quote("DRAFT"), 201));
    stubFetch({
      "/api/v1/costing/estimates": page([e]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }),
      "/api/v1/costing/quotes": (_u: string, init?: RequestInit) => (init?.method === "POST" ? post() : page([quote(status)])()),
    });
    // reads the page and may not calculate: the choice is for everybody
    render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead, PERM10.quoteRead, PERM10.quoteManage]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("quote-row");
    await screen.findByTestId("component-MATERIAL");
    return post;
  };
  it("one choice on page 34 changes every amount and its unit, asks the server for nothing and is remembered", async () => {
    await open();
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۹۲۵ ریال");
    const before = vi.mocked(fetch).mock.calls.length;
    fireEvent.change(screen.getByTestId("calc-currency"), { target: { value: "IRT" } });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۹۲٫۵ تومان");
    expect(screen.getByTestId("kpi-unit")).toHaveTextContent("۹٫۲۵ تومان");
    expect(screen.getByTestId("component-MATERIAL")).toHaveTextContent("۹٫۲ تومان");
    expect(screen.getByTestId("component-LABOUR")).toHaveTextContent("≈ ۰٫۱ تومان"); // 0.5 rial per unit was rounded to a rial, and still says so
    expect(screen.getByTestId("breakdown-table")).toHaveTextContent("تومان / واحد");
    expect(screen.getByTestId("curve-bar")).toHaveTextContent("۹٫۲۵ تومان");
    expect(screen.getByTestId("quote-row")).toHaveTextContent("قیمت: ۱۰۰ تومان"); // a draft follows the choice
    for (const t of ["kpi-total", "breakdown-table", "versions-table"]) expect(screen.getByTestId(t)).not.toHaveTextContent("ریال");
    expect(vi.mocked(fetch).mock.calls).toHaveLength(before);
    expect(localStorage.getItem(CURRENCY_KEY)).toBe("IRT");
  });
  it.each([["DRAFT", "۱۰۰ تومان", "−۱٫۵ تومان"], ["ISSUED", "۱٬۰۰۰ ریال", "−۱۵ ریال"], ["WITHDRAWN", "۱٬۰۰۰ ریال", "−۱۵ ریال"]])("an offer that is %s shows %s and a negative margin of %s", async (status, price, margin) => {
    setCurrency("IRT");
    stubFetch({ [`/api/v1/costing/quotes/${id(20)}`]: () => json(quote(status)) });
    render(<Shell perms={[PERM10.quoteRead]} qc={client()}><QuoteDialog quoteId={id(20)} estimates={[]} onClose={vi.fn()} /></Shell>);
    expect(await screen.findByTestId("quote-price")).toHaveTextContent(price);
    expect(screen.getByTestId("quote-margin")).toHaveTextContent(margin);
  });
  it("the whole row of an issued offer stays in rial", async () => {
    setCurrency("IRT");
    await open("ISSUED");
    expect(screen.getByTestId("quote-row")).toHaveTextContent(/۹۲٫۵ ریال.*قیمت: ۱٬۰۰۰ ریال/);
    expect(screen.getByTestId("quote-row")).not.toHaveTextContent("تومان");
  });
  it("entry is in rial under either choice, with the toman reading beside it; the typed rial is sent", async () => {
    setCurrency("IRT");
    const sent: unknown[] = [];
    stubFetch({
      "/api/v1/costing/rate-cards": page([{ id: id(30), row_version: 1, code: "SYN-M", name_fa: "کارت ساختگی", kind: "MACHINE", resource_class_id: id(40), rate_unit: "PER_MACHINE_MINUTE", overhead_driver: null }]),
      [`/api/v1/costing/rate-cards/${id(30)}/revisions`]: (_u: string, init?: RequestInit) => { if (init?.method === "POST") sent.push(JSON.parse(typeof init.body === "string" ? init.body : "null")); return page([])(); },
    });
    render(<Shell perms={[PERM10.rateRead, PERM10.ratePropose]} qc={client()}><RatesPage cardId={null} /></Shell>);
    expect(await screen.findByTestId("rate-card")).toHaveTextContent("تومان / ماشین-دقیقه");
    expect(screen.getByTestId("rates-currency")).toHaveValue("IRT"); // the same choice as on page 34
    fireEvent.click(screen.getByTestId("rate-propose"));
    const dialog = screen.getByTestId("rate-dialog");
    expect(dialog).toHaveTextContent("نرخ (ریال / ماشین-دقیقه)");
    expect(dialog).toHaveTextContent("تومان وارد نکنید");
    fireEvent.change(screen.getByTestId("rate-amount"), { target: { value: "61005" } });
    expect(dialog).toHaveTextContent("۶۱٬۰۰۵ ریال (۶٬۱۰۰٫۵ تومان)");
    fireEvent.change(screen.getByTestId("rate-reason"), { target: { value: "دلیل ساختگی" } });
    fireEvent.click(screen.getByTestId("rate-submit"));
    await waitFor(() => { expect(sent).toHaveLength(1); });
    expect(sent[0]).toMatchObject({ amount_rial: "61005" });
    expect(JSON.stringify(sent[0])).not.toMatch(/IRT|toman|6100\.5/);
  });
  it("a change in another tab is followed; an unknown stored value is rial", async () => {
    await open();
    localStorage.setItem(CURRENCY_KEY, "IRT");
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: CURRENCY_KEY })); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("تومان");
    localStorage.setItem(CURRENCY_KEY, "XXX");
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: CURRENCY_KEY })); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("ریال");
  });
  it("page 35 follows the choice only for a metric in rial; any other unit stays as defined", async () => {
    setCurrency("IRT");
    const metric = (unit: string) => ({ id: id(1), metric_id: id(2), metric_code: "syn_metric", revision_no: 1, name_fa: "شاخص ساختگی", formula_key: "syn", formula_text: "ساختگی", unit, required_sources: ["syn_source"], allowed_dimensions: [], owner_unit: "ساختگی", status: "PUBLISHED", row_version: 1, proposed_by: id(3), decided_by: null, decided_at: null, published_at: null });
    const value = { snapshot_id: id(4), metric_code: "syn_metric", metric_revision_no: 1, state: "STALE", period_from: "2026-01-01", period_to: "2026-01-01", computed_at: "2026-01-02T08:00:00Z", coverage_known: 1, coverage_total: 1, source_watermarks: [{ source: "syn_source", as_of: "2026-01-01T07:00:00Z", stale: true }], points: [{ dimension_values: [], value: "1234" }], lineage_count: 0 };
    for (const [unit, text] of [["ریال", "۱۲۳٫۴ تومان"], ["عدد", "۱٬۲۳۴ عدد"]] as const) {
      stubFetch({ "/api/v1/analytics/metrics": page([metric(unit)]), "/api/v1/analytics/query": () => json({ items: [value] }) });
      render(<Shell perms={[PERM10.metricRead]} qc={client()}><ManagementReportPage /></Shell>);
      expect(await screen.findByTestId("metric-value")).toHaveTextContent(text);
      cleanup();
    }
  });
  it("pay stays in rial", async () => {
    setCurrency("IRT");
    stubFetch({});
    render(<Shell perms={[PERM10.payRead, PERM10.payRequestCreate]} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.click(await screen.findByTestId("pay-new"));
    expect(screen.getByTestId("pay-new-dialog")).toHaveTextContent("مبلغ پیشنهادی (ریال)");
    expect(screen.getByTestId("pay-new-dialog")).not.toHaveTextContent("تومان");
  });
});

describe("10.5g who reviews an estimate (P10-D16)", () => {
  const OWNER = [PERM10.estimateRead, PERM10.estimateReview, PERM10.breakdownRead, PERM10.marginRead, PERM10.payRead];
  const FIN = [PERM10.estimateRead, PERM10.estimateReview, PERM10.breakdownRead, PERM10.marginRead, PERM10.quoteRead];
  const amounts: Partial<Estimate> = { total_amount_rial: "500", unit_cost_rial: "50", lines: [line("MATERIAL", "500")] };
  /** `fresh` is the server's MFA window: without it the answers have no amounts. */
  const show = async (role: string, perms: readonly string[], over: Partial<Estimate>, opt: { fresh?: boolean; step?: () => Promise<void>; review?: () => Response; n?: number } = {}) => {
    cleanup();
    const mfa = { fresh: opt.fresh ?? true };
    const e = est(opt.n ?? 1, "10", { outdated_kinds: [], ...over });
    const now = (): Estimate => (mfa.fresh || e.review_by !== "OWNER" ? { ...e, ...amounts } : e);
    const sent = vi.fn();
    stubFetch({
      "/api/v1/auth/session": () => json(session(Date.now())),
      "/api/v1/costing/estimates": () => json({ items: [now()], page: { page_size: 100, next_cursor: null } }),
      [`/api/v1/costing/estimates/${e.id}`]: () => json(now(), 200, { ETag: '"1"' }),
      [`/api/v1/costing/estimates/${e.id}/review`]: () => { sent(); return opt.review?.() ?? json({ ...now(), status: "REVIEWED" }); },
      "/api/v1/costing/quotes": page([]),
    });
    const step = vi.fn(opt.step ?? (() => { mfa.fresh = true; return Promise.resolve(); }));
    const qc = client();
    const ui = render(<Shell perms={perms} qc={qc} over={{ rolesFor: () => new Set([role]), requireStepUp: step }}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("component-OVERHEAD");
    return { sent, step, qc, ui, mfa };
  };
  const text = (): string => document.querySelector(".page")?.textContent ?? "";
  const note = (): void => { fireEvent.change(screen.getByTestId("estimate-review-dialog-text"), { target: { value: "یادداشت ساختگی" } }); };

  it("says who reviews, to every reader, and never a reason", async () => {
    await show("cost_officer", [PERM10.estimateRead], { review_by: "OWNER" }, { fresh: false });
    expect(screen.getByTestId("review-by")).toHaveTextContent("بازبینی این برآورد با مالک است.");
    expect(text()).not.toMatch(/دستمزد پنهان|حقوق|محرمانگی|یک نفر/);
    await show("cost_officer", [PERM10.estimateRead], { review_by: "FINANCE" });
    expect(screen.getByTestId("review-by")).toHaveTextContent("بازبینی این برآورد با مدیر مالی است.");
    await show("cost_officer", [PERM10.estimateRead], { review_by: "OWNER", status: "REVIEWED" });
    expect(screen.queryByTestId("review-by")).toBeNull();
  });
  it("offers the review only to the role that reviews this one", async () => {
    const offered = async (role: string, perms: readonly string[], by: Estimate["review_by"], may = false): Promise<string | null> => {
      await show(role, perms, by ? { review_by: by, may_review: may } : {});
      return screen.queryByTestId("estimate-review") ? null : (screen.queryByTestId("estimate-review-disabled")?.getAttribute("title") ?? "nothing");
    };
    expect(await offered("finance_manager", FIN, "FINANCE", true)).toBeNull();
    expect(await offered("finance_manager", FIN, "OWNER")).toBe("بازبینی این برآورد با مالک است.");
    expect(await offered("owner_admin", OWNER, "OWNER", true)).toBeNull();
    expect(await offered("owner_admin", OWNER, "FINANCE")).toBe("بازبینی این برآورد با مدیر مالی است.");
    expect(await offered("cost_officer", [PERM10.estimateRead], "FINANCE")).toMatch(/مدیر مالی/);
    // the right role, but may_review is false and nothing on the page says why: by the contract he made it
    expect(await offered("finance_manager", FIN, "FINANCE")).toMatch(/^سازنده برآورد/);
    // without costing.margin.read nobody is told who reviews: neither button nor line
    expect(await offered("commercial_officer", [PERM10.estimateRead], undefined)).toBe("nothing");
    expect(screen.queryByTestId("review-by")).toBeNull();
  });
  it("owner without a fresh MFA: no review; the code is asked for and the estimate is read again", async () => {
    const { step } = await show("owner_admin", OWNER, { review_by: "OWNER", may_review: true }, { fresh: false });
    expect(screen.queryByTestId("estimate-review")).toBeNull();
    expect(screen.getByTestId("breakdown-restricted")).toHaveTextContent(/کد تازه MFA.*ثبت می‌شود/);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("با کد تازه MFA دیده می‌شود");
    fireEvent.click(screen.getByTestId("amounts-show"));
    await screen.findByTestId("estimate-review");
    expect(step).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    expect(screen.queryByTestId("amounts-show")).toBeNull();
  });
  it("amounts that stay absent after the code leave the review closed and say so", async () => {
    await show("owner_admin", OWNER, { review_by: "OWNER" }, { fresh: false, step: () => Promise.resolve() });
    fireEvent.click(screen.getByTestId("amounts-show"));
    expect(await screen.findByTestId("action-error")).toHaveTextContent("بدون کد تازه MFA نشان داده نمی‌شوند");
    expect(screen.queryByTestId("estimate-review")).toBeNull();
    expect(screen.getByTestId("amounts-show")).toBeEnabled();
  });
  it("the owner reviews with the total in the dialog; when the amounts leave the page nothing can be sent", async () => {
    const { sent, qc, mfa } = await show("owner_admin", OWNER, { review_by: "OWNER", may_review: true });
    fireEvent.click(screen.getByTestId("estimate-review"));
    expect(screen.getByTestId("review-total")).toHaveTextContent("۵۰۰ ریال");
    note();
    expect(screen.getByTestId("estimate-review-dialog-submit")).toBeEnabled();
    mfa.fresh = false;
    act(() => { closeAmounts(qc); });
    const unseen = await screen.findByTestId("review-unseen");
    expect(screen.getByTestId("estimate-review-dialog-submit")).toBeDisabled();
    fireEvent.click(screen.getByTestId("estimate-review-dialog-submit"));
    expect(sent).not.toHaveBeenCalled();
    fireEvent.click(within(unseen).getByTestId("amounts-show"));
    await screen.findByTestId("review-total");
    fireEvent.click(screen.getByTestId("estimate-review-dialog-submit"));
    await waitFor(() => { expect(screen.queryByTestId("estimate-review-dialog")).toBeNull(); });
    expect(sent).toHaveBeenCalledTimes(1);
  });
  it.each([["ESTIMATE_REVIEW_BY_OWNER", /با مالک است/, /از مالک بخواهید/], ["ESTIMATE_REVIEW_BY_FINANCE", /با مدیر مالی است/, /از مدیر مالی بخواهید/]])("the refusal %s has its text and next step, without a reason", (code, reason, next) => {
    const { container } = render(<ActionError10 error={new ApiError({ kind: "problem", status: 403, code: "ACCESS_DENIED", messageFa: "دسترسی ندارید.", fieldErrors: [{ field: "id", code }] })} />);
    expect(container).toHaveTextContent(reason);
    expect(container).toHaveTextContent(next);
    expect(container).not.toHaveTextContent(/دستمزد|حقوق|محرمانگی|نرخ/);
  });
  it("the owner alone: no offers, rates, prices or labour runs, neither shown nor asked for", async () => {
    await show("owner_admin", OWNER, { review_by: "OWNER" });
    for (const k of ["versions-filter", "quote-new", "quote-new-disabled"]) expect(screen.queryByTestId(k), k).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(asked()).not.toMatch(/quotes|rate-cards|material-prices|labour-rate|estimate-bases/);
  });
});

describe("10.5h how long hidden amounts stay (REV-1496 to REV-1500)", () => {
  const COST = [PERM10.estimateRead, PERM10.estimateReview, PERM10.breakdownRead, PERM10.marginRead, PERM10.payRead];
  const MIN = 60_000;
  const asks = vi.fn();
  beforeEach(() => { asks.mockClear(); });
  const amounts: Partial<Estimate> = { total_amount_rial: "500", unit_cost_rial: "50", lines: [line("MATERIAL", "500")] };
  const revision = (n: number, estimate: number, margin: string) => ({ id: id(n), row_version: 1, quote_id: id(300), revision_no: n - 300, estimate_id: id(estimate), unit_price_rial: "77", valid_until: null, status: "DRAFT", created_by: id(5), issued_by: null, issued_at: null, margin_amount_rial: margin, margin_basis: "مبنای ساختگی" });
  /** Everything fresh for `age` ms less than the window; the server stops at the same moment as the page should. */
  const show = async (roles: string[], perms: readonly string[], age: number, more: Parameters<typeof stubFetch>[0] = {}, over: Partial<AuthState> = {}) => {
    cleanup();
    const mfa = { at: Date.now() - age };
    const fresh = () => Date.now() < mfa.at + MFA_WINDOW_MS;
    const e = est(1, "10", { outdated_kinds: [], review_by: "OWNER", may_review: roles.includes("owner_admin") });
    const other = est(2, "20", { status: "REVIEWED", review_by: "FINANCE", may_review: false, total_amount_rial: "900", unit_cost_rial: "45", lines: [] });
    const now = (): Estimate => (fresh() ? { ...e, ...amounts } : e);
    const quote = () => ({ id: id(300), row_version: 1, quote_no: "QU-SYN-1", customer_id: id(8), revisions: [fresh() ? revision(301, 1, "2727") : { ...revision(301, 1, ""), margin_amount_rial: undefined, margin_basis: undefined }, revision(302, 2, "3232")] });
    const reads = vi.fn();
    stubFetch({
      "/api/v1/auth/session": () => json(session(mfa.at)),
      "/api/v1/costing/estimates": () => json({ items: [now(), other], page: { page_size: 100, next_cursor: null } }),
      [`/api/v1/costing/estimates/${e.id}`]: () => { reads(); return json(now(), 200, { ETag: '"1"' }); },
      "/api/v1/costing/quotes": () => json({ items: [quote()], page: { page_size: 100, next_cursor: null } }),
      [`/api/v1/costing/quotes/${id(300)}`]: () => json(quote()), "/api/v1/identity/customers": page([]), ...more,
    });
    const step = vi.fn(() => { mfa.at = Date.now(); return Promise.resolve(); });
    const qc = client();
    const ui = render(<Shell perms={perms} qc={qc} over={{ rolesFor: () => new Set(roles), requireStepUp: step, ...over }}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("component-OVERHEAD");
    const kept = (): string => JSON.stringify(qc.getQueryCache().getAll().map((q) => q.state.data ?? null));
    return { qc, ui, kept, mfa, reads, step, now, e };
  };
  const gone = (kept: () => string): void => {
    expect(screen.getByTestId("kpi-total")).toHaveTextContent(RESTRICTED);
    expect(document.body.textContent).not.toMatch(/۵۰۰ ریال|۵۰ ریال/);
    expect(kept()).not.toMatch(/"500"|"50"|"2727"/);
  };
  const hide = (): void => {
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    fireEvent(document, new Event("visibilitychange"));
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    fireEvent(document, new Event("visibilitychange"));
  };

  it("REV-1496: an MFA that was 14 minutes old ends the amounts after one minute, not fifteen", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { kept } = await show(["owner_admin"], COST, 14 * MIN);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(50_000); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(11_000); });
    await waitFor(() => { gone(kept); });
    expect(screen.getByTestId("amounts-show")).toBeEnabled();
  });
  it("REV-1496: an answer on its way when the time ends does not bring them back", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { qc, kept, now, e } = await show(["owner_admin"], COST, 14 * MIN);
    const late = json(now(), 200, { ETag: '"1"' });
    let arrive: (r: Response) => void = () => undefined;
    const before = vi.mocked(fetch).getMockImplementation();
    vi.mocked(fetch).mockImplementation((u, i) => (typeof u === "string" && u.endsWith(e.id) ? new Promise((r) => { arrive = r; }) : (before?.(u, i) ?? Promise.reject(new Error("no stub")))));
    void qc.invalidateQueries({ queryKey: ["p10", "estimates", "one"] });
    act(() => { vi.advanceTimersByTime(61_000); });
    await waitFor(() => { gone(kept); });
    await act(async () => { arrive(late); await Promise.resolve(); });
    act(() => { vi.advanceTimersByTime(1000); });
    await waitFor(() => { expect(qc.isFetching()).toBe(0); });
    gone(kept);
  });
  it.each([3, 20])("REV-1551: a computer %i minutes ahead: shown to the end of the server's window, then the button asks for the code and they come back", async (ahead) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    // the page lives `ahead` minutes later than the server, whose times the answers carry
    const mfa = { at: Date.now() - (ahead + 10) * MIN };
    const fresh = () => Date.now() - ahead * MIN < mfa.at + MFA_WINDOW_MS;
    const e = est(1, "10", { outdated_kinds: [], review_by: "OWNER", may_review: true });
    const now = (): Estimate => (fresh() ? { ...e, ...amounts } : e);
    const { kept, step } = await show(["owner_admin"], COST, 0, {
      "/api/v1/auth/session": () => json(session(mfa.at, MFA_WINDOW_MS, ahead * MIN)),
      "/api/v1/costing/estimates": () => json({ items: [now()], page: { page_size: 100, next_cursor: null } }),
      [`/api/v1/costing/estimates/${e.id}`]: () => json(now(), 200, { ETag: '"1"' }),
    }, { requireStepUp: () => { mfa.at = Date.now() - ahead * MIN; asks(); return Promise.resolve(); } });
    expect(step).not.toHaveBeenCalled();
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(4 * MIN); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(MIN + 1000); });
    await waitFor(() => { gone(kept); });
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال"); });
    expect(asks).toHaveBeenCalledTimes(1);
    expect(document.body).not.toHaveTextContent("با ترک، قفل یا چاپ");
    expect(screen.getByTestId("estimate-review")).toBeEnabled();
  });
  it("REV-1552: null is not fresh, also when amounts come with it: not shown; the button asks for the code, no false text", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const e = { ...est(1, "10", { outdated_kinds: [], review_by: "OWNER", may_review: true }), ...amounts };
    const { mfa, step } = await show(["owner_admin"], COST, 20 * MIN, { [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }) });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent(RESTRICTED);
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال"); });
    expect(step).toHaveBeenCalledTimes(1);
    expect(Date.now() - mfa.at).toBeLessThan(MIN);
  });
  it.each([[5, 4, 2], [60, 40, 21]])("REV-1552: a window of %i minutes is followed: an MFA %i minutes old ends the amounts after the rest of it, not at 15", async (window, age, wait) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const e = { ...est(1, "10", { outdated_kinds: [], review_by: "OWNER", may_review: true }), ...amounts };
    const at = Date.now() - age * MIN;
    const { kept } = await show(["owner_admin"], COST, 0, {
      "/api/v1/auth/session": () => json(session(at, window * MIN)),
      "/api/v1/costing/estimates": () => json({ items: [e], page: { page_size: 100, next_cursor: null } }), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }),
    });
    act(() => { vi.advanceTimersByTime((wait - 1) * MIN - 10_000); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(20_000); });
    await waitFor(() => { gone(kept); });
  });
  it("REV-1641: the window gets shorter while amounts are open: they close at the earlier end; a late answer to an older question changes nothing", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const e = { ...est(1, "10", { outdated_kinds: [], review_by: "OWNER", may_review: true }), ...amounts };
    const at = Date.now();
    let window = 60;
    let slow: (() => void) | null = null;
    let hold = false;
    const { qc, kept } = await show(["owner_admin"], COST, 0, {
      "/api/v1/auth/session": () => {
        const answer = json(session(at, window * MIN));
        if (!hold) return answer;
        hold = false;
        return new Promise<Response>((r) => { slow = () => { r(answer); }; });
      },
      "/api/v1/costing/estimates": page([]), "/api/v1/costing/quotes": page([]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }),
    });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    const again = () => qc.invalidateQueries({ queryKey: ["p10", "estimates", "one"] });
    hold = true; // asked with the long window, answered last
    void again();
    await waitFor(() => { expect(slow).not.toBeNull(); });
    window = 5;
    await act(async () => { await again(); });
    await act(async () => { slow?.(); await Promise.resolve(); });
    act(() => { vi.advanceTimersByTime(4 * MIN); });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    act(() => { vi.advanceTimersByTime(MIN + 1000); });
    await waitFor(() => { gone(kept); });
  });
  it("REV-1643: the dialog of the code names no number of minutes", () => {
    render(<StepUpDialog onDone={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByTestId("step-up-dialog")).toHaveTextContent("تأیید دومرحله‌ای تازه نیاز دارد");
    expect(screen.getByTestId("step-up-dialog")).not.toHaveTextContent(/دقیقه|[0-9۰-۹]/);
  });
  it("REV-1552: a session answer without the field is not read as fresh", async () => {
    const older = { ...session(Date.now()), mfa_fresh_until: undefined };
    const { kept } = await show(["owner_admin"], COST, 0, { "/api/v1/auth/session": () => json(older) });
    gone(kept);
  });
  it("REV-1551: a session that cannot be read has its own text, asks for no code, and the button works once it can", async () => {
    let down = true;
    const at = Date.now();
    const { kept, step } = await show(["owner_admin"], COST, 0, { "/api/v1/auth/session": () => (down ? problem({ code: "SERVICE_UNAVAILABLE", message_fa: "x", request_id: id(9) }, 503) : json(session(at))) });
    gone(kept);
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(document.body).toHaveTextContent("زمان آخرین کد شما از سرور خوانده نشد"); });
    expect(document.body).not.toHaveTextContent("با ترک، قفل یا چاپ");
    gone(kept);
    down = false;
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال"); });
    expect(step).not.toHaveBeenCalled();
  });
  it("a session that cannot be read shows nothing: not known is not fresh", async () => {
    const { kept } = await show(["owner_admin"], COST, 0, { "/api/v1/auth/session": () => problem({ code: "SERVICE_UNAVAILABLE", message_fa: "x", request_id: id(9) }, 503) });
    gone(kept);
  });
  it("REV-1497: finance manager and HR manager in one person: the same end, no review for him, and he can ask again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { kept, step } = await show(["finance_manager", "hr_manager"], COST, 14 * MIN);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    expect(screen.getByTestId("estimate-review-disabled")).toHaveAttribute("title", "بازبینی این برآورد با مالک است.");
    act(() => { vi.advanceTimersByTime(61_000); });
    await waitFor(() => { gone(kept); });
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال"); });
    expect(step).toHaveBeenCalledTimes(1);
  });
  it("REV-1497: owner with a commercial role: the margin of an offer on it goes too, an ordinary margin stays; nothing is kept after leaving", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { kept, ui, step } = await show(["owner_admin", "commercial_manager"], [...COST, PERM10.quoteRead], 14 * MIN);
    await waitFor(() => { expect(kept()).toMatch(/"2727"/); });
    fireEvent.click(screen.getAllByTestId("quote-open")[0] as HTMLElement);
    await waitFor(() => { expect(screen.getAllByTestId("quote-margin").map((x) => x.textContent).sort()).toEqual(["۲٬۷۲۷ ریال", "۳٬۲۳۲ ریال"]); });
    act(() => { vi.advanceTimersByTime(61_000); });
    await waitFor(() => { gone(kept); });
    expect(screen.getAllByTestId("quote-margin").map((x) => x.textContent).sort()).toEqual([RESTRICTED, "۳٬۲۳۲ ریال"].sort());
    expect(kept()).toMatch(/"3232"/);
    fireEvent.click(within(screen.getByTestId("quote-hidden")).getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.queryByTestId("quote-hidden")).toBeNull(); });
    expect(step).toHaveBeenCalledTimes(1);
    ui.unmount();
    act(() => { vi.advanceTimersByTime(1000); });
    expect(kept()).not.toMatch(/"500"|"2727"/);
  });
  it.each([["the tab is hidden", hide], ["the page is printed", () => fireEvent(window, new Event("beforeprint"))], ["the session ends", () => fireEvent(window, new Event(AUTH_LOST_EVENT))]])("REV-1499: gone at once when %s; a click brings them back without a new code", async (_n, leave) => {
    const { kept, step, reads } = await show(["owner_admin"], COST, 0);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    const n = reads.mock.calls.length;
    leave();
    gone(kept);
    fireEvent(window, new Event("focus"));
    await act(async () => { await Promise.resolve(); });
    expect(reads).toHaveBeenCalledTimes(n); // coming back is no logged read
    gone(kept);
    fireEvent.click(screen.getByTestId("amounts-show"));
    await waitFor(() => { expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال"); });
    expect(step).not.toHaveBeenCalled();
  });
  it("another estimate of the same page is no leaving", async () => {
    await show(["owner_admin"], COST, 0);
    fireEvent(window, new Event("hashchange"));
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
  });
  it("10.3k: 401 on the owner's review asks for the code and sends the same request with the same key, with the amounts on the page again", async () => {
    const keys: string[] = [];
    const held: boolean[] = [];
    let kept = (): string => "";
    let first = true;
    const at = `/api/v1/costing/estimates/${id(1)}/review`;
    const x = await show(["owner_admin"], COST, 0, {
      [at]: (_u: string, init?: RequestInit) => {
        keys.push(new Headers(init?.headers).get("Idempotency-Key") ?? "");
        held.push(/"500"/.test(kept()));
        if (first) { first = false; return problem({ code: "MFA_REQUIRED", message_fa: "کد لازم است.", request_id: id(9) }, 401); }
        return json({ ...est(1, "10", { status: "REVIEWED" }) });
      },
    }, { requireStepUp: () => { hide(); return Promise.resolve(); } }); // the code comes from an app on the same phone
    kept = x.kept;
    fireEvent.click(await screen.findByTestId("estimate-review"));
    fireEvent.change(screen.getByTestId("estimate-review-dialog-text"), { target: { value: "یادداشت ساختگی" } });
    fireEvent.click(screen.getByTestId("estimate-review-dialog-submit"));
    await waitFor(() => { expect(screen.queryByTestId("estimate-review-dialog")).toBeNull(); });
    expect(held).toEqual([true, true]);
    expect(keys).toHaveLength(2);
    expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/);
    expect(keys[1]).toBe(keys[0]);
    expect(x.reads.mock.calls.length).toBeGreaterThan(1);
  });
});

describe("10.5h no pay change of an inactive person (P10-D12)", () => {
  it("the refusal says so and what is still possible", () => {
    render(<ActionError10 error={new ApiError({ kind: "problem", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", messageFa: "ممکن نیست.", fieldErrors: [{ field: "member_id", code: "PAY_MEMBER_INACTIVE" }] })} />);
    expect(document.body).toHaveTextContent("این فرد دیگر فعال نیست");
    expect(screen.getByTestId("action-next")).toHaveTextContent(/چیزی ثبت نشد.*رد درخواست.*پس‌گرفتن پیش‌نویس/);
  });
  it("after the refusal the same form is a new request: another key", async () => {
    const keys: string[] = [];
    function Probe() {
      const a = useAction10();
      return <button type="button" onClick={() => void a.run((k) => { keys.push(k); return Promise.reject(new ApiError({ kind: "problem", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", messageFa: "x", fieldErrors: [{ field: "member_id", code: "PAY_MEMBER_INACTIVE" }] })); }, [], "same")}>{a.pending ? "…" : "send"}</button>;
    }
    render(<Shell perms={[]} qc={client()}><Probe /></Shell>);
    fireEvent.click(screen.getByRole("button"));
    await screen.findByText("send");
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => { expect(keys).toHaveLength(2); });
    expect(keys[1]).not.toBe(keys[0]);
  });
});

describe("review of 10.5d (REV-1372 to REV-1374)", () => {
  const show = async (perms: string[], over: Partial<Estimate> = {}): Promise<void> => {
    cleanup();
    const e = est(1, "10", over);
    stubFetch({ "/api/v1/costing/estimates": page([e, est(2, "20", { status: "REVIEWED" })]), [`/api/v1/costing/estimates/${e.id}`]: () => json({ ...e, outdated_kinds: over.outdated_kinds ?? [] }, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]) });
    render(<Shell perms={[PERM10.estimateRead, ...perms]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("component-OVERHEAD");
  };
  it("REV-1372: with totals but no breakdown a hidden estimate gives no reason: neither the role, nor a rate, nor pay", async () => {
    await show([PERM10.marginRead]);
    for (const k of ["kpi-total", "kpi-unit"]) {
      expect(screen.getByTestId(k)).toHaveTextContent("در این برآورد نشان داده نمی‌شود");
      expect(screen.getByTestId(k)).not.toHaveTextContent(/نقش شما|پنهان|دستمزد|نرخ|حقوق|محرمانگی/);
    }
    expect(document.querySelector(".page")?.textContent).not.toMatch(/دستمزد پنهان|محرمانگی|حقوق/);
    expect(screen.getByTestId("kpi-prices")).toHaveTextContent("برای نقش شما بسته است"); // the lines are closed to this role, always
    await show([PERM10.marginRead], { total_amount_rial: "500", unit_cost_rial: "50" });
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("۵۰۰ ریال");
    await show([]);
    expect(screen.getByTestId("kpi-total")).toHaveTextContent("برای نقش شما بسته است");
  });
  it("REV-1374: the opened estimate is marked «قدیمی» in the list; the page says that only certain cases have the mark", async () => {
    await show([PERM10.breakdownRead, PERM10.marginRead], { status: "REVIEWED", total_amount_rial: "500", unit_cost_rial: "50", lines: [line("MATERIAL", "500")], outdated_kinds: ["BOM"] });
    expect(screen.getByTestId("versions-old-note")).toHaveTextContent(/فقط برای موارد قطعی.*بازکردن/);
    expect(screen.getAllByTestId("estimate-old")).toHaveLength(1);
    expect(screen.getAllByTestId("estimate-row")[0]).toContainElement(screen.getByTestId("estimate-old"));
    await show([PERM10.breakdownRead, PERM10.marginRead], { status: "REVIEWED", total_amount_rial: "500", unit_cost_rial: "50", lines: [line("MATERIAL", "500")] });
    expect(screen.queryByTestId("estimate-old")).toBeNull();
  });

  const OFF = "(غیرفعال)";
  const gone = { id: id(2), member_name: "فرد رفته", active: false, skills: [{ skill_validity_id: id(22), resource_class_id: id(40) }] };
  const here = { id: id(1), member_name: "فرد مانده", active: true, skills: [] };
  const request = (n: number, member: number, name: string) => ({ id: id(n), row_version: 1, request_no: `PR-${String(n)}`, member_id: id(member), stage: "HR_REVIEW", effective_from: "2099-01-01", member_name: name });
  const HR: string[] = [PERM10.skillRead, PERM10.skillManage, PERM10.payRead, PERM10.payRequestRead, PERM10.payRequestCreate, PERM10.payRequestDecide, PERM10.payHrDecide];
  const hr = async (requests: unknown[], perms = HR, people: Parameters<typeof stubFetch>[0] = { "/api/v1/hr/members": page([gone, here]) }): Promise<void> => {
    stubFetch({
      "/api/v1/hr/skill-assessments": page([{ id: id(80), row_version: 1, member_id: id(2), skill_validity_id: id(22), level: 3, assessed_on: "2026-01-01", review_due: null, status: "APPROVED", proposed_by: id(5), decided_by: null, decided_at: null, schedulable: true }]),
      "/api/v1/hr/certificates": page([{ id: id(70), row_version: 1, member_id: id(2), resource_class_id: id(40), title: "گواهی", issued_on: "2026-01-01", valid_until: null, status: "VALID" }]),
      "/api/v1/hr/training-records": page([{ id: id(71), row_version: 1, member_id: id(2), title: "آموزش", started_on: "2026-01-01", ended_on: null, result: "IN_PROGRESS" }]),
      "/api/v1/hr/skill-groups": page([{ id: id(40), code: "SYN_A", name_fa: "گروه ساختگی", active: true }]), "/api/v1/hr/pay-change-requests": page(requests), ...people,
    });
    render(<Shell perms={perms} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.click(screen.getByTestId("pay-list-load"));
    await screen.findAllByTestId("pay-request-row");
  };
  it("REV-1373: the mark stands in the filter, every list, the skill proposal and the pay box, and not at an active person", async () => {
    await hr([request(62, 2, "فرد رفته"), request(61, 1, "فرد مانده")]);
    await waitFor(() => { expect(screen.getByTestId("skill-row")).toHaveTextContent(`فرد رفته ${OFF}`); });
    for (const t of ["cert-row", "training-row"]) expect(screen.getByTestId(t)).toHaveTextContent(`فرد رفته ${OFF}`);
    const marked = within(screen.getByTestId("member-select")).getAllByRole("option").map((o) => o.textContent);
    expect(marked).toContain(`فرد رفته ${OFF}`);
    expect(marked).toContain("فرد مانده");
    expect(screen.getAllByTestId("pay-person").map((x) => x.textContent)).toEqual([`فرد رفته ${OFF}`, "فرد مانده"]);
    fireEvent.click(screen.getByTestId("skill-new"));
    expect(within(screen.getByTestId("skill-known")).getAllByRole("option")[1]).toHaveTextContent(`فرد رفته ${OFF} — گروه ساختگی`);
    fireEvent.keyDown(screen.getByTestId("skill-dialog"), { key: "Escape" });
    fireEvent.change(screen.getByTestId("member-select"), { target: { value: id(2) } });
    fireEvent.click(screen.getByTestId("pay-open"));
    expect(screen.getByTestId("pay-ask")).toHaveTextContent(`فرد رفته ${OFF}`);
  });
  it("REV-1373: the view and the decision of a pay request name an inactive person as such; approving is refused, rejecting is not (P10-D12)", async () => {
    await hr([request(62, 2, "فرد رفته"), request(61, 1, "فرد مانده")]);
    await waitFor(() => { expect(screen.getAllByTestId("pay-person")[0]).toHaveTextContent(OFF); });
    const [first, second] = screen.getAllByTestId("pay-request-decide") as [HTMLElement, HTMLElement];
    fireEvent.click(first);
    expect(screen.getByTestId("decide-person")).toHaveTextContent(`فرد رفته ${OFF}`);
    expect(screen.getByTestId("decide-inactive")).toHaveTextContent("تأیید پذیرفته نمی‌شود، رد درخواست ممکن است");
    fireEvent.keyDown(screen.getByTestId("pay-decision-dialog"), { key: "Escape" });
    fireEvent.click(second);
    expect(screen.getByTestId("decide-person")).not.toHaveTextContent(OFF);
    expect(screen.queryByTestId("decide-inactive")).toBeNull();
    expect(screen.queryByTestId("decide-activity-unknown")).toBeNull();
    fireEvent.keyDown(screen.getByTestId("pay-decision-dialog"), { key: "Escape" });
    fireEvent.click(screen.getAllByTestId("pay-request-view")[0] as HTMLElement);
    expect(screen.getByTestId("pay-request-dialog")).toHaveTextContent(`فرد رفته ${OFF}`);
  });
  it("REV-1373: an approver with the workforce list gets the mark from there; without any list the dialog says that it is unknown", async () => {
    const PM: string[] = [PERM10.payRequestRead, PERM10.payRequestDecide, PERM10.payHrDecide];
    await hr([request(60, 2, "فرد رفته")], [...PM, "resource.workforce.read"], { "/api/v1/resources/workforce": page([{ member_id: id(2), display_label: "فرد رفته", status: "INACTIVE", user_id: null, home_line_id: null, crew_code: null, row_version: 1 }]) });
    await waitFor(() => { expect(screen.getByTestId("pay-person")).toHaveTextContent(`فرد رفته ${OFF}`); });
    cleanup();
    await hr([request(60, 2, "فرد رفته")], PM, {});
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    expect(screen.getByTestId("decide-activity-unknown")).toBeInTheDocument();
    expect(screen.getByTestId("decision-submit")).toBeDisabled(); // only because the note is empty: not a new block
    fireEvent.change(screen.getByTestId("decision-note"), { target: { value: "یادداشت" } });
    expect(screen.getByTestId("decision-submit")).toBeEnabled();
  });
});

describe("10.5f the basis by name and the mark in lists (P10-D15, REV-1371, REV-1374)", () => {
  const COST = [PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead];
  const names = (bom: number, more = {}) => ({ product_type_name_fa: "گروه ساختگی", category_name_fa: "دسته ساختگی", product_no: "9001", product_name_fa: "محصول ساختگی", style_no: "0001", style_name_fa: "استایل ساختگی", style_revision_no: 1, bom_no: `BM-SYN-${String(bom)}`, bom_revision_no: bom, opc_no: "OP-SYN", opc_revision_no: 1, ...more });
  const present = { id: id(901), bom_revision_id: id(912), opc_revision_id: id(903), names: names(2) };
  const BASES = "/api/v1/costing/estimate-bases";
  const old = (kinds: string[], over: Partial<Estimate> = {}) => est(1, "300", { total_amount_rial: "900", unit_cost_rial: "3", lines: [line("MATERIAL", "900")], outdated_kinds: kinds, basis: names(1), ...over });
  const refused = () => problem({ code: "PERMISSION_DENIED", message_fa: "مجاز نیست.", request_id: id(9) }, 403);
  const show = async (e: Estimate, bases: (url: string) => Response, perms: readonly string[] = COST, others: Estimate[] = [], qc = client()) => {
    const bodies: unknown[] = [];
    stubFetch({
      "/api/v1/costing/estimates": (_u, init) => {
        if (init?.method === "POST") { bodies.push(JSON.parse(init.body as string)); return problem({ code: "SERVICE_UNAVAILABLE" }, 503); }
        return json({ items: [{ ...e, outdated_kinds: undefined, basis: undefined, known_outdated: true }, ...others], page: { page_size: 100, next_cursor: null } });
      },
      [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]), [BASES]: bases,
    });
    render(<Shell perms={perms} qc={qc}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("component-OVERHEAD");
    return bodies;
  };
  const baseCalls = () => vi.mocked(fetch).mock.calls.map(([u]) => new URL(u as string, "http://x")).filter((u) => u.pathname === BASES);

  it.each(["STYLE_REVISION", "BOM", "OPC"])("%s replaced: the present basis of the same style is found, named and calculated on, once", async (kind) => {
    const bodies = await show(old([kind, "RATE"]), page([present]));
    expect(await screen.findByTestId("present-basis")).toHaveTextContent(/BM-SYN-2.*نسخه ۲.*OP-SYN.*نسخه ۱/);
    expect(baseCalls().map((u) => u.searchParams.get("style_of_revision_id"))).toEqual([id(901)]);
    const button = screen.getByTestId("calc-submit");
    expect(button).toHaveTextContent("محاسبه دوباره با مبنای جاری");
    fireEvent.click(button);
    fireEvent.click(button);
    await screen.findByTestId("action-error");
    expect(bodies).toEqual([{ style_revision_id: id(901), bom_revision_id: id(912), opc_revision_id: id(903), quantity: "300", as_of: todayTehranIso() }]);
  });
  it("no present basis: says that the style has none now, and nothing can be sent", async () => {
    await show(old(["BOM"]), page([]));
    await waitFor(() => { expect(screen.getByTestId("calc-why")).toHaveTextContent("این استایل اکنون مبنای تأییدشده‌ای ندارد"); });
    expect(screen.getByTestId("calc-submit")).toBeDisabled();
  });
  it("a failed question is not «no basis»: it can be asked again", async () => {
    let n = 0;
    await show(old(["OPC"]), () => (++n === 1 ? refused() : page([present])()));
    const retry = await screen.findByTestId("present-retry");
    expect(screen.getByTestId("calc-why")).toHaveTextContent("خوانده نشد");
    expect(screen.getByTestId("calc-why")).not.toHaveTextContent("ندارد");
    expect(screen.getByTestId("calc-submit")).toBeDisabled();
    fireEvent.click(retry);
    expect(await screen.findByTestId("present-basis")).toBeInTheDocument();
    expect(screen.getByTestId("calc-submit")).toBeEnabled();
  });
  it("not asked for while the basis is current, nor by a role that cannot calculate", async () => {
    await show(old(["RATE"]), page([present]));
    expect(screen.getByTestId("calc-submit")).toHaveTextContent("با همین مبنا و تعداد");
    expect(baseCalls()).toEqual([]);
    cleanup();
    const bare = old(["BOM"]);
    delete bare.basis;
    await show(bare, page([present]), [PERM10.estimateRead, PERM10.breakdownRead]);
    expect(baseCalls()).toEqual([]);
    expect(screen.getByTestId("calc-why")).toHaveTextContent("کارشناس بهای تمام‌شده");
    expect(screen.queryByTestId("basis-names")).toBeNull();
    expect(screen.getByTestId("calc-basis")).toHaveTextContent("BOM 0000 + OPC 0000");
  });
  it("the basis is shown by name where the answer has it", async () => {
    await show(old([]), page([]));
    expect(screen.getByTestId("calc-basis")).toHaveTextContent(/استایل ساختگی \(نسخه ۱\) · .*BOM BM-SYN-1.* نسخه ۱/);
    expect(screen.getByTestId("basis-names")).toHaveTextContent("استایل ساختگی");
  });
  it("one picker with search: the server searches, more pages can be asked for, only a visible row can be used", async () => {
    const second = { ...present, id: id(921), bom_revision_id: id(922), opc_revision_id: id(923), names: names(3, { style_name_fa: "استایل دوم" }) };
    const answer = (url: string) => {
      const u = new URL(url, "http://x").searchParams;
      const q = u.get("q");
      const [items, next] = q ? [q === "دوم" ? [second] : [], null] : u.get("cursor") ? [[second], null] : [[present], "c2"];
      return json({ items, page: { page_size: 25, next_cursor: next } });
    };
    const bodies = await show(old([]), answer, [...COST, "engineering.bom.read", "engineering.opc.read"]);
    fireEvent.change(screen.getByTestId("calc-basis"), { target: { value: "other" } });
    expect(await screen.findAllByTestId("basis-row")).toHaveLength(1);
    fireEvent.click(screen.getByTestId("basis-more"));
    await waitFor(() => { expect(screen.getAllByTestId("basis-row")).toHaveLength(2); });
    fireEvent.click(screen.getAllByRole("radio")[0] as HTMLElement);
    expect(screen.getByTestId("basis-use")).toBeEnabled();
    fireEvent.change(screen.getByTestId("basis-q"), { target: { value: " دوم " } });
    await waitFor(() => { expect(screen.getByTestId("basis-row")).toHaveTextContent("استایل دوم"); });
    expect(screen.getByTestId("basis-use")).toBeDisabled(); // the chosen row is not in sight any more
    fireEvent.change(screen.getByTestId("basis-q"), { target: { value: "هیچ" } });
    await waitFor(() => { expect(screen.getByTestId("basis-status")).toHaveTextContent("موردی پیدا نشد"); });
    fireEvent.change(screen.getByTestId("basis-q"), { target: { value: "دوم" } });
    fireEvent.click(within(await screen.findByTestId("basis-row")).getByRole("radio"));
    fireEvent.click(screen.getByTestId("basis-use"));
    expect(screen.queryByTestId("basis-dialog")).toBeNull();
    fireEvent.click(screen.getByTestId("calc-submit"));
    await screen.findByTestId("action-error");
    expect(bodies).toEqual([expect.objectContaining({ style_revision_id: id(921), bom_revision_id: id(922), opc_revision_id: id(923) })]);
    expect(asked()).not.toContain("/engineering/");
  });
  const openPicker = () => { fireEvent.change(screen.getByTestId("calc-basis"), { target: { value: "other" } }); };
  const firstRadio = () => within(screen.getAllByTestId("basis-row")[0] as HTMLElement).getByRole("radio");
  it("REV-1416: Enter in the search box searches at once and never uses the row chosen before; nothing can be used while another word is typed", async () => {
    await show(old([]), page([present]));
    openPicker();
    await screen.findByTestId("basis-row");
    fireEvent.click(firstRadio());
    expect(screen.getByTestId("basis-use")).toBeEnabled();
    const box = screen.getByTestId("basis-q");
    expect(fireEvent.keyDown(box, { key: "Enter" })).toBe(false); // the browser does not submit the form
    fireEvent.change(box, { target: { value: "دیگر" } });
    expect(screen.getByTestId("basis-use")).toBeDisabled();
    fireEvent.submit(box.closest("form") as HTMLFormElement); // also not in another way
    expect(screen.getByTestId("basis-dialog")).toBeInTheDocument();
    expect(fireEvent.keyDown(box, { key: "Enter" })).toBe(false);
    expect(baseCalls().map((u) => u.searchParams.get("q"))).toEqual([null, "دیگر"]); // without the wait of the typing
    await waitFor(() => { expect(screen.getByTestId("basis-use")).toBeEnabled(); }); // the same row, found again by the new word
  });
  it("REV-1417: opened again, a failed or slow answer shows no row of the opening before; the error has a retry", async () => {
    const down = () => problem({ code: "SERVICE_UNAVAILABLE", message_fa: "سامانه در دسترس نیست.", request_id: id(9) }, 503);
    let answer: () => Response | Promise<Response> = page([present]);
    await show(old([]), () => answer() as Response);
    openPicker();
    await screen.findByTestId("basis-row");
    fireEvent.keyDown(screen.getByTestId("basis-dialog"), { key: "Escape" });
    await waitFor(() => { expect(screen.queryByTestId("basis-dialog")).toBeNull(); });
    await act(() => new Promise((r) => setTimeout(r, 5))); // a person needs longer to open it again
    let late: (r: Response) => void = () => undefined;
    answer = () => new Promise<Response>((r) => { late = r; });
    openPicker();
    await waitFor(() => { expect(baseCalls()).toHaveLength(2); });
    expect(screen.queryByTestId("basis-row")).toBeNull();
    expect(screen.getByTestId("basis-status")).toHaveTextContent("در حال دریافت");
    act(() => { late(down()); });
    expect(await screen.findByTestId("basis-error")).toBeInTheDocument();
    expect(screen.queryByTestId("basis-row")).toBeNull();
    expect(screen.getByTestId("basis-use")).toBeDisabled();
    answer = page([present]);
    fireEvent.click(screen.getByTestId("basis-retry"));
    expect(await screen.findByTestId("basis-row")).toBeInTheDocument();
    expect(screen.queryByTestId("basis-error")).toBeNull();
  });
  it("REV-1417: a repeated question that fails or waits closes the rows on the screen; a failed next page leaves the good ones", async () => {
    let answer: (url: string) => Response | Promise<Response> = () => json({ items: [present], page: { page_size: 25, next_cursor: "c2" } });
    const qc = client();
    await show(old([]), (u) => answer(u) as Response, COST, [], qc);
    openPicker();
    await screen.findByTestId("basis-row");
    fireEvent.click(firstRadio());
    const good = answer;
    answer = refused;
    fireEvent.click(screen.getByTestId("basis-more"));
    expect(await screen.findByTestId("basis-error")).toBeInTheDocument();
    expect(screen.getByTestId("basis-use")).toBeEnabled();
    act(() => { void qc.invalidateQueries({ queryKey: ["p10", "estimates", "bases"] }); }); // as after a return to the window
    await waitFor(() => { expect(screen.getByTestId("basis-status")).toHaveTextContent("این فهرست تازه نیست"); });
    expect(screen.getByTestId("basis-row")).toBeInTheDocument();
    expect(screen.getByTestId("basis-error")).toBeInTheDocument();
    expect(screen.getByTestId("basis-use")).toBeDisabled();
    let late: (r: Response) => void = () => undefined;
    answer = () => new Promise<Response>((r) => { late = r; });
    fireEvent.click(screen.getByTestId("basis-retry"));
    await waitFor(() => { expect(screen.getByTestId("basis-status")).toHaveTextContent("در حال دریافت"); });
    expect(screen.getByTestId("basis-use")).toBeDisabled();
    act(() => { late(good("") as Response); });
    await waitFor(() => { expect(screen.getByTestId("basis-use")).toBeEnabled(); });
    expect(screen.queryByTestId("basis-error")).toBeNull();
  });
  it("a refused list of bases is an error with a retry, not an empty list", async () => {
    await show(old([]), refused);
    fireEvent.change(screen.getByTestId("calc-basis"), { target: { value: "other" } });
    expect(await screen.findByTestId("basis-error")).toBeInTheDocument();
    expect(screen.queryByTestId("basis-status")).toBeNull();
  });
  it("«قدیمی» in the list and in the choice of an offer only for known_outdated true; the opened estimate goes by its own answer", async () => {
    const other = (n: number, more: Partial<Estimate>) => est(n, String(n * 10), more);
    const others = [other(2, { known_outdated: true, status: "REVIEWED" }), other(3, { known_outdated: false }), other(4, {}), other(5, { known_outdated: true, status: "SUPERSEDED" })];
    await show(old([]), page([]), [...COST, PERM10.quoteRead, PERM10.quoteManage], others);
    const marked = screen.getAllByTestId("estimate-row").filter((r) => within(r).queryByTestId("estimate-old"));
    expect(marked.every((r) => within(within(r).getAllByRole("cell")[0] as HTMLElement).queryByTestId("estimate-old"))).toBe(true); // REV-1418: beside the number
    expect(marked.map((r) => /ES-SYN-\d/.exec(r.textContent)?.[0])).toEqual(["ES-SYN-2"]); // 1 is open and up to date
    fireEvent.click(screen.getByTestId("quote-new"));
    const inOffer = within(screen.getByTestId("offer-estimate")).getAllByRole("option").filter((o) => o.textContent.includes("(قدیمی)")).map((o) => o.getAttribute("value"));
    expect(inOffer).toContain(id(2));
    expect(inOffer).not.toContain(id(3));
    expect(inOffer).not.toContain(id(4));
  });
});

describe("10.5i deputies, cancellation of an approved change (P10-D18, P10-D11)", () => {
  const LIST = "/api/v1/hr/pay-change-requests";
  const row = (n: number, over: Record<string, unknown> = {}) => ({ id: id(n), row_version: 3, request_no: `PR-${String(n)}`, member_id: id(1), member_name: "فرد ساختگی یک", stage: "APPROVED", effective_from: "2099-01-01", waiting_for: null, cancellation_open: false, ...over });
  const open = async (perms: readonly string[], rows: unknown[] | (() => unknown[]), more: Parameters<typeof stubFetch>[0] = {}) => {
    const list = vi.fn(() => json({ items: typeof rows === "function" ? rows() : rows, page: { page_size: 100, next_cursor: null } }));
    stubFetch({ [LIST]: list, "/api/v1/auth/session": () => json(session(Date.now())), ...more });
    render(<Shell perms={perms} qc={client()}><HrSkillsPage /></Shell>);
    fireEvent.click(screen.getByTestId("pay-list-load"));
    await screen.findAllByTestId("pay-request-row");
    return list;
  };
  const DEPUTY: string[] = [PERM10.payRequestRead, PERM10.payRequestDecide, PERM10.payPerformanceDeputise];
  const OWNER: string[] = [PERM10.payRequestRead, PERM10.payRead, PERM10.payRequestDecide, PERM10.payManagementDecide];
  const HR: string[] = [PERM10.payRequestRead, PERM10.payRead, PERM10.payRequestCreate];
  const headers = (path: string): Headers[] => vi.mocked(fetch).mock.calls.filter((c) => typeof c[0] === "string" && c[0].endsWith(path)).map((c) => new Headers(c[1]?.headers));

  it("every value of waiting_for has its text, null and an unknown one have none", () => {
    expect(waitingText("STAGE_HOLDER", "HR_REVIEW")).toBe("منتظر مدیر منابع انسانی");
    expect(waitingText("DEPUTY", "PERFORMANCE_REVIEW")).toContain("منتظر جانشین او");
    expect(waitingText("DEPUTY", "HR_REVIEW")).toBe("درباره خود مدیر منابع انسانی است؛ منتظر جانشین او"); // P10-D20
    expect(waitingText("DEPUTY_MISSING", "MANAGEMENT_APPROVAL")).toMatch(/درباره خود مالک.*تعیین نشده/);
    expect(waitingText("STAGE_HOLDER_MISSING", "HR_REVIEW")).toContain("کسی با نقش مدیر منابع انسانی");
    for (const x of [null, undefined, "NEW" as never]) expect(waitingText(x, "HR_REVIEW")).toBeNull();
  });
  it("the page works with the role of a deputy alone: he decides what waits for a deputy at his stage and nothing else", async () => {
    await open(DEPUTY, [
      row(61, { stage: "PERFORMANCE_REVIEW", waiting_for: "DEPUTY" }), row(62, { stage: "PERFORMANCE_REVIEW", waiting_for: "STAGE_HOLDER" }),
      row(63, { stage: "PERFORMANCE_REVIEW", waiting_for: "DEPUTY_MISSING" }), row(64, { stage: "MANAGEMENT_APPROVAL", waiting_for: "DEPUTY" }), row(65, { stage: "EFFECTIVE" }),
    ]);
    expect(screen.queryByTestId("page-hr-skills-denied")).toBeNull();
    expect(screen.getAllByTestId("pay-request-decide").map((b) => b.closest("tr")?.textContent.slice(0, 5))).toEqual(["PR-61"]);
    expect(screen.getAllByTestId("pay-waiting")).toHaveLength(4); // nothing at the one that is in effect
    expect(screen.getByTestId("pay-approvers")).toHaveTextContent("به‌عنوان جانشین");
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    expect(screen.getByTestId("decide-deputy")).toHaveTextContent("درباره خود مدیر تولید است؛ جانشین او");
    expect(asked()).not.toContain("/hr/members");
  });
  it("the deputy of the HR manager decides at the HR stage only (P10-D20)", async () => {
    await open([PERM10.payRequestRead, PERM10.payRequestDecide, PERM10.payHrDeputise], [
      row(61, { stage: "HR_REVIEW", waiting_for: "DEPUTY" }), row(62, { stage: "HR_REVIEW", waiting_for: "STAGE_HOLDER" }), row(63, { stage: "PERFORMANCE_REVIEW", waiting_for: "DEPUTY" }),
    ]);
    expect(screen.getAllByTestId("pay-request-decide").map((b) => b.closest("tr")?.textContent.slice(0, 5))).toEqual(["PR-61"]);
    fireEvent.click(screen.getByTestId("pay-request-decide"));
    expect(screen.getByTestId("decide-deputy")).toHaveTextContent("درباره خود مدیر منابع انسانی است؛ جانشین او");
  });
  it("the cancellation is offered to an HR officer, only before the start in Tehran and while none is open", async () => {
    const rows = [row(61), row(62, { effective_from: todayTehranIso() }), row(63, { cancellation_open: true, waiting_for: "STAGE_HOLDER" }), row(64, { stage: "EFFECTIVE" }), row(65, { stage: "CANCELLED" })];
    await open(HR, rows);
    expect(screen.getAllByTestId("pay-request-cancel").map((b) => b.closest("tr")?.textContent.slice(0, 5))).toEqual(["PR-61"]);
    expect(screen.getByTestId("pay-cancel-open")).toHaveTextContent("بدون تأیید، از ۱۲ دی ۱۴۷۷ اجرا می‌شود");
    expect(screen.queryByTestId("pay-cancel-decide")).toBeNull();
    cleanup();
    await open(OWNER, rows);
    expect(screen.queryByTestId("pay-request-cancel")).toBeNull();
    expect(screen.getByTestId("pay-cancel-decide").closest("tr")).toHaveTextContent("PR-63");
  });
  it("each step sends the version of the moment; the decision says what happens to the change", async () => {
    let now = row(61);
    await open([...HR, PERM10.payRequestDecide, PERM10.payManagementDecide], () => [now], {
      [`${LIST}/${id(61)}/cancel`]: () => { now = row(61, { row_version: 4, cancellation_open: true, waiting_for: "STAGE_HOLDER" }); return json(now); },
      [`${LIST}/${id(61)}/cancellation/decide`]: () => { now = row(61, { row_version: 5, stage: "CANCELLED" }); return json(now); },
    });
    fireEvent.click(screen.getByTestId("pay-request-cancel"));
    expect(screen.getByTestId("cancel-still-starts")).toHaveTextContent(/تغییر را متوقف نمی‌کند.*اجرا می‌شود/);
    expect(screen.getByTestId("pay-cancel-submit")).toBeDisabled();
    fireEvent.change(screen.getByTestId("pay-cancel-reason"), { target: { value: "دلیل ساختگی" } });
    fireEvent.click(screen.getByTestId("pay-cancel-submit"));
    fireEvent.click(await screen.findByTestId("pay-cancel-decide"));
    expect(screen.queryByTestId("pay-cancel-dialog")).toBeNull();
    const dialog = screen.getByTestId("pay-cancel-decision");
    expect(dialog).toHaveTextContent("تأیید لغو؛ تغییر حقوق اجرا نمی‌شود");
    expect(dialog).not.toHaveTextContent("دلیل ساختگی"); // the reason is in the logged view only
    fireEvent.change(screen.getByTestId("decision-note"), { target: { value: "یادداشت" } });
    // REV-1576: nothing is chosen; neither the button nor Enter sends anything
    for (const c of ["decision-approve", "decision-reject"]) expect(screen.getByTestId(c)).not.toBeChecked();
    expect(screen.getByTestId("decision-submit")).toBeDisabled();
    fireEvent.submit(screen.getByTestId("decision-note"));
    expect(headers("/cancellation/decide")).toHaveLength(0);
    fireEvent.click(screen.getByTestId("decision-approve"));
    fireEvent.click(screen.getByTestId("decision-submit"));
    await waitFor(() => { expect(screen.getByTestId("pay-request-row")).toHaveAttribute("data-stage", "CANCELLED"); });
    expect(headers("/cancel").map((h) => h.get("If-Match"))).toEqual(['"3"']);
    expect(headers("/cancellation/decide").map((h) => h.get("If-Match"))).toEqual(['"4"']);
    expect(screen.getByTestId("pay-stage")).toHaveTextContent("لغوشده");
  });
  it.each([["PAY_CANCEL_TOO_LATE", /تاریخ شروع این تغییر رسیده است.*درخواست تازه‌ای/], ["PAY_CANCEL_PENDING", /منتظر تصمیم است.*مالک/]])("%s is explained and the list is read again", async (code, text) => {
    const list = await open(HR, [row(61)], { [`${LIST}/${id(61)}/cancel`]: () => problem({ code: "STATE_TRANSITION_NOT_ALLOWED", message_fa: "ممکن نیست.", request_id: id(9), errors: [{ field: "", code }] }, 409) });
    fireEvent.click(screen.getByTestId("pay-request-cancel"));
    fireEvent.change(screen.getByTestId("pay-cancel-reason"), { target: { value: "دلیل" } });
    fireEvent.click(screen.getByTestId("pay-cancel-submit"));
    await screen.findByTestId("action-next");
    expect(screen.getByTestId("pay-cancel-dialog").textContent.replace(/\s+/g, " ")).toMatch(text);
    await waitFor(() => { expect(list).toHaveBeenCalledTimes(2); });
  });
  it("REV-1577: own stage and deputy of another: both are named; a reader of pay reads that he stands in too", async () => {
    await open([PERM10.payRequestRead, PERM10.payRequestDecide, PERM10.payPerformanceDecide, PERM10.payManagementDeputise], [row(61, { stage: "PERFORMANCE_REVIEW", waiting_for: "STAGE_HOLDER" }), row(62, { stage: "MANAGEMENT_APPROVAL", waiting_for: "DEPUTY" })]);
    expect(screen.getAllByTestId("pay-request-decide")).toHaveLength(2);
    expect(screen.getByTestId("pay-approvers")).toHaveTextContent(/در مرحله شما \(مدیر تولید\).*درباره خود مالک/);
    expect(screen.getByTestId("pay-approvers")).not.toHaveTextContent("فقط");
    cleanup();
    await open([PERM10.payRequestRead, PERM10.payRead, PERM10.payRequestDecide, PERM10.payHrDeputise], [row(61)]);
    expect(screen.getByTestId("pay-approvers")).toHaveTextContent(/ترتیب تأیید.*خود مدیر منابع انسانی.*جانشین/);
  });
  it.each([["ahead", 1], ["behind", -1]] as const)("REV-1578: computer one day %s: the last day is the server's", async (_, off) => {
    const day = (n: number) => new Date(Date.parse(todayTehranIso()) + n * 86_400_000).toISOString().slice(0, 10);
    const server = { ...session(Date.now()), last_seen_at: new Date(Date.now() - off * 86_400_000).toISOString() };
    // the days below are the server's: today is day(-off) of this computer
    await open(HR, [row(63, { effective_from: day(1 - off) }), row(62, { effective_from: day(-off) }), row(61, { effective_from: day(1 - off), cancellation_open: true })], { "/api/v1/auth/session": () => json(server) });
    expect(screen.getAllByTestId("pay-request-cancel").map((b) => b.closest("tr")?.textContent.slice(0, 5))).toEqual(["PR-63"]);
    expect(screen.getByTestId("pay-cancel-open")).toHaveTextContent("امروز آخرین روز تصمیم است");
  });
  it("REV-1578: the day of the server is not known: the button is offered, no days are counted, the list still comes", async () => {
    await open(HR, [row(62, { effective_from: todayTehranIso() }), row(61, { cancellation_open: true })], { "/api/v1/auth/session": () => problem({ code: "UNAVAILABLE", message_fa: "ن", request_id: id(9) }, 503) });
    expect(screen.getAllByTestId("pay-request-cancel")).toHaveLength(1);
    expect(screen.getByTestId("pay-cancel-open").textContent).toMatch(/اجرا می‌شود$/);
  });
  it("REV-1580: the mark under the name says what hangs, and is there only then", async () => {
    await open(HR, [row(64, { cancellation_open: true, waiting_for: "DEPUTY_MISSING" }), row(63, { stage: "HR_REVIEW", waiting_for: "STAGE_HOLDER_MISSING" }), row(62, { stage: "HR_REVIEW", waiting_for: "STAGE_HOLDER" }), row(61)]);
    expect(screen.getAllByTestId("pay-phone-mark").map((x) => x.textContent)).toEqual(["لغو منتظر تصمیم؛ اجرا از ۱۲ دی ۱۴۷۷ · جانشین تعیین نشده", "تصمیم‌گیرنده‌ای نیست"]);
  });
  it("REV-1529: a cancelled request, and a stage this page does not know, are drawn in list and view; neither is counted wrongly as open", async () => {
    const detail = (n: number, stage: string) => () => json({ ...row(n, { stage }), proposed_salary_value: "1", reason: "علت", requested_by: id(5), decisions: [{ stage, decision: "APPROVE", decided_by: id(6), decided_at: "2026-01-05T00:00:00Z", note: "ن" }], access_log_id: id(8), cancellations: [] });
    await open(HR, [row(62, { stage: "HR_REVIEW" }), row(61, { stage: "CANCELLED" }), row(60, { stage: "LATER" })], { [`${LIST}/${id(61)}/view`]: detail(61, "CANCELLED"), [`${LIST}/${id(60)}/view`]: detail(60, "LATER") });
    expect(screen.getByTestId("kpi-pay")).toHaveTextContent("۱");
    expect(screen.getAllByTestId("pay-stage").map((x) => x.textContent)).toEqual(["بررسی منابع انسانی", "لغوشده", "LATER"]);
    for (const [n, text] of [[1, "لغوشده"], [2, "LATER"]] as const) {
      fireEvent.click(screen.getAllByTestId("pay-request-view")[n] as HTMLElement);
      fireEvent.change(screen.getByTestId("pay-request-purpose"), { target: { value: "هدف ساختگی" } });
      fireEvent.click(screen.getByTestId("pay-request-show"));
      expect(await screen.findByTestId("pay-request-values")).toHaveTextContent(text);
      fireEvent.keyDown(screen.getByTestId("pay-request-dialog"), { key: "Escape" });
    }
  });
  it("REV-1530: waiting cancellations stand first, with the days that are left", async () => {
    const day = (n: number) => new Date(Date.parse(todayTehranIso()) + n * 86_400_000).toISOString().slice(0, 10);
    await open(HR, [row(63), row(62, { cancellation_open: true, effective_from: day(1) }), row(61, { cancellation_open: true, effective_from: day(5) })]);
    expect(screen.getAllByTestId("pay-request-row").map((r) => r.textContent.slice(0, 5))).toEqual(["PR-62", "PR-61", "PR-63"]);
    expect(screen.getAllByTestId("pay-cancel-open").map((x) => /\((.*)\)/.exec(x.textContent)?.[1])).toEqual(["امروز آخرین روز تصمیم است", "۵ روز دیگر"]);
  });
  it("reason and note of every cancellation come with the logged view and leave with it", async () => {
    const c = (status: string, n: number) => ({ status, reason: `دلیل ${String(n)}`, requested_by: id(5), requested_at: `2026-01-0${String(n)}T00:00:00Z`, decided_by: status === "REJECTED" ? id(6) : null, decided_at: status === "REJECTED" ? "2026-01-05T00:00:00Z" : null, note: status === "REJECTED" ? "یادداشت رد" : "" });
    const detail = (over: Record<string, unknown>) => () => json({ ...row(61, over), proposed_salary_value: "1", reason: "علت", requested_by: id(5), decisions: [], access_log_id: id(8), cancellations: [c("REJECTED", 1), c("REQUESTED", 2)] });
    let answer = detail({ cancellation_open: true, waiting_for: "STAGE_HOLDER" });
    await open(HR, [row(61, { cancellation_open: true })], { [`${LIST}/${id(61)}/view`]: () => answer() });
    expect(document.body).not.toHaveTextContent("دلیل 1");
    const show = async () => {
      fireEvent.change(screen.getByTestId("pay-request-purpose"), { target: { value: "هدف ساختگی" } });
      fireEvent.click(screen.getByTestId("pay-request-show"));
      return screen.findByTestId("pay-cancellations");
    };
    fireEvent.click(screen.getByTestId("pay-request-view"));
    let shown = await show();
    expect(shown).toHaveTextContent(/لغو: رد شد.*دلیل 1.*یادداشت رد.*لغو: منتظر تصمیم.*تغییر پابرجاست.*دلیل 2/);
    fireEvent.click(screen.getByTestId("pay-request-hide"));
    expect(document.body).not.toHaveTextContent(/دلیل [12]|یادداشت رد/);
    answer = detail({ cancellation_open: false }); // the start date has come, the job has not run yet
    shown = await show();
    expect(shown).toHaveTextContent("دیگر درباره لغو تصمیم گرفته نمی‌شود");
  });
});

describe("10.5i estimated time standards (DEC-011, item 7)", () => {
  const open = async (v: boolean | null | undefined) => {
    const e = est(1, "10", { total_amount_rial: "10", unit_cost_rial: "1", lines: [{ ...line("LABOUR", "10"), estimated_time: v ?? null }], ...(v === undefined ? {} : { estimated_time: v }) });
    stubFetch({ "/api/v1/costing/estimates": page([e]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]) });
    render(<Shell perms={[PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    await screen.findByTestId("line-details");
  };
  it("true: a badge with its explanation at the estimate, its line and its row; the calculation stays open", async () => {
    await open(true);
    expect(within(screen.getByTestId("estimate-chips")).getByTestId("estimated-time")).toHaveTextContent(/زمان تخمینی.*تخمین مهندسی.*بسته نمی‌شود/);
    expect(within(screen.getByTestId("line-details")).getByTestId("time-chip")).toHaveTextContent(TIME_KIND.estimated.label);
    expect(within(screen.getByTestId("estimate-row")).getByTestId("time-chip")).toHaveTextContent(TIME_KIND.estimated.label);
    expect(screen.getByTestId("calc-submit")).toBeEnabled();
  });
  it("null: not recorded, never «estimated»; false: nothing", async () => {
    await open(null);
    expect(screen.getByTestId("estimated-time")).toHaveTextContent(TIME_KIND.unknown.label);
    cleanup();
    await open(false);
    expect(screen.queryByTestId("estimated-time")).toBeNull();
    expect(screen.queryByTestId("time-chip")).toBeNull();
  });
  it("REV-1579: an estimate of before has null everywhere: said at the labour, not at the material", async () => {
    const e = est(1, "10", { total_amount_rial: "10", unit_cost_rial: "1", estimated_time: null, lines: [{ ...line("MATERIAL", "4"), estimated_time: null }, { ...line("LABOUR", "6"), estimated_time: null }] });
    stubFetch({ "/api/v1/costing/estimates": page([e]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]) });
    render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    const rows = within(await screen.findByTestId("line-details")).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).queryAllByTestId("time-chip").length)).toEqual([0, 1]);
  });
  it("10.5k: a second renewal is refused with the rule and both ways out (QUOTE_RENEWAL_USED, 10.3r)", () => {
    const e = new ApiError({ kind: "problem", status: 409, code: "STATE_TRANSITION_NOT_ALLOWED", messageFa: "ممکن نیست.", fieldErrors: [{ field: "estimate_id", code: "QUOTE_RENEWAL_USED" }] });
    render(<Shell perms={[]} qc={client()}><ActionError10 error={e} /></Shell>);
    expect(screen.getByTestId("action-error")).toHaveTextContent(/بدون برآورد تازه فقط یک بار.*تغییر قیمت فروش در این قاعده اثری ندارد.*پس از همان تمدید محاسبه شده باشد/);
    expect(screen.getByTestId("action-error")).not.toHaveTextContent("QUOTE_RENEWAL_USED");
    expect(screen.getByTestId("action-next")).toHaveTextContent(/چیزی ثبت نشد.*برآورد تازه‌ای محاسبه و بازبینی شود.*یا آخرین روز اعتبار را دیرتر از پیشنهاد صادرشده قبلی همین مشتری برای همین استایل و همین تعداد نگذارید/); // REV-1642
  });
  it("10.5k: a time of a style group has its label beside «زمان تخمینی» and alone, with the explanation; other lines have none", async () => {
    const lines = [{ ...line("MATERIAL", "1"), estimated_time: false, style_time_group_id: null }, { ...line("LABOUR", "3"), estimated_time: true, style_time_group_id: id(70) }, { ...line("MACHINE", "6"), estimated_time: false, style_time_group_id: id(70) }, { ...line("LABOUR", "7"), estimated_time: true, style_time_group_id: null }];
    const show = async (ls: typeof lines) => {
      const e = est(1, "10", { total_amount_rial: "17", unit_cost_rial: "1.7", estimated_time: true, lines: ls });
      stubFetch({ "/api/v1/costing/estimates": page([e]), [`/api/v1/costing/estimates/${e.id}`]: () => json(e, 200, { ETag: '"1"' }), "/api/v1/costing/quotes": page([]) });
      render(<Shell perms={[PERM10.estimateRead, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
      return within(await screen.findByTestId("line-details"));
    };
    const d = await show(lines);
    const rows = d.getAllByRole("row").slice(1);
    expect(rows.map((r) => [within(r).queryAllByTestId("time-chip").length, within(r).queryAllByTestId("group-time-chip").length])).toEqual([[0, 0], [1, 1], [0, 1], [1, 0]]);
    expect(within(rows[1] as HTMLElement).getByTestId("group-time-chip")).toHaveTextContent("زمان استاندارد گروه");
    expect(d.getByTestId("group-time-why")).toHaveTextContent("استایل دیگری از همان گروه تأییدشده");
    cleanup();
    expect((await show(lines.slice(3))).queryByTestId("group-time-why")).toBeNull();
  });
  it("an offer says it too", async () => {
    const revision = { id: id(21), row_version: 1, quote_id: id(20), revision_no: 1, estimate_id: id(1), estimated_time: true, unit_price_rial: "100", valid_until: null, status: "DRAFT", created_by: id(5), issued_by: null, issued_at: null };
    stubFetch({ [`/api/v1/costing/quotes/${id(20)}`]: () => json({ id: id(20), row_version: 1, quote_no: "Q-SYN-1", customer_id: id(6), revisions: [revision] }) });
    render(<Shell perms={[PERM10.quoteRead]} qc={client()}><QuoteDialog quoteId={id(20)} estimates={[]} onClose={vi.fn()} /></Shell>);
    expect(within(await screen.findByTestId("quote-revision")).getByTestId("estimated-time")).toHaveTextContent(TIME_KIND.estimated.label);
  });
});

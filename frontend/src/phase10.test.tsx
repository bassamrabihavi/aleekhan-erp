// PHASE_10 / 10.5 UI unit tests (pages 34 / 35 / 37 / 38). The page flows run in e2e/phase10.spec.ts against the real
// stack. Every value is SYNTHETIC. Covered: money and quantity as decimal text (never a float, never a made-up zero),
// one row per cost component with a named gap, comparison only of calculated quantities, the idempotency key over a
// retry, one request for a double click, the pay view (not cached / stored / titled, dropped or masked in time, late
// answers thrown away), «دسترسی محدود», the 403 of a pick list, honest empty pages, menu items by permission.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./api/client";
import { AUTH_LOST_EVENT } from "./api/http";
import { COMPONENTS, PERM10, type Estimate, type EstimateLine } from "./api/phase10";
import { AuthCtx, type AuthState, type AuthStatus } from "./auth/context";
import { outcomeUnknown, useAction10 } from "./lib/action10";
import { COMPONENT_FA, nextStep, OPEN10, PROBLEM_FA, RESTRICTED } from "./lib/labels10";
import { barShare, comparison, componentRows, faNumber, moneyInput, perUnit, quantityInput, rial, scaled } from "./lib/money10";
import { NAV } from "./lib/nav";
import { PAY_VISIBLE_MS } from "./lib/payReveal";
import { periodOf } from "./lib/period10";
import { PayBox } from "./pages/HrPay";
import { HrSkillsPage } from "./pages/HrSkillsPage";
import { ManagementReportPage } from "./pages/ManagementReportPage";
import { PerformancePage } from "./pages/PerformancePage";
import { ActionError10, Money, RefField } from "./pages/phase10Shared";
import { PricingPage } from "./pages/PricingPage";
import { QuoteDialog } from "./pages/PricingQuotes";
import { json, problem, stubFetch } from "./test/fetchStub";

const id = (n: number): string => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const line = (component: EstimateLine["component"], amount: string | null, why: string | null = null): EstimateLine => ({
  component, source_kind: "SYN", source_id: null, source_revision_no: null, opc_operation_id: null, input_qty: "1", input_unit: "SYN", price_revision_id: null, rate_revision_id: null, amount_rial: amount, problem: why,
});
const est = (n: number, quantity: string, over: Partial<Estimate> = {}): Estimate => ({
  id: id(n), row_version: 1, estimate_no: `ES-SYN-${String(n)}`, style_revision_id: id(901), bom_revision_id: id(902), opc_revision_id: id(903), quantity, as_of: "2026-01-01", status: "CALCULATED", completeness: "COMPLETE", input_hash: null, rule_version: null, problem_count: 0, ...over,
});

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
const page = (items: unknown[]) => () => json({ items, page: { page_size: 100, next_cursor: null } });

beforeEach(() => {
  vi.spyOn(document, "hasFocus").mockReturnValue(true);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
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
  it("every component and problem of the contract has a Persian text; no text says the minutes are undecided", () => {
    for (const c of COMPONENTS) expect(COMPONENT_FA[c].label).toMatch(/[آ-ی]/);
    for (const p of ["MATERIAL_PRICE_MISSING", "MATERIAL_PRICE_EXPIRED", "RATE_MISSING", "UOM_CONVERSION_MISSING", "TIME_STANDARD_MISSING", "BOM_INCOMPLETE", "COMPONENT_POLICY_MISSING"]) expect(PROBLEM_FA[p]?.name, p).toMatch(/[آ-ی]/);
    expect(PROBLEM_FA.RATE_MISSING?.why).toContain("محاسبه نرخ دستمزد هنوز فعال نشده است");
    expect(JSON.stringify([PROBLEM_FA, OPEN10])).not.toMatch(/دقیقه/);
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
    const e = est(1, "10", { completeness: "INCOMPLETE", problem_count: 2, total_amount_rial: null, unit_cost_rial: null, lines: [line("MATERIAL", "920"), line("OVERHEAD", null, "COMPONENT_POLICY_MISSING"), line("LABOUR", null, "RATE_MISSING")] });
    stubFetch(routes(e));
    render(<Shell perms={[PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    expect(await screen.findByTestId("why-incomplete")).toHaveTextContent("عدد کل ندارد");
    expect(screen.getByTestId("why-COMPONENT_POLICY_MISSING")).toHaveTextContent("DEC-021");
    expect(screen.getByTestId("component-OVERHEAD")).toHaveTextContent("قاعده مصوب ندارد");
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
  it("REV-1225: with the BOM permission and a refused BOM list the style id can be typed to its end", async () => {
    const e = est(1, "10");
    stubFetch({ ...routes(e), "/api/v1/engineering/boms": () => problem({ code: "PERMISSION_DENIED", message_fa: "مجاز نیست.", request_id: id(9) }, 403) });
    render(<Shell perms={[PERM10.estimateRead, PERM10.estimateManage, PERM10.breakdownRead, "engineering.bom.read"]} qc={client()}><PricingPage estimateId={e.id} /></Shell>);
    fireEvent.change(await screen.findByTestId("calc-basis"), { target: { value: "other" } });
    fireEvent.change(await screen.findByTestId("basis-bom-id"), { target: { value: id(902) } });
    fireEvent.change(screen.getByTestId("basis-style-id"), { target: { value: "0" } });
    fireEvent.change(screen.getByTestId("basis-style-id"), { target: { value: id(901) } });
    fireEvent.change(screen.getByTestId("basis-opc-id"), { target: { value: id(903) } });
    expect(screen.getByTestId("basis-style-id")).toHaveValue(id(901));
    expect(screen.getByTestId("basis-use")).toBeEnabled();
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

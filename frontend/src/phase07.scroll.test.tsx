// The list that scrolls inside its panel (REV-1961). jsdom has no layout, so the sizes are given here; the real layout is
// measured in e2e/phase07-full.spec.ts and in the fidelity run.
import { act, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { AlertsPanel, ScrollBox, type Alert7 } from "./pages/phase07Shared";

const ROW = 40;
let look: (() => void)[] = [];
function size(n: number, room: number) {
  vi.stubGlobal("ResizeObserver", class { constructor(cb: () => void) { look.push(cb); } observe() { /* reported by hand */ } disconnect() { /* nothing */ } });
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(room);
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(Math.max(n * ROW, room));
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    const i = this.tagName === "LI" ? Number(this.dataset.n) : 0;
    const top = this.tagName === "LI" ? i * ROW - (this.closest("[role=region]")?.scrollTop ?? 0) : 0;
    return new DOMRect(0, top, 100, ROW);
  });
}
const show = (n: number) => render(<ScrollBox label="فهرست" what="هشدار" items="li"><ul>{Array.from({ length: n }, (_, i) => <li key={i} data-n={i}>{i}</li>)}</ul></ScrollBox>);
const report = () => { act(() => { for (const x of look) x(); }); };
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); look = []; });

describe("a list with limited room", () => {
  it("says how many entries are cut or out of view, below and above, and can then be reached by keyboard", () => {
    size(5, 100);
    show(5);
    report();
    const box = screen.getByRole("region", { name: "فهرست" });
    expect(screen.getByTestId("scroll-more")).toHaveTextContent("۳ هشدار پایین‌تر"); // the third one is cut
    expect(screen.getByTestId("scroll-more")).not.toHaveTextContent("بالاتر");
    expect(box).toHaveAttribute("tabindex", "0");
    box.scrollTop = 100;
    act(() => { box.dispatchEvent(new Event("scroll")); });
    expect(screen.getByTestId("scroll-more")).toHaveTextContent("۳ هشدار بالاتر");
    expect(screen.getByTestId("scroll-more")).not.toHaveTextContent("پایین‌تر");
  });

  it("says nothing when everything is in view", () => {
    size(2, 100);
    show(2);
    report();
    expect(screen.queryByTestId("scroll-more")).toBeNull();
    expect(screen.getByRole("region", { name: "فهرست" })).not.toHaveAttribute("tabindex");
  });
});

const alert = (key: string, tone: Alert7["tone"], button = false): Alert7 => ({ key, tone, text: key, ...(button ? { action: <button type="button">{`کار ${key}`}</button> } : {}) });
/** The sizes of `size`, for alerts: their place is their place in the list. */
function alertSize(room: number) {
  size(0, room);
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(function (this: HTMLElement) { return Math.max(this.querySelectorAll("li").length * ROW, room); });
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    return new DOMRect(0, this.tagName === "LI" ? [...(this.parentElement?.children ?? [])].indexOf(this) * ROW - (this.closest("[role=region]")?.scrollTop ?? 0) : 0, 100, ROW);
  });
}
const list = () => screen.getByRole("region", { name: "فهرست هشدارها" });

describe("alerts by urgency (REV-2122)", () => {
  it("red first, then decisions, then information; within one kind the order stays", () => {
    render(<AlertsPanel sources={[]} items={[alert("الف", "decision"), alert("ب", "info"), alert("پ", "danger"), alert("ت", "decision"), alert("ث", "danger")]} />);
    expect(screen.getAllByTestId("alert").map((x) => x.textContent)).toEqual(["پ", "ث", "الف", "ت", "ب"]);
  });

  it("the line names the urgent ones that are out of view, below and above, and only those", () => {
    alertSize(60);
    render(<AlertsPanel sources={[]} items={[alert("الف", "decision"), alert("پ", "danger"), alert("ت", "danger"), alert("ث", "danger")]} />);
    report();
    expect(screen.getByTestId("scroll-more")).toHaveTextContent("۳ هشدار پایین‌تر، ۲ فوری");
    list().scrollTop = 100; // the last one is in view
    act(() => { list().dispatchEvent(new Event("scroll")); });
    expect(screen.getByTestId("scroll-more")).toHaveTextContent("۳ هشدار بالاتر، ۳ فوری");
    expect(screen.getByTestId("scroll-more")).not.toHaveTextContent("پایین‌تر");
  });

  it("without an urgent one out of view the word does not appear", () => {
    alertSize(60);
    render(<AlertsPanel sources={[]} items={[alert("الف", "danger"), alert("ب", "decision"), alert("پ", "info")]} />);
    report();
    expect(screen.getByTestId("scroll-more")).toHaveTextContent("۲ هشدار پایین‌تر");
    expect(screen.getByTestId("scroll-more")).not.toHaveTextContent("فوری");
  });
});

describe("the focus while the list shrinks (REV-2123)", () => {
  const many = [1, 2, 3, 4].map((n) => alert(`هشدار ${String(n)}`, "danger", true));
  it("stays on the list when everything fits again, and the list leaves the order of Tab only afterwards", () => {
    alertSize(60);
    const { rerender } = render(<AlertsPanel sources={[]} items={many} />);
    report();
    act(() => { list().focus(); });
    rerender(<AlertsPanel sources={[]} items={many.slice(0, 1)} />);
    report();
    expect(screen.queryByTestId("scroll-more")).toBeNull();
    expect(list()).toHaveFocus();
    expect(list()).toHaveAttribute("tabindex", "0");
    act(() => { list().blur(); });
    expect(list()).not.toHaveAttribute("tabindex");
  });

  it("goes to the list when the entry with the focus is gone", () => {
    alertSize(600);
    const { rerender } = render(<AlertsPanel sources={[]} items={many} />);
    act(() => { screen.getByRole("button", { name: "کار هشدار 2" }).focus(); });
    rerender(<AlertsPanel sources={[]} items={many.filter((x) => x.key !== "هشدار 2")} />);
    expect(list()).toHaveFocus();
  });

  it("also when that entry was settled in the dialog its own button had opened", () => {
    alertSize(600);
    const dialog = <div role="dialog"><button type="button">پایان</button></div>;
    const { rerender } = render(<><AlertsPanel sources={[]} items={many} />{dialog}</>);
    act(() => { screen.getByRole("button", { name: "کار هشدار 2" }).focus(); });
    act(() => { screen.getByRole("button", { name: "پایان" }).focus(); });
    const rest = many.filter((x) => x.key !== "هشدار 2");
    rerender(<><AlertsPanel sources={[]} items={rest} />{dialog}</>);
    expect(screen.getByRole("button", { name: "پایان" })).toHaveFocus(); // the dialog keeps it as long as it is open
    rerender(<AlertsPanel sources={[]} items={rest} />);
    rerender(<AlertsPanel sources={[]} items={[...rest]} />);
    expect(list()).toHaveFocus();
  });

  it("does not take the focus from somewhere else", () => {
    alertSize(600);
    const { rerender } = render(<><AlertsPanel sources={[]} items={many} /><input aria-label="جستجو" /></>);
    act(() => { screen.getByRole("button", { name: "کار هشدار 2" }).focus(); });
    act(() => { screen.getByLabelText("جستجو").focus(); });
    rerender(<><AlertsPanel sources={[]} items={many.slice(0, 1)} /><input aria-label="جستجو" /></>);
    expect(screen.getByLabelText("جستجو")).toHaveFocus();
  });
});

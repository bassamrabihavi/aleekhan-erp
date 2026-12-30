// The list that scrolls inside its panel (REV-1961). jsdom has no layout, so the sizes are given here; the real layout is
// measured in e2e/phase07-full.spec.ts and in the fidelity run.
import { act, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { ScrollBox } from "./pages/phase07Shared";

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

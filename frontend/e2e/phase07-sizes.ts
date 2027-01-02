// What a person can see and reach on a PHASE_07 page at one window size (REV-2164). Returns a sentence for everything that is
// wrong, so that a failing test names it.
import type { Page } from "@playwright/test";

/** The sizes between the four measured widths, and the smallest phone. 640 is a window of 1280 at 200 % zoom. */
export const SIZES = [[1366, 768], [1280, 720], [1201, 800], [1101, 800], [1024, 768], [901, 800], [640, 400], [360, 740]] as const;

/** `step`: one step inside the list is allowed, which the line «↓ … پایین‌تر» under it points to; for a panel that first says
 * what could not be read. */
export const troubles = (p: Page, step = false): Promise<string[]> => p.evaluate((mayScroll) => {
  const bad: string[] = [];
  const box = (e: Element) => e.getBoundingClientRect();
  const all = (sel: string, at: ParentNode = document) => [...at.querySelectorAll<HTMLElement>(sel)].filter((e) => box(e).height > 0);
  const name = (e: Element) => `${e.getAttribute("data-testid") ?? e.className.toString()} «${(e.textContent ?? "").trim().slice(0, 30)}»`;
  const page = document.querySelector("main#main") ?? document.body;
  if (document.documentElement.scrollWidth > window.innerWidth) bad.push(`the page is ${String(document.documentElement.scrollWidth - window.innerWidth)} px wider than the window`);

  // nothing leaves its panel: what stands in a list that scrolls may be longer than the list
  const SCROLLS = ".p7scroll, .p3tablewrap, .p7hall__scroll, .sr-only";
  for (const panel of all("[data-fid].panel, [data-fid].p3panel", page)) {
    const r = box(panel);
    for (const e of all("*", panel)) {
      if (e.closest(".sr-only") || (e.parentElement?.closest(SCROLLS) && panel.contains(e.parentElement.closest(SCROLLS)))) continue;
      const q = box(e);
      if (q.bottom > r.bottom + 1 || q.left < r.left - 1 || q.right > r.right + 1) { bad.push(`${name(e)} leaves the panel ${panel.dataset.fid ?? ""} by ${String(Math.round(Math.max(q.bottom - r.bottom, r.left - q.left, q.right - r.right)))} px`); break; }
    }
  }
  for (const t of all(".p7tiles__tile strong", page)) {
    const r = box(t.closest(".p7tiles__tile") ?? t);
    if (box(t).top < r.top || box(t).bottom > r.bottom) bad.push(`${name(t)} leaves its tile`);
  }

  // one whole row and one whole alert are in view inside their lists, and the list fits between the bars of the window
  const bar = document.querySelector(".p7bar");
  const room = (bar ? box(bar).height : 0) + 58 + (window.innerWidth <= 600 ? 40 : 0);
  for (const [what, list, item] of [["row", '[data-fid="table"] .p7scroll', "tbody tr"], ["alert", '[data-fid="alerts"] .p7scroll', ".p6alerts__item"]] as const) {
    const at = all(list, page)[0];
    const one = at && all(item, at)[0];
    if (!at || !one) continue;
    at.scrollTop = 0;
    if (mayScroll) at.scrollTop = box(one).top - box(at).top - (at.querySelector("thead")?.getBoundingClientRect().height ?? 0);
    const head = at.querySelector("thead");
    const top = head ? box(head).bottom : box(at).top;
    if (box(one).top < top - 1 || box(one).bottom > box(at).bottom + 1) bad.push(`no whole ${what} in view: it needs ${String(Math.round(box(one).height))} px, the list shows ${String(Math.round(box(at).bottom - top))} px`);
    if (box(one).height > window.innerHeight - room) bad.push(`one ${what} is higher than the window leaves`);
  }

  // no word is broken; a serial number stays on one line (usernames and codes of the server are not words)
  const walk = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const el = n.parentElement;
    if (!el || box(el).height === 0 || el.closest(".sr-only, script, option")) continue;
    for (const m of (n.textContent ?? "").matchAll(/[\u0600-\u06ff\u200c]{2,}|\d{4,}/g)) {
      const range = document.createRange();
      range.setStart(n, m.index);
      range.setEnd(n, m.index + m[0].length);
      const lines = new Set([...range.getClientRects()].filter((r) => r.width > 0).map((r) => Math.round(r.top)));
      if (lines.size > 1) { bad.push(`the word «${m[0].slice(0, 20)}» is broken in ${name(el)}`); break; }
    }
  }
  return [...new Set(bad)];
}, step);

/** With a message on the page: it is in view and stands over nothing that can be reached at the two ends of the page; every
 * control can be scrolled clear of it. */
export const covered = (p: Page): Promise<string[]> => p.evaluate(() => {
  const bar = document.querySelector<HTMLElement>(".p7bar");
  if (!bar) return ["no message bar"];
  const bad: string[] = [];
  const seen = (where: string) => {
    const b = bar.getBoundingClientRect();
    if (b.top < 0 || b.bottom > window.innerHeight + 1 || b.left < 0 || b.right > window.innerWidth + 1) bad.push(`${where}: the message is not wholly in the window`);
    for (const e of bar.querySelectorAll<HTMLElement>("button, .p7msg__text")) {
      const r = e.getBoundingClientRect();
      const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!at || !bar.contains(at)) bad.push(`${where}: ${e.textContent ?? ""} is covered by ${at?.className.toString() ?? "nothing"}`);
      if (e.tagName === "BUTTON" && (r.width < 44 || r.height < 44)) bad.push(`a button of the message is ${String(Math.round(r.width))} x ${String(Math.round(r.height))} px`);
    }
  };
  window.scrollTo(0, 0);
  seen("top");
  for (const e of document.querySelectorAll<HTMLElement>("main#main button, main#main input, main#main select, main#main .p6alerts__item")) {
    if (bar.contains(e) || e.getBoundingClientRect().height === 0) continue;
    e.scrollIntoView({ block: "nearest" });
    const r = e.getBoundingClientRect();
    const b = bar.getBoundingClientRect();
    if (r.bottom > b.top + 1 && r.top < b.bottom - 1 && r.height < b.top - 76) bad.push(`${e.dataset.testid ?? e.className} stays behind the message`);
  }
  window.scrollTo(0, document.documentElement.scrollHeight);
  seen("end");
  window.scrollTo(0, 0);
  return [...new Set(bad)];
});

// Option lists and catalogues read every page (REV 04.3: the permission catalogue grew past one API page in
// matrix v4.0, so reading only the first page lost the business_approval flag of later permissions).
import { describe, expect, it, vi } from "vitest";

import type { Page } from "../api/phase01";
import { fetchAllOptions, OPTION_PAGE, TooManyPages } from "./paging";

interface Perm {
  code: string;
  business_approval: boolean;
}

/** A synthetic catalogue of `n` permissions served in pages of `size` with an opaque cursor. */
function server(n: number, size = OPTION_PAGE) {
  const rows: Perm[] = Array.from({ length: n }, (_, i) => ({ code: `perm.${String(i).padStart(3, "0")}`, business_approval: i % 50 === 49 }));
  return vi.fn((paging: { cursor: string | undefined; page_size: number }): Promise<Page<Perm>> => {
    const start = paging.cursor ? Number(atob(paging.cursor)) : 0;
    const end = Math.min(start + Math.min(paging.page_size, size), rows.length);
    return Promise.resolve({ items: rows.slice(start, end), page: { page_size: paging.page_size, next_cursor: end < rows.length ? btoa(String(end)) : null } });
  });
}

describe("fetchAllOptions", () => {
  it("follows next_cursor across pages and keeps server order", async () => {
    const fetchPage = server(237);
    const all = await fetchAllOptions(fetchPage);
    expect(fetchPage).toHaveBeenCalledTimes(3);
    expect(fetchPage.mock.calls.map((c) => c[0])).toEqual([
      { cursor: undefined, page_size: OPTION_PAGE },
      { cursor: btoa("100"), page_size: OPTION_PAGE },
      { cursor: btoa("200"), page_size: OPTION_PAGE },
    ]);
    expect(all.items).toHaveLength(237);
    expect(all.items.map((p) => p.code)).toEqual(Array.from({ length: 237 }, (_, i) => `perm.${String(i).padStart(3, "0")}`));
    expect(all.page.next_cursor).toBeNull();
    // a flag on the last page is present (the regression: only the first 100 rows were read)
    expect(all.items.find((p) => p.code === "perm.199")?.business_approval).toBe(true);
  });

  it("reads a single page once when there is no cursor", async () => {
    const fetchPage = server(7);
    const all = await fetchAllOptions(fetchPage);
    expect(fetchPage).toHaveBeenCalledTimes(1);
    expect(all.items).toHaveLength(7);
  });

  it("returns an empty list for an empty catalogue", async () => {
    expect((await fetchAllOptions(server(0))).items).toEqual([]);
  });

  it("refuses a list longer than the page bound instead of cutting it", async () => {
    await expect(fetchAllOptions(server(50, 10), 3)).rejects.toBeInstanceOf(TooManyPages);
  });

  it("propagates a failed page (no partial list)", async () => {
    let calls = 0;
    const failing = (paging: { cursor: string | undefined; page_size: number }): Promise<Page<Perm>> => {
      calls += 1;
      if (calls === 2) return Promise.reject(new Error("network"));
      return server(300)(paging);
    };
    await expect(fetchAllOptions(failing)).rejects.toThrow("network");
  });
});

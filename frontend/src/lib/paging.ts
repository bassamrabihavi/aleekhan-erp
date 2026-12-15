// Cursor paging helpers (REV-0344): read every page of a list (e.g. a full CSV export), never only the visible one.
import type { Page } from "../api/phase01";

/** Upper bound on pages read by one export (100 rows each); a longer list is refused, never cut silently. */
export const MAX_EXPORT_PAGES = 500;

export class TooManyPages extends Error {
  constructor() {
    super("too many pages");
    this.name = "TooManyPages";
  }
}

/** Follows `next_cursor` from the first page to the last and returns all rows in server order. */
export async function fetchAllPages<T>(fetchPage: (cursor: string | undefined) => Promise<Page<T>>, maxPages = MAX_EXPORT_PAGES): Promise<T[]> {
  const out: T[] = [];
  let cursor: string | undefined;
  for (let i = 0; i < maxPages; i += 1) {
    const page = await fetchPage(cursor);
    out.push(...page.items);
    if (!page.page.next_cursor) return out;
    cursor = page.page.next_cursor;
  }
  throw new TooManyPages();
}

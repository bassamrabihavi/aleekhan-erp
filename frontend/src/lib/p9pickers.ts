// Option pages of the filters of page 27 and the written form of a sales issue number (kept out of the component files for
// react-refresh).
import { g, get } from "../api/phase02";
import { g9, get9, type SalesDocument } from "../api/phase09";
import type { FetchPick } from "../components/SearchPicker";

export const documentNo = (d: SalesDocument): string => `${d.fiscal_year}/${d.document_no}`;

/** Serials for the list filter: the search of PHASE_02 when the caller may read serials, otherwise the open commitments. */
export const serialPick = (maySearch: boolean): FetchPick => async (q, cursor, signal) => {
  if (maySearch) {
    const d = (await get("/identity/serials", g.serialPage, { q: q || undefined, cursor, page_size: 100 }, signal)).data;
    return { options: d.items.map((s) => ({ id: s.serial_id, label: s.serial_number })), next: d.page.next_cursor };
  }
  const d = (await get9("/dispatch/commitments", g9.commitmentPage, { cursor, page_size: 100 }, signal)).data;
  return { options: d.items.map((c) => ({ id: c.serial_id, label: c.serial_number })), next: d.page.next_cursor };
};

/** The customers of the list filter (server search); only for holders of identity.customer.read. */
export const customerPick: FetchPick = async (q, cursor, signal) => {
  const d = (await get("/identity/customers", g.customerPage, { q: q || undefined, cursor, page_size: 100 }, signal)).data;
  return { options: d.items.map((c) => ({ id: c.customer_id, label: `${c.display_name_fa} · ${c.customer_no}` })), next: d.page.next_cursor };
};

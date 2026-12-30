// Option pages of the pickers of pages 26 and 27, and small helpers of their forms (kept out of the component files for
// react-refresh).
import { docGuards } from "../api/phase01";
import { g, get } from "../api/phase02";
import { g9, get9, type SalesDocument } from "../api/phase09";
import { toFaDigits } from "./format";
import { toLatinDigits } from "./jalali";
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

export const goodsLabel = (g: { serial_number: string; actual_grade: string | null; qc_release_id: string | null }): string =>
  `سریال ${g.serial_number} · گرید ${g.actual_grade ?? "—"} · آزادسازی ${(g.qc_release_id ?? "").slice(0, 8)}`;

/** The goods for a line of a blind count, without any quantity (REV-1924): what lies in the place, or with a serial number
 * every release of that serial that the store has received. The id names the serial and the release. */
export const countGoods = (count: string, serial_number: string): FetchPick => async (_q, cursor, signal) => {
  const d = (await get9(`/fg/counts/${count}/goods`, g9.countGoodsPage, { serial_number: serial_number || undefined, cursor, page_size: 100 }, signal)).data;
  return { options: d.items.map((x) => ({ id: `${x.serial_id} ${x.qc_release_id}`, label: goodsLabel(x) })), next: d.page.next_cursor };
};

/** Documents that can be a proof of delivery: S2 or higher (the file has personal data). */
export const proofDocuments: FetchPick = async (_q, cursor, signal) => {
  const d = (await get("/documents", docGuards.docPage, { cursor, page_size: 100 }, signal)).data;
  return { options: d.items.filter((x) => x.sensitivity === "S2" || x.sensitivity === "S3").map((x) => ({ id: x.document_id, label: x.title_fa })), next: d.page.next_cursor };
};
export const proofRevisions = (document: string): FetchPick => async (_q, cursor, signal) => {
  const d = (await get(`/documents/${document}/revisions`, docGuards.revPage, { cursor, page_size: 100 }, signal)).data;
  return { options: d.items.map((r) => ({ id: r.revision_id, label: `نسخه ${toFaDigits(r.revision_no)} · ${r.original_name}${r.scan_status === "CLEAN" ? "" : " (اسکن سالم ندارد)"}`, disabled: r.scan_status !== "CLEAN" })), next: d.page.next_cursor };
};

/** A Jalali field shows its own error and reports null; a form with such a field is not sent. */
export function hasInvalidField(form: HTMLFormElement): boolean {
  const bad = form.querySelector<HTMLElement>('[aria-invalid="true"]');
  bad?.focus();
  return bad !== null;
}

/** "HH:MM" with any digits, or null. */
export function clockTime(text: string): string | null {
  const m = /^\s*(\d{1,2})[:٫.](\d{2})\s*$/.exec(toLatinDigits(text));
  return m && Number(m[1]) < 24 && Number(m[2]) < 60 ? `${(m[1] ?? "").padStart(2, "0")}:${m[2] ?? ""}` : null;
}

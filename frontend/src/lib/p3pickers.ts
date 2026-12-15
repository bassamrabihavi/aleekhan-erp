// Server-backed option pages of the PHASE_03 pickers (REV-0344): search (`q`) and `next_cursor` go to the API.
import { g3, get3 } from "../api/phase03";
import type { PickOption, PickPage } from "../components/SearchPicker";

/** Page size of the server-backed pickers (the API maximum). */
export const PICK_PAGE = 100;

/** Options of «افزودن نسخه به بسته»: the approved revision of each tool, searched (`q`) and paged on the server
 * (REV-0344: any die / cliche / jig / plan is reachable). A tool without an approved revision is listed disabled. */
export async function packageItemOptions(kind: string, q: string, cursor: string | undefined, signal: AbortSignal): Promise<PickPage> {
  const base = { q: q || undefined, cursor, page_size: PICK_PAGE };
  const none = " (بدون نسخه تأییدشده)";
  const opt = (rev: string | null, id: string, label: string): PickOption => (rev ? { id: rev, label } : { id: `none:${id}`, label: label + none, disabled: true });
  if (kind === "PATTERN_DXF") {
    const d = (await get3("/engineering/dxf-artifacts", g3.artifactPage, { ...base, purpose: "PATTERN", status: "CURRENT_APPROVED" }, signal)).data;
    return { options: d.items.map((a) => ({ id: a.dxf_artifact_id, label: a.original_name })), next: d.page.next_cursor };
  }
  if (kind === "DIE_REVISION") {
    const d = (await get3("/engineering/dies", g3.diePage, { ...base, status: "ACTIVE" }, signal)).data;
    return { options: d.items.map((x) => opt(x.current_revision_id, x.die_id, x.die_name)), next: d.page.next_cursor };
  }
  if (kind === "CLICHE_REVISION") {
    const d = (await get3("/engineering/cliches", g3.clichePage, base, signal)).data;
    return { options: d.items.map((x) => opt(x.current_revision_id, x.cliche_id, `${x.cliche_code} · ${x.brand_label}`)), next: d.page.next_cursor };
  }
  if (kind === "JIG_REVISION") {
    const d = (await get3("/engineering/jigs", g3.jigPage, { ...base, status: "ACTIVE" }, signal)).data;
    return { options: d.items.map((x) => opt(x.current_revision_id, x.jig_id, x.name_fa)), next: d.page.next_cursor };
  }
  const d = (await get3("/engineering/skiving-plans", g3.planPage, base, signal)).data;
  return { options: d.items.map((x) => opt(x.current_revision_id, x.skiving_plan_id, x.piece_label)), next: d.page.next_cursor };
}

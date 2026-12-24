// Option pages of other modules for the PHASE_10 forms; each is used only with that module's own read permission
// (RefField) and falls back to typing the id. People and skill groups have a second source of names (P10-D14).
import { g as g2, get as get2 } from "../api/phase02";
import { g4, get4 } from "../api/phase04";
import { g5, get5 } from "../api/phase05";
import { g10, get10, K10, PERM10 } from "../api/phase10";
import type { FetchPick } from "../components/SearchPicker";
import { toFaDigits } from "./format";
import { offMark } from "./labels10";
import { fetchAllOptions } from "./paging";

const SIZE = 100;

export const pickCustomer: FetchPick = async (q, cursor, signal) => {
  const d = (await get2("/identity/customers", g2.customerPage, { q: q || undefined, status: "ACTIVE", cursor, page_size: SIZE }, signal)).data;
  return { options: d.items.map((c) => ({ id: c.customer_id, label: `${c.display_name_fa} · ${c.customer_no}` })), next: d.page.next_cursor };
};
export const pickMaterial: FetchPick = async (q, cursor, signal) => {
  const d = (await get4("/materials/items", g4.materialPage, { q: q || undefined, cursor, page_size: SIZE }, signal)).data;
  return { options: d.items.map((m) => ({ id: m.material_id, label: `${m.code} · ${m.canonical_name_fa}` })), next: d.page.next_cursor };
};
export const pickUom: FetchPick = async (_q, _cursor, signal) => {
  const d = (await get4("/materials/uoms", g4.uomList, undefined, signal)).data;
  return { options: d.items.map((u) => ({ id: u.code, label: `${u.label_fa} (${u.code})` })), next: null };
};
export const pickResourceClass = (kind?: string): FetchPick => async (_q, cursor, signal) => {
  const d = (await get4("/engineering/resource-classes", g4.resourcePage, { kind, cursor, page_size: SIZE }, signal)).data;
  return { options: d.items.map((r) => ({ id: r.resource_class_id, label: `${r.label_fa} · ${r.code}` })), next: d.page.next_cursor };
};
export const pickMember: FetchPick = async (_q, cursor, signal) => {
  const d = (await get5("/resources/workforce", g5.memberPage, { cursor, page_size: SIZE }, signal)).data;
  return { options: d.items.map((m) => ({ id: m.member_id, label: m.display_label + offMark(m.status === "ACTIVE") })), next: d.page.next_cursor };
};

/** Another open list of the same records, tried when the first one is closed to the caller or answers 403. */
export interface PickSource {
  permission: string;
  queryKey: readonly unknown[];
  fetchPage: FetchPick;
}
const fa = new Intl.Collator("fa");
/** The server sends these names in the order of the ids: they are read whole and sorted, so that a name can be found. */
export const HR_MEMBERS: PickSource = {
  permission: PERM10.skillRead,
  queryKey: [...K10.ref, "hr-member"],
  fetchPage: async (_q, _cursor, signal) => {
    const d = await fetchAllOptions(async (p) => (await get10("/hr/members", g10.hrMemberPage, p, signal)).data, 20);
    return { options: d.items.map((m) => ({ id: m.id, label: m.member_name + offMark(m.active) })).sort((a, b) => fa.compare(a.label, b.label)), next: null };
  },
};
const skillGroups = (permission: string, path: string): PickSource => ({
  permission,
  queryKey: [...K10.ref, "skill-group", path],
  fetchPage: async (_q, _cursor, signal) => {
    const d = await fetchAllOptions(async (p) => (await get10(path, g10.skillGroupPage, p, signal)).data, 20);
    return { options: d.items.map((g) => ({ id: g.id, label: `${g.name_fa} · ${g.code}${offMark(g.active)}` })).sort((a, b) => fa.compare(a.label, b.label)), next: null };
  },
});
export const SKILL_GROUPS: readonly PickSource[] = [skillGroups(PERM10.skillRead, "/hr/skill-groups"), skillGroups(PERM10.ratePropose, "/costing/skill-groups")];

interface BomPick { bom_revision_id: string; style_revision_id: string }
/** Approved BOM revisions; the style revision of each is remembered so that the form does not ask for it again. */
export const pickBom = (seen: Map<string, string>): FetchPick => async (_q, cursor, signal) => {
  const d = (await get4("/engineering/boms", g4.bomRevPage, { status: "APPROVED", cursor, page_size: SIZE }, signal)).data;
  for (const b of d.items as BomPick[]) seen.set(b.bom_revision_id, b.style_revision_id);
  return { options: d.items.map((b) => ({ id: b.bom_revision_id, label: `${b.bom_no} — نسخه ${toFaDigits(b.revision_no)}` })), next: d.page.next_cursor };
};
export const pickOpc = (style: string): FetchPick => async (_q, cursor, signal) => {
  const d = (await get4("/engineering/opc", g4.opcRevPage, { status: "APPROVED", style_revision_id: style || undefined, cursor, page_size: SIZE }, signal)).data;
  return { options: d.items.map((o) => ({ id: o.opc_revision_id, label: `${o.opc_no} — نسخه ${toFaDigits(o.revision_no)}` })), next: d.page.next_cursor };
};

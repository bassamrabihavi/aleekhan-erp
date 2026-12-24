// What an estimate is calculated on, by name (10.3f, P10-D15 PROVISIONAL). The server gives names, numbers and ids only,
// and only to a holder of costing.estimate.manage; replaced revisions are not in its list.
import { useQuery } from "@tanstack/react-query";

import { g10, get10, K10, type BasisNames, type EstimateBasis } from "../api/phase10";
import { toFaDigits } from "./format";

export interface Basis { style_revision_id: string; bom_revision_id: string; opc_revision_id: string; names?: BasisNames }
export const asBasis = (b: EstimateBasis): Basis => ({ style_revision_id: b.id, bom_revision_id: b.bom_revision_id, opc_revision_id: b.opc_revision_id, names: b.names });

export const BASES = "/costing/estimate-bases";
const ltr = (code: string): string => `\u2066${code}\u2069`; // isolated: an <option> cannot hold a <bdi>
export const revisionNames = (n: BasisNames): string => `${ltr(`BOM ${n.bom_no}`)} نسخه ${toFaDigits(n.bom_revision_no)} + ${ltr(`OPC ${n.opc_no}`)} نسخه ${toFaDigits(n.opc_revision_no)}`;
export const styleNames = (n: BasisNames): string => `${n.style_name_fa} (نسخه ${toFaDigits(n.style_revision_no)})`;
export const basisName = (n: BasisNames): string => `${styleNames(n)} · ${revisionNames(n)}`;

/** The present basis of the style of an estimate; at most one, by the database. It is asked again after every calculation. */
export const usePresentBasis = (styleRevisionId: string, enabled: boolean) => useQuery({
  queryKey: [...K10.estimates, "present-basis", styleRevisionId],
  enabled,
  staleTime: 0,
  queryFn: async ({ signal }) => (await get10(BASES, g10.estimateBasisPage, { style_of_revision_id: styleRevisionId, page_size: 1 }, signal)).data.items[0] ?? null,
});

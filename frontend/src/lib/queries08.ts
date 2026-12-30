// Shared PHASE_08 reads and calls of page 24 (kept out of the component files for react-refresh).
import { g6, type QualityHold } from "../api/phase06";
import { g8, K8, PERM8, send8 } from "../api/phase08";
import { useAuth } from "../auth/context";
import { useAllPages } from "./queries06";

/** The inspections of one lot, newest first (whole list). */
export function useLotInspections(lotId: string) {
  const { can } = useAuth();
  const q = useAllPages([...K8.inspections, "lot"], "/quality/inspections", g8.inspectionPage, { material_lot_id: lotId }, can(PERM8.inspectionRead));
  const items = [...(q.data?.items ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return { ...q, items };
}

/** Starts the inspection of a lot; the answer opens it. */
export function startInspection(lotId: string, key: string) {
  return send8("/quality/incoming-inspections", g8.inspection, { material_lot_id: lotId }, key);
}

/** The end of one hold on the hold page: what no open inspection decides (server: DEC-151). */
export function endHold(h: QualityHold, disposition: "RELEASE" | "REJECT_LOT", note: string, key: string) {
  return send8(`/qa/material-holds/${h.quality_hold_id}/release`, g6.hold, { disposition, note }, key, h.row_version);
}

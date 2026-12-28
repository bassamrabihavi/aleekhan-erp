// Who reviews an estimate (10.3h, P10-D16 PROVISIONAL): the server says FINANCE or OWNER, never why, and the pages do not
// guess a reason. The amounts of an OWNER estimate reach the owner only with a fresh MFA, and the server logs each such
// read: they are asked for by a click, not kept after the page is left, and taken off the screen when the MFA is old.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";

import { ApiError } from "../api/client";
import { K10, PERM10, type Estimate } from "../api/phase10";
import { useAuth } from "../auth/context";
import { useAction10 } from "./action10";

/** The window of a fresh MFA (DEC-051: 15 minutes). */
export const AMOUNTS_VISIBLE_MS = 15 * 60_000;

const REVIEWERS = {
  FINANCE: { role: "finance_manager", name: "مدیر مالی" },
  OWNER: { role: "owner_admin", name: "مالک" },
} as const;
export const reviewerName = (e: Pick<Estimate, "review_by">): string | null => (e.review_by ? REVIEWERS[e.review_by].name : null);

/** Does the caller hold the role that reviews estimates of this kind? The server decides again in the review. */
export function useReviewer(): (by: Estimate["review_by"]) => boolean {
  const { can, rolesFor } = useAuth();
  return (by) => !!by && can(PERM10.estimateReview) && rolesFor(PERM10.estimateReview).has(REVIEWERS[by].role);
}

// The answers do not name the maker. What this person made here, or was refused as its maker, is not offered to him.
const made = new Set<string>();
const listeners = new Set<() => void>();
const listen = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export function markMade(userId: string | undefined, estimateId: string): void {
  made.add(`${userId ?? ""} ${estimateId}`);
  for (const f of listeners) f();
}
export const useIsMade = (userId: string | undefined, estimateId: string): boolean => useSyncExternalStore(listen, () => made.has(`${userId ?? ""} ${estimateId}`));

const strip = (e: Estimate): Estimate => {
  if (e.review_by !== "OWNER" || e.total_amount_rial === undefined) return e;
  const out = { ...e };
  delete out.total_amount_rial;
  delete out.unit_cost_rial;
  delete out.lines;
  return out;
};
/** Takes the amounts of OWNER estimates out of every answer that is held. */
export function dropAmounts(qc: QueryClient): void {
  qc.setQueriesData<{ data?: Estimate; items?: Estimate[] }>({ queryKey: [...K10.estimates, "one"] }, (d) => (d?.data ? { ...d, data: strip(d.data) } : d));
  qc.setQueriesData<{ data?: Estimate; items?: Estimate[] }>({ queryKey: [...K10.estimates, "list"] }, (d) => (d?.items ? { ...d, items: d.items.map(strip) } : d));
}

export interface OwnerAmounts {
  /** The amounts of this estimate are his to see, but they are not on the page. */
  locked: boolean;
  pending: boolean;
  error: unknown;
  show: () => void;
}

/** `read` asks for the estimate again. Without a fresh MFA its answer has no amounts: then the code is asked for, once. */
export function useOwnerAmounts(e: Estimate | null, list: readonly Estimate[], read: () => Promise<Estimate | undefined>): OwnerAmounts {
  const qc = useQueryClient();
  const action = useAction10();
  const mine = useReviewer()("OWNER");
  const held = mine && [e, ...list].some((x) => x?.review_by === "OWNER" && x.total_amount_rial !== undefined);
  useEffect(() => {
    if (!held) return;
    const t = setTimeout(() => { dropAmounts(qc); }, AMOUNTS_VISIBLE_MS);
    return () => { clearTimeout(t); };
  }, [held, qc]);
  return {
    locked: mine && e?.review_by === "OWNER" && e.total_amount_rial === undefined,
    pending: action.pending,
    error: action.error,
    show: () => void action.run(async () => {
      const got = await read();
      if (got?.total_amount_rial === undefined) throw new ApiError({ kind: "problem", status: 401, code: "MFA_REQUIRED", messageFa: "مبلغ‌ها بدون کد تازه MFA نشان داده نمی‌شوند." });
    }, [[...K10.estimates, "list"]]),
  };
}

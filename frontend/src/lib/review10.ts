// Who reviews an estimate (10.3h, 10.3k, P10-D16 PROVISIONAL): the server says FINANCE or OWNER in `review_by`, never why,
// and whether this person may do it in `may_review`. The pages guess neither. How long hidden amounts stay: amounts10.ts.
import { ApiError } from "../api/client";
import type { QueryKey } from "@tanstack/react-query";

import { PERM10, type Estimate } from "../api/phase10";
import { useAuth } from "../auth/context";
import { useAction10 } from "./action10";
import { amountsClosed, openAmounts } from "./amounts10";

const REVIEWERS = {
  FINANCE: { role: "finance_manager", name: "مدیر مالی" },
  OWNER: { role: "owner_admin", name: "مالک" },
} as const;
export const reviewerName = (e: Pick<Estimate, "review_by">): string | null => (e.review_by ? REVIEWERS[e.review_by].name : null);

/** Does the caller hold the role that reviews estimates of this kind? Only for the texts; `may_review` decides. */
export function useReviewer(): (by: Estimate["review_by"]) => boolean {
  const { can, rolesFor } = useAuth();
  return (by) => !!by && can(PERM10.estimateReview) && rolesFor(PERM10.estimateReview).has(REVIEWERS[by].role);
}

/** Can a fresh MFA show this person the amounts of an estimate that Finance does not see? */
export function useSeesHidden(): boolean {
  const { can } = useAuth();
  return can(PERM10.marginRead) && can(PERM10.payRead);
}

export interface HiddenAmounts {
  /** The amounts are this person's to see, but they are not on the page. */
  locked: boolean;
  pending: boolean;
  error: unknown;
  show: () => void;
}
export const notShown = (messageFa: string): ApiError => new ApiError({ kind: "problem", status: 409, code: "AMOUNTS_NOT_SHOWN", messageFa });

/** `read` asks the server again and says whether the amounts came; `more` = what is read again after that. Without a fresh MFA they do not: then the code is
 * asked for, once. */
export function useHiddenAmounts(locked: boolean, read: () => Promise<boolean>, more: QueryKey[]): HiddenAmounts {
  const action = useAction10();
  return {
    locked,
    pending: action.pending,
    error: action.error,
    show: () => void action.run(async () => {
      openAmounts();
      if (await read()) return;
      const why = amountsClosed(); // too old, here or at the server, is the one case that a code helps
      if (why === "unread") throw notShown("زمان آخرین کد شما از سرور خوانده نشد و بدون آن مبلغ‌ها نشان داده نمی‌شود. چند لحظه بعد دوباره بخواهید.");
      if (why === "left") throw notShown("با ترک، قفل یا چاپ صفحه مبلغ‌ها پنهان شد؛ دوباره بخواهید.");
      throw new ApiError({ kind: "problem", status: 401, code: "MFA_REQUIRED", messageFa: "مبلغ‌ها بدون کد تازه MFA نشان داده نمی‌شوند." });
    }, more),
  };
}

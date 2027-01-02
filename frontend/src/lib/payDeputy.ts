// The roles that decide a pay change in place of the holder of a stage, when it is about himself (P10-D18, P10-D20). The server goes by the
// permission, not by the code of the role (phase10_role_is_pay_deputy), and so do the pages. The owner never approves
// such an assignment alone, also not for the first holder: DEC-055 does not apply to them.
import { useQuery } from "@tanstack/react-query";

import { guards, read, type Role } from "../api/phase01";
import { PERM10, type PayStage } from "../api/phase10";
import { useAuth } from "../auth/context";
import { QK, useRoleOptions } from "./queries";

/** The one place that knows which stage has a deputy (P10-D18, P10-D20); every text is made of the name of the stage's holder
 * (STAGE_DECIDER). */
export const DEPUTY_PERM: Partial<Record<PayStage, string>> = { PERFORMANCE_REVIEW: PERM10.payPerformanceDeputise, HR_REVIEW: PERM10.payHrDeputise, MANAGEMENT_APPROVAL: PERM10.payManagementDeputise };
const DEPUTY_RIGHTS: ReadonlySet<string> = new Set(Object.values(DEPUTY_PERM));
export const isPayDeputy = (role: Pick<Role, "permissions"> | undefined): boolean => role?.permissions.some((p) => DEPUTY_RIGHTS.has(p)) ?? false;
const STAGE_RIGHTS: ReadonlySet<string> = new Set([PERM10.payPerformanceDecide, PERM10.payHrDecide, PERM10.payManagementDecide]);
export const holdsPayStage = (role: Pick<Role, "permissions"> | undefined): boolean => role?.permissions.some((p) => STAGE_RIGHTS.has(p)) ?? false;

/** Said where such a role is given and where its approval waits. */
export const DEPUTY_SECOND = "این نقش جانشین تأیید تغییر حقوق است؛ انتساب آن را، حتی برای نخستین دارنده، همیشه نفر دوم تأیید می‌کند و تأیید اولیه مالک (DEC-055) برای آن نیست.";
/** REV-1566, REV-1611: one person decides one stage of a request, so nobody is both a deputy and the holder of a stage. The server refuses
 * the second of the two assignments (PAY_DEPUTY_HOLDS_STAGE); each text stands where that second one can be given. */
export const DEPUTY_NO_STAGE = "قاعده: جانشین تأیید حقوق هیچ‌یک از سه مرحله تأیید حقوق (مدیر تولید، مدیر منابع انسانی، مالک) را بر عهده ندارد و سامانه انتساب خلاف آن را نمی‌پذیرد؛ چون هر نفر درباره یک درخواست فقط در یک مرحله تصمیم می‌گیرد. اگر این شخص یکی از آن‌ها را دارد، شخص دیگری را برگزینید یا اول آن نقش را لغو کنید.";
export const STAGE_NO_DEPUTY = "قاعده: کسی که جانشین تأیید حقوق است این نقش را نمی‌گیرد و سامانه انتساب خلاف آن را نمی‌پذیرد؛ چون این نقش در یکی از سه مرحله تأیید حقوق تصمیم می‌گیرد و هر نفر درباره یک درخواست فقط در یک مرحله. اگر این شخص جانشین است، اول نقش جانشینی او را لغو کنید یا شخص دیگری را برگزینید.";
export const DEPUTY_GLOBAL = "این نقش فقط با دامنه سراسری اثر دارد.";

/** Is this waiting assignment one of a deputy? null = not known yet. When it cannot be read, the answer is «no» and the server
 * decides, so that the first holder of every other role can still be approved. */
export function useDeputyAssignment(assignmentId: string, enabled: boolean): boolean | null {
  const { can } = useAuth();
  const may = enabled && can("platform.identity.assignment.read") && can("platform.identity.role.read");
  const roles = useRoleOptions(may);
  const one = useQuery({
    queryKey: [...QK.assignments, "one", assignmentId],
    enabled: may,
    queryFn: async ({ signal }) => (await read(`/admin/role-assignments/${assignmentId}`, guards.assignment, undefined, signal)).data,
  });
  if (!may || roles.isError || one.isError) return false;
  if (!roles.data || !one.data) return null;
  const { role_id } = one.data;
  return isPayDeputy(roles.data.items.find((r) => r.role_id === role_id));
}

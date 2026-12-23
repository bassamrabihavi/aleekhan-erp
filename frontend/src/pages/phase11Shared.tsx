// Shared presentation of the PHASE_11 pages (11.5): the page strip, the note of an open decision and an action that is
// shown in every case - enabled for a holder of its permission, otherwise disabled with the reason. Used by pages 36
// and 47 (part A); meant for pages 42 and 45 (part B) too.
import type { ReactNode } from "react";

import { useAuth } from "../auth/context";
import { DisabledAction } from "../components/Phase02";
import { DECISION_FA11 } from "../lib/labels11";
import { PERM11 } from "../api/phase11";

/** «منتظر تصمیم کارفرما» next to an action that the server refuses until the decision is made. Not an error. */
export function WaitingNote({ decision, children, testId = "waiting-note" }: { decision: string; children?: ReactNode; testId?: string }) {
  return (
    <p className="gatenote" data-testid={testId}>
      منتظر تصمیم کارفرما (<bdi dir="ltr">{decision}</bdi>): {DECISION_FA11[decision] ?? "موضوع تصمیم در دفتر تصمیم‌ها"}.{children ? <> {children}</> : null}
    </p>
  );
}

/** A role-sensitive action: never hidden. `blocked` = another reason why it cannot be used now. */
export function Action11({ label, perm, blocked, onClick, testId, tone = "outline" }: { label: string; perm: string; blocked?: string | null | undefined; onClick: () => void; testId: string; tone?: "primary" | "outline" | "danger" }) {
  const { can } = useAuth();
  const why = !can(perm) ? `مجوز ${perm} را ندارید. تقسیم این مجوزها منتظر تصمیم کارفرما (DEC-134) است.` : blocked;
  if (why) return <DisabledAction label={label} reason={why} primary={tone === "primary"} testId={`${testId}-disabled`} />;
  const cls = tone === "primary" ? "btn btn--primary btn--compact" : tone === "danger" ? "btn btn--danger-outline btn--compact" : "btn btn--outline btn--compact";
  return (
    <button type="button" className={cls} onClick={onClick} data-testid={testId}>
      {label}
    </button>
  );
}

const TABS: readonly (readonly [string, string, string, readonly string[]])[] = [
  ["ops", "#/ops", "سلامت و پردازش‌ها (۳۶)", [PERM11.healthRead, PERM11.jobRead, PERM11.integrityRead]],
  ["parameters", "#/parameters", "پارامترها (۴۲)", ["platform.config.parameter.read"]],
  ["security", "#/security", "کاربران و امنیت (۴۶)", ["platform.identity.user.read", "platform.identity.role.read", "platform.identity.assignment.read"]],
  ["rules", "#/rules", "داده‌های پایه و قوانین (۴۷)", [PERM11.ruleRead]],
];

/** Sub-navigation between the platform pages (the catalogue's page strip, built as real links). */
export function P11Tabs({ current }: { current: "ops" | "rules" }) {
  const { canAny } = useAuth();
  return (
    <nav className="pagetabs" aria-label="صفحه‌های مدیریت سامانه" data-testid="p11-tabs">
      {TABS.filter(([key, , , perms]) => key === current || canAny(perms)).map(([key, href, label]) =>
        key === current ? (
          <span key={key} className="pagetabs__item" aria-current="page">{label}</span>
        ) : (
          <a key={key} href={href} className="pagetabs__item">{label}</a>
        ),
      )}
    </nav>
  );
}

// Shared presentation of the PHASE_11 pages (11.5): the page strip, the note of an open decision and an action that is
// shown in every case - enabled for a holder of its permission, otherwise disabled with the reason. Used by pages 36,
// 42, 45 and 47.
import { useEffect, useRef, useState, type ReactNode } from "react";

import { useAuth } from "../auth/context";
import { DisabledAction } from "../components/Phase02";
import { toFaDigits } from "../lib/format";
import { DECISION_FA11 } from "../lib/labels11";
import type { Older } from "../lib/queries11";
import { rowsInView } from "../lib/rowsInView";
import { AI_ANY, OWNER_ROLE, PERM11 } from "../api/phase11";

/** REV-1181: true today, on page 42 and in its dialogs. Remove it (and its uses) when the module forms read the layouts. */
export const NOT_IN_FORMS = "هنوز هیچ فرمی از این چیدمان‌ها و فیلدها استفاده نمی‌کند.";

/** «منتظر تصمیم کارفرما» next to an action that the server refuses until the decision is made. Not an error. */
export function WaitingNote({ decision, children, testId = "waiting-note" }: { decision: string; children?: ReactNode; testId?: string }) {
  return (
    <p className="gatenote" data-testid={testId}>
      منتظر تصمیم کارفرما (<bdi dir="ltr">{decision}</bdi>): {DECISION_FA11[decision] ?? "موضوع تصمیم در دفتر تصمیم‌ها"}.{children ? <> {children}</> : null}
    </p>
  );
}

/** A recommendation that is applied because the employer has not answered yet (DEC-068); a later answer wins. */
export function DefaultNote({ decision, children, testId }: { decision: string; children: ReactNode; testId?: string | undefined }) {
  return (
    <p className="gatenote" data-testid={testId}>
      پیش‌فرض موقت تا پاسخ کارفرما (<bdi dir="ltr">{decision}</bdi>): {children}
    </p>
  );
}

/** Why the reader may not decide on a revision that was put back. */
export const RESTORED_OWN = `شما این نسخه را برگردانده‌اید یا در نوشتن محتوای آن نقش داشته‌اید؛ نفر دوم تصمیم می‌گیرد و مالک هم استثنا نیست (DEC-135).`;

/** Shown with a version that can be put back. */
export function RestoreNote({ testId }: { testId: string }) {
  return <p className="gatenote" data-testid={testId}>بازگشت، نسخه‌ای تازه و «منتظر تأیید» می‌سازد؛ نفر دوم آن را تأیید و منتشر می‌کند و تا آن زمان نسخه جاری می‌ماند (DEC-135).</p>;
}

/** DEC-144 (a), approved by the employer: said wherever a scope is chosen or read. */
export const SCOPE_ORDER = "اگر چند دامنه یک قاعده هم‌زمان جور باشد، دامنه ریزتر به‌کار می‌رود: استایل، محصول، خط، واحد، کارخانه (DEC-144).";
export function ScopeOrderNote({ testId }: { testId: string }) {
  return <p className="gatenote" data-testid={testId}>{SCOPE_ORDER}</p>;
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

/** An action of the owner alone (switch of the assistant, budget, taking a tool away). Everybody else sees it disabled. */
export function OwnerAction({ blocked, ...rest }: Parameters<typeof Action11>[0]) {
  const { rolesFor } = useAuth();
  const owner = rolesFor(rest.perm).has(OWNER_ROLE);
  if (owner) return <Action11 {...rest} blocked={blocked} />;
  return <DisabledAction label={rest.label} reason="فقط مالک سامانه این کار را انجام می‌دهد؛ مجوز به‌تنهایی کافی نیست." primary={rest.tone === "primary"} testId={`${rest.testId}-disabled`} />;
}

/** Under a history that is not complete: how many versions are shown, and the next older ones. */
export function OlderRows({ shown, older }: { shown: number; older: Older<unknown> }) {
  if (!older.more) return null;
  return (
    <div className="actions6" data-testid="older-rows">
      <span className="field__hint" role="status">{older.failed ? "نسخه‌های قدیمی‌تر دریافت نشد." : `فقط ${toFaDigits(shown)} نسخه تازه‌تر نشان داده شده است.`}</span>
      <button type="button" className="btn btn--outline btn--compact" disabled={older.pending} onClick={older.load} data-testid="older-load">{older.pending ? "در حال دریافت…" : older.failed ? "دوباره" : "نسخه‌های قدیمی‌تر"}</button>
    </div>
  );
}

/** Placed right after a list with a height limit: says how many rows are in view, so a cut list never looks complete. */
export function CutHint({ what = "ردیف" }: { what?: string }) {
  const me = useRef<HTMLParagraphElement>(null);
  const [cut, setCut] = useState<{ seen: number; all: number } | null>(null);
  useEffect(() => {
    const box = me.current?.previousElementSibling;
    if (!(box instanceof HTMLElement)) return;
    const look = () => {
      const now = rowsInView(box);
      setCut((old) => (old?.seen === now?.seen && old?.all === now?.all ? old : now));
    };
    look();
    box.addEventListener("scroll", look, { passive: true });
    const size = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(look);
    size?.observe(box);
    if (box.firstElementChild) size?.observe(box.firstElementChild);
    return () => {
      box.removeEventListener("scroll", look);
      size?.disconnect();
    };
  });
  return (
    <p ref={me} className="cuthint11" data-testid="cut-hint" hidden={cut === null}>
      {cut ? `${toFaDigits(cut.seen)} از ${toFaDigits(cut.all)} ${what} در دید است؛ بقیه با اسکرول همین فهرست.` : ""}
    </p>
  );
}

const TABS: readonly (readonly [string, string, string, readonly string[]])[] = [
  ["ops", "#/ops", "سلامت و پردازش‌ها (۳۶)", [PERM11.healthRead, PERM11.jobRead, PERM11.integrityRead]],
  ["parameters", "#/parameters", "پارامترها و چیدمان (۴۲)", [PERM11.parameterRead, PERM11.layoutRead, PERM11.fieldRead]],
  ["assistant", "#/assistant", "دستیار هوشمند (۴۵)", AI_ANY],
  ["security", "#/security", "کاربران و امنیت (۴۶)", ["platform.identity.user.read", "platform.identity.role.read", "platform.identity.assignment.read"]],
  ["rules", "#/rules", "داده‌های پایه و قوانین (۴۷)", [PERM11.ruleRead]],
];

/** Sub-navigation between the platform pages (the catalogue's page strip, built as real links). */
export function P11Tabs({ current }: { current: "ops" | "rules" | "parameters" | "assistant" }) {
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

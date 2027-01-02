// Shared PHASE_06 presentation (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.0): the Rahkaran snapshot freshness banner
// (WH-01: FRESH / STALE / UNKNOWN, the threshold basis incl. TECHNICAL_DEFAULT, the SAME_AS_OF flag, the open
// decisions), the gate note of a rule that is not approved («در انتظار تصمیم DEC-xxx»), the honest state of a PLANNED
// operation, a WITHHELD-permission action, material / location references and the warehouse page strip.
import type { ReactNode } from "react";

import { DECISIONS6, PERM6, withheldReason, type SnapshotBanner } from "../api/phase06";
import { useAuth } from "../auth/context";
import { DisabledAction } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { BASIS, DECISION_FA, FRESHNESS, gateText, shortId, SNAPSHOT_FLAG } from "../lib/labels06";
import { materialOf, useMaterials, useSnapshotBanner, type Paged } from "../lib/queries06";
import { Pager } from "./SecurityPage";

/** The banner's decision note: an OPEN decision is «در انتظار تصمیم …»; an APPROVED one that the server still names
 * (DEC-016 (c): the allowed age is owed by the employer) says the rule is approved and only its number is missing. */
function bannerDecisions(ids: readonly string[]): string {
  const open = ids.filter((d) => DECISIONS6[d]?.state !== "APPROVED");
  const approved = ids.filter((d) => DECISIONS6[d]?.state === "APPROVED");
  return [
    open.length > 0 ? `در انتظار تصمیم ${gateText(open)}` : "",
    approved.length > 0 ? `${approved.join("، ")} مصوب است؛ عدد سن مجاز Snapshot هنوز تعیین نشده و پیش‌فرض فنی به کار می‌رود` : "",
  ].filter(Boolean).join(" · ");
}

/** The banner itself (pure; used by the pages and the unit tests). `plain`: no decision number and no machine word. */
export function FreshnessBanner({ banner, compact = false, plain = false }: { banner: SnapshotBanner; compact?: boolean; plain?: boolean }) {
  const f = toneLabel(FRESHNESS, banner.freshness);
  const cls = banner.freshness === "STALE" ? "snapbanner snapbanner--stale" : banner.freshness === "UNKNOWN" ? "snapbanner snapbanner--unknown" : "snapbanner";
  return (
    <div className={compact ? `${cls} snapbanner--compact` : cls} role="status" data-testid="snapshot-banner" data-freshness={banner.freshness} title={compact && !plain && banner.blocked_by_decisions.length > 0 ? bannerDecisions(banner.blocked_by_decisions) : undefined}>
      <span className="snapbanner__main">
        {plain ? "آخرین موجودی دریافتی از راهکاران" : "آخرین Snapshot راهکاران"}: {banner.as_of ? <time dateTime={banner.as_of}>{formatJalaliDateTime(banner.as_of)}</time> : "ثبت‌شده‌ای نیست"}{" "}
        <StatusChip tone={f.tone} label={f.label} testId="snapshot-freshness" />
      </span>
      <span className="snapbanner__meta" data-testid="snapshot-basis" data-basis={banner.threshold_basis}>
        {compact ? null : <>آستانه تازگی: {banner.threshold_hours ? `${toFaDigits(banner.threshold_hours)} ساعت` : "نامعلوم"} · </>}{BASIS[banner.threshold_basis] ?? banner.threshold_basis}
      </span>
      {banner.flags.map((x) => (
        <span key={x} className="chip chip--warning chip--inline" data-testid={`snapshot-flag-${x.toLowerCase()}`}>{plain ? (x === "SAME_AS_OF" ? "هم‌تاریخ با دریافت دیگر" : "نیاز به بررسی") : SNAPSHOT_FLAG[x] ?? x}</span>
      ))}
      {banner.blocked_by_decisions.length > 0 && !compact ? (
        <span className="snapbanner__meta" data-testid="snapshot-decisions">{bannerDecisions(banner.blocked_by_decisions)}</span>
      ) : null}
    </div>
  );
}

/** The banner of the current ACCOUNTED snapshot (listSourceSnapshots), with its loading / error / permission states. */
export function SnapshotFreshness({ compact = false, plain = false }: { compact?: boolean; plain?: boolean }) {
  const { can } = useAuth();
  const q = useSnapshotBanner();
  if (!can(PERM6.snapshotRead)) {
    return <p className="snapbanner snapbanner--unknown" role="status" data-testid="snapshot-banner" data-freshness="NO_ACCESS">تازگی Snapshot راهکاران برای نقش شما قابل مشاهده نیست.</p>;
  }
  if (q.isPending) return <p className="snapbanner snapbanner--unknown state--loading" role="status" data-testid="snapshot-banner-loading">در حال دریافت تازگی Snapshot…</p>;
  if (!q.data) return <p className="snapbanner snapbanner--stale" role="alert" data-testid="snapshot-banner" data-freshness="ERROR">تازگی Snapshot دریافت نشد؛ داده موجودی را بدون تاریخ معتبر فرض نکنید.</p>;
  return <FreshnessBanner banner={q.data.banner} compact={compact} plain={plain} />;
}

/** «در انتظار تصمیم DEC-xxx» next to an action whose rule gate is closed (the server answers 409 RULE_NOT_APPROVED).
 * `compact`: the decision ids only (the topics stay in the tooltip and in the 409 refusal of the action). */
export function GateNote({ decisions, testId = "gate-note", compact = false }: { decisions: readonly string[]; testId?: string; compact?: boolean }) {
  if (decisions.length === 0) return null;
  const topics = decisions.map((d) => DECISION_FA[d] ?? "").filter(Boolean).join("؛ ");
  const ids = decisions.map((d) => <bdi key={d} dir="ltr">{d}</bdi>).reduce<ReactNode[]>((a, x, i) => (i === 0 ? [x] : [...a, "، ", x]), []);
  return (
    <p className="gatenote" data-testid={testId} title={compact ? topics : undefined}>
      در انتظار تصمیم {ids}{compact ? " — سرور فعلاً رد می‌کند." : `: ${topics} — سرور این اقدام را تا تصمیم کارفرما رد می‌کند.`}
    </p>
  );
}

/** A PLANNED operation of the contract: an honest «هنوز در دسترس نیست» with its reason, never sample data. */
export function PlannedState({ title, reason, testId = "planned-state" }: { title: string; reason: string; testId?: string }) {
  return (
    <div className="state state--planned" role="status" data-testid={testId}>
      <p className="state__title">{title} — هنوز در دسترس نیست.</p>
      <p className="state__hint">{reason}</p>
    </div>
  );
}

/** An action behind a WITHHELD permission of matrix v6.2 (granted to nobody): disabled with the reason. Nothing when
 * the caller holds the permission (the page renders the real action instead). */
export function WithheldAction({ label, perm, testId, primary = false }: { label: string; perm: string; testId?: string; primary?: boolean }) {
  const { can } = useAuth();
  const why = can(perm) ? null : (withheldReason(perm) ?? "نقش شما اجازه این کار را ندارد.");
  return why ? <DisabledAction label={label} reason={why} primary={primary} {...(testId ? { testId } : {})} /> : null;
}

/** Material code (and name) when the caller may read materials; otherwise its short id, never a guessed name. */
export function MaterialRef({ id, withName = false }: { id: string | null | undefined; withName?: boolean }) {
  const m = useMaterials();
  const it = materialOf(m.data?.items, id);
  if (!it) return <code dir="ltr" className="code-id" title={id ?? undefined}>{shortId(id)}</code>;
  return (
    <>
      <bdi dir="ltr">{it.code}</bdi>
      {withName ? <small className="cell-sub" title={it.canonical_name_fa}>{it.canonical_name_fa}</small> : null}
    </>
  );
}

const P6_TABS: readonly (readonly [string, string, string, string])[] = [
  ["stock", "#/warehouse/stock", "موجودی و شمارش (۴۹)", PERM6.stockRead],
  ["qa", "#/qa/materials", "QA مواد (۲۴)", PERM6.holdRead],
  ["imports", "#/integration/imports", "ورود اطلاعات راهکاران (۴۳)", PERM6.importRead],
  ["recon", "#/integration/reconciliation", "مغایرت و تطبیق (۴۴)", PERM6.reconRead],
  ["separations", "#/warehouse/separations", "جداسازی (۱۸)", PERM6.reservationRead],
  ["gaps", "#/warehouse/gaps", "پرونده GAP (۱۹)", PERM6.gapRead],
  ["requirements", "#/supply/requirements", "نیازسنجی (۲۰)", PERM6.requirementRead],
];

/** Sub-navigation between the PHASE_06 warehouse pages (the catalogue's page strip, built as real links). */
export function P6Tabs({ current }: { current: "stock" | "qa" | "imports" | "recon" }) {
  const { can } = useAuth();
  return (
    <nav className="pagetabs" aria-label="صفحه‌های انبار و راهکاران" data-testid="p6-tabs">
      {P6_TABS.filter(([key, , , perm]) => key === current || can(perm)).map(([key, href, label]) =>
        key === current ? (
          <span key={key} className="pagetabs__item" aria-current="page">{label}</span>
        ) : (
          <a key={key} href={href} className="pagetabs__item">{label}</a>
        ),
      )}
    </nav>
  );
}

const PROD_CHIPS: readonly (readonly [string, string, string | null, string])[] = [
  ["21", "مدیریت برش و تحویل دسته‌های تولید", null, "فاز ۷"],
  ["22", "مدیریت اجرای خطوط تولید", "#/production/lines", ""],
  ["23", "ترمینال اپراتور — ثبت سریع عملیات", "#/production/terminal", ""],
  ["24", "تضمین کیفیت مواد و قرنطینه (QA)", "#/qa/materials", ""],
  ["25", "کنترل کیفیت نهایی و درجه‌بندی (QC)", "#/qa/products", ""],
  ["26", "انبار محصول نهایی و تحویل از پروژه", "#/fg/store", ""],
  ["27", "ارسال، حواله و تحویل مشتری", "#/dispatch/shipments", ""],
  ["28", "نمای سرپرست", "#/production/supervisor", ""],
];

/** Page chips 21-28 (catalogue «pagechips» of 21_28): pages of later phases are visibly disabled with their phase. */
export function ProductionChips({ active }: { active: "22" | "23" | "24" | "25" | "26" | "27" | "28" }) {
  return (
    <nav className="p3chips" aria-label="صفحات ۲۱ تا ۲۸" data-fid="page-chips">
      {PROD_CHIPS.map(([n, label, href, phase]) =>
        href ? (
          <a key={n} href={href} className="p3chips__item" aria-current={n === active ? "page" : undefined} title={label} data-fid-item>
            {toFaDigits(n)} · {label}
          </a>
        ) : (
          <button key={n} type="button" className="p3chips__item" disabled title={`${label} — در دست ساخت (${phase})`} data-fid-item>
            {toFaDigits(n)} · {label}
          </button>
        ),
      )}
    </nav>
  );
}

/** «صفحه قبل / بعد» under a cursor-paged table (REV-0651); nothing when the list fits one page. */
export function P6Pager({ paging, next, label }: { paging: Paged; next: string | null | undefined; label?: string }) {
  if (paging.depth === 0 && !next) return null;
  return (
    <div className="p6pager" role="group" aria-label={label ? `صفحه‌بندی ${label}` : "صفحه‌بندی جدول"} data-testid="p6-pager">
      {label ? <span className="p6pager__label">{label}</span> : null}
      <span className="p6pager__at">صفحه {toFaDigits(paging.depth + 1)}{next ? " · ردیف‌های بیشتری هست" : ""}</span>
      <Pager depth={paging.depth} next={next ?? null} onNext={paging.next} onPrev={paging.prev} />
    </div>
  );
}

// Shared PHASE_03 presentation (MOCK_UI_BINDING §8; DEC-061 G-1): KPI cards with an icon (title and number centred),
// framed panels with a numbered heading, the die family tabs (pages 7-10), the page chips 13-20, a die code as
// exact 14 characters (LTR), millimetre text as returned (never re-rounded), honest «not decided» / later-phase
// markers (never a mockup number) and the step rail of a staged process.
import type { ReactNode } from "react";

import { Icon, type IconName } from "./Icon";
import { LATER_TEXT } from "./Phase02";
import { toFaDigits } from "../lib/format";

export { LATER_TEXT };

/** KPI card of the PHASE_03 catalogue: icon, title, value, note; centred (DEC-061 G-1). */
export function IconKpi({ icon, label, value, note, tone, testId }: { icon: IconName; label: string; value: ReactNode; note?: ReactNode; tone?: "good" | "critical" | "later" | "warn" | undefined; testId?: string }) {
  return (
    <li className={tone ? `p3kpi p3kpi--${tone}` : "p3kpi"} data-fid-item data-testid={testId}>
      <span className="p3kpi__icon" aria-hidden="true">
        <Icon name={icon} size={20} />
      </span>
      <span className="p3kpi__label">{label}</span>
      {/* "…" = the count is still loading: marked busy (assistive tech; tests wait for it) */}
      <strong className={value === "…" ? "p3kpi__value state--loading" : "p3kpi__value"} aria-busy={value === "…" ? true : undefined}>{value}</strong>
      {note ? <small className="p3kpi__note">{note}</small> : null}
    </li>
  );
}

/** A framed panel (catalogue «card») that is one fidelity region. */
export function Panel({ fid, title, titleId, actions, children, className, testId, as = "section" }: { fid?: string; title: ReactNode; titleId: string; actions?: ReactNode; children: ReactNode; className?: string; testId?: string; as?: "section" | "aside" }) {
  const Tag = as;
  return (
    <Tag className={className ? `panel p3panel ${className}` : "panel p3panel"} aria-labelledby={titleId} data-fid={fid} data-testid={testId}>
      <div className="p3panel__head">
        <h2 id={titleId}>{title}</h2>
        {actions ? <div className="p3panel__actions">{actions}</div> : null}
      </div>
      {children}
    </Tag>
  );
}

/** Label / value rows inside a panel (dt / dd); values are real fields or an honest dash. */
export function Facts({ rows, testId, cols = 2 }: { rows: { label: string; value: ReactNode; testId?: string }[]; testId?: string; cols?: 1 | 2 | 3 }) {
  return (
    <dl className={`p3facts p3facts--${String(cols)}`} data-testid={testId}>
      {rows.map((r) => (
        <div key={r.label} className="p3facts__row">
          <dt>{r.label}</dt>
          <dd data-testid={r.testId}>{r.value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 14-digit die code: exact characters, LTR; a reserved (not yet confirmed) code is marked as such. */
export function DieCode14({ code, status, testId }: { code: string | null | undefined; status?: string; testId?: string }) {
  if (!code) return <span className="muted">بدون کد</span>;
  return (
    <span className="code14-wrap">
      <bdi dir="ltr" className="code14" data-testid={testId}>
        {code}
      </bdi>
      {status === "RESERVED" ? <span className="p3tag p3tag--warn">رزرو</span> : null}
    </span>
  );
}

/** Millimetre text as returned by the server (decimal TEXT, never re-rounded); null = not recorded. */
export function Mm({ value }: { value: string | null | undefined }) {
  if (value === null || value === undefined || value === "") return <span className="muted">ثبت نشده</span>;
  return (
    <span>
      <bdi dir="ltr">{value}</bdi> mm
    </span>
  );
}

/** An open business decision: the figure is not computed until the employer decides (RULE_NOT_APPROVED). */
export function NotDecided({ decision, text = "قاعده تصویب نشده" }: { decision: string; text?: string }) {
  return (
    <span className="p3notdecided" data-testid="not-decided">
      {text} · <bdi dir="ltr">{decision}</bdi>
    </span>
  );
}

/** Later-phase text inside a region (fidelity: the honest «در دست ساخت» placeholder). */
export function LaterNote({ phase, detail }: { phase: string; detail?: string }) {
  return (
    <div className="p3later" data-testid="later-note">
      <p className="p3later__text">{LATER_TEXT}</p>
      {detail ? <p className="p3later__detail">{detail}</p> : null}
      <p className="p3later__meta">
        فاز مالک: <bdi dir="ltr">{phase}</bdi>
      </p>
    </div>
  );
}

/** Die family navigation (pages 7, 8, 9, 10; catalogue tab bar). */
export function DieTabs({ active, dieId }: { active: "dxf" | "registry" | "die" | "similar" | "supply"; dieId?: string | null }) {
  const tabs: { id: typeof active; label: string; href: string | null }[] = [
    { id: "dxf", label: "استخراج از DXF", href: "#/engineering/dxf" },
    { id: "registry", label: "بانک و کدگذاری تیغه‌ها", href: "#/engineering/dies" },
    { id: "die", label: "پرونده تیغه", href: dieId ? `#/engineering/dies/${dieId}` : null },
    { id: "similar", label: "جستجوی تیغه مشابه", href: "#/engineering/similar" },
    { id: "supply", label: "آمادگی و انبارک", href: "#/supply/fabrication" },
  ];
  return (
    <nav className="p3tabs" aria-label="بخش‌های تیغه" data-fid="page-tabs">
      {tabs.map((t) =>
        t.href ? (
          <a key={t.id} href={t.href} className="p3tabs__item" aria-current={t.id === active ? "page" : undefined} data-fid-item>
            {t.label}
          </a>
        ) : (
          <button key={t.id} type="button" className="p3tabs__item" disabled title="ابتدا یک تیغه را از بانک انتخاب کنید" data-fid-item>
            {t.label}
          </button>
        ),
      )}
    </nav>
  );
}

/** Page chips 13-20 (catalogue «pagechips»); pages of later phases are visibly disabled with their reason (15 and 16
 * are built in PHASE_04 / 04.5). */
export type EngChip = "13" | "14" | "15" | "16" | "17" | "18" | "19" | "20";

export function EngineeringChips({ active }: { active: EngChip }) {
  const chips: { n: string; label: string; href: string | null; phase?: string }[] = [
    { n: "13", label: "مدیریت مقر و جیگ", href: "#/engineering/jigs" },
    { n: "14", label: "نقشه و عملیات لیویس", href: "#/engineering/skiving" },
    { n: "15", label: "ویرایشگر BOM و کنترل معنایی", href: "#/engineering/bom" },
    { n: "16", label: "مسیر عملیات و OPC", href: "#/engineering/opc" },
    { n: "17", label: "بسته فنی و آزادسازی مهندسی", href: "#/engineering/packages" },
    // PHASE_06 (06.5): built
    { n: "18", label: "جداسازی و رزرو مواد", href: "#/warehouse/separations" },
    { n: "19", label: "کسری‌ها و پرونده GAP", href: "#/warehouse/gaps" },
    { n: "20", label: "نیازسنجی و تأمین تجمیعی", href: "#/supply/requirements" },
  ];
  return (
    <nav className="p3chips" aria-label="صفحات ۱۳ تا ۲۰" data-fid="page-chips">
      {chips.map((c) =>
        c.href ? (
          <a key={c.n} href={c.href} className="p3chips__item" aria-current={c.n === active ? "page" : undefined} data-fid-item>
            {toFaDigits(c.n)} · {c.label}
          </a>
        ) : (
          <button key={c.n} type="button" className="p3chips__item" disabled title={`در دست ساخت — ${c.phase ?? ""}`} data-fid-item>
            {toFaDigits(c.n)} · {c.label}
          </button>
        ),
      )}
    </nav>
  );
}

/** A staged process (numbered circles): done / current / pending from real state only. */
export function StepRail({ steps, current, label, testId }: { steps: string[]; current: number | null; label: string; testId?: string }) {
  return (
    <ol className="p3steps" aria-label={label} data-testid={testId}>
      {steps.map((s, i) => {
        const n = i + 1;
        const state = current === null ? "todo" : n < current ? "done" : n === current ? "now" : "todo";
        return (
          <li key={s} className={`p3steps__item p3steps__item--${state}`} aria-current={state === "now" ? "step" : undefined} data-fid-item>
            <span className="p3steps__dot" aria-hidden="true">
              {state === "done" ? <Icon name="check" size={16} /> : state === "now" ? <Icon name="clock" size={16} /> : <span className="p3steps__n">{toFaDigits(n)}</span>}
            </span>
            <span className="p3steps__label">{s}</span>
            <span className="sr-only">{state === "done" ? " (انجام شد)" : state === "now" ? " (مرحله جاری)" : " (در انتظار)"}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** QA-gate bullets (pages 13, 14, 17): each check is a real condition of the record, true / false / unknown. */
export function GateList({ items }: { items: { label: string; ok: boolean | null }[] }) {
  return (
    <ul className="p3gate">
      {items.map((x) => (
        <li key={x.label} className={x.ok === true ? "p3gate__item p3gate__item--ok" : x.ok === false ? "p3gate__item p3gate__item--no" : "p3gate__item"}>
          <span className="p3gate__mark" aria-hidden="true">
            <Icon name={x.ok === true ? "check" : "alert"} size={14} />
          </span>
          <span>{x.label}</span>
          <span className="sr-only">{x.ok === true ? " (برقرار)" : x.ok === false ? " (برقرار نیست)" : " (نامعلوم)"}</span>
        </li>
      ))}
    </ul>
  );
}

/** A table that may scroll inside its panel: focusable so keyboard users can scroll it (WCAG 2.1.1). */
/** `wide`: no wrapping below 900px and hidden on phones (the page shows a card list instead). `phoneScroll`
 *  (PHASE_04 pages without a card list): the wide table stays visible on phones and scrolls horizontally. */
export function TableWrap({ children, wide = false, phoneScroll = false }: { children: ReactNode; wide?: boolean; phoneScroll?: boolean }) {
  const cls = ["p3tablewrap", wide ? "p3tablewrap--wide" : "", phoneScroll ? "p3tablewrap--phonescroll" : ""].filter(Boolean).join(" ");
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable region must be reachable by keyboard
    <div className={cls} tabIndex={0}>
      {children}
    </div>
  );
}

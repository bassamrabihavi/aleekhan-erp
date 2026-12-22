// Shared PHASE_05 presentation (MOCK_UI_BINDING §10.0): scenario kind badge, solver status line, firmness and
// unverified-constraint chips, minutes (person / machine, never summed, unknown stated), line names, the
// accessible Gantt (keyboard: Tab / arrow keys between bars, Enter selects; it scrolls inside its own container so
// the page never overflows on a phone) and small hooks reading the shared reference lists.
import { useRef, type KeyboardEvent, type ReactNode } from "react";

import type { ScenarioKind, ScenarioRun } from "../api/phase05";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { FIRMNESS, RUN_STATE, SCENARIO_KIND, solverText, UNVERIFIED, faTime, faDay, minutesText } from "../lib/labels05";
import { barLabelFits } from "./phase05Gantt";

export function KindBadge({ kind, testId = "scenario-kind" }: { kind: ScenarioKind; testId?: string }) {
  const k = SCENARIO_KIND[kind];
  return <StatusChip tone={k?.tone ?? "neutral"} label={k?.label ?? kind} testId={testId} />;
}

/** «سناریو — تعهد نمی‌سازد» banner of a WHAT_IF run: visibly separate from the committed schedule. */
export function WhatIfBanner({ kind }: { kind: ScenarioKind }) {
  const k = SCENARIO_KIND[kind];
  if (!k) return null;
  const what = kind === "WHAT_IF" || kind === "WHAT_IF_UNVERIFIED";
  return (
    <p className={what ? "ruleline ruleline--warning whatif-banner" : "ruleline"} data-testid={what ? "whatif-banner" : "commit-banner"}>
      <strong>{k.label}.</strong> {k.hint}
    </p>
  );
}

export function RunLine({ run }: { run: ScenarioRun }) {
  return (
    <span className="runline" data-testid="run-status">
      <StatusChip {...toneLabel(RUN_STATE, run.state)} />
      <span data-testid="solver-status">{solverText(run.solver_status, run.stop_reason, run.relative_gap)}</span>
      {run.rule_set_status === "TECHNICAL_DEFAULT" ? <StatusChip tone="warning" label="قواعد حل‌کننده: پیش‌فرض فنی (تأیید مالک ندارد)" /> : null}
    </span>
  );
}

export function FirmnessChip({ firmness }: { firmness: string }) {
  return <StatusChip {...toneLabel(FIRMNESS, firmness)} testId={`firmness-${firmness.toLowerCase()}`} />;
}

export function UnverifiedChips({ items, compact = false }: { items: readonly string[]; compact?: boolean }) {
  if (items.length === 0) return null;
  if (compact) {
    const all = items.map((c) => UNVERIFIED[c] ?? c).join("، ");
    return (
      <span className="chip chip--neutral chip--inline" data-testid="unverified-chips" title={all}>
        {toFaDigits(items.length)} قید بررسی‌نشده<span className="sr-only">: {all}</span>
      </span>
    );
  }
  return (
    <span className="chips-inline" data-testid="unverified-chips">
      {items.map((c) => (
        <span key={c} className="chip chip--neutral chip--inline">{UNVERIFIED[c] ?? c}</span>
      ))}
    </span>
  );
}

export function Minutes({ value, unit, testId }: { value: string | null | undefined; unit: "person" | "machine"; testId?: string }) {
  const known = value !== null && value !== undefined;
  return <span className={known ? "min" : "min min--unknown"} data-testid={testId} data-unknown={known ? undefined : "true"}>{minutesText(value, unit)}</span>;
}

export function SerialRef({ id }: { id: string }) {
  return (
    <a href={`#/serials/${id}`} className="code-id" dir="ltr" title={id}>
      {id.slice(0, 8)}
    </a>
  );
}

export function AsOf({ at }: { at: string }) {
  return <span className="asof">داده به‌روز تا: <time dateTime={at}>{formatJalaliDateTime(at)}</time></span>;
}

// ------------------------------------------------------------------------------------------------ Gantt
export interface GanttLane {
  key: string;
  label: string;
  sub?: string;
}
export interface GanttBar {
  id: string;
  lane: string;
  start: number;
  end: number;
  label: string;
  /** Full description read by screen readers (serial, operation, start / end, flags). */
  describe: string;
  tone: "plan" | "frozen" | "blocked" | "whatif" | "fast";
}

/** Horizontal Gantt. Time runs from the start edge (right in RTL). Ticks: one per local day, or per 2 hours
 * when the window is one day. Scrolls inside its own container (min width) - the page never overflows. */
export function Gantt({ lanes, bars, from, to, label, testId = "gantt", onSelect, selected, laneHead = "خط / ایستگاه" }: { lanes: GanttLane[]; bars: GanttBar[]; from: number; to: number; label: string; testId?: string; onSelect?: (id: string) => void; selected?: string | null; laneHead?: string }) {
  const span = Math.max(1, to - from);
  const ref = useRef<HTMLDivElement>(null);
  const dayMs = 86_400_000;
  const ticks: { at: number; text: string }[] = [];
  if (span <= dayMs * 1.01) {
    const step = span <= 8 * 3_600_000 ? 3_600_000 : 2 * 3_600_000;
    for (let t = from; t < to; t += step) ticks.push({ at: t, text: faTime(new Date(t).toISOString()) });
  } else {
    const step = span > 14 * dayMs ? Math.ceil(span / dayMs / 14) * dayMs : dayMs;
    for (let t = from; t < to; t += step) ticks.push({ at: t, text: faDay(t) });
  }
  const pos = (t: number) => Math.min(100, Math.max(0, ((t - from) / span) * 100));
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
    const all = Array.from(ref.current?.querySelectorAll<HTMLButtonElement>("button.gbar") ?? []);
    const i = all.findIndex((b) => b === document.activeElement);
    if (i < 0 || all.length === 0) return;
    e.preventDefault();
    // RTL: ArrowLeft moves forward in time (the next bar), ArrowRight back
    const next = e.key === "Home" ? 0 : e.key === "End" ? all.length - 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? Math.min(all.length - 1, i + 1) : Math.max(0, i - 1);
    all[next]?.focus();
  };
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex, jsx-a11y/no-noninteractive-element-interactions -- the scroll container must be reachable by keyboard (WCAG 2.1.1); arrow keys move between its bar buttons
    <div className="gantt5" role="region" aria-label={label} tabIndex={0} data-testid={testId} ref={ref} onKeyDown={onKey}>
      <div className="gantt5__grid">
        <div className="gantt5__head" aria-hidden="true">
          <span className="gantt5__lanehead">{laneHead}</span>
          <span className="gantt5__ticks">
            {ticks.map((t) => (
              <span key={t.at} className="gantt5__tick" style={{ insetInlineStart: `${pos(t.at)}%` }}>{t.text}</span>
            ))}
          </span>
        </div>
        <ul className="gantt5__lanes" aria-label={`${label} — ردیف‌ها`}>
          {lanes.map((l) => {
            const mine = bars.filter((b) => b.lane === l.key);
            return (
              <li key={l.key} className="gantt5__lane">
                <span className="gantt5__lanename">
                  <strong>{l.label}</strong>
                  {l.sub ? <small>{l.sub}</small> : null}
                </span>
                <span className="gantt5__area">
                  {ticks.map((t) => (
                    <span key={t.at} className="gantt5__gridline" style={{ insetInlineStart: `${pos(t.at)}%` }} aria-hidden="true" />
                  ))}
                  {mine.map((b) => {
                    const s = pos(b.start);
                    const w = Math.max(1.2, pos(b.end) - s);
                    const fits = barLabelFits(w, b.label);
                    return (
                      <button
                        key={b.id}
                        type="button"
                        className={`gbar gbar--${b.tone}${selected === b.id ? " gbar--on" : ""}${fits ? "" : " gbar--compact"}`}
                        style={{ insetInlineStart: `${s}%`, width: `${w}%` }}
                        aria-label={`${b.label} — ${b.describe}`}
                        aria-pressed={selected === b.id}
                        title={b.describe}
                        onClick={() => { onSelect?.(b.id); }}
                        data-testid="gantt-bar"
                      >
                        {fits ? <span className="gbar__text">{b.label}</span> : null}
                      </button>
                    );
                  })}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

export function GanttLegend({ items }: { items: { tone: GanttBar["tone"] | "later"; label: string }[] }) {
  return (
    <ul className="linekey5" aria-label="راهنمای رنگ‌ها">
      {items.map((x) => (
        <li key={x.label}><i className={`linekey5__dot linekey5__dot--${x.tone}`} aria-hidden="true" />{x.label}</li>
      ))}
    </ul>
  );
}

/** A small «toggle bar» of the catalogue (aria-pressed buttons). */
export function ToggleBar<T extends string>({ value, options, onChange, label, testId }: { value: T; options: { id: T; label: string }[]; onChange: (v: T) => void; label: string; testId?: string }) {
  return (
    <div className="togglebar5" role="group" aria-label={label} data-testid={testId}>
      {options.map((o) => (
        <button key={o.id} type="button" className={o.id === value ? "btn btn--outline btn--small is-on" : "btn btn--outline btn--small"} aria-pressed={o.id === value} onClick={() => { onChange(o.id); }}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Section({ fid, title, titleId, extra, children, className, testId }: { fid?: string; title: string; titleId: string; extra?: ReactNode; children: ReactNode; className?: string; testId?: string }) {
  return (
    <section className={className ? `panel ${className}` : "panel"} aria-labelledby={titleId} data-fid={fid} data-testid={testId}>
      <div className="panel__head panel__head--wrap">
        <h2 id={titleId}>{title}</h2>
        {extra}
      </div>
      {children}
    </section>
  );
}


const P5_TABS: readonly (readonly [string, string, string])[] = [
  ["tower", "#/planning", "اتاق کنترل (۳)"],
  ["programs", "#/planning/programs", "برنامه‌ها و پیش‌بینی (۳۰)"],
  ["schedule", "#/planning/schedule", "زمان‌بندی (۳۱)"],
  ["scenarios", "#/planning/scenarios", "سناریو و ظرفیت (۳۲)"],
  ["calendars", "#/resources/calendars", "تقویم کاری"],
  ["machines", "#/maintenance/machines", "ماشین‌ها و توقف (۵۱)"],
];

/** Sub-navigation between the PHASE_05 planning pages (the catalogue's page strip, built as real links). */
export function P5Tabs({ current }: { current: "tower" | "programs" | "schedule" | "scenarios" | "calendars" | "machines" }) {
  return (
    <nav className="pagetabs" aria-label="صفحه‌های برنامه‌ریزی ظرفیت" data-testid="p5-tabs">
      {P5_TABS.map(([key, href, label]) =>
        key === current ? (
          <span key={key} className="pagetabs__item" aria-current="page">{label}</span>
        ) : (
          <a key={key} href={href} className="pagetabs__item">{label}</a>
        ),
      )}
    </nav>
  );
}

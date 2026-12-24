// The 13_20 engineering template (catalogue 13_20_engineering_supply, DEC-061 G-1) shared by pages 13, 14, 15, 16
// and 17: page head, page chips 13-20, four KPI cards, filter bar, QA gate | visual, table, tasks | process path.
// Moved out of ToolsPage (04.5) so the PHASE_04 pages 15 / 16 use the same regions (data-fid ids) and look.
import type { ReactNode } from "react";

import { ForbiddenState } from "../components/DataView";
import { Field } from "../components/Form";
import type { IconName } from "../components/Icon";
import { EngineeringChips, GateList, StepRail, type EngChip } from "../components/Phase03";
import { HelpButton, P3Head } from "./phase03Shared";

export function InfoButtons({ owner, rules }: { owner: ReactNode; rules: ReactNode }) {
  return (
    <>
      <HelpButton label="منبع و مالک داده" text={owner} />
      <HelpButton label="قواعد و کنترل‌ها" text={rules} />
    </>
  );
}

export function Gate({ title = "کنترل‌های پیش از تأیید", items, note, extra }: { title?: string; items: { label: string; ok: boolean | null }[]; note: string; extra?: ReactNode }) {
  return (
    <section className="panel p3panel p3qa" aria-labelledby="qa-title" data-fid="qa-gate" data-testid="qa-gate">
      <div className="p3panel__head">
        <h2 id="qa-title">{title}</h2>
        <span className="p3pill">QA Gate</span>
      </div>
      <GateList items={items} />
      <p className="p3qa__note">{note}</p>
      {extra}
    </section>
  );
}

export function Tasks({ items }: { items: string[] }) {
  return (
    <section className="panel p3panel" aria-labelledby="tasks-title" data-fid="tasks" data-testid="tasks">
      <div className="p3panel__head">
        <h2 id="tasks-title">تسک‌ها و هشدارهای مرتبط</h2>
      </div>
      <ul className="p3tasks">
        {items.length === 0 ? (
          <li className="p3tasks__item">
            <span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />
            هشدار باز ثبت نشده است.
          </li>
        ) : null}
        {items.map((t) => (
          <li key={t} className="p3tasks__item">
            <span className="p3tasks__dot" aria-hidden="true" />
            {t}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Process({ steps, current }: { steps: string[]; current: number | null }) {
  return (
    <section className="panel p3panel" aria-labelledby="proc-title" data-fid="process" data-testid="process">
      <div className="p3panel__head">
        <h2 id="proc-title">مسیر فرآیند و مالکیت</h2>
      </div>
      <StepRail steps={steps} current={current} label="مسیر فرآیند و مالکیت" />
    </section>
  );
}

export function Kpis({ children, label }: { children: ReactNode; label: string }) {
  return (
    <ul className="p3kpis p3kpis--t" data-fid="kpis" aria-label={label}>
      {children}
    </ul>
  );
}

export function Shell({ testId, page, chip, head, kpis, filters, gate, visual, table, tasks, process, children }: { testId: string; page: string; chip: EngChip; head: ReactNode; kpis: ReactNode; filters: ReactNode; gate: ReactNode; visual: ReactNode; table: ReactNode; tasks: ReactNode; process: ReactNode; children?: ReactNode }) {
  return (
    <div className={`page p3page p3page--t p3page--p${chip}`} data-testid={testId}>
      {head}
      <EngineeringChips active={chip} />
      {kpis}
      <div className="p3filterbar" data-fid="filters">
        {filters}
      </div>
      <div className="p3grid p3grid--ta">
        {gate}
        {visual}
      </div>
      {table}
      <div className="p3grid p3grid--tb">
        {tasks}
        {process}
      </div>
      {children}
      <span className="sr-only">{page}</span>
    </div>
  );
}

export function Visual({ title, id, children, aside }: { title: string; id: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="panel p3panel p3visual" aria-labelledby={id} data-fid="visual" data-testid="visual">
      <div className="p3panel__head">
        <h2 id={id}>{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Cards({ items }: { items: { label: string; value: ReactNode; icon?: IconName }[] }) {
  return (
    <ul className="p3cards p3cards--3">
      {items.map((x) => (
        <li key={x.label} className="p3card">
          <span>{x.label}</span>
          <strong>{x.value}</strong>
        </li>
      ))}
    </ul>
  );
}

export function TablePanel({ title, id, actions, children }: { title: string; id: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="panel p3panel" aria-labelledby={id} data-fid="table" data-testid="tool-table">
      <div className="p3panel__head">
        <h2 id={id}>{title}</h2>
        {actions ? <div className="p3panel__actions">{actions}</div> : null}
      </div>
      {children}
    </section>
  );
}

export function SearchField({ value, onChange, label = "جستجو در جدول", placeholder = "نام، کد، Revision…" }: { value: string; onChange: (v: string) => void; label?: string; placeholder?: string }) {
  return (
    <Field label={label}>
      {(id) => <input id={id} className="input" value={value} placeholder={placeholder} onChange={(e) => { onChange(e.target.value); }} data-testid="table-search" />}
    </Field>
  );
}

export function StatusFilter({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: Record<string, { label: string }> }) {
  return (
    <Field label="وضعیت اطلاعات">
      {(id) => (
        <select id={id} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="status-filter">
          <option value="">همه وضعیت‌ها</option>
          {Object.entries(options).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
      )}
    </Field>
  );
}

export function Denied({ testId, page, title }: { testId: string; page: string; title: string }) {
  return (
    <div className="page p3page p3page--t" data-testid={testId}>
      <P3Head page={page} title={title} />
      <ForbiddenState />
    </div>
  );
}

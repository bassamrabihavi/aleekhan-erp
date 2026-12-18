// Shared presentation of the PHASE_04 pages (MOCK_UI_BINDING §9): quantities as decimal text with their unit (null =
// «نامشخص», never 0, C-129), five separate durations (TIME-02, never one total), closed operations with their reason
// (RULE_NOT_APPROVED; never a fake success), problem lists of a validation / preview, the 15 / 16 / time-study tabs
// and the style-revision / OPC-operation pickers.
import { useId, type ReactNode } from "react";

import { g4, get4, NO_APPROVED_STANDARD, type CheckProblem, type DurationSet } from "../api/phase04";
import { SearchPicker } from "../components/SearchPicker";
import { toFaDigits } from "../lib/format";
import { DURATION_LABEL, REASON4 } from "../lib/labels04";
import { PICK_PAGE } from "../lib/p3pickers";

export const UNKNOWN_FA = "نامشخص";

/** Decimal text as returned (LTR, never re-rounded) with its unit; null / empty = «نامشخص». */
export function Qty({ value, unit, testId }: { value: string | null | undefined; unit?: string | null | undefined; testId?: string | undefined }) {
  if (value === null || value === undefined || value === "") {
    return (
      <span className="muted" data-testid={testId}>
        {UNKNOWN_FA}
      </span>
    );
  }
  return (
    <span data-testid={testId}>
      <bdi dir="ltr">{value}</bdi>
      {unit ? (
        <>
          {" "}
          <bdi dir="ltr" className="p4unit">{unit}</bdi>
        </>
      ) : null}
    </span>
  );
}

/** A waste rate (fraction of net, decimal text) shown as given; null = «نامشخص». */
export function Rate({ value, testId }: { value: string | null | undefined; testId?: string | undefined }) {
  return <Qty value={value} unit={value ? "(کسر)" : null} testId={testId} />;
}

/** The five durations of a PUBLISHED standard (or an evaluation statistic), each in its own cell; the marker
 * NO_APPROVED_STANDARD renders the honest text, never 0 and never a family value (TIME-01). */
export function Durations({ value, testId, compact = false }: { value: DurationSet | typeof NO_APPROVED_STANDARD | null; testId?: string; compact?: boolean }) {
  if (value === null || value === NO_APPROVED_STANDARD) {
    return (
      <span className="p4nostd" data-testid={testId}>
        استاندارد منتشرشده ندارد
      </span>
    );
  }
  return (
    <dl className={compact ? "p4dur p4dur--compact" : "p4dur"} data-testid={testId}>
      {(Object.keys(DURATION_LABEL) as (keyof DurationSet)[]).map((k) => (
        <div key={k} className="p4dur__row">
          <dt>{DURATION_LABEL[k]}</dt>
          <dd>
            <Qty value={value[k]} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** An operation the approved decisions keep closed: the button is visibly disabled and the reason is printed next to
 * it (not only a tooltip), with the decision id. The server refuses the same call with 409 RULE_NOT_APPROVED. */
export function ClosedAction({ label, closed, testId }: { label: string; closed: { decision: string; reason: string }; testId: string }) {
  const id = useId();
  return (
    <span className="p4closed">
      <button type="button" className="btn btn--outline btn--compact" disabled aria-describedby={id} data-testid={testId}>
        {label}
      </button>
      <span id={id} className="p4closed__why" data-testid={`${testId}-reason`}>
        بسته است: {closed.reason} · <bdi dir="ltr">{closed.decision}</bdi>
      </span>
    </span>
  );
}

/** Problems of a validation / preview (stable code + server text); BLOCKING first. */
export function ProblemList({ problems, testId, empty }: { problems: CheckProblem[]; testId: string; empty: string }) {
  if (problems.length === 0) {
    return (
      <p className="p4ok" data-testid={`${testId}-empty`}>
        {empty}
      </p>
    );
  }
  const sorted = [...problems].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "BLOCKING" ? -1 : 1));
  return (
    <ul className="p3warnlist" data-testid={testId}>
      {sorted.map((x, i) => (
        <li key={`${x.code}-${x.ref_id ?? ""}-${String(i)}`} className="p3warnlist__item" data-testid="problem">
          <strong>{x.severity === "BLOCKING" ? "مانع" : "هشدار"}:</strong> {x.message_fa || REASON4[x.code] || x.code}{" "}
          <code dir="ltr" className="code-id">{x.code}</code>
        </li>
      ))}
    </ul>
  );
}

/** Tabs between the PHASE_04 engineering views (page 15 BOM, page 16 OPC, time study under page 16, materials). */
export function P4Tabs({ active }: { active: "bom" | "opc" | "time" | "materials" | "sheet" }) {
  const tabs: { id: typeof active; label: string; href: string }[] = [
    { id: "bom", label: "ساختار مواد (BOM)", href: "#/engineering/bom" },
    { id: "opc", label: "مسیر عملیات (OPC)", href: "#/engineering/opc" },
    { id: "time", label: "زمان‌سنجی", href: "#/engineering/time-studies" },
    { id: "materials", label: "مواد، نام مترادف و واحد", href: "#/engineering/materials" },
    { id: "sheet", label: "برگه تولید و لیست برش", href: "#/engineering/production-sheets" },
  ];
  return (
    <nav className="p3tabs" aria-label="بخش‌های مهندسی محصول" data-fid="page-tabs">
      {tabs.map((t) => (
        <a key={t.id} href={t.href} className="p3tabs__item" aria-current={t.id === active ? "page" : undefined} data-fid-item>
          {t.label}
        </a>
      ))}
    </nav>
  );
}

/** Short id (8 chars, LTR) of a record the page has no readable name for. */
export function Sid({ id }: { id: string | null | undefined }) {
  if (!id) return <span className="muted">—</span>;
  return (
    <code dir="ltr" className="code-id" title={id}>
      {id.slice(0, 8)}
    </code>
  );
}

/** The operation of an OPC revision (server-paged OPC revisions, then the operations of the chosen revision). */
export function OpcOperationPicker({ revision, onRevision, value, onChange }: { revision: string; onRevision: (v: string) => void; value: string; onChange: (v: string) => void }) {
  return (
    <>
      <SearchPicker
        label="نسخه OPC"
        testId="ts-opc"
        value={revision}
        onChange={(v) => { onRevision(v); onChange(""); }}
        searchable={false}
        queryKey={["p4", "opc", "pick"]}
        emptyLabel="— انتخاب OPC —"
        fetchPage={async (_q, cursor, signal) => {
          const d = (await get4("/engineering/opc", g4.opcRevPage, { cursor, page_size: PICK_PAGE }, signal)).data;
          return { options: d.items.map((r) => ({ id: r.opc_revision_id, label: `${r.opc_no} · نسخه ${toFaDigits(r.revision_no)}` })), next: d.page.next_cursor };
        }}
      />
      <SearchPicker
        key={revision}
        label="عملیات"
        testId="ts-operation"
        value={value}
        onChange={onChange}
        disabled={!revision}
        searchable={false}
        queryKey={["p4", "opc", "pick-ops", revision]}
        emptyLabel="— انتخاب عملیات —"
        fetchPage={async (_q, _cursor, signal) => {
          const d = (await get4(`/engineering/opc/${revision}/operations`, g4.operationList, undefined, signal)).data;
          return { options: d.items.map((o) => ({ id: o.opc_operation_id, label: `${o.seq_label} · ${o.title_fa}` })), next: null };
        }}
      />
    </>
  );
}

/** Wraps a label + value in a definition row for small fact lists. */
export function Fact({ label, children, testId }: { label: string; children: ReactNode; testId?: string }) {
  return (
    <div className="p3facts__row">
      <dt>{label}</dt>
      <dd data-testid={testId}>{children}</dd>
    </div>
  );
}

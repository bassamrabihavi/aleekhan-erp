// Page 15 «ویرایشگر BOM و کنترل معنایی» (PHASE_04 / 04.5, MOCK_UI_BINDING §9.3; catalogue 13_20 template, target =
// contact sheet). One BOM revision per style revision: tree (product -> assemblies -> parts) with qty per parent, and
// unbounded material lines per role (rows, never columns: C-105), each with its own unit, net quantity and waste
// source (LINE value approved with the BOM, RULE only from an approved rule - closed by DEC-031 (a), UNKNOWN blocks).
// The QA gate is the server validation (`validateBomRevision`); submit by the maker, approve / reject by another
// engineering approver with fresh MFA (SoD). Copy = a new DRAFT revision copied from this one; comparison, aggregate
// (BOM-02, multiplied along the path) and the DEC-077 BOM/DXF reconciliation (a comparator, not part of release) are
// read-only reports. Material codes come only from the master (Rahkaran); a match is a suggestion, never applied.
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { CLOSED, g4, get4, K4, PERM4, patch4, read4, send4, type BomLine, type BomNode, type BomRevision, type BomValidation, type MaterialRole, type MaterialUom } from "../api/phase04";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction } from "../components/Phase02";
import { IconKpi, TableWrap } from "../components/Phase03";
import { SearchPicker, type PickOption } from "../components/SearchPicker";
import { EmptyState } from "../components/States";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { BOM_ORIGIN, CHANGE_KIND, DISCREPANCY, LINE_ORIGIN, MATCH_BASIS, NODE_KIND, OUTPUT_UOM, RESOLUTION, REVISION4, VERDICT, WASTE_SOURCE } from "../lib/labels04";
import { countText } from "../lib/p3format";
import { PICK_PAGE } from "../lib/p3pickers";
import { navigate } from "../lib/router";
import { useRoles, useUoms } from "../lib/queries04";
import { useAction } from "../lib/useAction";
import { Cards, Denied, Gate, InfoButtons, Kpis, Process, SearchField, Shell, StatusFilter, TablePanel, Tasks, Visual } from "./engTemplate";
import { P3Head, StyleRevisionField } from "./phase03Shared";
import { ClosedAction, P4Tabs, ProblemList, Qty, Rate, Sid } from "./phase04Shared";

const OWNER = "مالک: مهندسی و طراحی. منبع: نسخه‌های BOM همین سامانه؛ کد و نام ماده فقط از فهرست مواد (راهکاران، فقط‌خواندنی)؛ داده نمایشی کاتالوگ هرگز داده نیست.";
const RULES =
  "هر ردیف مواد یک سطر است (تعداد ردیف محدود نیست)؛ واحد، مقدار خالص و پرت هر ردیف مستقل است و مقدار نامعلوم «نامشخص» می‌ماند (هرگز صفر). پرت «قاعده» فقط از قاعده تأییدشده می‌آید و کتابخانه قاعده پرت هنوز تصویب نشده (DEC-031). ارسال با سازنده، تأیید یا رد با تأییدکننده مهندسی دیگر و MFA تازه. نسخه تأییدشده تغییرناپذیر است؛ تغییر = نسخه جدید (کپی).";

export function BomPage({ revisionId }: { revisionId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM4.bomRead)) return <Denied testId="bom-page" page="صفحه ۱۵ · فاز ۴" title="ویرایشگر BOM و کنترل معنایی" />;
  return <BomView revisionId={revisionId} />;
}

type BomDialog = "new" | "copy" | "node" | "line" | "reject" | null;

function BomView({ revisionId }: { revisionId: string | null }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  const [nodeSel, setNodeSel] = useState<string | null>(null);
  const [dialog, setDialog] = useState<BomDialog>(null);
  const [editLine, setEditLine] = useState<BomLine | null>(null);
  const newest = useQuery({
    queryKey: [...K4.bom, "newest", status],
    queryFn: async ({ signal }) => (await get4("/engineering/boms", g4.bomRevPage, { status: status || undefined, page_size: 1 }, signal)).data,
  });
  const selId = revisionId ?? newest.data?.items[0]?.bom_revision_id ?? null;
  const one = useQuery({
    queryKey: [...K4.bom, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get4(`/engineering/boms/${selId ?? ""}`, g4.bomRev, undefined, signal),
  });
  const r: BomRevision | null = one.data?.data ?? null;
  // REV-0454: If-Match only from the loaded revision (its ETag, else its row_version) - never a guessed 0; every
  // mutating action stays disabled / hidden until it is known
  const version: number | null = one.data ? (one.data.version ?? one.data.data.row_version) : null;
  const base = r ? `/engineering/boms/${r.bom_revision_id}` : "";
  const nodes = useQuery({
    queryKey: [...K4.bom, "nodes", selId, version],
    enabled: !!selId,
    queryFn: async ({ signal }) => (await get4(`/engineering/boms/${selId ?? ""}/nodes`, g4.nodeList, undefined, signal)).data.items,
  });
  const lines = useQuery({
    queryKey: [...K4.bom, "lines", selId, version],
    enabled: !!selId,
    queryFn: async ({ signal }) => (await get4(`/engineering/boms/${selId ?? ""}/lines`, g4.lineList, undefined, signal)).data,
  });
  // side-effect free validation (POST): re-run whenever the revision version changes
  const validation = useQuery({
    queryKey: [...K4.bom, "validation", selId, version],
    enabled: !!selId,
    queryFn: async () => (await read4(`/engineering/boms/${selId ?? ""}/validate`, g4.bomValidation)).data,
  });
  const roles = useRoles();
  const v: BomValidation | null = validation.data ?? null;
  const all = lines.data?.items ?? [];
  const shown = all.filter((l) => (!nodeSel || l.node_id === nodeSel) && (!term.trim() || `${l.material_code_snapshot ?? ""} ${l.material_text_raw} ${l.display_label_fa}`.includes(term.trim())));
  const conflicts = v ? v.problems.filter((x) => x.code === "BOM_MATERIAL_CODE_NAME_CONFLICT").length : undefined;
  const blocking = v ? v.problems.filter((x) => x.severity === "BLOCKING").length : undefined;
  const coverage = r ? (r.line_count === 0 ? null : Math.round(((r.line_count - r.unresolved_line_count) / r.line_count) * 100)) : undefined;
  const draft = r?.status === "DRAFT";
  const maker = !!r && r.created_by === me?.user.user_id;
  const editable = draft && can(PERM4.bomManage) && version !== null;
  const inv = [K4.bom];
  const has = (code: string) => (v ? v.problems.some((x) => x.code === code) : null);
  const step = r ? (r.status === "DRAFT" ? 3 : r.status === "SUBMITTED" ? 4 : r.status === "APPROVED" || r.status === "SUPERSEDED" ? 5 : 3) : null;
  return (
    <Shell
      testId="bom-page"
      page="صفحه ۱۵"
      chip="15"
      head={
        <P3Head
          page="صفحه ۱۵ · فاز ۴"
          title="ویرایشگر BOM و کنترل معنایی"
          lead="ساختار چندسطحی محصول و ردیف‌های مواد هر قطعه؛ هر ردیف واحد، مصرف و پرت مستقل دارد و تأیید با نفر دوم است."
          actions={
            <>
              <InfoButtons owner={OWNER} rules={RULES} />
              {editable ? (
                <button type="button" className="btn btn--primary btn--compact" onClick={() => { setEditLine(null); setDialog("line"); }} data-testid="bom-add-line">
                  <Icon name="plus" size={16} />
                  افزودن متریال
                </button>
              ) : (
                <DisabledAction label="افزودن متریال" reason={!r ? "BOMی انتخاب نشده است." : !draft ? "فقط نسخه پیش‌نویس ویرایش می‌شود؛ برای تغییر نسخه جدید بسازید." : "ویرایش BOM با نقش مهندسی است."} primary icon="plus" testId="bom-add-line" />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه BOM">
          <IconKpi icon="check" label="پوشش کد معتبر" value={coverage === undefined ? countText(undefined, one.isError) : coverage === null ? "بدون ردیف" : `${toFaDigits(coverage)}٪`} note={r ? `${toFaDigits(r.line_count - r.unresolved_line_count)} از ${toFaDigits(r.line_count)} ردیف` : "ردیف‌های شناخته‌شده / همه"} tone={r && r.unresolved_line_count === 0 && r.line_count > 0 ? "good" : undefined} testId="kpi-bom-coverage" />
          <IconKpi icon="history" label="Revision" value={r ? <bdi dir="ltr">R{r.revision_no}</bdi> : "—"} note={r ? (REVISION4[r.status]?.label ?? r.status) : "BOMی نیست"} testId="kpi-bom-revision" />
          <IconKpi icon="alertCircle" label="مغایرت نام و کد" value={countText(conflicts, validation.isError)} note="از کنترل سرور" tone={conflicts ? "critical" : undefined} testId="kpi-bom-conflicts" />
          <IconKpi icon="alert" label="مشکلات مانع تأیید" value={countText(blocking, validation.isError)} note={v ? (v.ready ? "آماده ارسال" : "باید رفع شود") : "در حال کنترل"} tone={blocking ? "critical" : v?.ready ? "good" : undefined} testId="kpi-bom-blocking" />
        </Kpis>
      }
      filters={
        <>
          <SearchPicker
            label="BOM (شماره / نسخه)"
            testId="bom-select"
            value={selId ?? ""}
            onChange={(id) => { if (id) { setNodeSel(null); navigate(`/engineering/bom/${id}`); } }}
            queryKey={[...K4.bom, "pick", status]}
            emptyLabel={null}
            searchable={false}
            current={r ? bomOption(r) : null}
            fetchPage={async (_q, cursor, signal) => {
              const d = (await get4("/engineering/boms", g4.bomRevPage, { status: status || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
              return { options: d.items.map(bomOption), next: d.page.next_cursor };
            }}
          />
          <StatusFilter value={status} onChange={setStatus} options={REVISION4} />
          <SearchField value={term} onChange={setTerm} label="جستجو در ردیف‌ها" />
        </>
      }
      gate={
        <Gate
          items={[
            { label: "همه ردیف‌ها کد معتبر از فهرست مواد دارند (کد پیشنهادی صرفاً نمونه قاعده است).", ok: r && r.line_count > 0 ? r.unresolved_line_count === 0 : null },
            { label: "مصرف و پرت هر ردیف مستقل و معلوم است.", ok: v ? !(has("BOM_QUANTITY_UNKNOWN") ?? false) && !(has("WASTE_SOURCE_UNKNOWN") ?? false) : null },
            { label: "کد و نام هر ماده با فهرست مواد یکی است.", ok: v ? !(has("BOM_MATERIAL_CODE_NAME_CONFLICT") ?? false) : null },
            { label: "جایگزین تأییدشده با انحراف موردی فرق دارد.", ok: null },
          ]}
          note={v ? (v.ready ? "کنترل سرور: آماده ارسال برای تأیید." : `کنترل سرور: ${toFaDigits(v.problems.length)} مورد باید رفع شود.`) : validation.isError ? "کنترل سرور انجام نشد." : "کنترل سرور در حال اجرا…"}
          extra={
            <>
              {v ? <ProblemList problems={v.problems} testId="bom-problems" empty="مشکلی گزارش نشد." /> : null}
              <div className="actions">
                {r && draft && can(PERM4.bomManage) ? (
                  <button type="button" className="btn btn--primary btn--compact" disabled={action.pending || version === null} onClick={() => { if (version !== null) void action.run((key) => send4(`${base}/submit`, g4.bomRev, {}, key, version), inv); }} data-testid="bom-submit">
                    ارسال برای تأیید
                  </button>
                ) : null}
                {r?.status === "SUBMITTED" && can(PERM4.bomApprove) && !maker ? (
                  <>
                    <button type="button" className="btn btn--primary btn--compact" disabled={action.pending || version === null} onClick={() => { if (version !== null) void action.run((key) => send4(`${base}/approve`, g4.bomRev, {}, key, version), inv); }} data-testid="bom-approve">
                      تأیید BOM
                    </button>
                    <button type="button" className="btn btn--danger-outline btn--compact" disabled={version === null} onClick={() => { setDialog("reject"); }} data-testid="bom-reject">
                      رد
                    </button>
                  </>
                ) : null}
                {r?.status === "SUBMITTED" && can(PERM4.bomApprove) && maker ? <span className="field__hint" data-testid="bom-own">سازنده این نسخه نمی‌تواند آن را تأیید کند (تفکیک وظایف).</span> : null}
              </div>
              <ActionError error={action.error} />
            </>
          }
        />
      }
      visual={
        <Visual title="درخت BOM" id="p15-vis">
          <DataView query={nodes} loading="در حال دریافت درخت…" errorTitle="درخت BOM دریافت نشد" isEmpty={(d) => d.length === 0} empty={{ title: "BOMی انتخاب نشده یا درختی ندارد." }}>
            {(items) => <BomTree nodes={items} selected={nodeSel} onSelect={setNodeSel} />}
          </DataView>
          <Cards
            items={[
              { label: "منبع الگو", value: nodes.data ? <PatternSource nodes={nodes.data} /> : "—" },
              { label: "تعداد مبنا", value: r ? `۱ ${OUTPUT_UOM[r.output_uom] ?? r.output_uom} محصول` : "—" },
              { label: "OPC مرتبط", value: <RelatedOpc styleRevisionId={r?.style_revision_id ?? null} /> },
              { label: "وضعیت BOM", value: r ? <span title={r.decided_at ? `تصمیم ${formatJalaliDateTime(r.decided_at)}` : undefined}><StatusChip {...toneLabel(REVISION4, r.status)} testId="bom-status" /></span> : "—" },
              { label: "منشأ", value: r ? <>{BOM_ORIGIN[r.origin] ?? r.origin}{r.copied_from_bom_revision_id ? <> · کپی از <Sid id={r.copied_from_bom_revision_id} /></> : null}</> : "—" },
              { label: "شماره BOM", value: r ? <bdi dir="ltr" data-testid="bom-no">{r.bom_no}</bdi> : "—" },
            ]}
          />
          {editable ? (
            <div className="actions">
              <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("node"); }} data-testid="bom-add-node">
                <Icon name="plus" size={16} />
                افزودن مجموعه / قطعه
              </button>
            </div>
          ) : null}
        </Visual>
      }
      table={
        <TablePanel
          title={nodeSel ? "ردیف‌های مواد قطعه انتخاب‌شده" : "ردیف‌های مواد (همه قطعات)"}
          id="p15-table"
          actions={
            <>
              {nodeSel ? <button type="button" className="btn btn--link btn--compact" onClick={() => { setNodeSel(null); }} data-testid="bom-all-nodes">نمایش همه قطعات</button> : null}
              <button type="button" className="btn btn--outline btn--compact" disabled={!r || validation.isFetching} onClick={() => void validation.refetch()} data-testid="bom-validate">
                اجرای کنترل
              </button>
              {r && can(PERM4.bomManage) && (r.status === "APPROVED" || r.status === "REJECTED") ? (
                <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("copy"); }} data-testid="bom-copy">
                  نسخه جدید (کپی)
                </button>
              ) : null}
              {can(PERM4.bomManage) ? (
                <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("new"); }} data-testid="bom-new">
                  BOM جدید
                </button>
              ) : null}
            </>
          }
        >
          {!selId && !newest.isPending ? (
            <EmptyState title="هنوز BOMی ثبت نشده است." hint={can(PERM4.bomManage) ? "با «BOM جدید» برای یک استایل پیش‌نویس بسازید." : undefined} />
          ) : (
            <DataView query={lines} loading="در حال دریافت ردیف‌ها…" errorTitle="ردیف‌های BOM دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این BOM هنوز ردیف مواد ندارد.", hint: editable ? "با «افزودن متریال» ردیف اضافه کنید." : undefined }}>
              {() => <LineTable lines={shown} all={all} roles={roles.data ?? []} nodes={nodes.data ?? []} editable={editable} base={base} version={version} onEdit={(l) => { setEditLine(l); setDialog("line"); }} />}
            </DataView>
          )}
        </TablePanel>
      }
      tasks={<Tasks items={v ? v.problems.slice(0, 5).map((x) => x.message_fa) : []} />}
      process={<Process steps={["الگوی DXF", "AutoBOM (در دست ساخت)", "بازبینی", "تأیید"]} current={step} />}
    >
      {r ? <BomReports r={r} /> : null}
      <P4Tabs active="bom" />
      {dialog === "new" ? <NewBom onClose={() => { setDialog(null); }} /> : null}
      {dialog === "copy" && r ? <NewBom copyOf={r} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "node" && r ? <NodeDialog base={base} nodes={nodes.data ?? []} defaultParent={nodeSel} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "line" && r && version !== null ? <LineDialog base={base} version={version} nodes={nodes.data ?? []} roles={roles.data ?? []} line={editLine} defaultNode={nodeSel} onClose={() => { setDialog(null); setEditLine(null); }} /> : null}
      {dialog === "reject" && r && version !== null ? <ReasonDialog title="رد نسخه BOM" submitLabel="رد" danger action={action} onClose={() => { setDialog(null); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`${base}/reject`, g4.bomRev, { reason }, key, version), inv))} /> : null}
    </Shell>
  );
}

function bomOption(r: BomRevision): PickOption {
  return { id: r.bom_revision_id, label: `${r.bom_no} · نسخه ${toFaDigits(r.revision_no)} · ${REVISION4[r.status]?.label ?? r.status}` };
}

// ------------------------------------------------------------------------------------------- tree
/** «منبع الگو»: how many cut parts of this BOM point at an approved pattern DXF (the BOM's own nodes; nothing guessed). */
function PatternSource({ nodes }: { nodes: BomNode[] }) {
  const parts = nodes.filter((n) => n.node_kind === "PART");
  const withDxf = parts.filter((n) => n.pattern_dxf_artifact_id).length;
  if (parts.length === 0) return <>قطعه‌ای ندارد</>;
  return <span data-testid="bom-pattern-source">DXF برای {toFaDigits(withDxf)} از {toFaDigits(parts.length)} قطعه</span>;
}

/** «OPC مرتبط»: the newest OPC revision of the same style revision (read permission needed; otherwise not shown). */
function RelatedOpc({ styleRevisionId }: { styleRevisionId: string | null }) {
  const { can } = useAuth();
  const allowed = can(PERM4.opcRead);
  const q = useQuery({
    queryKey: [...K4.opc, "for-style", styleRevisionId],
    enabled: allowed && !!styleRevisionId,
    queryFn: async ({ signal }) => (await get4("/engineering/opc", g4.opcRevPage, { style_revision_id: styleRevisionId ?? undefined, page_size: 1 }, signal)).data,
  });
  if (!allowed || !styleRevisionId) return <>—</>;
  if (q.isPending) return <span className="muted">در حال دریافت…</span>;
  if (q.isError) return <span className="muted">دریافت نشد</span>;
  const o = q.data.items[0];
  if (!o) return <span data-testid="bom-related-opc">ثبت نشده</span>;
  return (
    <a href={`#/engineering/opc/${o.opc_revision_id}`} data-testid="bom-related-opc">
      <bdi dir="ltr">{o.opc_no}</bdi> · نسخه {toFaDigits(o.revision_no)}
    </a>
  );
}

function BomTree({ nodes, selected, onSelect }: { nodes: BomNode[]; selected: string | null; onSelect: (id: string | null) => void }) {
  const children = useMemo(() => {
    const m = new Map<string | null, BomNode[]>();
    for (const n of nodes) {
      const k = n.parent_node_id;
      m.set(k, [...(m.get(k) ?? []), n]);
    }
    for (const list of m.values()) list.sort((a, b) => a.sort_order - b.sort_order || a.name_fa.localeCompare(b.name_fa, "fa"));
    return m;
  }, [nodes]);
  const render = (parent: string | null, depth: number) => {
    const list = children.get(parent) ?? [];
    if (list.length === 0) return null;
    return (
      <ul className={depth === 0 ? "p4tree" : "p4tree__children"}>
        {list.map((n) => (
          <li key={n.bom_node_id} className="p4tree__item">
            <button type="button" className="p4tree__node" aria-pressed={selected === n.bom_node_id} onClick={() => { onSelect(selected === n.bom_node_id ? null : n.bom_node_id); }} data-testid="bom-node">
              <span className="p3tag">{NODE_KIND[n.node_kind] ?? n.node_kind}</span> {n.name_fa}
              {n.node_kind !== "PRODUCT" ? (
                <span className="muted">
                  {" "}
                  × <Qty value={n.qty_per_parent} unit={n.qty_uom} />
                </span>
              ) : null}
              {n.cut_qty_per_unit ? <span className="muted"> · برش {toFaDigits(n.cut_qty_per_unit)}</span> : null}
            </button>
            {render(n.bom_node_id, depth + 1)}
          </li>
        ))}
      </ul>
    );
  };
  return (
    <div className="p4treewrap" data-testid="bom-tree">
      {render(null, 0)}
    </div>
  );
}

// ------------------------------------------------------------------------------------------ lines
function LineTable({ lines, all, roles, nodes, editable, base, version, onEdit }: { lines: BomLine[]; all: BomLine[]; roles: MaterialRole[]; nodes: BomNode[]; editable: boolean; base: string; version: number | null; onEdit: (l: BomLine) => void }) {
  const action = useAction();
  const canEdit = editable && version !== null; // REV-0454: never an If-Match guessed before the version is known
  const roleLabel = (c: string) => roles.find((x) => x.code === c)?.label_fa ?? c;
  const nodeName = (id: string) => nodes.find((n) => n.bom_node_id === id)?.name_fa ?? "—";
  /** ↑ / ↓ inside the same node and role: the server stores the new display order (C-105). */
  const move = (l: BomLine, dir: -1 | 1) => {
    const group = all.filter((x) => x.node_id === l.node_id && x.role_code === l.role_code).sort((a, b) => a.display_order - b.display_order);
    const i = group.findIndex((x) => x.bom_line_id === l.bom_line_id);
    const j = i + dir;
    if (version === null || i < 0 || j < 0 || j >= group.length) return;
    const ids = group.map((x) => x.bom_line_id);
    [ids[i], ids[j]] = [ids[j] ?? "", ids[i] ?? ""];
    void action.run((key) => send4(`${base}/line-order`, g4.lineList, { node_id: l.node_id, role_code: l.role_code, bom_line_ids: ids }, key, version), [K4.bom]);
  };
  return (
    <>
      <ActionError error={action.error} />
      <TableWrap wide phoneScroll>
        <table className="p3table" data-testid="bom-lines">
          <caption className="sr-only">ردیف‌های مواد BOM</caption>
          <thead>
            <tr>
              <th scope="col">ردیف</th>
              <th scope="col">کد</th>
              <th scope="col">عنوان استاندارد / متن خام</th>
              <th scope="col">نقش</th>
              <th scope="col">قطعه</th>
              <th scope="col">مصرف خالص / واحد</th>
              <th scope="col">پرت</th>
              <th scope="col">وضعیت کد</th>
              <th scope="col">عملیات</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <tr key={l.bom_line_id} data-testid="bom-line-row">
                <td>{l.display_label_fa}</td>
                <td>{l.material_code_snapshot ? <bdi dir="ltr" className="code14" data-testid="bom-line-code">{l.material_code_snapshot}</bdi> : <span className="muted">بدون کد</span>}</td>
                <td>
                  {l.material_text_raw || <span className="muted">—</span>}
                  {l.usage_location ? <small className="muted"> · محل مصرف: {l.usage_location}</small> : null}
                  {l.origin !== "MANUAL" ? <small className="muted"> · {LINE_ORIGIN[l.origin] ?? l.origin}</small> : null}
                </td>
                <td>{roleLabel(l.role_code)}</td>
                <td>{nodeName(l.node_id)}</td>
                <td><Qty value={l.net_qty} unit={l.qty_uom} testId="bom-line-qty" /></td>
                <td>
                  <Rate value={l.waste_rate} />
                  <br />
                  <StatusChip {...toneLabel(WASTE_SOURCE, l.waste_source)} />
                </td>
                <td><StatusChip {...toneLabel(RESOLUTION, l.resolution)} testId="bom-line-resolution" /></td>
                <td>
                  {canEdit ? (
                    <span className="p4rowactions">
                      <button type="button" className="btn btn--outline btn--small" onClick={() => { onEdit(l); }} data-testid="bom-line-edit">ویرایش</button>
                      <button type="button" className="btn btn--outline btn--small" aria-label={`بالا بردن ${l.display_label_fa}`} disabled={action.pending} onClick={() => { move(l, -1); }}>↑</button>
                      <button type="button" className="btn btn--outline btn--small" aria-label={`پایین بردن ${l.display_label_fa}`} disabled={action.pending} onClick={() => { move(l, 1); }}>↓</button>
                      <button type="button" className="btn btn--danger-outline btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/engineering/bom-lines/${l.bom_line_id}/remove`, g4.bomRev, {}, key, version), [K4.bom])} data-testid="bom-line-remove">حذف</button>
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="field__hint">تعداد ردیف‌ها محدود نیست؛ «خرجکار n» / «آستر n» فقط شماره نمایش است. {toFaDigits(lines.length)} ردیف نمایش داده شد.</p>
    </>
  );
}

// ---------------------------------------------------------------------------------------- dialogs
function NewBom({ copyOf, onClose }: { copyOf?: BomRevision; onClose: () => void }) {
  const action = useAction();
  const [rev, setRev] = useState("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const submit = () => {
    const body = copyOf
      ? { style_revision_id: copyOf.style_revision_id, origin: "COPY", copy_from_bom_revision_id: copyOf.bom_revision_id, change_reason: reason.trim(), note: note.trim() }
      : { style_revision_id: rev, origin: "MANUAL", change_reason: reason.trim(), note: note.trim() };
    void action.run((key) => send4("/engineering/boms", g4.bomRev, body, key), [K4.bom]).then((r) => {
      if (r) {
        onClose();
        navigate(`/engineering/bom/${r.data.bom_revision_id}`);
      }
    });
  };
  return (
    <Dialog title={copyOf ? "نسخه جدید BOM (کپی از همین نسخه)" : "BOM جدید"} onClose={onClose} testId="bom-new-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        {copyOf ? (
          <p className="lead">
            همه گره‌ها و ردیف‌های <bdi dir="ltr">{copyOf.bom_no}</bdi> نسخه {toFaDigits(copyOf.revision_no)} در یک پیش‌نویس جدید کپی می‌شود؛ نسخه فعلی تغییر نمی‌کند.
          </p>
        ) : (
          <StyleRevisionField value={rev} onChange={setRev} />
        )}
        <Field label="دلیل تغییر">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="bom-new-reason" />}</Field>
        <Field label="یادداشت">{(id) => <input id={id} className="input" maxLength={2000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={(!copyOf && !rev) || action.pending} data-testid="bom-new-submit">ایجاد پیش‌نویس</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** The value a node select really holds: the user's pick while it is still one of the options, else the default (when
 * valid), else the first option. Derived on every render so it follows the nodes query - the list is briefly empty
 * after each change (the query key carries the revision version) and a dialog opened in that gap must not keep "". */
function pickNode(options: BomNode[], picked: string, fallback: string | null): string {
  if (picked && options.some((n) => n.bom_node_id === picked)) return picked;
  if (fallback && options.some((n) => n.bom_node_id === fallback)) return fallback;
  return options[0]?.bom_node_id ?? "";
}

export function NodeDialog({ base, nodes, defaultParent, onClose }: { base: string; nodes: BomNode[]; defaultParent: string | null; onClose: () => void }) {
  const action = useAction();
  const uoms = useUoms();
  const parents = nodes.filter((n) => n.node_kind !== "PART");
  const [picked, setParent] = useState("");
  const parent = pickNode(parents, picked, defaultParent);
  const [kind, setKind] = useState("PART");
  const [name, setName] = useState("");
  const [qty, setQty] = useState("1");
  const [uom, setUom] = useState("");
  const [cut, setCut] = useState("");
  const [mirror, setMirror] = useState("NONE");
  const [crop, setCrop] = useState("");
  const [mix, setMix] = useState("");
  const why = !parent
    ? (nodes.length === 0 ? "ساختار BOM هنوز بارگذاری نشده است؛ چند لحظه صبر کنید." : "مجموعه یا محصول والد را انتخاب کنید.")
    : !name.trim() ? "نام را وارد کنید." : !qty.trim() ? "تعداد در والد را وارد کنید." : !uom ? "واحد را انتخاب کنید." : null;
  const submit = () => {
    const body: Record<string, unknown> = { parent_node_id: parent, node_kind: kind, name_fa: name.trim(), qty_per_parent: qty.trim(), qty_uom: uom, mirror };
    if (kind === "PART" && cut.trim()) body.cut_qty_per_unit = Number(cut);
    if (crop.trim()) body.crop_direction = crop.trim();
    if (mix.trim()) body.cut_mix_label = mix.trim();
    void action.run((key) => send4(`${base}/nodes`, g4.node, body, key), [K4.bom]).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title="افزودن مجموعه / قطعه" onClose={onClose} testId="bom-node-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <Field label="زیرِ">
          {(id) => (
            <select id={id} className="input" value={parent} onChange={(e) => { setParent(e.target.value); }} data-testid="node-parent">
              {parents.map((n) => <option key={n.bom_node_id} value={n.bom_node_id}>{NODE_KIND[n.node_kind]} · {n.name_fa}</option>)}
            </select>
          )}
        </Field>
        <Field label="نوع">
          {(id) => (
            <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }} data-testid="node-kind">
              <option value="PART">قطعه</option>
              <option value="ASSEMBLY">مجموعه</option>
            </select>
          )}
        </Field>
        <Field label="نام">{(id) => <input id={id} className="input" required maxLength={200} value={name} onChange={(e) => { setName(e.target.value); }} data-testid="node-name" />}</Field>
        <div className="formgrid">
          <Field label="تعداد در والد" hint="عدد اعشاری متنی">{(id, h) => <input id={id} className="input" dir="ltr" inputMode="decimal" aria-describedby={h} value={qty} onChange={(e) => { setQty(e.target.value); }} data-testid="node-qty" />}</Field>
          <UomSelect value={uom} onChange={setUom} uoms={uoms.data ?? []} testId="node-uom" />
        </div>
        {kind === "PART" ? (
          <div className="formgrid">
            <Field label="تعداد برش در هر واحد">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={cut} onChange={(e) => { setCut(e.target.value); }} data-testid="node-cut" />}</Field>
            <Field label="قرینه">
              {(id) => (
                <select id={id} className="input" value={mirror} onChange={(e) => { setMirror(e.target.value); }}>
                  <option value="NONE">بدون قرینه</option>
                  <option value="PAIR_LEFT_RIGHT">چپ و راست</option>
                </select>
              )}
            </Field>
            <Field label="کروین (جهت برش)">{(id) => <input id={id} className="input" maxLength={60} value={crop} onChange={(e) => { setCrop(e.target.value); }} />}</Field>
            <Field label="ترکیب برش">{(id) => <input id={id} className="input" maxLength={60} value={mix} onChange={(e) => { setMix(e.target.value); }} />}</Field>
          </div>
        ) : null}
        <ActionError error={action.error} />
        {why ? <p id="node-submit-why" className="field__hint" data-testid="node-submit-why">{why}</p> : null}
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!!why || action.pending} aria-describedby={why ? "node-submit-why" : undefined} data-testid="node-submit">افزودن</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function UomSelect({ value, onChange, uoms, testId, label = "واحد" }: { value: string; onChange: (v: string) => void; uoms: MaterialUom[]; testId: string; label?: string }) {
  return (
    <Field label={label}>
      {(id) => (
        <select id={id} className="input" value={value} onChange={(e) => { onChange(e.target.value); }} data-testid={testId}>
          <option value="">— انتخاب واحد —</option>
          {uoms.filter((u) => u.status !== "RETIRED").map((u) => <option key={u.code} value={u.code}>{u.label_fa} ({u.code})</option>)}
        </select>
      )}
    </Field>
  );
}

/** Create / edit one material line (PATCH needs the revision If-Match). The material comes from the master picker;
 * «پیشنهاد تطبیق» lists suggestions the user may pick - nothing is linked automatically (C-127, C-144). */
export function LineDialog({ base, version, nodes, roles, line, defaultNode, onClose }: { base: string; version: number; nodes: BomNode[]; roles: MaterialRole[]; line: BomLine | null; defaultNode: string | null; onClose: () => void }) {
  const action = useAction();
  const match = useAction();
  const uoms = useUoms();
  const parts = nodes.filter((n) => n.node_kind !== "PRODUCT");
  const [picked, setNode] = useState("");
  // follows the loaded nodes (see pickNode): default = the selected tree node, else the first part / assembly
  const node = pickNode(nodes, picked, line?.node_id ?? (defaultNode && parts.some((n) => n.bom_node_id === defaultNode) ? defaultNode : (parts[0]?.bom_node_id ?? null)));
  const activeRoles = roles.filter((r) => r.status === "ACTIVE");
  const [pickedRole, setRole] = useState(line?.role_code ?? "");
  const role = line ? (line.role_code) : activeRoles.some((r) => r.code === pickedRole) ? pickedRole : (activeRoles[0]?.code ?? "");
  const [material, setMaterial] = useState(line?.material_id ?? "");
  const [materialLabel, setMaterialLabel] = useState<PickOption | null>(line?.material_id ? { id: line.material_id, label: `${line.material_code_snapshot ?? ""} · ${line.material_text_raw}` } : null);
  const [raw, setRaw] = useState(line?.material_text_raw ?? "");
  const [qty, setQty] = useState(line?.net_qty ?? "");
  const [uom, setUom] = useState(line?.qty_uom ?? "");
  const [source, setSource] = useState(line?.waste_source ?? "LINE");
  const [rate, setRate] = useState(line?.waste_rate ?? "");
  const [wasteReason, setWasteReason] = useState(line?.waste_reason ?? "");
  const [usage, setUsage] = useState(line?.usage_location ?? "");
  const [grade, setGrade] = useState(line?.required_grade_text ?? "");
  const [alt, setAlt] = useState(line?.alternative_set_label ?? "");
  const [suggestions, setSuggestions] = useState<{ material_id: string; code: string; canonical_name_fa: string; basis: string; score: string }[] | null>(null);
  const why = line
    ? null
    : !node
      ? (nodes.length === 0 ? "ساختار BOM هنوز بارگذاری نشده است؛ چند لحظه صبر کنید." : "قطعه یا مجموعه را انتخاب کنید.")
      : !role ? (roles.length === 0 ? "فهرست نقش‌های ماده هنوز بارگذاری نشده است." : "نقش فعالی برای ماده تعریف نشده است.") : null;
  const submit = () => {
    const body: Record<string, unknown> = {
      material_id: material || null,
      material_text_raw: raw.trim(),
      net_qty: qty.trim() || null,
      qty_uom: uom || null,
      waste_source: source,
      waste_rate: source === "UNKNOWN" ? null : rate.trim() || null,
      waste_reason: wasteReason.trim(),
      usage_location: usage.trim(),
      required_grade_text: grade.trim(),
      alternative_set_label: alt.trim(),
    };
    const run = line
      ? action.run((key) => patch4(`/engineering/bom-lines/${line.bom_line_id}`, g4.line, body, key, version), [K4.bom])
      : action.run((key) => send4(`${base}/lines`, g4.line, { ...body, node_id: node, role_code: role }, key), [K4.bom]);
    void run.then((r) => { if (r) onClose(); });
  };
  const suggest = () => {
    void match.run(() => read4("/materials/items/match", g4.match, { text: raw.trim(), limit: 5 })).then((r) => { if (r) setSuggestions(r.data.suggestions); });
  };
  return (
    <Dialog title={line ? `ویرایش ردیف ${line.display_label_fa}` : "افزودن ردیف مواد"} onClose={onClose} testId="bom-line-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        {!line ? (
          <div className="formgrid">
            <Field label="قطعه / مجموعه">
              {(id) => (
                <select id={id} className="input" value={node} onChange={(e) => { setNode(e.target.value); }} data-testid="line-node">
                  {nodes.map((n) => <option key={n.bom_node_id} value={n.bom_node_id}>{NODE_KIND[n.node_kind]} · {n.name_fa}</option>)}
                </select>
              )}
            </Field>
            <Field label="نقش ماده">
              {(id) => (
                <select id={id} className="input" value={role} onChange={(e) => { setRole(e.target.value); }} data-testid="line-role">
                  {activeRoles.map((r) => <option key={r.code} value={r.code}>{r.label_fa}</option>)}
                </select>
              )}
            </Field>
          </div>
        ) : null}
        <SearchPicker
          label="ماده از فهرست مواد (کد راهکاران)"
          testId="line-material"
          value={material}
          onChange={setMaterial}
          current={materialLabel}
          queryKey={[...K4.materials, "pick"]}
          emptyLabel="— بدون ماده (ردیف شناخته‌نشده) —"
          placeholder="کد یا نام ماده…"
          fetchPage={async (q, cursor, signal) => {
            const d = (await get4("/materials/items", g4.materialPage, { q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
            return { options: d.items.map((m) => ({ id: m.material_id, label: `${m.code} · ${m.canonical_name_fa}`, disabled: m.status === "DISPUTED" || m.status === "RETIRED" })), next: d.page.next_cursor };
          }}
        />
        <Field label="متن خام ماده (همان‌طور که در منبع آمده)" hint="بدون ماده انتخاب‌شده ردیف «شناخته‌نشده» می‌ماند و مانع تأیید است.">
          {(id, h) => <input id={id} className="input" maxLength={300} aria-describedby={h} value={raw} onChange={(e) => { setRaw(e.target.value); }} data-testid="line-raw" />}
        </Field>
        <div className="actions">
          <button type="button" className="btn btn--outline btn--small" disabled={!raw.trim() || match.pending} onClick={suggest} data-testid="line-suggest">پیشنهاد تطبیق</button>
        </div>
        <ActionError error={match.error} />
        {suggestions ? (
          suggestions.length === 0 ? (
            <p className="field__hint" data-testid="line-suggestions-empty">پیشنهادی پیدا نشد؛ ماده را از فهرست انتخاب کنید یا ردیف را شناخته‌نشده نگه دارید.</p>
          ) : (
            <ul className="p4suggest" data-testid="line-suggestions" aria-label="پیشنهادهای تطبیق (اعمال خودکار نمی‌شود)">
              {suggestions.map((x) => (
                <li key={x.material_id}>
                  <button type="button" className="btn btn--link btn--small" onClick={() => { setMaterial(x.material_id); setMaterialLabel({ id: x.material_id, label: `${x.code} · ${x.canonical_name_fa}` }); }}>
                    <bdi dir="ltr">{x.code}</bdi> · {x.canonical_name_fa}
                  </button>
                  <small className="muted"> {MATCH_BASIS[x.basis] ?? x.basis} · امتیاز <bdi dir="ltr">{x.score}</bdi></small>
                </li>
              ))}
            </ul>
          )
        ) : null}
        <div className="formgrid">
          <Field label="مصرف خالص در هر واحد" hint="خالی = نامشخص (صفر نیست)">{(id, h) => <input id={id} className="input" dir="ltr" inputMode="decimal" aria-describedby={h} value={qty} onChange={(e) => { setQty(e.target.value); }} data-testid="line-qty" />}</Field>
          <UomSelect value={uom} onChange={setUom} uoms={uoms.data ?? []} testId="line-uom" label="واحد مصرف" />
        </div>
        <Field label="منبع پرت">
          {(id) => (
            <select id={id} className="input" value={source} onChange={(e) => { setSource(e.target.value); }} data-testid="line-waste-source">
              <option value="LINE">مقدار همین ردیف (با BOM تأیید می‌شود)</option>
              <option value="UNKNOWN">نامشخص (مانع تأیید)</option>
              <option value="RULE" disabled>قاعده پرت تأییدشده — بسته است (DEC-031)</option>
            </select>
          )}
        </Field>
        {source === "LINE" ? (
          <div className="formgrid">
            <Field label="نرخ پرت (کسر از خالص، مثل 0.08)">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={rate} onChange={(e) => { setRate(e.target.value); }} data-testid="line-waste-rate" />}</Field>
            <Field label="دلیل / منبع مقدار پرت">{(id) => <input id={id} className="input" maxLength={1000} value={wasteReason} onChange={(e) => { setWasteReason(e.target.value); }} data-testid="line-waste-reason" />}</Field>
          </div>
        ) : null}
        <div className="formgrid">
          <Field label="محل مصرف">{(id) => <input id={id} className="input" maxLength={200} value={usage} onChange={(e) => { setUsage(e.target.value); }} />}</Field>
          <Field label="گرید موردنیاز (متن)">{(id) => <input id={id} className="input" maxLength={100} value={grade} onChange={(e) => { setGrade(e.target.value); }} />}</Field>
          <Field label="گروه جایگزین">{(id) => <input id={id} className="input" maxLength={60} value={alt} onChange={(e) => { setAlt(e.target.value); }} />}</Field>
        </div>
        <ActionError error={action.error} />
        {why ? <p id="line-submit-why" className="field__hint" data-testid="line-submit-why">{why}</p> : null}
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!!why || action.pending} aria-describedby={why ? "line-submit-why" : undefined} data-testid="line-submit">{line ? "ذخیره" : "افزودن ردیف"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------- reports
/** Read-only reports of one revision: aggregate for N units (BOM-02), comparison with another revision, BOM/DXF
 * reconciliation (DEC-077 comparator; never part of release), plus the closed legacy import / waste-rule actions. */
function BomReports({ r }: { r: BomRevision }) {
  const [qty, setQty] = useState("1");
  const [asked, setAsked] = useState<string | null>(null);
  const [other, setOther] = useState(r.copied_from_bom_revision_id ?? r.parent_revision_id ?? "");
  const base = `/engineering/boms/${r.bom_revision_id}`;
  const aggregate = useQuery({
    queryKey: [...K4.bom, "aggregate", r.bom_revision_id, r.row_version, asked],
    enabled: asked !== null,
    queryFn: async ({ signal }) => (await get4(`${base}/aggregate`, g4.aggregate, { quantity: asked ?? "1" }, signal)).data,
  });
  const comparison = useQuery({
    queryKey: [...K4.bom, "comparison", r.bom_revision_id, r.row_version, other],
    enabled: !!other,
    queryFn: async ({ signal }) => (await get4(`${base}/comparison`, g4.comparison, { other_bom_revision_id: other }, signal)).data,
  });
  const reconciliation = useQuery({
    queryKey: [...K4.bom, "dxf", r.bom_revision_id, r.row_version],
    queryFn: async ({ signal }) => (await get4(`${base}/dxf-reconciliation`, g4.reconciliation, undefined, signal)).data,
  });
  return (
    <div className="p3grid p4reports">
      <section className="panel p3panel" aria-labelledby="bom-agg-title" data-testid="bom-aggregate">
        <div className="p3panel__head">
          <h2 id="bom-agg-title">جمع مواد برای تعداد سفارش</h2>
        </div>
        <form className="form p4inline" onSubmit={(e) => { e.preventDefault(); setAsked(qty.trim() || "1"); }}>
          <Field label={`تعداد (${OUTPUT_UOM[r.output_uom] ?? r.output_uom})`}>{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={qty} onChange={(e) => { setQty(e.target.value); }} data-testid="agg-qty" />}</Field>
          <button type="submit" className="btn btn--outline btn--compact" data-testid="agg-run">محاسبه</button>
        </form>
        {asked === null ? (
          <p className="field__hint">ضرب در مسیر درخت؛ هر رخداد یک بار شمرده می‌شود (BOM-02).</p>
        ) : (
          <DataView query={aggregate} loading="در حال محاسبه…" errorTitle="جمع مواد محاسبه نشد" isEmpty={(d) => d.rows.length === 0} empty={{ title: "ردیف قابل جمعی نیست." }}>
            {(d) => (
              <TableWrap>
                <table className="p3table" data-testid="agg-table">
                  <caption className="sr-only">جمع مواد</caption>
                  <thead>
                    <tr>
                      <th scope="col">کد</th>
                      <th scope="col">ماده</th>
                      <th scope="col">خالص</th>
                      <th scope="col">با پرت</th>
                      <th scope="col">ردیف‌ها</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.rows.map((x, i) => (
                      <tr key={`${x.material_id ?? "none"}-${x.colour_id ?? ""}-${x.finish_id ?? ""}-${x.qty_uom}-${String(i)}`}>
                        <td>{x.material_code ? <bdi dir="ltr" className="code14">{x.material_code}</bdi> : <span className="muted">بدون کد</span>}</td>
                        <td>{x.material_text_raw || "—"}</td>
                        <td><Qty value={x.net_total} unit={x.qty_uom} /></td>
                        <td><Qty value={x.gross_total} unit={x.qty_uom} /></td>
                        <td>{toFaDigits(x.line_count)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        )}
      </section>
      <section className="panel p3panel" aria-labelledby="bom-cmp-title" data-testid="bom-compare">
        <div className="p3panel__head">
          <h2 id="bom-cmp-title">مقایسه با نسخه دیگر</h2>
        </div>
        <SearchPicker
          label="نسخه مقایسه"
          testId="cmp-other"
          value={other}
          onChange={setOther}
          searchable={false}
          queryKey={[...K4.bom, "cmp-pick", r.style_revision_id]}
          emptyLabel="— انتخاب نسخه —"
          fetchPage={async (_q, cursor, signal) => {
            const d = (await get4("/engineering/boms", g4.bomRevPage, { style_revision_id: r.style_revision_id, cursor, page_size: PICK_PAGE }, signal)).data;
            return { options: d.items.filter((x) => x.bom_revision_id !== r.bom_revision_id).map(bomOption), next: d.page.next_cursor };
          }}
        />
        {other ? (
          <DataView query={comparison} loading="در حال مقایسه…" errorTitle="مقایسه انجام نشد" isEmpty={(d) => d.changes.length === 0} empty={{ title: "دو نسخه تفاوتی ندارند." }}>
            {(d) => (
              <ul className="p4changes" data-testid="cmp-changes">
                {d.changes.map((c, i) => (
                  <li key={`${c.key}-${String(i)}`} data-testid="cmp-change">
                    <StatusChip {...toneLabel(CHANGE_KIND, c.change)} /> {c.ref_kind === "NODE" ? "گره" : "ردیف"} <bdi dir="ltr">{c.key}</bdi>
                    {c.fields.length ? <small className="muted"> · {c.fields.join("، ")}</small> : null}
                  </li>
                ))}
              </ul>
            )}
          </DataView>
        ) : (
          <p className="field__hint">نسخه‌ای برای مقایسه انتخاب نشده است.</p>
        )}
      </section>
      <section className="panel p3panel" aria-labelledby="bom-dxf-title" data-testid="bom-reconciliation">
        <div className="p3panel__head">
          <h2 id="bom-dxf-title">تطبیق BOM با الگوی DXF</h2>
          <span className="p3pill">گزارش مقایسه · DEC-077</span>
        </div>
        <DataView query={reconciliation} loading="در حال مقایسه با الگو…" errorTitle="گزارش تطبیق دریافت نشد">
          {(d) => (
            <>
              <p>
                نتیجه: <StatusChip {...toneLabel(VERDICT, d.verdict)} testId="dxf-verdict" /> · قطعه‌های BOM {toFaDigits(d.part_count)} · قطعه‌های الگو {d.piece_count === null ? "نامشخص" : toFaDigits(d.piece_count)} · بدون الگو {toFaDigits(d.parts_without_pattern)} · برش بدون تیغه تأییدشده {toFaDigits(d.cut_parts_without_approved_die)}
              </p>
              <p className="field__hint">این گزارش فقط مقایسه است و جزو قواعد آزادسازی نیست؛ مصرف خودکار از DXF ساخته نمی‌شود.</p>
              {d.discrepancies.length ? (
                <ul className="p3warnlist" data-testid="dxf-discrepancies">
                  {d.discrepancies.slice(0, 50).map((x, i) => (
                    <li key={`${x.code}-${x.ref}-${String(i)}`} className="p3warnlist__item">
                      {DISCREPANCY[x.code] ?? x.code}: {x.label || "—"}
                    </li>
                  ))}
                </ul>
              ) : null}
            </>
          )}
        </DataView>
        <div className="actions">
          <ClosedAction label="اعمال فایل قدیمی BOM" closed={CLOSED.bomImportApply} testId="bom-import-apply" />
          <ClosedAction label="تأیید قاعده پرت" closed={CLOSED.wasteRuleApprove} testId="waste-rule-approve" />
        </div>
      </section>
    </div>
  );
}

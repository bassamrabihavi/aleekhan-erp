// Page 16 «مسیر عملیات و OPC» (PHASE_04 / 04.5, MOCK_UI_BINDING §9.4; catalogue 13_20 template, target = contact
// sheet). One OPC revision per style revision: operations (kind, persons, optional / alternative group, quality gate),
// finish-to-start dependencies (parallel = no edge; an edge that would close a cycle is refused by the server and the
// refusal is shown, OPC-01), resource requirements (several at once, classes only - machines / lines are PHASE_05)
// and the parallel levels of the server's graph validation. Times only from PUBLISHED standards, five separate
// figures (TIME-02); otherwise «استاندارد منتشرشده ندارد» (TIME-01). Approve per revision by another engineering
// approver with fresh MFA (DEC-010 (a)); a PAIR route needs the explicit shoe-route confirmation; generic template
// approval stays closed. The OPC never assigns the production line (Planning, PHASE_05).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { CLOSED, g4, get4, K4, NO_APPROVED_STANDARD, PERM4, read4, send4, type OpcOperation, type OpcRevision, type OpcValidation, type ResourceClass } from "../api/phase04";
import { g, get, PERM } from "../api/phase02";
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
import { OP_KIND, RESOURCE_KIND, REVISION4 } from "../lib/labels04";
import { countText } from "../lib/p3format";
import { fetchAllOptions } from "../lib/paging";
import { PICK_PAGE } from "../lib/p3pickers";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { Cards, Denied, Gate, InfoButtons, Kpis, Process, SearchField, Shell, StatusFilter, TablePanel, Tasks, Visual } from "./engTemplate";
import { P3Head, StyleRevisionField } from "./phase03Shared";
import { ClosedAction, Durations, P4Tabs, ProblemList, Sid } from "./phase04Shared";

const OWNER = "مالک: مهندسی و طراحی. زمان‌ها فقط از استاندارد منتشرشده مطالعه زمان (هرگز عدد نمایشی). تخصیص خط تولید با برنامه‌ریزی است، نه OPC.";
const RULES =
  "وابستگی‌ها پایان‌به‌شروع هستند و حلقه پذیرفته نمی‌شود (OPC-01)؛ عملیات بدون وابستگی موازی اجرا می‌شوند. زمان نفر، ماشین، آماده‌سازی و انتظار جدا نگه داشته می‌شوند و جمع نمی‌شوند. هر OPC جداگانه با تأییدکننده مهندسی دیگر و MFA تازه تأیید می‌شود (DEC-010)؛ تأیید الگوی عمومی عملیات بسته است. مسیر جفتی (کفش) تأیید صریح مسیر لازم دارد.";

export function OpcPage({ revisionId }: { revisionId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM4.opcRead)) return <Denied testId="opc-page" page="صفحه ۱۶ · فاز ۴" title="مسیر عملیات و OPC" />;
  return <OpcView revisionId={revisionId} />;
}

type OpcDialog = "new" | "copy" | "operation" | "reject" | "approve" | null;

function OpcView({ revisionId }: { revisionId: string | null }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  // MOCK_UI_BINDING §9.4 filter «شناسه محصول / سریال»: an OPC belongs to a style revision; the picked serial gives its
  // style revision and the OPC list is filtered by it (listOpcRevisions?style_revision_id=)
  const [serialSel, setSerialSel] = useState("");
  const [srFilter, setSrFilter] = useState("");
  const [dialog, setDialog] = useState<OpcDialog>(null);
  const [depFor, setDepFor] = useState<OpcOperation | null>(null);
  const [resFor, setResFor] = useState<OpcOperation | null>(null);
  const newest = useQuery({
    queryKey: [...K4.opc, "newest", status, srFilter],
    queryFn: async ({ signal }) => (await get4("/engineering/opc", g4.opcRevPage, { status: status || undefined, style_revision_id: srFilter || undefined, page_size: 1 }, signal)).data,
  });
  const selId = revisionId ?? newest.data?.items[0]?.opc_revision_id ?? null;
  const one = useQuery({
    queryKey: [...K4.opc, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) => get4(`/engineering/opc/${selId ?? ""}`, g4.opcRev, undefined, signal),
  });
  const r: OpcRevision | null = one.data?.data ?? null;
  // REV-0454: If-Match only from the loaded revision (its ETag, else its row_version) - never a guessed 0; every
  // mutating action stays disabled / hidden until it is known
  const version: number | null = one.data ? (one.data.version ?? one.data.data.row_version) : null;
  const base = r ? `/engineering/opc/${r.opc_revision_id}` : "";
  const ops = useQuery({
    queryKey: [...K4.opc, "operations", selId, version],
    enabled: !!selId,
    queryFn: async ({ signal }) => (await get4(`/engineering/opc/${selId ?? ""}/operations`, g4.operationList, undefined, signal)).data,
  });
  const validation = useQuery({
    queryKey: [...K4.opc, "validation", selId, version],
    enabled: !!selId,
    queryFn: async () => (await read4(`/engineering/opc/${selId ?? ""}/validate`, g4.opcValidation)).data,
  });
  const classes = useQuery({
    queryKey: [...K4.reference, "resource-classes"],
    // every page (the API maximum is 100 per page; 200 was refused with 400 and left the picker empty)
    queryFn: async ({ signal }) => (await fetchAllOptions(async (paging) => (await get4("/engineering/resource-classes", g4.resourcePage, paging, signal)).data)).items,
    staleTime: 60_000,
  });
  const v: OpcValidation | null = validation.data ?? null;
  const all = ops.data?.items ?? [];
  const shown = all.filter((o) => !term.trim() || `${o.seq_label} ${o.title_fa}`.includes(term.trim()));
  const withStd = all.filter((o) => o.standard !== NO_APPROVED_STANDARD).length;
  const waits = all.filter((o) => o.op_kind === "WAIT").length;
  const graphErrors = v ? v.problems.filter((x) => x.code === "OPC_DEPENDENCY_CYCLE" || x.code === "OPC_OPERATION_UNREACHABLE").length : undefined;
  const draft = r?.status === "DRAFT";
  const editable = draft && can(PERM4.opcManage) && version !== null;
  const maker = !!r && r.created_by === me?.user.user_id;
  const inv = [K4.opc];
  const step = r ? (r.status === "DRAFT" ? 3 : r.status === "SUBMITTED" ? 4 : r.status === "APPROVED" || r.status === "SUPERSEDED" ? 5 : 3) : null;
  return (
    <Shell
      testId="opc-page"
      page="صفحه ۱۶"
      chip="16"
      head={
        <P3Head
          page="صفحه ۱۶ · فاز ۴"
          title="مسیر عملیات و OPC"
          lead="عملیات، وابستگی‌ها و منابع هر استایل؛ زمان فقط از استاندارد منتشرشده و جدا برای نفر، ماشین، آماده‌سازی و انتظار."
          actions={
            <>
              <InfoButtons owner={OWNER} rules={RULES} />
              {editable ? (
                <button type="button" className="btn btn--primary btn--compact" onClick={() => { setDialog("operation"); }} data-testid="opc-add-op">
                  <Icon name="plus" size={16} />
                  افزودن عملیات
                </button>
              ) : (
                <DisabledAction label="افزودن عملیات" reason={!r ? "OPCی انتخاب نشده است." : !draft ? "فقط نسخه پیش‌نویس ویرایش می‌شود؛ برای تغییر نسخه جدید بسازید." : "ویرایش OPC با نقش مهندسی است."} primary icon="plus" testId="opc-add-op" />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه OPC">
          <IconKpi icon="layers" label="عملیات" value={r ? toFaDigits(r.operation_count) : countText(undefined, one.isError)} note={r ? `نسخه ${toFaDigits(r.revision_no)} · ${REVISION4[r.status]?.label ?? r.status}` : "OPCی نیست"} testId="kpi-opc-ops" />
          <IconKpi icon="clock" label="استاندارد زمان منتشرشده" value={ops.data ? `${toFaDigits(withStd)} از ${toFaDigits(all.length)}` : countText(undefined, ops.isError)} note="بقیه: «استاندارد منتشرشده ندارد»" tone={ops.data && withStd === 0 && all.length > 0 ? "warn" : undefined} testId="kpi-opc-std" />
          <IconKpi icon="history" label="عملیات انتظار" value={ops.data ? toFaDigits(waits) : countText(undefined, ops.isError)} note="انتظار دقیقه نفر مصرف نمی‌کند" testId="kpi-opc-wait" />
          <IconKpi icon="alertCircle" label="خطاهای وابستگی" value={countText(graphErrors, validation.isError)} note={v ? (v.acyclic ? "بدون حلقه" : "حلقه وجود دارد") : "در حال کنترل"} tone={graphErrors ? "critical" : v ? "good" : undefined} testId="kpi-opc-graph" />
        </Kpis>
      }
      filters={
        <>
          <SerialFilter
            value={serialSel}
            onChange={(serialId, styleRevisionId) => {
              setSerialSel(serialId);
              setSrFilter(styleRevisionId);
              if (revisionId) navigate("/engineering/opc");
            }}
          />
          <SearchPicker
            label="OPC (شماره / نسخه)"
            testId="opc-select"
            value={selId ?? ""}
            onChange={(id) => { if (id) navigate(`/engineering/opc/${id}`); }}
            queryKey={[...K4.opc, "pick", status, srFilter]}
            emptyLabel={null}
            searchable={false}
            current={r ? opcOption(r) : null}
            fetchPage={async (_q, cursor, signal) => {
              const d = (await get4("/engineering/opc", g4.opcRevPage, { status: status || undefined, style_revision_id: srFilter || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
              return { options: d.items.map(opcOption), next: d.page.next_cursor };
            }}
          />
          <StatusFilter value={status} onChange={setStatus} options={REVISION4} />
          <SearchField value={term} onChange={setTerm} label="جستجو در عملیات" />
        </>
      }
      gate={
        <Gate
          items={[
            { label: "وابستگی‌ها حلقه ندارند (DAG).", ok: v ? v.acyclic : null },
            { label: "زمان کار و زمان انتظار جدا هستند.", ok: null },
            { label: "عملیات می‌تواند چند منبع هم‌زمان بخواهد.", ok: null },
            { label: "OPC مالک خط فیزیکی نیست؛ برنامه‌ریزی خط را تعیین می‌کند.", ok: null },
          ]}
          note={v ? (v.ready ? "کنترل سرور: آماده ارسال برای تأیید." : `کنترل سرور: ${toFaDigits(v.problems.length)} مورد باید رفع شود.`) : validation.isError ? "کنترل سرور انجام نشد." : "کنترل سرور در حال اجرا…"}
          extra={
            <>
              {v ? <ProblemList problems={v.problems} testId="opc-problems" empty="مشکلی گزارش نشد." /> : null}
              <div className="actions">
                {r && draft && can(PERM4.opcManage) ? (
                  <button type="button" className="btn btn--primary btn--compact" disabled={action.pending || version === null} onClick={() => { if (version !== null) void action.run((key) => send4(`${base}/submit`, g4.opcRev, {}, key, version), inv); }} data-testid="opc-submit">
                    ارسال برای تأیید
                  </button>
                ) : null}
                {r?.status === "SUBMITTED" && can(PERM4.opcApprove) && !maker ? (
                  <>
                    <button type="button" className="btn btn--primary btn--compact" disabled={version === null} onClick={() => { setDialog("approve"); }} data-testid="opc-approve">تأیید OPC</button>
                    <button type="button" className="btn btn--danger-outline btn--compact" disabled={version === null} onClick={() => { setDialog("reject"); }} data-testid="opc-reject">رد</button>
                  </>
                ) : null}
                {r?.status === "SUBMITTED" && can(PERM4.opcApprove) && maker ? <span className="field__hint" data-testid="opc-own">سازنده این نسخه نمی‌تواند آن را تأیید کند (تفکیک وظایف).</span> : null}
              </div>
              <ActionError error={action.error} />
            </>
          }
        />
      }
      visual={
        <Visual title="گراف وابستگی عملیات" id="p16-vis">
          <Graph ops={all} v={v} />
          <Cards
            items={[
              { label: "OPC Revision", value: r ? <><bdi dir="ltr" data-testid="opc-no">{r.opc_no}</bdi> · نسخه {toFaDigits(r.revision_no)} <StatusChip {...toneLabel(REVISION4, r.status)} testId="opc-status" /></> : "—" },
              { label: "Style (نسخه استایل)", value: <Sid id={r?.style_revision_id} /> },
              { label: "تدوین‌کننده", value: <Sid id={r?.created_by} /> },
              { label: "تأییدکننده", value: r?.decided_by ? <><Sid id={r.decided_by} /> · {r.decided_at ? formatJalaliDateTime(r.decided_at) : ""}</> : "—" },
              { label: "روش زمان‌سنجی", value: "مطالعه زمان (فقط استاندارد منتشرشده)" },
              { label: "تخصیص خط", value: <span className="muted">توسط برنامه‌ریزی (فاز ۵)؛ OPC خط را تعیین نمی‌کند</span> },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="جدول عملیات و زمان استاندارد"
          id="p16-table"
          actions={
            <>
              <button type="button" className="btn btn--outline btn--compact" disabled={!r || validation.isFetching} onClick={() => void validation.refetch()} data-testid="opc-validate">اجرای کنترل</button>
              {r && can(PERM4.opcManage) && (r.status === "APPROVED" || r.status === "REJECTED") ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("copy"); }} data-testid="opc-copy">نسخه جدید (کپی)</button> : null}
              {can(PERM4.opcManage) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("new"); }} data-testid="opc-new">OPC جدید</button> : null}
            </>
          }
        >
          {!selId && !newest.isPending ? (
            <EmptyState title="هنوز OPCی ثبت نشده است." hint={can(PERM4.opcManage) ? "با «OPC جدید» برای یک استایل پیش‌نویس بسازید." : undefined} />
          ) : (
            <DataView query={ops} loading="در حال دریافت عملیات…" errorTitle="عملیات OPC دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این OPC هنوز عملیات ندارد.", hint: editable ? "با «افزودن عملیات» شروع کنید." : undefined }}>
              {() => <OpsTable ops={shown} all={all} classes={classes.data ?? []} editable={editable} version={version} onDep={setDepFor} onRes={setResFor} canPlan={can(PERM4.studyManage)} />}
            </DataView>
          )}
        </TablePanel>
      }
      tasks={<Tasks items={v ? v.problems.slice(0, 5).map((x) => x.message_fa) : []} />}
      process={<Process steps={["نمونه‌سازی", "زمان‌سنجی", "مهندسی", "برنامه‌ریزی Planning (فاز ۵)"]} current={step === 5 ? 4 : step} />}
    >
      <div className="actions p4closedrow">
        <ClosedAction label="تأیید الگوی عمومی عملیات" closed={CLOSED.templateApprove} testId="template-approve" />
      </div>
      <P4Tabs active="opc" />
      {dialog === "new" ? <NewOpc onClose={() => { setDialog(null); }} /> : null}
      {dialog === "copy" && r ? <NewOpc copyOf={r} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "operation" && r ? <OperationDialog base={base} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "approve" && r && version !== null ? <ApproveOpc r={r} version={version} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "reject" && r && version !== null ? <ReasonDialog title="رد نسخه OPC" submitLabel="رد" danger action={action} onClose={() => { setDialog(null); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`${base}/reject`, g4.opcRev, { reason }, key, version), inv))} /> : null}
      {depFor && r ? <DependencyDialog base={base} op={depFor} ops={all} onClose={() => { setDepFor(null); }} /> : null}
      {resFor ? <ResourceDialog op={resFor} classes={classes.data ?? []} classesError={classes.error} onClose={() => { setResFor(null); }} /> : null}
    </Shell>
  );
}

/** «شناسه محصول / سریال»: a serial (searched by its number) whose style revision filters the OPC list. */
function SerialFilter({ value, onChange }: { value: string; onChange: (serialId: string, styleRevisionId: string) => void }) {
  const { can } = useAuth();
  const [revOf] = useState(() => new Map<string, string>());
  if (!can(PERM.serialRead)) return null;
  return (
    <SearchPicker
      label="شناسه محصول / سریال"
      testId="opc-serial"
      value={value}
      onChange={(id) => { onChange(id, id ? (revOf.get(id) ?? "") : ""); }}
      queryKey={["p2", "serials", "for-p16"]}
      emptyLabel="— همه —"
      placeholder="شماره سریال…"
      fetchPage={async (q, cursor, signal) => {
        const d = (await get("/identity/serials", g.serialPage, { q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
        for (const x of d.items) revOf.set(x.serial_id, x.style_revision_id);
        return { options: d.items.map((x) => ({ id: x.serial_id, label: `${x.serial_number}${x.product_code ? ` · ${x.product_code}` : ""}` })), next: d.page.next_cursor };
      }}
    />
  );
}

function opcOption(r: OpcRevision): PickOption {
  return { id: r.opc_revision_id, label: `${r.opc_no} · نسخه ${toFaDigits(r.revision_no)} · ${REVISION4[r.status]?.label ?? r.status}` };
}

// ------------------------------------------------------------------------------------------ graph
/** Parallel levels of the server's validation (operations of one level run in parallel); a cycle lists its members. */
function Graph({ ops, v }: { ops: OpcOperation[]; v: OpcValidation | null }) {
  const byId = new Map(ops.map((o) => [o.opc_operation_id, o]));
  const label = (id: string) => byId.get(id)?.seq_label ?? id.slice(0, 6);
  if (ops.length === 0) return <EmptyState title="عملیاتی برای رسم نیست." />;
  if (!v) return <p className="field__hint">در حال کنترل گراف…</p>;
  if (!v.acyclic) {
    return (
      <div className="notice notice--error" role="alert" data-testid="opc-cycle">
        <strong>حلقه وابستگی:</strong> {v.cycle_operation_ids.map(label).join(" ← ")}
      </div>
    );
  }
  const edges = ops.flatMap((o) => o.predecessor_ids.map((p) => `${label(p)} ← ${o.seq_label}`));
  return (
    <div className="p4graph" data-testid="opc-graph">
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- the levels scroll sideways on phones; a scrollable region must be reachable by keyboard */}
      <ol className="p4levels" aria-label="سطح‌های موازی (عملیات یک سطح هم‌زمان)" tabIndex={0}>
        {v.parallel_levels.map((lvl, i) => (
          <li key={lvl.join("-")} className="p4levels__level" data-testid="opc-level">
            <span className="p4levels__n">سطح {toFaDigits(i + 1)}</span>
            <ul className="p4levels__ops">
              {lvl.map((id) => (
                <li key={id} className="p4levels__op">
                  <bdi dir="ltr">{label(id)}</bdi> · {byId.get(id)?.title_fa ?? "—"}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      <p className="field__hint" data-testid="opc-edges">وابستگی‌ها (پیش‌نیاز ← پسین): {edges.length ? edges.join("، ") : "ندارد (همه موازی)"}</p>
    </div>
  );
}

// ------------------------------------------------------------------------------------- operations
function OpsTable({ ops, all, classes, editable, version, onDep, onRes, canPlan }: { ops: OpcOperation[]; all: OpcOperation[]; classes: ResourceClass[]; editable: boolean; version: number | null; onDep: (o: OpcOperation) => void; onRes: (o: OpcOperation) => void; canPlan: boolean }) {
  const action = useAction();
  const seq = (id: string) => all.find((o) => o.opc_operation_id === id)?.seq_label ?? id.slice(0, 6);
  const cls = (id: string) => classes.find((c) => c.resource_class_id === id);
  return (
    <>
      <ActionError error={action.error} />
      <TableWrap wide phoneScroll>
        <table className="p3table p4ops" data-testid="opc-ops">
          <caption className="sr-only">عملیات OPC</caption>
          <thead>
            <tr>
              <th scope="col">شناسه (توالی)</th>
              <th scope="col">عملیات</th>
              <th scope="col">نوع / نفر</th>
              <th scope="col">منبع موردنیاز</th>
              <th scope="col">پیش‌نیاز</th>
              <th scope="col">زمان (منتشرشده)</th>
              <th scope="col">وضعیت زمان</th>
              <th scope="col">عملیات</th>
            </tr>
          </thead>
          <tbody>
            {ops.map((o) => (
              <tr key={o.opc_operation_id} data-testid="opc-op-row">
                <td><bdi dir="ltr">{o.seq_label}</bdi></td>
                <td>
                  {o.title_fa}
                  {o.optional ? <small className="muted"> · اختیاری</small> : null}
                  {o.alternative_group ? <small className="muted"> · گروه جایگزین <bdi dir="ltr">{o.alternative_group}</bdi></small> : null}
                  {o.quality_gate ? <small className="muted"> · دروازه کیفیت</small> : null}
                </td>
                <td>
                  {OP_KIND[o.op_kind] ?? o.op_kind}
                  <br />
                  <small className="muted">نفر {toFaDigits(o.min_persons)}–{toFaDigits(o.max_persons)}</small>
                </td>
                <td>
                  {o.resource_requirements.length === 0 ? <span className="muted">—</span> : (
                    <ul className="p4mini">
                      {o.resource_requirements.map((q) => (
                        <li key={q.resource_requirement_id}>
                          {cls(q.resource_class_id)?.label_fa ?? <Sid id={q.resource_class_id} />} × {toFaDigits(q.quantity)}
                          {q.concurrent ? <small className="muted"> (هم‌زمان)</small> : null}
                          {editable ? <button type="button" className="btn btn--link btn--small" aria-label="حذف منبع" disabled={action.pending} onClick={() => { if (version !== null) void action.run((key) => send4(`/engineering/opc-resource-requirements/${q.resource_requirement_id}/remove`, g4.opcRev, {}, key, version), [K4.opc]); }}>×</button> : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td>
                  {o.dependencies.length === 0 ? <span className="muted">ندارد</span> : (
                    <ul className="p4mini">
                      {o.dependencies.map((d) => (
                        <li key={d.opc_dependency_id} data-testid="opc-dep">
                          <bdi dir="ltr">{seq(d.predecessor_id)}</bdi>
                          {editable ? <button type="button" className="btn btn--link btn--small" aria-label={`حذف وابستگی به ${seq(d.predecessor_id)}`} disabled={action.pending} onClick={() => { if (version !== null) void action.run((key) => send4(`/engineering/opc-dependencies/${d.opc_dependency_id}/remove`, g4.opcRev, {}, key, version), [K4.opc]); }}>×</button> : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td><Durations value={o.standard} compact testId="opc-op-std" /></td>
                <td>
                  {/* MOCK_UI_BINDING §9.4 «وضعیت» = the state of the operation's time standard (operations have no own state) */}
                  {o.standard === NO_APPROVED_STANDARD ? <StatusChip tone="warning" label="بدون استاندارد منتشرشده" testId="opc-op-state" /> : <StatusChip tone="success" label="استاندارد منتشرشده" testId="opc-op-state" />}
                </td>
                <td>
                  <span className="p4rowactions">
                    {editable ? (
                      <>
                        <button type="button" className="btn btn--outline btn--small" onClick={() => { onDep(o); }} data-testid="opc-op-dep">وابستگی</button>
                        <button type="button" className="btn btn--outline btn--small" onClick={() => { onRes(o); }} data-testid="opc-op-res">منبع</button>
                        <button type="button" className="btn btn--danger-outline btn--small" disabled={action.pending} onClick={() => { if (version !== null) void action.run((key) => send4(`/engineering/opc-operations/${o.opc_operation_id}/remove`, g4.opcRev, {}, key, version), [K4.opc]); }} data-testid="opc-op-remove">حذف</button>
                      </>
                    ) : null}
                    {canPlan ? <a className="btn btn--link btn--small" href={`#/engineering/time-studies/plan/${o.opc_revision_id}/${o.opc_operation_id}`} data-testid="opc-op-study">زمان‌سنجی</a> : null}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    </>
  );
}

// ---------------------------------------------------------------------------------------- dialogs
function NewOpc({ copyOf, onClose }: { copyOf?: OpcRevision; onClose: () => void }) {
  const action = useAction();
  const [rev, setRev] = useState("");
  const [reason, setReason] = useState("");
  const submit = () => {
    const body = copyOf
      ? { style_revision_id: copyOf.style_revision_id, copy_from_opc_revision_id: copyOf.opc_revision_id, change_reason: reason.trim() }
      : { style_revision_id: rev, change_reason: reason.trim() };
    void action.run((key) => send4("/engineering/opc", g4.opcRev, body, key), [K4.opc]).then((r) => {
      if (r) {
        onClose();
        navigate(`/engineering/opc/${r.data.opc_revision_id}`);
      }
    });
  };
  return (
    <Dialog title={copyOf ? "نسخه جدید OPC (کپی از همین نسخه)" : "OPC جدید"} onClose={onClose} testId="opc-new-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        {copyOf ? <p className="lead">عملیات، وابستگی‌ها و منابع <bdi dir="ltr">{copyOf.opc_no}</bdi> در یک پیش‌نویس جدید کپی می‌شود.</p> : <StyleRevisionField value={rev} onChange={setRev} />}
        <p className="field__hint">الگوهای عمومی عملیات هنوز تأیید نشده‌اند (DEC-010)؛ عملیات را دستی اضافه کنید.</p>
        <Field label="دلیل تغییر">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="opc-new-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={(!copyOf && !rev) || action.pending} data-testid="opc-new-submit">ایجاد پیش‌نویس</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function OperationDialog({ base, onClose }: { base: string; onClose: () => void }) {
  const action = useAction();
  const [seq, setSeq] = useState("");
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("MANUAL");
  const [minP, setMinP] = useState("1");
  const [maxP, setMaxP] = useState("1");
  const [optional, setOptional] = useState(false);
  const [alt, setAlt] = useState("");
  const [qc, setQc] = useState(false);
  const wait = kind === "WAIT";
  const submit = () => {
    const body: Record<string, unknown> = { seq_label: seq.trim(), title_fa: title.trim(), op_kind: kind, min_persons: wait ? 0 : Number(minP), max_persons: wait ? 0 : Number(maxP), optional, quality_gate: qc, alternative_group: alt.trim() || null };
    void action.run((key) => send4(`${base}/operations`, g4.operation, body, key), [K4.opc]).then((r) => { if (r) onClose(); });
  };
  return (
    <Dialog title="افزودن عملیات" onClose={onClose} testId="opc-op-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <div className="formgrid">
          <Field label="توالی (مثل 10)">{(id) => <input id={id} className="input" dir="ltr" maxLength={16} required value={seq} onChange={(e) => { setSeq(e.target.value); }} data-testid="op-seq" />}</Field>
          <Field label="نوع">
            {(id) => (
              <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }} data-testid="op-kind">
                {Object.entries(OP_KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            )}
          </Field>
        </div>
        <Field label="عنوان عملیات">{(id) => <input id={id} className="input" maxLength={200} required value={title} onChange={(e) => { setTitle(e.target.value); }} data-testid="op-title" />}</Field>
        {wait ? (
          <p className="field__hint">عملیات انتظار نفر ندارد و دقیقه نفر مصرف نمی‌کند.</p>
        ) : (
          <div className="formgrid">
            <Field label="کمترین نفر">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={minP} onChange={(e) => { setMinP(e.target.value); }} />}</Field>
            <Field label="بیشترین نفر">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={maxP} onChange={(e) => { setMaxP(e.target.value); }} data-testid="op-max" />}</Field>
          </div>
        )}
        <Field label="گروه جایگزین (اختیاری)">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={alt} onChange={(e) => { setAlt(e.target.value); }} />}</Field>
        <label className="check">
          <input type="checkbox" checked={optional} onChange={(e) => { setOptional(e.target.checked); }} /> عملیات اختیاری
        </label>
        <label className="check">
          <input type="checkbox" checked={qc} onChange={(e) => { setQc(e.target.checked); }} /> دروازه کیفیت
        </label>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!seq.trim() || !title.trim() || action.pending} data-testid="op-submit">افزودن</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** A finish-to-start edge into `op`. A cycle is refused by the server (OPC_DEPENDENCY_CYCLE) and the dialog shows it. */
function DependencyDialog({ base, op, ops, onClose }: { base: string; op: OpcOperation; ops: OpcOperation[]; onClose: () => void }) {
  const action = useAction();
  const candidates = ops.filter((o) => o.opc_operation_id !== op.opc_operation_id && !op.predecessor_ids.includes(o.opc_operation_id));
  const [pred, setPred] = useState(candidates[0]?.opc_operation_id ?? "");
  return (
    <Dialog title={`پیش‌نیاز برای ${op.seq_label} · ${op.title_fa}`} onClose={onClose} testId="opc-dep-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4(`${base}/dependencies`, g4.dependency, { predecessor_id: pred, successor_id: op.opc_operation_id, kind: "FINISH_START" }, key), [K4.opc]).then((r) => { if (r) onClose(); }); }}>
        <Field label="عملیات پیش‌نیاز (پایان‌به‌شروع)">
          {(id) => (
            <select id={id} className="input" value={pred} onChange={(e) => { setPred(e.target.value); }} data-testid="dep-pred">
              {candidates.map((o) => <option key={o.opc_operation_id} value={o.opc_operation_id}>{o.seq_label} · {o.title_fa}</option>)}
            </select>
          )}
        </Field>
        <p className="field__hint">وابستگی‌ای که حلقه بسازد پذیرفته نمی‌شود.</p>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!pred || action.pending} data-testid="dep-submit">افزودن وابستگی</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

function ResourceDialog({ op, classes, classesError, onClose }: { op: OpcOperation; classes: ResourceClass[]; classesError: unknown; onClose: () => void }) {
  const { can } = useAuth();
  const action = useAction();
  const create = useAction();
  const active = classes.filter((c) => c.status === "ACTIVE");
  const [cls, setCls] = useState(active[0]?.resource_class_id ?? "");
  const [qty, setQty] = useState("1");
  const [concurrent, setConcurrent] = useState(true);
  const [kind, setKind] = useState("SKILL");
  const [code, setCode] = useState("");
  const [label, setLabel] = useState("");
  return (
    <Dialog title={`منبع موردنیاز ${op.seq_label} · ${op.title_fa}`} onClose={onClose} testId="opc-res-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4(`/engineering/opc-operations/${op.opc_operation_id}/resource-requirements`, g4.requirement, { resource_class_id: cls, quantity: Number(qty), concurrent }, key), [K4.opc]).then((r) => { if (r) onClose(); }); }}>
        <Field label="رده منبع">
          {(id) => (
            <select id={id} className="input" value={cls} onChange={(e) => { setCls(e.target.value); }} data-testid="res-class">
              <option value="">— انتخاب —</option>
              {active.map((c) => <option key={c.resource_class_id} value={c.resource_class_id}>{RESOURCE_KIND[c.kind] ?? c.kind} · {c.label_fa} ({c.code})</option>)}
            </select>
          )}
        </Field>
        <ActionError error={classesError} />
        <div className="formgrid">
          <Field label="تعداد">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={qty} onChange={(e) => { setQty(e.target.value); }} data-testid="res-qty" />}</Field>
          <label className="check">
            <input type="checkbox" checked={concurrent} onChange={(e) => { setConcurrent(e.target.checked); }} /> هم‌زمان با منابع دیگر
          </label>
        </div>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!cls || action.pending} data-testid="res-submit">افزودن منبع</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
      {can(PERM4.opcReference) ? (
        <form className="form p4subform" onSubmit={(e) => { e.preventDefault(); void create.run((key) => send4("/engineering/resource-classes", (x: unknown): x is ResourceClass => typeof x === "object" && x !== null && "resource_class_id" in x, { kind, code: code.trim(), label_fa: label.trim() }, key), [K4.reference]).then((r) => { if (r) { setCls(r.data.resource_class_id); setCode(""); setLabel(""); } }); }}>
          <p className="field__hint">رده منبع موردنیاز در فهرست نیست؟ (فقط رده؛ ماشین و خط مشخص در فاز ۵)</p>
          <div className="formgrid">
            <Field label="نوع رده">
              {(id) => (
                <select id={id} className="input" value={kind} onChange={(e) => { setKind(e.target.value); }}>
                  {Object.entries(RESOURCE_KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              )}
            </Field>
            <Field label="کد (لاتین بزرگ)">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); }} data-testid="res-new-code" />}</Field>
            <Field label="عنوان">{(id) => <input id={id} className="input" maxLength={100} value={label} onChange={(e) => { setLabel(e.target.value); }} data-testid="res-new-label" />}</Field>
          </div>
          <ActionError error={create.error} />
          <button type="submit" className="btn btn--outline btn--compact" disabled={!code.trim() || !label.trim() || create.pending} data-testid="res-new-submit">ثبت رده منبع</button>
        </form>
      ) : null}
    </Dialog>
  );
}

/** Approve one OPC revision (MFA step-up on demand). A PAIR route needs the explicit shoe-route confirmation. */
function ApproveOpc({ r, version, onClose }: { r: OpcRevision; version: number; onClose: () => void }) {
  const action = useAction();
  const [note, setNote] = useState("");
  const [shoe, setShoe] = useState(false);
  const pair = r.output_uom === "PAIR";
  return (
    <Dialog title={`تأیید ${r.opc_no} نسخه ${toFaDigits(r.revision_no)}`} onClose={onClose} testId="opc-approve-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4(`/engineering/opc/${r.opc_revision_id}/approve`, g4.opcRev, pair ? { note: note.trim(), shoe_route_confirmed: shoe } : { note: note.trim() }, key, version), [K4.opc]).then((x) => { if (x) onClose(); }); }}>
        <p className="lead">تأیید با MFA تازه ثبت می‌شود؛ نسخه تأییدشده تغییرناپذیر است.</p>
        {pair ? (
          <label className="check">
            <input type="checkbox" checked={shoe} onChange={(e) => { setShoe(e.target.checked); }} data-testid="opc-shoe" /> مسیر جفتی (کفش) را صریحاً تأیید می‌کنم
          </label>
        ) : null}
        <Field label="یادداشت (اختیاری)">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={action.pending} data-testid="opc-approve-submit">تأیید</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}


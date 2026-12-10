// Pages 13 «مدیریت مقر و جیگ», 14 «نقشه و عملیات لیویس» and 17 «بسته فنی و آزادسازی مهندسی» (PHASE_03,
// MOCK_UI_BINDING §8, catalogue 13_20 template: page chips, four KPI cards, filters, QA gate | drawing / manifest,
// table, tasks | process path). Jig and skiving revisions: draft -> submitted -> approved by a second person; the
// F-label -> thickness table is not decided (DEC-065), so only the F label is shown. Package: items are approved
// revisions; BOM / OPC are PHASE_04 (honest «در دست ساخت — فاز ۴» rows); release is locked until PHASE_04
// (DEC-063): the button shows the lock, never a fake release. No numbers of the mockup are shown.
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import {
  g3,
  get3,
  K3,
  PERM3,
  send3,
  type Jig,
  type JigRevision,
  type PackageCheck,
  type SkivingPlan,
  type SkivingRevision,
  type TechnicalPackage,
} from "../api/phase03";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon, type IconName } from "../components/Icon";
import { DisabledAction, LATER_TEXT } from "../components/Phase02";
import {
  EngineeringChips,
  GateList,
  IconKpi,
  NotDecided,
  StepRail,
  TableWrap,
} from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { countText } from "../lib/p3format";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import {
  ITEM_KIND,
  PACKAGE_PROBLEM,
  PACKAGE_STATUS,
  REV_STATUS,
  TOOL_STATUS,
} from "../lib/labels03";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { HelpButton, P3Head, StyleRevisionField } from "./phase03Shared";

// ------------------------------------------------------------------------------------- shared template
function InfoButtons({ owner, rules }: { owner: ReactNode; rules: ReactNode }) {
  return (
    <>
      <HelpButton label="منبع و مالک داده" text={owner} />
      <HelpButton label="قواعد و کنترل‌ها" text={rules} />
    </>
  );
}

function Gate({
  title = "کنترل‌های پیش از تأیید",
  items,
  note,
  extra,
}: {
  title?: string;
  items: { label: string; ok: boolean | null }[];
  note: string;
  extra?: ReactNode;
}) {
  return (
    <section
      className="panel p3panel p3qa"
      aria-labelledby="qa-title"
      data-fid="qa-gate"
      data-testid="qa-gate"
    >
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

function Tasks({ items }: { items: string[] }) {
  return (
    <section
      className="panel p3panel"
      aria-labelledby="tasks-title"
      data-fid="tasks"
      data-testid="tasks"
    >
      <div className="p3panel__head">
        <h2 id="tasks-title">تسک‌ها و هشدارهای مرتبط</h2>
      </div>
      <ul className="p3tasks">
        {items.length === 0 ? (
          <li className="p3tasks__item">
            <span
              className="p3tasks__dot p3tasks__dot--ok"
              aria-hidden="true"
            />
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

function Process({
  steps,
  current,
}: {
  steps: string[];
  current: number | null;
}) {
  return (
    <section
      className="panel p3panel"
      aria-labelledby="proc-title"
      data-fid="process"
      data-testid="process"
    >
      <div className="p3panel__head">
        <h2 id="proc-title">مسیر فرآیند و مالکیت</h2>
      </div>
      <StepRail steps={steps} current={current} label="مسیر فرآیند و مالکیت" />
    </section>
  );
}

function Kpis({ children, label }: { children: ReactNode; label: string }) {
  return (
    <ul className="p3kpis p3kpis--t" data-fid="kpis" aria-label={label}>
      {children}
    </ul>
  );
}

function Shell({
  testId,
  page,
  chip,
  head,
  kpis,
  filters,
  gate,
  visual,
  table,
  tasks,
  process,
  children,
}: {
  testId: string;
  page: string;
  chip: "13" | "14" | "17";
  head: ReactNode;
  kpis: ReactNode;
  filters: ReactNode;
  gate: ReactNode;
  visual: ReactNode;
  table: ReactNode;
  tasks: ReactNode;
  process: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div
      className={`page p3page p3page--t p3page--p${chip}`}
      data-testid={testId}
    >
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

function Visual({
  title,
  id,
  children,
}: {
  title: string;
  id: string;
  children: ReactNode;
}) {
  return (
    <section
      className="panel p3panel p3visual"
      aria-labelledby={id}
      data-fid="visual"
      data-testid="visual"
    >
      <div className="p3panel__head">
        <h2 id={id}>{title}</h2>
      </div>
      {children}
    </section>
  );
}

function Cards({
  items,
}: {
  items: { label: string; value: ReactNode; icon?: IconName }[];
}) {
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

function TablePanel({
  title,
  id,
  actions,
  children,
}: {
  title: string;
  id: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      className="panel p3panel"
      aria-labelledby={id}
      data-fid="table"
      data-testid="tool-table"
    >
      <div className="p3panel__head">
        <h2 id={id}>{title}</h2>
        {actions ? <div className="p3panel__actions">{actions}</div> : null}
      </div>
      {children}
    </section>
  );
}

function SearchField({
  value,
  onChange,
  label = "جستجو در جدول",
}: {
  value: string;
  onChange: (v: string) => void;
  label?: string;
}) {
  return (
    <Field label={label}>
      {(id) => (
        <input
          id={id}
          className="input"
          value={value}
          placeholder="نام، کد، Revision…"
          onChange={(e) => {
            onChange(e.target.value);
          }}
          data-testid="table-search"
        />
      )}
    </Field>
  );
}

function StatusFilter({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (v: string) => void;
  options: Record<string, { label: string }>;
}) {
  return (
    <Field label="وضعیت اطلاعات">
      {(id) => (
        <select
          id={id}
          className="input"
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          data-testid="status-filter"
        >
          <option value="">همه وضعیت‌ها</option>
          {Object.entries(options).map(([k, v]) => (
            <option key={k} value={k}>
              {v.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

/** Revision workflow buttons of a jig / skiving revision (submit by the maker, approve / reject by another person). */
function RevisionActions({
  kind,
  id,
  r,
  maker,
}: {
  kind: "jig" | "skiving";
  id: string;
  r: { status: string; row_version: number; submitted_by: string | null };
  maker: boolean;
}) {
  const { can, me } = useAuth();
  const action = useAction();
  const [rejecting, setRejecting] = useState(false);
  const manage = kind === "jig" ? PERM3.jigManage : PERM3.skivingManage;
  const approve = kind === "jig" ? PERM3.jigApprove : PERM3.skivingApprove;
  const base = `/engineering/${kind}-revisions/${id}`;
  const guard = (v: unknown): v is { status: string } =>
    kind === "jig" ? g3.jigRevision(v) : g3.skivingRevision(v);
  const inv = [kind === "jig" ? K3.jigs : K3.skiving];
  return (
    <>
      {r.status === "DRAFT" && can(manage) && maker ? (
        <button
          type="button"
          className="btn btn--outline btn--small"
          onClick={() =>
            void action.run(
              (key) => send3(`${base}/submit`, guard, {}, key, r.row_version),
              inv,
            )
          }
          data-testid={`${kind}-rev-submit`}
        >
          ارسال برای تأیید
        </button>
      ) : null}
      {r.status === "SUBMITTED" &&
      can(approve) &&
      r.submitted_by !== me?.user.user_id ? (
        <>
          <button
            type="button"
            className="btn btn--primary btn--small"
            onClick={() =>
              void action.run(
                (key) =>
                  send3(`${base}/approve`, guard, {}, key, r.row_version),
                inv,
              )
            }
            data-testid={`${kind}-rev-approve`}
          >
            تأیید
          </button>
          <button
            type="button"
            className="btn btn--danger-outline btn--small"
            onClick={() => {
              setRejecting(true);
            }}
          >
            رد
          </button>
        </>
      ) : null}
      <ActionError error={action.error} />
      {rejecting ? (
        <ReasonDialog
          title="رد نسخه"
          submitLabel="رد"
          danger
          action={action}
          onClose={() => {
            setRejecting(false);
          }}
          onSubmit={async (reason) =>
            !!(await action.run(
              (key) =>
                send3(`${base}/reject`, guard, { reason }, key, r.row_version),
              inv,
            ))
          }
        />
      ) : null}
    </>
  );
}

function Denied({
  testId,
  page,
  title,
}: {
  testId: string;
  page: string;
  title: string;
}) {
  return (
    <div className="page p3page p3page--t" data-testid={testId}>
      <P3Head page={page} title={title} />
      <ForbiddenState />
    </div>
  );
}

/** Style revisions the user may pick for a new jig / skiving plan / package (current revision of each style). */
// ================================================================================================ page 13
export function JigsPage() {
  const { can } = useAuth();
  if (!can(PERM3.jigRead))
    return (
      <Denied
        testId="jig-page"
        page="صفحه ۱۳ · فاز ۳"
        title="مدیریت مقر و جیگ"
      />
    );
  return <JigsView />;
}

function JigsView() {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [jigType, setJigType] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"new" | "revision" | null>(null);
  const list = useQuery({
    queryKey: [...K3.jigs, "list", status],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/jigs",
          g3.jigPage,
          { status: status || undefined, page_size: 100 },
          signal,
        )
      ).data,
  });
  const counts = useQuery({
    queryKey: [...K3.jigs, "counts"],
    queryFn: async ({ signal }) =>
      (await get3("/engineering/jigs/counts", g3.jigCounts, undefined, signal))
        .data,
  });
  const all = list.data?.items ?? [];
  const types = [...new Set(all.map((j) => j.jig_type))].sort();
  const items = all.filter(
    (j) =>
      (!jigType || j.jig_type === jigType) &&
      (!term.trim() || `${j.name_fa} ${j.jig_type}`.includes(term.trim())),
  );
  const sel = all.find((j) => j.jig_id === picked) ?? items[0] ?? null;
  const revs = useQuery({
    queryKey: [...K3.jigs, "revisions", sel?.jig_id],
    enabled: !!sel,
    queryFn: async ({ signal }) =>
      (
        await get3(
          `/engineering/jigs/${sel?.jig_id ?? ""}/revisions`,
          g3.jigRevisionPage,
          { page_size: 20 },
          signal,
        )
      ).data,
  });
  const revisions = revs.data?.items ?? [];
  const cur: JigRevision | null =
    revisions.find((r) => r.jig_revision_id === sel?.current_revision_id) ??
    null;
  const latest = revisions[0] ?? null;
  const c = counts.data;
  const tasks = [
    ...all
      .filter((j) => j.status === "REVIEW_REQUIRED")
      .map((j) => `«${j.name_fa}»: الگو تغییر کرده است؛ مقر باید بازبینی شود.`),
    ...(c && c.awaiting_approval > 0
      ? [`${toFaDigits(c.awaiting_approval)} نسخه مقر منتظر تأیید مهندسی است.`]
      : []),
  ];
  return (
    <Shell
      testId="jig-page"
      page="صفحه ۱۳"
      chip="13"
      head={
        <P3Head
          page="صفحه ۱۳ · فاز ۳"
          title="مدیریت مقر و جیگ"
          lead="هر مقر به یک نسخه استایل و الگوی تأییدشده وصل است؛ تغییر الگو مقر وابسته را به بازبینی می‌برد."
          actions={
            <>
              <InfoButtons
                owner="مالک: مهندسی. منبع: نسخه‌های مقر و فایل‌های DXF ثبت‌شده در سامانه؛ وضعیت فیزیکی از انبارک."
                rules="نسخه مقر برای ارسال باید DXF مقر و DXF الگو داشته باشد؛ تأیید با نفر دوم (engineering_approver یا مالک)؛ مقر بدون نسخه تأییدشده آماده خط نیست."
              />
              {can(PERM3.jigManage) ? (
                <button
                  type="button"
                  className="btn btn--primary btn--compact"
                  onClick={() => {
                    setDialog("new");
                  }}
                  data-testid="jig-new"
                >
                  <Icon name="plus" size={16} />
                  ایجاد پیش‌نویس مقر
                </button>
              ) : (
                <DisabledAction
                  label="ایجاد پیش‌نویس مقر"
                  reason="ثبت مقر با نقش مهندسی است."
                  primary
                  icon="plus"
                  testId="jig-new"
                />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="شمارش مقرها">
          <IconKpi
            icon="check"
            label="آمادگی برای خط"
            value={countText(c?.ready_for_line, counts.isError)}
            note="فعال با نسخه فیزیکی سالم"
            tone="good"
            testId="kpi-jig-ready"
          />
          <IconKpi
            icon="history"
            label="Revision معتبر"
            value={countText(c?.jigs.by_status.ACTIVE, counts.isError)}
            note="مقر فعال با نسخه تأییدشده"
            testId="kpi-jig-active"
          />
          <IconKpi
            icon="clock"
            label="در انتظار تأیید مونتاژ"
            value={countText(c?.awaiting_approval, counts.isError)}
            note="نسخه ارسال‌شده برای تأیید"
            tone="warn"
            testId="kpi-jig-waiting"
          />
          <IconKpi
            icon="cube"
            label="کل مقرها"
            value={countText(c?.jigs.total, counts.isError)}
            note={
              c
                ? `نیازمند بازبینی: ${toFaDigits(c.jigs.by_status.REVIEW_REQUIRED ?? 0)}`
                : "ثبت‌شده"
            }
            testId="kpi-jig-total"
          />
        </Kpis>
      }
      filters={
        <>
          <Field label="نوع مقر">
            {(id) => (
              <select
                id={id}
                className="input"
                value={jigType}
                onChange={(e) => {
                  setJigType(e.target.value);
                }}
                data-testid="jig-type-filter"
              >
                <option value="">همه انواع</option>
                {types.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <StatusFilter
            value={status}
            onChange={setStatus}
            options={TOOL_STATUS}
          />
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            {
              label: "الگوی تأییدشده، ملاک مقایسه Revision است.",
              ok: cur ? !!cur.pattern_dxf_artifact_id : null,
            },
            {
              label: "انبارک وضعیت فیزیکی را ثبت می‌کند.",
              ok: sel ? !!sel.physical_summary : null,
            },
            {
              label: "تغییر الگو باید به بررسی مقر وابسته منجر شود.",
              ok: sel ? sel.status !== "REVIEW_REQUIRED" : null,
            },
          ]}
          note="داده‌های حساس فقط در گردش کار مالک داده تغییر می‌کنند؛ این صفحه وضعیت واقعی ثبت‌شده را نشان می‌دهد."
        />
      }
      visual={
        <Visual title="شماتیک و مشخصات مقر" id="p13-vis">
          <div
            className="p3drawing p3drawing--empty"
            role="img"
            aria-label="نقشه مقر فقط از فایل DXF مقر نمایش داده می‌شود"
          >
            <Icon name="cube" size={28} />
            <span>
              {sel
                ? `${sel.name_fa} · ${sel.jig_type}`
                : "مقری انتخاب نشده است"}
            </span>
            <span className="field__hint">
              نقشه فقط از DXF مقر؛ شماتیک ساختگی نمایش داده نمی‌شود.
            </span>
          </div>
          <Cards
            items={[
              {
                label: "شماره الگو",
                value: cur?.pattern_dxf_artifact_id ? "DXF الگو ثبت‌شده" : "—",
              },
              { label: "کد استایل", value: sel ? "نسخه استایل متصل" : "—" },
              {
                label: "منبع نقشه",
                value: cur?.dxf_artifact_id ? "DXF مقر" : "—",
              },
              {
                label: "تأیید مهندسی",
                value: cur ? (
                  <StatusChip {...toneLabel(REV_STATUS, cur.status)} />
                ) : latest ? (
                  <StatusChip {...toneLabel(REV_STATUS, latest.status)} />
                ) : (
                  "—"
                ),
              },
              {
                label: "وضعیت مقر",
                value: sel ? (
                  <StatusChip {...toneLabel(TOOL_STATUS, sel.status)} />
                ) : (
                  "—"
                ),
              },
              {
                label: "نسخه فیزیکی",
                value: sel?.physical_summary
                  ? toFaDigits(sel.physical_summary.copies_total)
                  : "—",
              },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="جدول مقرها و نسخه‌ها"
          id="p13-table"
          actions={
            sel && can(PERM3.jigManage) ? (
              <button
                type="button"
                className="btn btn--outline btn--compact"
                onClick={() => {
                  setDialog("revision");
                }}
                data-testid="jig-new-revision"
              >
                نسخه جدید مقر انتخاب‌شده
              </button>
            ) : null
          }
        >
          <DataView
            query={list}
            loading="در حال دریافت مقرها…"
            errorTitle="فهرست مقرها دریافت نشد"
            isEmpty={() => items.length === 0}
            empty={{ title: "مقری ثبت نشده است." }}
          >
            {() => (
              <TableWrap>
                <table
                  className="p3table p3table--select"
                  data-testid="jig-table"
                >
                  <thead>
                    <tr>
                      <th scope="col">نام مقر</th>
                      <th scope="col">Revision</th>
                      <th scope="col">فایل فنی</th>
                      <th scope="col">وضعیت فنی</th>
                      <th scope="col">موقعیت/مسئول</th>
                      <th scope="col">عملیات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((j) => (
                      <tr
                        key={j.jig_id}
                        aria-selected={j.jig_id === sel?.jig_id}
                        data-testid="jig-row"
                      >
                        <td>{j.name_fa}</td>
                        <td>
                          {j.current_revision_id
                            ? j.jig_id === sel?.jig_id && cur
                              ? toFaDigits(cur.revision_no)
                              : "تأییدشده"
                            : "—"}
                        </td>
                        <td>{j.jig_type}</td>
                        <td>
                          <StatusChip {...toneLabel(TOOL_STATUS, j.status)} />
                        </td>
                        <td>
                          {j.physical_summary?.locations.length
                            ? j.physical_summary.locations
                                .map((l) => l.code)
                                .join("، ")
                            : "مهندسی"}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn--outline btn--small"
                            aria-pressed={j.jig_id === sel?.jig_id}
                            onClick={() => {
                              setPicked(j.jig_id);
                            }}
                            data-testid="jig-pick"
                          >
                            بررسی
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          {sel && revisions.length ? (
            <ul className="p3timeline" data-testid="jig-revisions">
              {revisions.map((r) => (
                <li key={r.jig_revision_id} className="p3timeline__item">
                  <span className="p3timeline__dot" aria-hidden="true" />
                  <span>
                    {sel.name_fa} · Revision {toFaDigits(r.revision_no)}
                  </span>
                  <StatusChip
                    {...toneLabel(REV_STATUS, r.status)}
                    testId="jig-rev-status"
                  />
                  <RevisionActions
                    kind="jig"
                    id={r.jig_revision_id}
                    r={r}
                    maker
                  />
                </li>
              ))}
            </ul>
          ) : null}
        </TablePanel>
      }
      tasks={<Tasks items={tasks} />}
      process={
        <Process
          steps={["مهندسی", "انبارک", "تأمین", "Planning"]}
          current={
            sel
              ? sel.status === "ACTIVE"
                ? sel.physical_summary
                  ? 3
                  : 2
                : 1
              : null
          }
        />
      }
    >
      {dialog === "new" ? (
        <NewJig
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
      {dialog === "revision" && sel ? (
        <NewJigRevision
          jig={sel}
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
    </Shell>
  );
}

function NewJig({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [rev, setRev] = useState("");
  const [type, setType] = useState("");
  const [name, setName] = useState("");
  return (
    <Dialog
      title="ایجاد پیش‌نویس مقر"
      onClose={onClose}
      testId="jig-new-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run(
              (key) =>
                send3(
                  "/engineering/jigs",
                  g3.jig,
                  {
                    style_revision_id: rev,
                    jig_type: type.trim(),
                    name_fa: name.trim(),
                  },
                  key,
                ),
              [K3.jigs],
            )
            .then((r) => {
              if (r) onClose();
            });
        }}
      >
        <StyleRevisionField value={rev} onChange={setRev} />
        <Field label="نام مقر">
          {(id) => (
            <input
              id={id}
              className="input"
              maxLength={200}
              value={name}
              onChange={(e) => {
                setName(e.target.value);
              }}
              data-testid="jig-name"
            />
          )}
        </Field>
        <Field label="نوع مقر">
          {(id) => (
            <input
              id={id}
              className="input"
              maxLength={64}
              value={type}
              onChange={(e) => {
                setType(e.target.value);
              }}
              data-testid="jig-type"
            />
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!rev || !type.trim() || !name.trim() || action.pending}
            data-testid="jig-new-submit"
          >
            ثبت
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            انصراف
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function ArtifactSelect({
  label,
  purpose,
  value,
  onChange,
  testId,
}: {
  label: string;
  purpose: string;
  value: string;
  onChange: (v: string) => void;
  testId: string;
}) {
  const arts = useQuery({
    queryKey: [...K3.dxf, "artifacts", purpose],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/dxf-artifacts",
          g3.artifactPage,
          { purpose, status: "CURRENT_APPROVED", page_size: 50 },
          signal,
        )
      ).data,
  });
  return (
    <Field label={label}>
      {(id) => (
        <select
          id={id}
          className="input"
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          data-testid={testId}
        >
          <option value="">— بدون فایل —</option>
          {(arts.data?.items ?? []).map((a) => (
            <option key={a.dxf_artifact_id} value={a.dxf_artifact_id}>
              {a.original_name}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

function NewJigRevision({ jig, onClose }: { jig: Jig; onClose: () => void }) {
  const action = useAction();
  const [dxf, setDxf] = useState("");
  const [pattern, setPattern] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Dialog
      title={`نسخه جدید «${jig.name_fa}»`}
      onClose={onClose}
      testId="jig-revision-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run(
              (key) =>
                send3(
                  `/engineering/jigs/${jig.jig_id}/revisions`,
                  g3.jigRevision,
                  {
                    ...(dxf ? { dxf_artifact_id: dxf } : {}),
                    ...(pattern ? { pattern_dxf_artifact_id: pattern } : {}),
                    ...(reason.trim() ? { change_reason: reason.trim() } : {}),
                  },
                  key,
                ),
              [K3.jigs],
            )
            .then((r) => {
              if (r) onClose();
            });
        }}
      >
        <ArtifactSelect
          label="DXF مقر"
          purpose="JIG"
          value={dxf}
          onChange={setDxf}
          testId="jig-rev-dxf"
        />
        <ArtifactSelect
          label="DXF الگو"
          purpose="PATTERN"
          value={pattern}
          onChange={setPattern}
          testId="jig-rev-pattern"
        />
        <Field label="دلیل تغییر">
          {(id) => (
            <textarea
              id={id}
              className="input"
              rows={2}
              maxLength={1000}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
              }}
            />
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={action.pending}
            data-testid="jig-rev-create"
          >
            ثبت پیش‌نویس
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            انصراف
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ================================================================================================ page 14
export function SkivingPage({ planId }: { planId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM3.skivingRead))
    return (
      <Denied
        testId="skiving-page"
        page="صفحه ۱۴ · فاز ۳"
        title="نقشه و عملیات لیویس"
      />
    );
  return <SkivingView planId={planId} />;
}

function SkivingView({ planId }: { planId: string | null }) {
  const { can } = useAuth();
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [adding, setAdding] = useState(false);
  const plans = useQuery({
    queryKey: [...K3.skiving, "plans", status],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/skiving-plans",
          g3.planPage,
          { status: status || undefined, page_size: 100 },
          signal,
        )
      ).data,
  });
  const plan: SkivingPlan | null =
    plans.data?.items.find((p) => p.skiving_plan_id === planId) ??
    (planId ? null : (plans.data?.items[0] ?? null));
  const revs = useQuery({
    queryKey: [...K3.skiving, "revisions", plan?.skiving_plan_id],
    enabled: !!plan,
    queryFn: async ({ signal }) =>
      (
        await get3(
          `/engineering/skiving-plans/${plan?.skiving_plan_id ?? ""}/revisions`,
          g3.skivingRevisionPage,
          { page_size: 20 },
          signal,
        )
      ).data,
  });
  const revisions = revs.data?.items ?? [];
  const shown: SkivingRevision | null =
    revisions.find(
      (r) => r.skiving_revision_id === plan?.current_revision_id,
    ) ??
    revisions[0] ??
    null;
  const regions = (shown?.regions ?? []).filter(
    (g0) =>
      !term.trim() ||
      `${g0.region_label} ${g0.edge_ref} ${g0.skiving_kind}`.includes(
        term.trim(),
      ),
  );
  const unapproved = revisions.filter(
    (r) => r.status !== "APPROVED" && r.status !== "SUPERSEDED",
  ).length;
  return (
    <Shell
      testId="skiving-page"
      page="صفحه ۱۴"
      chip="14"
      head={
        <P3Head
          page="صفحه ۱۴ · فاز ۳"
          title="نقشه و عملیات لیویس"
          lead="نواحی لیویس هر قطعه با عرض و برچسب F ثبت می‌شوند؛ تبدیل F به ضخامت هنوز تصویب نشده است (DEC-065)."
          actions={
            <>
              <InfoButtons
                owner="مالک: مهندسی. منبع: نسخه‌های طرح لیویس ثبت‌شده در سامانه."
                rules="هر نسخه دست‌کم یک ناحیه با عرض دارد؛ تأیید با نفر دوم؛ برچسب F بدون جدول تبدیل مصوب به ضخامت تبدیل نمی‌شود (DEC-065)."
              />
              {can(PERM3.skivingManage) && plan ? (
                <button
                  type="button"
                  className="btn btn--primary btn--compact"
                  onClick={() => {
                    setAdding(true);
                  }}
                  data-testid="skiving-add"
                >
                  <Icon name="plus" size={16} />
                  افزودن ناحیه
                </button>
              ) : (
                <DisabledAction
                  label="افزودن ناحیه"
                  reason={
                    plan
                      ? "ثبت نواحی با نقش مهندسی است."
                      : "طرح لیویسی انتخاب نشده است."
                  }
                  primary
                  icon="plus"
                  testId="skiving-add"
                />
              )}
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه طرح لیویس">
          <IconKpi
            icon="layers"
            label="نواحی تعریف‌شده"
            value={
              shown
                ? toFaDigits(shown.regions.length)
                : countText(undefined, plans.isError)
            }
            note="در نسخه نمایش‌داده‌شده"
            testId="kpi-sk-regions"
          />
          <IconKpi
            icon="clock"
            label="موارد بدون تأیید"
            value={
              revs.isSuccess
                ? toFaDigits(unapproved)
                : countText(undefined, revs.isError)
            }
            note="نسخه‌های پیش‌نویس یا ارسال‌شده"
            tone="warn"
            testId="kpi-sk-unapproved"
          />
          <IconKpi
            icon="history"
            label="Revision"
            value={shown ? toFaDigits(shown.revision_no) : "—"}
            note={
              shown
                ? (REV_STATUS[shown.status]?.label ?? shown.status)
                : "بدون نسخه"
            }
            testId="kpi-sk-rev"
          />
          <IconKpi
            icon="alertCircle"
            label="تبدیل F به ضخامت"
            value={<NotDecided decision="DEC-065" />}
            note="فقط برچسب F نمایش داده می‌شود"
            tone="warn"
            testId="kpi-sk-f"
          />
        </Kpis>
      }
      filters={
        <>
          <Field label="طرح لیویس (قطعه)">
            {(id) => (
              <select
                id={id}
                className="input"
                value={plan?.skiving_plan_id ?? ""}
                onChange={(e) => {
                  navigate(`/engineering/skiving/${e.target.value}`);
                }}
                data-testid="skiving-plan"
              >
                {(plans.data?.items ?? []).map((p) => (
                  <option key={p.skiving_plan_id} value={p.skiving_plan_id}>
                    {p.piece_label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <StatusFilter
            value={status}
            onChange={setStatus}
            options={TOOL_STATUS}
          />
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            {
              label: "هر ناحیه عرض لیویس دارد.",
              ok: shown ? shown.regions.every((x) => !!x.width_mm) : null,
            },
            {
              label: "نسخه نمایش‌داده‌شده تأییدشده است.",
              ok: shown ? shown.status === "APPROVED" : null,
            },
            { label: "تبدیل F به ضخامت تصویب شده است (DEC-065).", ok: false },
          ]}
          note="ضخامت هدف فقط با جدول مصوب F محاسبه می‌شود؛ تا تصمیم، فقط برچسب F ثبت است."
        />
      }
      visual={
        <Visual title="نواحی لیویس روی قطعه" id="p14-vis">
          <RegionStrip rev={shown} />
          <Cards
            items={[
              {
                label: "فایل DXF",
                value: shown?.dxf_artifact_id ? "DXF لیویس ثبت‌شده" : "—",
              },
              { label: "نوع چرم", value: plan?.material_ref || "—" },
              {
                label: "وضعیت",
                value: plan ? (
                  <StatusChip {...toneLabel(TOOL_STATUS, plan.status)} />
                ) : (
                  "—"
                ),
              },
              {
                label: "تأییدکننده",
                value: shown?.decided_at
                  ? `تأیید ${formatJalaliDateTime(shown.decided_at)}`
                  : "—",
              },
              { label: "قطعه", value: plan?.piece_label ?? "—" },
              {
                label: "نسخه",
                value: shown ? toFaDigits(shown.revision_no) : "—",
              },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="جدول نواحی لیویس"
          id="p14-table"
          actions={
            shown ? (
              <>
                <StatusChip
                  {...toneLabel(REV_STATUS, shown.status)}
                  testId="skiving-rev-status"
                />
                <RevisionActions
                  kind="skiving"
                  id={shown.skiving_revision_id}
                  r={shown}
                  maker
                />
              </>
            ) : null
          }
        >
          <DataView
            query={revs}
            loading="در حال دریافت نسخه‌ها…"
            errorTitle="نسخه‌های لیویس دریافت نشد"
            isEmpty={() => regions.length === 0}
            empty={{
              title: plan
                ? "این طرح هنوز ناحیه‌ای ندارد."
                : "طرح لیویسی ثبت نشده است.",
            }}
          >
            {() => (
              <TableWrap>
                <table className="p3table" data-testid="skiving-table">
                  <thead>
                    <tr>
                      <th scope="col">ناحیه</th>
                      <th scope="col">نوع عملیات</th>
                      <th scope="col">ضخامت هدف</th>
                      <th scope="col">عرض لیویس</th>
                      <th scope="col">ترتیب</th>
                      <th scope="col">عملیات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regions.map((x) => (
                      <tr key={x.seq} data-testid="skiving-row">
                        <td>
                          {x.region_label || "—"}{" "}
                          {x.edge_ref ? (
                            <span className="muted">· {x.edge_ref}</span>
                          ) : null}
                        </td>
                        <td>{x.skiving_kind || "—"}</td>
                        <td>
                          {x.target_f_label ? (
                            <bdi dir="ltr">{x.target_f_label}</bdi>
                          ) : (
                            "—"
                          )}{" "}
                          {x.target_thickness_mm ? (
                            <span>({x.target_thickness_mm} mm)</span>
                          ) : null}
                        </td>
                        <td>
                          {x.width_mm ? (
                            <>
                              <bdi dir="ltr">{x.width_mm}</bdi> mm
                            </>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td>{toFaDigits(x.seq)}</td>
                        <td>{x.machine_ref || x.direction || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        </TablePanel>
      }
      tasks={
        <Tasks
          items={[
            ...(unapproved > 0
              ? [`${toFaDigits(unapproved)} نسخه لیویس هنوز تأیید نشده است.`]
              : []),
            "ضخامت هدف تا تصویب جدول F محاسبه نمی‌شود (DEC-065).",
          ]}
        />
      }
      process={
        <Process
          steps={["قطعات", "نواحی", "تأیید مهندسی", "OPC"]}
          current={
            shown
              ? shown.status === "APPROVED"
                ? 4
                : shown.regions.length
                  ? 3
                  : 2
              : plan
                ? 1
                : null
          }
        />
      }
    >
      {adding && plan ? (
        <NewSkivingRevision
          plan={plan}
          base={shown}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </Shell>
  );
}

/** The regions' widths drawn to scale side by side (stored widths only). */
function RegionStrip({ rev }: { rev: SkivingRevision | null }) {
  const widths = (rev?.regions ?? [])
    .map((x) => ({ seq: x.seq, w: Number(x.width_mm), label: x.region_label }))
    .filter((x) => Number.isFinite(x.w) && x.w > 0);
  if (widths.length === 0) {
    return (
      <div
        className="p3drawing p3drawing--empty"
        role="img"
        aria-label="ناحیه‌ای برای نمایش نیست"
      >
        <Icon name="layers" size={28} />
        <span>پس از ثبت نواحی، عرض هر ناحیه به مقیاس نمایش داده می‌شود.</span>
      </div>
    );
  }
  const total = widths.reduce((s, x) => s + x.w, 0);
  const starts = widths.map((_, i) =>
    widths.slice(0, i).reduce((s, x) => s + x.w, 0),
  );
  return (
    <div className="p3drawing">
      <svg
        viewBox={`0 0 ${String(total)} ${String(total * 0.35)}`}
        role="img"
        aria-label={`عرض ${toFaDigits(widths.length)} ناحیه لیویس به مقیاس`}
        preserveAspectRatio="xMidYMid meet"
        data-testid="skiving-strip"
      >
        {widths.map((x, i) => {
          const x0 = starts[i] ?? 0;
          return (
            <g key={x.seq}>
              <rect
                x={x0}
                y={total * 0.05}
                width={x.w}
                height={total * 0.25}
                className="p3drawing__box"
                vectorEffect="non-scaling-stroke"
              />
              <text
                x={x0 + x.w / 2}
                y={total * 0.18}
                className="p3drawing__n"
                fontSize={total / 16}
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {toFaDigits(x.seq)}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="p3drawing__cap">عرض نواحی به مقیاس (mm)</p>
    </div>
  );
}

function NewSkivingRevision({
  plan,
  base,
  onClose,
}: {
  plan: SkivingPlan;
  base: SkivingRevision | null;
  onClose: () => void;
}) {
  const action = useAction();
  const [rows, setRows] = useState(() => [
    ...(base?.regions ?? []).map((x) => ({
      region_label: x.region_label,
      edge_ref: x.edge_ref,
      skiving_kind: x.skiving_kind,
      target_f_label: x.target_f_label ?? "",
      width_mm: x.width_mm ?? "",
    })),
    {
      region_label: "",
      edge_ref: "",
      skiving_kind: "",
      target_f_label: "",
      width_mm: "",
    },
  ]);
  const [reason, setReason] = useState("");
  const DIMRE = /^[0-9]{1,9}(\.[0-9]{1,3})?$/;
  const filled = rows.filter((r) => r.width_mm.trim() !== "");
  const valid =
    filled.length > 0 && filled.every((r) => DIMRE.test(r.width_mm.trim()));
  const set = (i: number, k: keyof (typeof rows)[number], v: string) => {
    setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  };
  return (
    <Dialog
      title={`افزودن ناحیه · ${plan.piece_label}`}
      onClose={onClose}
      testId="skiving-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const regions = filled.map((r) => ({
            ...(r.region_label.trim()
              ? { region_label: r.region_label.trim() }
              : {}),
            ...(r.edge_ref.trim() ? { edge_ref: r.edge_ref.trim() } : {}),
            ...(r.skiving_kind.trim()
              ? { skiving_kind: r.skiving_kind.trim() }
              : {}),
            ...(r.target_f_label.trim()
              ? { target_f_label: r.target_f_label.trim() }
              : {}),
            width_mm: r.width_mm.trim(),
          }));
          void action
            .run(
              (key) =>
                send3(
                  `/engineering/skiving-plans/${plan.skiving_plan_id}/revisions`,
                  g3.skivingRevision,
                  {
                    regions,
                    ...(reason.trim() ? { change_reason: reason.trim() } : {}),
                  },
                  key,
                ),
              [K3.skiving],
            )
            .then((r) => {
              if (r) onClose();
            });
        }}
      >
        <p className="lead">
          هر نسخه جدید همه نواحی را دارد (نسخه قبلی تغییر نمی‌کند).
        </p>
        {rows.map((r, i) => (
          <div key={i} className="formgrid p3regionrow">
            <Field label={`ناحیه ${toFaDigits(i + 1)}`}>
              {(id) => (
                <input
                  id={id}
                  className="input"
                  value={r.region_label}
                  onChange={(e) => {
                    set(i, "region_label", e.target.value);
                  }}
                  data-testid={`sk-label-${String(i)}`}
                />
              )}
            </Field>
            <Field label="نوع عملیات">
              {(id) => (
                <input
                  id={id}
                  className="input"
                  value={r.skiving_kind}
                  onChange={(e) => {
                    set(i, "skiving_kind", e.target.value);
                  }}
                />
              )}
            </Field>
            <Field label="برچسب F">
              {(id) => (
                <input
                  id={id}
                  className="input"
                  dir="ltr"
                  value={r.target_f_label}
                  onChange={(e) => {
                    set(i, "target_f_label", e.target.value);
                  }}
                />
              )}
            </Field>
            <Field label="عرض (mm)">
              {(id) => (
                <input
                  id={id}
                  className="input"
                  dir="ltr"
                  value={r.width_mm}
                  onChange={(e) => {
                    set(i, "width_mm", e.target.value);
                  }}
                  data-testid={`sk-width-${String(i)}`}
                />
              )}
            </Field>
          </div>
        ))}
        <button
          type="button"
          className="btn btn--link"
          onClick={() => {
            setRows([
              ...rows,
              {
                region_label: "",
                edge_ref: "",
                skiving_kind: "",
                target_f_label: "",
                width_mm: "",
              },
            ]);
          }}
        >
          + ردیف دیگر
        </button>
        <Field label="دلیل تغییر">
          {(id) => (
            <textarea
              id={id}
              className="input"
              rows={2}
              maxLength={1000}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
              }}
            />
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!valid || action.pending}
            data-testid="sk-submit"
          >
            ثبت نسخه
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            انصراف
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ================================================================================================ page 17
export function PackagesPage({ packageId }: { packageId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM3.packageRead))
    return (
      <Denied
        testId="package-page"
        page="صفحه ۱۷ · فاز ۳"
        title="بسته فنی و آزادسازی مهندسی"
      />
    );
  return <PackagesView packageId={packageId} />;
}

const LATER_KINDS = ["BOM", "OPC"];

function PackagesView({ packageId }: { packageId: string | null }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [status, setStatus] = useState("");
  const [term, setTerm] = useState("");
  const [check, setCheck] = useState<PackageCheck | null>(null);
  const [dialog, setDialog] = useState<"item" | "reject" | "new" | null>(null);
  const list = useQuery({
    queryKey: [...K3.packages, "list", status],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/technical-packages",
          g3.pkgPage,
          { status: status || undefined, page_size: 100 },
          signal,
        )
      ).data,
  });
  const selId = packageId ?? list.data?.items[0]?.technical_package_id ?? null;
  const one = useQuery({
    queryKey: [...K3.packages, "one", selId],
    enabled: !!selId,
    queryFn: ({ signal }) =>
      get3(
        `/engineering/technical-packages/${selId ?? ""}`,
        g3.pkg,
        undefined,
        signal,
      ),
  });
  const p: TechnicalPackage | null = one.data?.data ?? null;
  const version = one.data?.version ?? p?.row_version ?? 0;
  const base = p
    ? `/engineering/technical-packages/${p.technical_package_id}`
    : "";
  const inv = [K3.packages];
  const items = (p?.items ?? []).filter(
    (i) =>
      !term.trim() ||
      (ITEM_KIND[i.item_kind] ?? i.item_kind).includes(term.trim()),
  );
  const referenced = (p?.items ?? []).filter(
    (i) => i.availability === "REFERENCED",
  );
  const later = LATER_KINDS.filter(
    (k) => !(p?.items ?? []).some((i) => i.item_kind === k),
  );
  const problemOf = (refId: string | null, kind: string) =>
    check?.problems.find(
      (x) => (refId && x.ref_id === refId) || x.item_kind === kind,
    );
  const runCheck = () => {
    if (!p) return;
    void action
      .run((key) => send3(`${base}/compatibility-check`, g3.pkgCheck, {}, key))
      .then((r) => {
        if (r) setCheck(r.data);
      });
  };
  const step = p
    ? p.status === "DRAFT"
      ? check
        ? 2
        : 1
      : p.status === "UNDER_REVIEW"
        ? 3
        : p.status === "APPROVED"
          ? 4
          : 1
    : null;
  return (
    <Shell
      testId="package-page"
      page="صفحه ۱۷"
      chip="17"
      head={
        <P3Head
          page="صفحه ۱۷ · فاز ۳"
          title="بسته فنی و آزادسازی مهندسی"
          lead="بسته فنی نسخه‌های تأییدشده یک استایل را کنار هم می‌گذارد؛ BOM و OPC در فاز ۴ می‌آیند و آزادسازی تا آن زمان قفل است."
          actions={
            <>
              <InfoButtons
                owner="مالک: مهندسی. منبع: نسخه‌های تأییدشده تیغه، کلیشه، مقر، لیویس و الگوی DXF همین سامانه."
                rules="ارسال برای تأیید فقط پس از کنترل سازگاری بدون مشکل؛ تأیید با نفر دوم؛ آزادسازی (Release) تا فاز ۴ قفل است (DEC-063)."
              />
              <button
                type="button"
                className="btn btn--primary btn--compact"
                disabled={!p || action.pending}
                onClick={runCheck}
                data-testid="pkg-check"
              >
                بررسی سازگاری
              </button>
            </>
          }
        />
      }
      kpis={
        <Kpis label="خلاصه بسته فنی">
          <IconKpi
            icon="check"
            label="اجزای تأییدشده"
            value={
              p
                ? toFaDigits(referenced.length)
                : countText(undefined, one.isError)
            }
            note="نسخه‌های ارجاع‌شده در بسته"
            tone="good"
            testId="kpi-pkg-items"
          />
          <IconKpi
            icon="alertCircle"
            label="کنترل سازگاری"
            value={
              check
                ? check.ready
                  ? "سازگار"
                  : `${toFaDigits(check.problems.length)} مشکل`
                : "اجرا نشده"
            }
            note="نتیجه آخرین بررسی همین صفحه"
            tone={check ? (check.ready ? "good" : "critical") : undefined}
            testId="kpi-pkg-check"
          />
          <IconKpi
            icon="clipboard"
            label="پیش‌نویس بسته"
            value={p ? <bdi dir="ltr">{p.package_no}</bdi> : "—"}
            note={
              p ? (PACKAGE_STATUS[p.status]?.label ?? p.status) : "بسته‌ای نیست"
            }
            testId="kpi-pkg-no"
          />
          <IconKpi
            icon="serial"
            label="سریال هدف"
            value={<span className="kpi__value--later">{LATER_TEXT}</span>}
            note="اتصال بسته به سریال با فاز ۴"
            tone="later"
            testId="kpi-pkg-serial"
          />
        </Kpis>
      }
      filters={
        <>
          <Field label="شناسه محصول / سریال (بسته)">
            {(id) => (
              <select
                id={id}
                className="input"
                value={selId ?? ""}
                onChange={(e) => {
                  setCheck(null);
                  navigate(`/engineering/packages/${e.target.value}`);
                }}
                data-testid="pkg-select"
              >
                {(list.data?.items ?? []).map((x) => (
                  <option
                    key={x.technical_package_id}
                    value={x.technical_package_id}
                  >
                    {x.package_no} · نسخه {toFaDigits(x.revision_no)}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <StatusFilter
            value={status}
            onChange={setStatus}
            options={PACKAGE_STATUS}
          />
          <SearchField value={term} onChange={setTerm} />
        </>
      }
      gate={
        <Gate
          items={[
            {
              label: "Release Package بعد از آزادسازی تغییرناپذیر است.",
              ok: null,
            },
            {
              label: "تغییر در تولید با Effectivity و Batch Scope ثبت می‌شود.",
              ok: null,
            },
            {
              label: "انبار فقط بسته Release شده را دریافت می‌کند.",
              ok: p ? p.status === "RELEASED" : null,
            },
          ]}
          note={
            p?.release_lock.message_fa
              ? `آزادسازی قفل است: ${p.release_lock.message_fa} (${p.release_lock.decision_id})`
              : "آزادسازی تا فاز ۴ قفل است."
          }
          extra={
            <div className="actions">
              <DisabledAction
                label="Release"
                reason={
                  p
                    ? `${p.release_lock.message_fa} · ${p.release_lock.decision_id}`
                    : "بسته‌ای انتخاب نشده"
                }
                primary
                testId="pkg-release"
              />
            </div>
          }
        />
      }
      visual={
        <Visual title="Manifest بسته فنی" id="p17-vis">
          <div className="p3manifest" data-testid="pkg-manifest">
            <p className="p3manifest__title">
              {p ? (
                <>
                  بسته فنی <bdi dir="ltr">{p.package_no}</bdi> ·{" "}
                  {PACKAGE_STATUS[p.status]?.label ?? p.status}
                </>
              ) : (
                "بسته‌ای انتخاب نشده"
              )}
            </p>
            <ul className="p3manifest__list">
              {(p?.items ?? []).map((i) => (
                <li key={i.package_item_id}>
                  <Icon
                    name={i.availability === "REFERENCED" ? "check" : "clock"}
                    size={14}
                  />{" "}
                  {ITEM_KIND[i.item_kind] ?? i.item_kind}
                  {i.availability !== "REFERENCED" ? (
                    <span className="muted"> · {LATER_TEXT}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
          <Cards
            items={[
              { label: "محصول / استایل", value: p ? "نسخه استایل متصل" : "—" },
              {
                label: "بسته فنی",
                value: p ? <bdi dir="ltr">{p.package_no}</bdi> : "—",
              },
              {
                label: "سریال هدف",
                value: <span className="muted">{LATER_TEXT}</span>,
              },
              {
                label: "گرید موردنیاز",
                value: <span className="muted">{LATER_TEXT}</span>,
              },
              {
                label: "وضعیت",
                value: p ? (
                  <StatusChip
                    {...toneLabel(PACKAGE_STATUS, p.status)}
                    testId="pkg-status"
                  />
                ) : (
                  "—"
                ),
              },
              {
                label: "تأیید نهایی",
                value: p?.decided_at ? formatJalaliDateTime(p.decided_at) : "—",
              },
            ]}
          />
        </Visual>
      }
      table={
        <TablePanel
          title="نسخه‌های داخل بسته"
          id="p17-table"
          actions={
            p ? (
              <>
                {p.status === "DRAFT" && can(PERM3.packageManage) ? (
                  <button
                    type="button"
                    className="btn btn--outline btn--compact"
                    onClick={() => {
                      setDialog("item");
                    }}
                    data-testid="pkg-add-item"
                  >
                    <Icon name="plus" size={16} />
                    افزودن نسخه
                  </button>
                ) : null}
                {p.status === "DRAFT" && can(PERM3.packageManage) ? (
                  <button
                    type="button"
                    className="btn btn--primary btn--compact"
                    disabled={action.pending}
                    onClick={() =>
                      void action.run(
                        (key) =>
                          send3(`${base}/submit`, g3.pkg, {}, key, version),
                        inv,
                      )
                    }
                    data-testid="pkg-submit"
                  >
                    ارسال برای تأیید
                  </button>
                ) : null}
                {p.status === "UNDER_REVIEW" &&
                can(PERM3.packageApprove) &&
                p.created_by !== me?.user.user_id ? (
                  <>
                    <button
                      type="button"
                      className="btn btn--primary btn--compact"
                      onClick={() =>
                        void action.run(
                          (key) =>
                            send3(`${base}/approve`, g3.pkg, {}, key, version),
                          inv,
                        )
                      }
                      data-testid="pkg-approve"
                    >
                      تأیید بسته
                    </button>
                    <button
                      type="button"
                      className="btn btn--danger-outline btn--compact"
                      onClick={() => {
                        setDialog("reject");
                      }}
                    >
                      رد
                    </button>
                  </>
                ) : null}
                {can(PERM3.packageManage) ? (
                  <button
                    type="button"
                    className="btn btn--outline btn--compact"
                    onClick={() => {
                      setDialog("new");
                    }}
                    data-testid="pkg-new"
                  >
                    بسته جدید
                  </button>
                ) : null}
              </>
            ) : can(PERM3.packageManage) ? (
              <button
                type="button"
                className="btn btn--outline btn--compact"
                onClick={() => {
                  setDialog("new");
                }}
                data-testid="pkg-new"
              >
                بسته جدید
              </button>
            ) : (
              <span className="field__hint">
                مدیریت بسته با نقش مهندسی است.
              </span>
            )
          }
        >
          <ActionError error={action.error} />
          <DataView
            query={list}
            loading="در حال دریافت بسته‌ها…"
            errorTitle="بسته‌های فنی دریافت نشد"
            isEmpty={(d) => d.items.length === 0}
            empty={{ title: "بسته فنی‌ای ثبت نشده است." }}
          >
            {() => (
              <TableWrap>
                <table className="p3table" data-testid="pkg-table">
                  <thead>
                    <tr>
                      <th scope="col">سند فنی</th>
                      <th scope="col">Revision / مرجع</th>
                      <th scope="col">وضعیت</th>
                      <th scope="col">نتیجه کنترل</th>
                      <th scope="col">عملیات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((i) => {
                      const prob = problemOf(i.ref_id, i.item_kind);
                      return (
                        <tr key={i.package_item_id} data-testid="pkg-row">
                          <td>{ITEM_KIND[i.item_kind] ?? i.item_kind}</td>
                          <td>
                            {i.ref_id ? (
                              <code dir="ltr" className="code-id">
                                {i.ref_id.slice(0, 8)}
                              </code>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td>
                            {i.availability === "REFERENCED" ? (
                              "ارجاع به نسخه"
                            ) : (
                              <span className="p3later-inline">
                                {LATER_TEXT} — فاز ۴
                              </span>
                            )}
                          </td>
                          <td>
                            {!check ? (
                              "بررسی نشده"
                            ) : prob ? (
                              <span className="p3bad">
                                {PACKAGE_PROBLEM[prob.code] ?? prob.code}
                              </span>
                            ) : (
                              "معتبر"
                            )}
                          </td>
                          <td>
                            {p?.status === "DRAFT" &&
                            can(PERM3.packageManage) &&
                            i.availability === "REFERENCED" ? (
                              <RemoveItem
                                base={base}
                                itemId={i.package_item_id}
                                version={version}
                              />
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      );
                    })}
                    {later.map((k) => (
                      <tr key={k} data-testid="pkg-later-row">
                        <td>{k}</td>
                        <td>—</td>
                        <td>
                          <span className="p3later-inline">
                            {LATER_TEXT} — فاز ۴
                          </span>
                        </td>
                        <td>—</td>
                        <td>—</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          {check && check.problems.some((x) => !x.ref_id) ? (
            <ul className="p3warnlist" data-testid="pkg-problems">
              {check.problems
                .filter((x) => !x.ref_id)
                .map((x) => (
                  <li key={x.code} className="p3warnlist__item">
                    {PACKAGE_PROBLEM[x.code] ?? x.code}
                  </li>
                ))}
            </ul>
          ) : null}
        </TablePanel>
      }
      tasks={
        <Tasks
          items={[
            ...(check && !check.ready
              ? [
                  `کنترل سازگاری ${toFaDigits(check.problems.length)} مشکل دارد.`,
                ]
              : []),
            "همه Revisionها باید با هم سازگار باشند.",
            "بسته آزادشده قابل ویرایش نیست.",
          ]}
        />
      }
      process={
        <Process
          steps={["انتخاب Revision", "کنترل", "تأیید", "Release"]}
          current={step}
        />
      }
    >
      {dialog === "item" && p ? (
        <AddItem
          base={base}
          version={version}
          onClose={() => {
            setDialog(null);
            setCheck(null);
          }}
        />
      ) : null}
      {dialog === "new" ? (
        <NewPackage
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
      {dialog === "reject" && p ? (
        <ReasonDialog
          title="رد بسته فنی"
          submitLabel="رد"
          danger
          action={action}
          onClose={() => {
            setDialog(null);
          }}
          onSubmit={async (reason) =>
            !!(await action.run(
              (key) =>
                send3(`${base}/reject`, g3.pkg, { reason }, key, version),
              inv,
            ))
          }
        />
      ) : null}
    </Shell>
  );
}

function RemoveItem({
  base,
  itemId,
  version,
}: {
  base: string;
  itemId: string;
  version: number;
}) {
  const action = useAction();
  return (
    <>
      <button
        type="button"
        className="btn btn--danger-outline btn--small"
        disabled={action.pending}
        onClick={() =>
          void action.run(
            (key) =>
              send3(`${base}/items/${itemId}/remove`, g3.pkg, {}, key, version),
            [K3.packages],
          )
        }
        data-testid="pkg-remove"
      >
        حذف از بسته
      </button>
      <ActionError error={action.error} />
    </>
  );
}

function NewPackage({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [rev, setRev] = useState("");
  return (
    <Dialog title="بسته فنی جدید" onClose={onClose} testId="pkg-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run(
              (key) =>
                send3(
                  "/engineering/technical-packages",
                  g3.pkg,
                  { style_revision_id: rev },
                  key,
                ),
              [K3.packages],
            )
            .then((r) => {
              if (r) {
                onClose();
                navigate(
                  `/engineering/packages/${r.data.technical_package_id}`,
                );
              }
            });
        }}
      >
        <StyleRevisionField value={rev} onChange={setRev} />
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!rev || action.pending}
            data-testid="pkg-new-submit"
          >
            ایجاد پیش‌نویس
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            انصراف
          </button>
        </div>
      </form>
    </Dialog>
  );
}

/** Add an approved revision (or the current approved pattern DXF) to a draft package. */
function AddItem({
  base,
  version,
  onClose,
}: {
  base: string;
  version: number;
  onClose: () => void;
}) {
  const action = useAction();
  const [kind, setKind] = useState("PATTERN_DXF");
  const [ref, setRef] = useState("");
  const options = useQuery({
    queryKey: [...K3.packages, "options", kind],
    queryFn: async ({ signal }): Promise<{ id: string; label: string }[]> => {
      if (kind === "PATTERN_DXF")
        return (
          await get3(
            "/engineering/dxf-artifacts",
            g3.artifactPage,
            { purpose: "PATTERN", status: "CURRENT_APPROVED", page_size: 50 },
            signal,
          )
        ).data.items.map((a) => ({
          id: a.dxf_artifact_id,
          label: a.original_name,
        }));
      if (kind === "DIE_REVISION")
        return (
          await get3(
            "/engineering/dies",
            g3.diePage,
            { status: "ACTIVE", page_size: 100 },
            signal,
          )
        ).data.items
          .filter((d) => d.current_revision_id)
          .map((d) => ({ id: d.current_revision_id ?? "", label: d.die_name }));
      if (kind === "CLICHE_REVISION")
        return (
          await get3(
            "/engineering/cliches",
            g3.clichePage,
            { page_size: 100 },
            signal,
          )
        ).data.items
          .filter((c) => c.current_revision_id)
          .map((c) => ({
            id: c.current_revision_id ?? "",
            label: `${c.cliche_code} · ${c.brand_label}`,
          }));
      if (kind === "JIG_REVISION")
        return (
          await get3(
            "/engineering/jigs",
            g3.jigPage,
            { status: "ACTIVE", page_size: 100 },
            signal,
          )
        ).data.items
          .filter((j) => j.current_revision_id)
          .map((j) => ({ id: j.current_revision_id ?? "", label: j.name_fa }));
      return (
        await get3(
          "/engineering/skiving-plans",
          g3.planPage,
          { page_size: 100 },
          signal,
        )
      ).data.items
        .filter((s) => s.current_revision_id)
        .map((s) => ({
          id: s.current_revision_id ?? "",
          label: s.piece_label,
        }));
    },
  });
  return (
    <Dialog
      title="افزودن نسخه به بسته"
      onClose={onClose}
      testId="pkg-item-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run(
              (key) =>
                send3(
                  `${base}/items`,
                  g3.pkg,
                  { item_kind: kind, ref_id: ref },
                  key,
                  version,
                ),
              [K3.packages],
            )
            .then((r) => {
              if (r) onClose();
            });
        }}
      >
        <Field label="نوع">
          {(id) => (
            <select
              id={id}
              className="input"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                setRef("");
              }}
              data-testid="pkg-item-kind"
            >
              {[
                "PATTERN_DXF",
                "DIE_REVISION",
                "CLICHE_REVISION",
                "JIG_REVISION",
                "SKIVING_REVISION",
              ].map((k) => (
                <option key={k} value={k}>
                  {ITEM_KIND[k]}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="نسخه تأییدشده">
          {(id) => (
            <select
              id={id}
              className="input"
              value={ref}
              onChange={(e) => {
                setRef(e.target.value);
              }}
              data-testid="pkg-item-ref"
            >
              <option value="">— انتخاب —</option>
              {(options.data ?? []).map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!ref || action.pending}
            data-testid="pkg-item-submit"
          >
            افزودن
          </button>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            انصراف
          </button>
        </div>
      </form>
    </Dialog>
  );
}

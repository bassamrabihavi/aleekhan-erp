// Pages 7 «استخراج و شناسایی تیغه از DXF» and 8 «بانک تیغه‌ها و کدگذاری» (PHASE_03, MOCK_UI_BINDING §8,
// ENG-01..ENG-03). Page 7: a registered DXF file, its extraction runs and the die candidates found in it (a
// candidate is a suggestion: an engineer triages it - match an existing die or propose a new one - and registers
// it in the die bank; nothing becomes a die by itself). Page 8: the die bank with the 14-digit die code (DEC-008:
// reserved by an engineering approver, confirmed by a second one, cancelled / re-issued only with a reason; while no
// code rule revision is ACTIVE the server refuses with RULE_NOT_APPROVED and the page says so). Every number is a
// stored row: no sample values of the mockup.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { docGuards, read, type DocumentItem } from "../api/phase01";
import {
  g3,
  get3,
  K3,
  PERM3,
  send3,
  type Die,
  type DieCandidate,
  type DieCode,
  type DieCodeWarning,
  type DxfArtifact,
} from "../api/phase03";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, Num } from "../components/Phase02";
import {
  DieCode14,
  DieTabs,
  Facts,
  IconKpi,
  NotDecided,
  Panel,
  TableWrap,
} from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { countText } from "../lib/p3format";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import {
  CANDIDATE_STATUS,
  CODE_STATUS3,
  DIE_STATUS,
  DXF_PURPOSE,
  DXF_STATUS,
  MATERIAL,
  RUN_STATE,
  TRIAGE,
} from "../lib/labels03";
import { navigate, segments, useRoute } from "../lib/router";
import { useAction } from "../lib/useAction";
import { downloadCsv } from "../lib/p3format";
import { HelpButton, P3Head, StyleRevisionField } from "./phase03Shared";

// ================================================================================================ page 7
export function DxfPage() {
  const { can } = useAuth();
  const route = useRoute();
  const [artifactId] = segments(route, "/engineering/dxf");
  if (!can(PERM3.dxfRead)) {
    return (
      <div className="page p3page p3page--die" data-testid="dxf-page">
        <P3Head page="صفحه ۷ · فاز ۳" title="استخراج و شناسایی تیغه از DXF" />
        <ForbiddenState />
      </div>
    );
  }
  return <DxfView key={artifactId ?? "none"} artifactId={artifactId ?? null} />;
}

function DxfView({ artifactId }: { artifactId: string | null }) {
  const { can } = useAuth();
  const action = useAction();
  const artifacts = useQuery({
    queryKey: [...K3.dxf, "artifacts"],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/dxf-artifacts",
          g3.artifactPage,
          { page_size: 50 },
          signal,
        )
      ).data,
  });
  const selected =
    artifacts.data?.items.find((a) => a.dxf_artifact_id === artifactId) ??
    (artifactId ? null : (artifacts.data?.items[0] ?? null));
  const sel = selected?.dxf_artifact_id ?? artifactId;
  const counts = useQuery({
    queryKey: [...K3.dxf, "counts", sel],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/dxf-artifacts/counts",
          g3.dxfCounts,
          sel ? { dxf_artifact_id: sel } : undefined,
          signal,
        )
      ).data,
  });
  const runs = useQuery({
    queryKey: [...K3.dxf, "runs", sel],
    enabled: !!sel,
    queryFn: async ({ signal }) =>
      (
        await get3(
          `/engineering/dxf-artifacts/${sel ?? ""}/extraction-runs`,
          g3.runPage,
          { page_size: 10 },
          signal,
        )
      ).data,
  });
  const cands = useQuery({
    queryKey: [...K3.dxf, "candidates", sel],
    enabled: !!sel && can(PERM3.candRead),
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/die-candidates",
          g3.candidatePage,
          { dxf_artifact_id: sel, page_size: 100 },
          signal,
        )
      ).data,
  });
  const lastRun = runs.data?.items[0] ?? null;
  const c = counts.data;
  const items = cands.data?.items ?? [];
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [triage, setTriage] = useState<DieCandidate[] | null>(null);
  const [registering, setRegistering] = useState(false);

  const scan = () => {
    if (!sel) return;
    void action.run(
      (key) =>
        send3(
          `/engineering/dxf-artifacts/${sel}/extraction-runs`,
          g3.run,
          {},
          key,
        ),
      [K3.dxf],
    );
  };
  return (
    <div
      className="page p3page p3page--die p3page--p7"
      data-testid="dxf-extract"
    >
      <P3Head
        page="صفحه ۷ · فاز ۳"
        title="استخراج و شناسایی تیغه از DXF"
        lead="فایل DXF ثبت‌شده خوانده می‌شود و مسیرهای بسته به‌عنوان «مورد پیشنهادی تیغه» فهرست می‌شوند؛ هیچ موردی بدون بررسی مهندسی تیغه نمی‌شود."
        actions={
          <>
            <HelpButton
              label="راهنمای فرآیند"
              text="۱. فایل DXF از صفحه اسناد بارگذاری و این‌جا ثبت می‌شود. ۲. مهندسی ارشد نسخه جاری فایل را تأیید می‌کند. ۳. «اسکن جدید» استخراج را در صف می‌گذارد؛ اجرای خودکار صف در گام ۰۳.۶ وصل می‌شود. ۴. هر مورد استخراج‌شده بررسی می‌شود: تطبیق با تیغه موجود، پیشنهاد تیغه جدید، نیاز به اطلاعات یا رد. ۵. مورد بررسی‌شده در بانک تیغه ثبت می‌شود و کد ۱۴رقمی در صفحه ۸ رزرو و تأیید می‌شود."
            />
            <button
              type="button"
              className="btn btn--outline btn--compact"
              disabled={items.length === 0}
              onClick={() => {
                exportCandidates(items, selected);
              }}
              data-testid="dxf-export"
            >
              <Icon name="download" size={16} />
              خروجی فهرست
            </button>
            {can(PERM3.dxfImport) ? (
              <button
                type="button"
                className="btn btn--primary btn--compact"
                disabled={!sel || action.pending}
                onClick={scan}
                data-testid="dxf-scan"
              >
                <Icon name="search" size={16} />
                اسکن جدید
              </button>
            ) : (
              <DisabledAction
                label="اسکن جدید"
                reason="فقط مهندسی (engineering_officer / engineering_approver) استخراج را اجرا می‌کند."
                primary
                testId="dxf-scan"
              />
            )}
          </>
        }
      />
      <ActionError error={action.error} />
      <DieTabs active="dxf" />
      <ul
        className="p3kpis"
        data-fid="kpis"
        aria-label="شمارش فایل‌ها و موارد استخراج‌شده"
      >
        <IconKpi
          icon="documents"
          label="فایل نمونه DXF"
          value={countText(c?.artifacts.total, counts.isError)}
          note={
            selected
              ? (DXF_STATUS[selected.status]?.label ?? selected.status)
              : "فایل ثبت‌شده"
          }
          testId="kpi-dxf-files"
        />
        <IconKpi
          icon="layers"
          label="موجودیت‌های مدل"
          value={lastRun ? countText(lastRun.entity_count) : "—"}
          note={
            lastRun
              ? `آخرین اجرا: ${RUN_STATE[lastRun.state]?.label ?? lastRun.state}`
              : "هنوز اجرایی نیست"
          }
          testId="kpi-entities"
        />
        <IconKpi
          icon="scissors"
          label="چندخطی‌های لایه برش"
          value={countText(c?.candidates.total, counts.isError)}
          note="مورد پیشنهادی تیغه (نه تیغه قطعی)"
          testId="kpi-candidates"
        />
        <IconKpi
          icon="code"
          label="کد جدید صادرشده"
          value={
            c ? (
              c.die_codes_reserved.available ? (
                countText(c.die_codes_reserved.count)
              ) : (
                <NotDecided
                  decision={c.die_codes_reserved.decision_id ?? "DEC-008"}
                />
              )
            ) : (
              countText(undefined, counts.isError)
            )
          }
          note="کد ۱۴رقمی تیغه‌های همین فایل"
          tone={c && !c.die_codes_reserved.available ? "warn" : undefined}
          testId="kpi-codes"
        />
      </ul>
      <div className="p3grid p3grid--p7a">
        <Panel
          fid="source-settings"
          title="۱. منبع فایل و تنظیمات استخراج"
          titleId="p7-source"
          testId="dxf-source"
        >
          <DataView
            query={artifacts}
            loading="در حال دریافت فایل‌ها…"
            errorTitle="فهرست فایل‌های DXF دریافت نشد"
            isEmpty={(d) => d.items.length === 0}
            empty={{
              title: "هنوز فایل DXF ثبت نشده است.",
              hint: "فایل را در صفحه اسناد بارگذاری و با «ثبت DXF» این‌جا ثبت کنید.",
            }}
          >
            {(d) => (
              <>
                <Field label="مسیر / فایل منبع">
                  {(id) => (
                    <select
                      id={id}
                      className="input"
                      value={sel ?? ""}
                      onChange={(e) => {
                        navigate(`/engineering/dxf/${e.target.value}`);
                      }}
                      data-testid="dxf-select"
                    >
                      {d.items.map((a) => (
                        <option
                          key={a.dxf_artifact_id}
                          value={a.dxf_artifact_id}
                        >
                          {a.original_name} ·{" "}
                          {DXF_PURPOSE[a.purpose] ?? a.purpose}
                        </option>
                      ))}
                    </select>
                  )}
                </Field>
                {selected ? (
                  <Facts
                    rows={[
                      {
                        label: "کد محصول",
                        value: selected.style_revision_id
                          ? "متصل به نسخه استایل"
                          : "به استایل وصل نشده",
                      },
                      {
                        label: "روش دریافت",
                        value: "بارگذاری در اسناد و ثبت در سامانه",
                      },
                      {
                        label: "وضعیت فایل",
                        value: (
                          <StatusChip
                            {...toneLabel(DXF_STATUS, selected.status)}
                            testId="dxf-status"
                          />
                        ),
                      },
                      {
                        label: "واحد طراحی",
                        value: <bdi dir="ltr">{selected.source_unit}</bdi>,
                      },
                      {
                        label: "ثبت",
                        value: formatJalaliDateTime(selected.registered_at),
                      },
                      {
                        label: "نسخه DXF",
                        value: selected.dxf_version ? (
                          <bdi dir="ltr">{selected.dxf_version}</bdi>
                        ) : (
                          "—"
                        ),
                      },
                    ]}
                  />
                ) : artifactId ? (
                  <p className="field__hint" role="status">
                    این فایل در فهرست نیست یا به آن دسترسی ندارید.
                  </p>
                ) : null}
              </>
            )}
          </DataView>
          <div className="actions p3panel__foot">
            {can(PERM3.dxfImport) ? (
              <button
                type="button"
                className="btn btn--outline btn--compact"
                onClick={() => {
                  setRegistering(true);
                }}
                data-testid="dxf-register"
              >
                بررسی نمونه موجود
              </button>
            ) : null}
            {selected &&
            can(PERM3.dxfApprove) &&
            selected.status === "REGISTERED" ? (
              <ApproveDxf artifact={selected} />
            ) : null}
            <DisabledAction
              label="تنظیم پایش خودکار"
              reason="پایش خودکار پوشه DXF هنوز تصویب نشده است (فقط ثبت دستی فایل)."
              testId="dxf-watch"
            />
          </div>
        </Panel>
        <Panel
          fid="geometry-preview"
          title="۲. پیش‌نمایش هندسه DXF"
          titleId="p7-preview"
          testId="dxf-preview"
        >
          <GeometryPreview
            items={items}
            unit={selected?.source_unit ?? ""}
            loading={cands.isPending && !!sel}
          />
        </Panel>
      </div>
      <Panel
        fid="candidates"
        title="۳. موارد شناسایی‌شده برای بررسی مهندسی"
        titleId="p7-cands"
        testId="dxf-candidates"
        actions={
          can(PERM3.candReview) ? (
            <>
              <button
                type="button"
                className="btn btn--outline btn--compact"
                disabled={items.length === 0}
                onClick={() => {
                  setPicked(
                    picked.size === items.length
                      ? new Set()
                      : new Set(items.map((x) => x.die_candidate_id)),
                  );
                }}
                data-testid="cand-pick-all"
              >
                انتخاب موارد
              </button>
              <button
                type="button"
                className="btn btn--primary btn--compact"
                disabled={picked.size === 0}
                onClick={() => {
                  setTriage(
                    items.filter(
                      (x) => picked.has(x.die_candidate_id) && reviewable(x),
                    ),
                  );
                }}
                data-testid="cand-review-picked"
              >
                ارسال موارد انتخابی برای بررسی
              </button>
            </>
          ) : (
            <span className="field__hint">
              بررسی موارد فقط با نقش مهندسی است.
            </span>
          )
        }
      >
        {!can(PERM3.candRead) ? (
          <ForbiddenState />
        ) : (
          <DataView
            query={cands}
            loading="در حال دریافت موارد…"
            errorTitle="موارد استخراج‌شده دریافت نشد"
            isEmpty={(d) => d.items.length === 0}
            empty={{
              title: "برای این فایل هنوز موردی استخراج نشده است.",
              hint: lastRun
                ? `وضعیت آخرین اجرا: ${RUN_STATE[lastRun.state]?.label ?? lastRun.state}`
                : "با «اسکن جدید» استخراج را در صف بگذارید.",
            }}
          >
            {(d) => (
              <CandidateTable
                items={d.items}
                picked={picked}
                setPicked={setPicked}
                onTriage={(x) => {
                  setTriage([x]);
                }}
              />
            )}
          </DataView>
        )}
      </Panel>
      <div className="p3grid p3grid--p7b">
        <Panel
          fid="control-steps"
          title="۴. مراحل کنترل قبل از ثبت تیغه"
          titleId="p7-steps"
        >
          <ol className="p3checks">
            <CheckStep
              label="شناسایی منبع و Revision"
              ok={selected ? selected.status === "CURRENT_APPROVED" : null}
              note={
                selected
                  ? (DXF_STATUS[selected.status]?.label ?? selected.status)
                  : "فایلی انتخاب نشده"
              }
            />
            <CheckStep
              label="تشخیص مسیرهای بالقوه تیغه"
              ok={lastRun ? lastRun.state === "SUCCEEDED" : null}
              note={
                lastRun
                  ? `${RUN_STATE[lastRun.state]?.label ?? lastRun.state} · ${countText(lastRun.candidate_count)} مورد`
                  : "اجرا نشده"
              }
            />
            <CheckStep
              label="تطبیق با بانک تیغه‌ها"
              ok={
                items.length
                  ? items.every((x) => x.status !== "EXTRACTED")
                  : null
              }
              note={`${toFaDigits(items.filter((x) => x.status !== "EXTRACTED").length)} از ${toFaDigits(items.length)} بررسی‌شده`}
            />
            <CheckStep
              label="تأیید مهندسی و تخصیص کد"
              ok={
                c
                  ? c.die_codes_reserved.available
                    ? (c.die_codes_reserved.count ?? 0) > 0
                    : false
                  : null
              }
              note={
                c && !c.die_codes_reserved.available
                  ? "قاعده کد تیغه فعال نیست (DEC-008)"
                  : `کدهای رزرو/تأییدشده: ${countText(c?.die_codes_reserved.count)}`
              }
            />
          </ol>
        </Panel>
        <Panel
          fid="run-warnings"
          title="هشدارهای اجرای استخراج"
          titleId="p7-warn"
          testId="dxf-run"
        >
          <DataView
            query={runs}
            loading="در حال دریافت اجراها…"
            errorTitle="اجراهای استخراج دریافت نشد"
            isEmpty={(d) => d.items.length === 0}
            empty={{ title: "هنوز استخراجی اجرا نشده است." }}
          >
            {() =>
              lastRun ? (
                <>
                  <Facts
                    rows={[
                      {
                        label: "وضعیت اجرا",
                        value: (
                          <StatusChip
                            {...toneLabel(RUN_STATE, lastRun.state)}
                            testId="run-state"
                          />
                        ),
                      },
                      {
                        label: "زمان درخواست",
                        value: formatJalaliDateTime(lastRun.requested_at),
                      },
                      {
                        label: "نسخه قاعده",
                        value: <bdi dir="ltr">{lastRun.rule_version}</bdi>,
                      },
                      {
                        label: "نسخه خواننده",
                        value: <bdi dir="ltr">{lastRun.parser_version}</bdi>,
                      },
                    ]}
                  />
                  {lastRun.state === "QUEUED" ? (
                    <p className="p3note" role="status">
                      در صف اجرا؛ اجرای خودکار صف استخراج در گام ۰۳.۶ وصل
                      می‌شود.
                    </p>
                  ) : null}
                  <ul className="p3warnlist" data-testid="run-warnings">
                    {lastRun.warnings.length === 0 ? (
                      <li className="p3warnlist__none">هشداری ثبت نشده است.</li>
                    ) : null}
                    {lastRun.warnings.map((w) => (
                      <li key={w.code} className="p3warnlist__item">
                        <bdi dir="ltr">{w.code}</bdi> · {toFaDigits(w.count)}{" "}
                        مورد
                      </li>
                    ))}
                  </ul>
                  {lastRun.coverage_note ? (
                    <p className="field__hint">{lastRun.coverage_note}</p>
                  ) : null}
                </>
              ) : null
            }
          </DataView>
        </Panel>
      </div>
      {triage && triage.length > 0 ? (
        <TriageDialog
          queue={triage}
          onClose={() => {
            setTriage(null);
            setPicked(new Set());
          }}
        />
      ) : null}
      {registering ? (
        <RegisterDxfDialog
          onClose={() => {
            setRegistering(false);
          }}
        />
      ) : null}
    </div>
  );
}

const reviewable = (x: DieCandidate) =>
  x.status === "EXTRACTED" || x.status === "NEEDS_INFO";

function CheckStep({
  label,
  ok,
  note,
}: {
  label: string;
  ok: boolean | null;
  note: string;
}) {
  return (
    <li
      className={
        ok === true
          ? "p3checks__item p3checks__item--ok"
          : ok === false
            ? "p3checks__item p3checks__item--no"
            : "p3checks__item"
      }
    >
      <span className="p3checks__mark" aria-hidden="true">
        <Icon name={ok === true ? "check" : "clock"} size={14} />
      </span>
      <span className="p3checks__label">{label}</span>
      <span className="p3checks__note">{note}</span>
    </li>
  );
}

function exportCandidates(items: DieCandidate[], art: DxfArtifact | null) {
  downloadCsv(
    `dxf-candidates-${art?.original_name ?? "file"}.csv`,
    [
      "group_index",
      "layer",
      "aci_color",
      "geometry",
      "members",
      "status",
      "die_code",
    ],
    items.map((x) => [
      String(x.group_index),
      x.source_layer,
      String(x.source_aci_color ?? ""),
      x.geometry_types.join(" "),
      String(x.member_count),
      x.status,
      x.linked_die_code ?? "",
    ]),
  );
}

/** Bounding boxes of the candidates drawn to scale (stored values only; no drawing is invented). */
function GeometryPreview({
  items,
  unit,
  loading,
}: {
  items: DieCandidate[];
  unit: string;
  loading: boolean;
}) {
  const boxes = items
    .map((x) => ({
      id: x.die_candidate_id,
      n: x.group_index,
      x0: Number(x.bounding_box.min_x),
      y0: Number(x.bounding_box.min_y),
      x1: Number(x.bounding_box.max_x),
      y1: Number(x.bounding_box.max_y),
    }))
    .filter((b) => [b.x0, b.y0, b.x1, b.y1].every(Number.isFinite));
  if (loading) return <p className="field__hint">در حال دریافت…</p>;
  if (boxes.length === 0) {
    return (
      <div
        className="p3drawing p3drawing--empty"
        role="img"
        aria-label="پیش‌نمایش هندسه: موردی برای نمایش نیست"
        data-testid="dxf-preview-empty"
      >
        <span>
          پس از استخراج، کادر هر مسیر بسته این‌جا به مقیاس نمایش داده می‌شود.
        </span>
      </div>
    );
  }
  const minX = Math.min(...boxes.map((b) => b.x0));
  const minY = Math.min(...boxes.map((b) => b.y0));
  const maxX = Math.max(...boxes.map((b) => b.x1));
  const maxY = Math.max(...boxes.map((b) => b.y1));
  const w = Math.max(maxX - minX, 1);
  const h = Math.max(maxY - minY, 1);
  const pad = Math.max(w, h) * 0.06;
  return (
    <div className="p3drawing">
      <svg
        viewBox={`${String(minX - pad)} ${String(-(maxY + pad))} ${String(w + 2 * pad)} ${String(h + 2 * pad)}`}
        role="img"
        aria-label={`کادر ${toFaDigits(boxes.length)} مسیر بسته استخراج‌شده (واحد ${unit})`}
        preserveAspectRatio="xMidYMid meet"
        data-testid="dxf-preview-svg"
      >
        {boxes.map((b) => (
          <g key={b.id}>
            <rect
              x={b.x0}
              y={-b.y1}
              width={b.x1 - b.x0}
              height={b.y1 - b.y0}
              className="p3drawing__box"
              vectorEffect="non-scaling-stroke"
            />
            <text
              x={b.x0 + (b.x1 - b.x0) / 2}
              y={-b.y0 - (b.y1 - b.y0) / 2}
              className="p3drawing__n"
              fontSize={Math.max(w, h) / 18}
              textAnchor="middle"
              dominantBaseline="middle"
            >
              {toFaDigits(b.n)}
            </text>
          </g>
        ))}
      </svg>
      <p className="p3drawing__cap">
        کادر محیطی مسیرها به مقیاس · واحد <bdi dir="ltr">{unit}</bdi>
      </p>
    </div>
  );
}

function CandidateTable({
  items,
  picked,
  setPicked,
  onTriage,
}: {
  items: DieCandidate[];
  picked: Set<string>;
  setPicked: (s: Set<string>) => void;
  onTriage: (x: DieCandidate) => void;
}) {
  const { can } = useAuth();
  const review = can(PERM3.candReview);
  return (
    <TableWrap>
      <table className="p3table" data-testid="cand-table">
        <thead>
          <tr>
            <th scope="col">انتخاب</th>
            <th scope="col">شناسه مسیر DXF</th>
            <th scope="col">لایه</th>
            <th scope="col">نوع هندسه</th>
            <th scope="col">وضعیت تطبیق</th>
            <th scope="col">کد راهکاران</th>
            <th scope="col">تصمیم مهندسی</th>
          </tr>
        </thead>
        <tbody>
          {items.map((x) => (
            <tr key={x.die_candidate_id} data-testid="cand-row">
              <td>
                <input
                  type="checkbox"
                  aria-label={`انتخاب مورد ${toFaDigits(x.group_index)}`}
                  checked={picked.has(x.die_candidate_id)}
                  disabled={!review || !reviewable(x)}
                  onChange={(e) => {
                    const s = new Set(picked);
                    if (e.target.checked) s.add(x.die_candidate_id);
                    else s.delete(x.die_candidate_id);
                    setPicked(s);
                  }}
                />
              </td>
              <td>
                <bdi dir="ltr">#{x.group_index}</bdi> ·{" "}
                {toFaDigits(x.member_count)} عضو
              </td>
              <td>
                <bdi dir="ltr">{x.source_layer || "—"}</bdi>
              </td>
              <td>
                <bdi dir="ltr">{x.geometry_types.join(", ") || "—"}</bdi>
              </td>
              <td>
                <StatusChip
                  {...toneLabel(CANDIDATE_STATUS, x.status)}
                  testId="cand-status"
                />
              </td>
              <td>
                {x.linked_die_code ? (
                  <DieCode14 code={x.linked_die_code} />
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
              <td>
                <CandidateAction x={x} onTriage={onTriage} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function CandidateAction({
  x,
  onTriage,
}: {
  x: DieCandidate;
  onTriage: (x: DieCandidate) => void;
}) {
  const { can } = useAuth();
  const action = useAction();
  if (!can(PERM3.candReview))
    return (
      <span className="muted">
        {x.triage_decision
          ? (TRIAGE[x.triage_decision] ?? x.triage_decision)
          : "—"}
      </span>
    );
  if (reviewable(x)) {
    return (
      <button
        type="button"
        className="btn btn--outline btn--small"
        onClick={() => {
          onTriage(x);
        }}
        data-testid="cand-triage"
      >
        بررسی
      </button>
    );
  }
  if (x.status === "TRIAGED") {
    return (
      <>
        <button
          type="button"
          className="btn btn--primary btn--small"
          disabled={action.pending}
          onClick={() =>
            void action.run(
              (key) =>
                send3(
                  `/engineering/die-candidates/${x.die_candidate_id}/register`,
                  g3.candidate,
                  {},
                  key,
                  x.row_version,
                ),
              [K3.dxf, K3.dies],
            )
          }
          data-testid="cand-register"
        >
          ثبت در بانک تیغه
        </button>
        <ActionError error={action.error} />
      </>
    );
  }
  if (x.linked_die_id) {
    return (
      <a
        href={`#/engineering/dies/${x.linked_die_id}`}
        className="btn btn--link btn--small"
        data-testid="cand-die-link"
      >
        پرونده تیغه
      </a>
    );
  }
  return (
    <span className="muted">
      {x.triage_decision
        ? (TRIAGE[x.triage_decision] ?? x.triage_decision)
        : "—"}
    </span>
  );
}

/** Engineering triage of one or more candidates (one after another). */
function TriageDialog({
  queue,
  onClose,
}: {
  queue: DieCandidate[];
  onClose: () => void;
}) {
  const [i, setI] = useState(0);
  const x = queue[i];
  if (!x) return null;
  return (
    <TriageForm
      key={x.die_candidate_id}
      x={x}
      pos={i}
      total={queue.length}
      onDone={() => {
        if (i + 1 < queue.length) setI(i + 1);
        else onClose();
      }}
      onClose={onClose}
    />
  );
}

function TriageForm({
  x,
  pos,
  total,
  onDone,
  onClose,
}: {
  x: DieCandidate;
  pos: number;
  total: number;
  onDone: () => void;
  onClose: () => void;
}) {
  const { can } = useAuth();
  const action = useAction();
  const [decision, setDecision] = useState<
    "PROPOSE_NEW" | "MATCH_EXISTING" | "NEEDS_INFO" | "REJECT"
  >(can(PERM3.dieManage) ? "PROPOSE_NEW" : "NEEDS_INFO");
  const [name, setName] = useState(
    x.extracted_text_raw[0] ?? x.candidate_name_normalized,
  );
  const [material, setMaterial] = useState("WOOD");
  const [dieId, setDieId] = useState("");
  const [reason, setReason] = useState("");
  const similar = useQuery({
    queryKey: [...K3.dxf, "similar", x.die_candidate_id],
    queryFn: async ({ signal }) =>
      (
        await get3(
          `/engineering/die-candidates/${x.die_candidate_id}/similar-dies`,
          g3.similar,
          undefined,
          signal,
        )
      ).data,
  });
  const needsReason = decision === "REJECT" || decision === "NEEDS_INFO";
  const valid =
    decision === "PROPOSE_NEW"
      ? name.trim().length > 0
      : decision === "MATCH_EXISTING"
        ? !!dieId
        : reason.trim().length >= 3;
  return (
    <Dialog
      title={`بررسی مهندسی مورد ${toFaDigits(x.group_index)}${total > 1 ? ` (${toFaDigits(pos + 1)} از ${toFaDigits(total)})` : ""}`}
      onClose={onClose}
      testId="triage-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body =
            decision === "PROPOSE_NEW"
              ? {
                  decision,
                  new_die: { die_name: name.trim(), material },
                  ...(reason.trim() ? { reason: reason.trim() } : {}),
                }
              : decision === "MATCH_EXISTING"
                ? {
                    decision,
                    die_id: dieId,
                    ...(reason.trim() ? { reason: reason.trim() } : {}),
                  }
                : { decision, reason: reason.trim() };
          void action
            .run(
              (key) =>
                send3(
                  `/engineering/die-candidates/${x.die_candidate_id}/triage`,
                  g3.candidate,
                  body,
                  key,
                  x.row_version,
                ),
              [K3.dxf, K3.dies],
            )
            .then((r) => {
              if (r) onDone();
            });
        }}
      >
        <p className="lead">
          لایه <bdi dir="ltr">{x.source_layer || "—"}</bdi> ·{" "}
          {toFaDigits(x.member_count)} عضو · متن‌های خوانده‌شده:{" "}
          {x.extracted_text_raw.length
            ? x.extracted_text_raw.join("، ")
            : "ندارد"}
        </p>
        <fieldset className="p3radios">
          <legend>تصمیم</legend>
          {(
            ["PROPOSE_NEW", "MATCH_EXISTING", "NEEDS_INFO", "REJECT"] as const
          ).map((d) => (
            <label key={d} className="p3radios__item">
              <input
                type="radio"
                name="decision"
                value={d}
                checked={decision === d}
                disabled={d === "PROPOSE_NEW" && !can(PERM3.dieManage)}
                onChange={() => {
                  setDecision(d);
                }}
                data-testid={`triage-${d}`}
              />
              {TRIAGE[d]}
            </label>
          ))}
        </fieldset>
        {decision === "PROPOSE_NEW" ? (
          <div className="formgrid formgrid--2">
            <Field label="نام تیغه">
              {(id) => (
                <input
                  id={id}
                  className="input"
                  value={name}
                  maxLength={200}
                  onChange={(e) => {
                    setName(e.target.value);
                  }}
                  data-testid="triage-name"
                />
              )}
            </Field>
            <Field label="جنس">
              {(id) => (
                <select
                  id={id}
                  className="input"
                  value={material}
                  onChange={(e) => {
                    setMaterial(e.target.value);
                  }}
                  data-testid="triage-material"
                >
                  <option value="WOOD">{MATERIAL.WOOD}</option>
                  <option value="METAL">{MATERIAL.METAL}</option>
                </select>
              )}
            </Field>
          </div>
        ) : null}
        {decision === "MATCH_EXISTING" ? (
          <Field label="تیغه موجود (هم‌نام پس از یکسان‌سازی)">
            {(id) => (
              <select
                id={id}
                className="input"
                value={dieId}
                onChange={(e) => {
                  setDieId(e.target.value);
                }}
                data-testid="triage-die"
              >
                <option value="">— انتخاب —</option>
                {(similar.data?.items ?? []).map((d) => (
                  <option key={d.die_id} value={d.die_id}>
                    {d.die_name} {d.die_code ? `· ${d.die_code}` : ""}
                  </option>
                ))}
              </select>
            )}
          </Field>
        ) : null}
        {decision === "MATCH_EXISTING" &&
        similar.data &&
        similar.data.items.length === 0 ? (
          <p className="field__hint">
            تیغه هم‌نامی در بانک نیست؛ «پیشنهاد تیغه جدید» را انتخاب کنید.
          </p>
        ) : null}
        <Field label={needsReason ? "دلیل (الزامی)" : "یادداشت (اختیاری)"}>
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
              data-testid="triage-reason"
            />
          )}
        </Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!valid || action.pending}
            data-testid="triage-submit"
          >
            {action.pending ? "در حال ارسال…" : "ثبت تصمیم"}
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

function ApproveDxf({ artifact }: { artifact: DxfArtifact }) {
  const action = useAction();
  const [rejecting, setRejecting] = useState(false);
  return (
    <>
      {!artifact.style_revision_id ? (
        <DisabledAction
          label="تأیید نسخه جاری"
          reason="فایل به نسخه استایل وصل نیست؛ «نسخه جاری» برای یک نسخه استایل تأیید می‌شود (DEC-029)."
          primary
          testId="dxf-approve"
        />
      ) : (
        <button
          type="button"
          className="btn btn--primary btn--compact"
          disabled={action.pending}
          onClick={() =>
            void action.run(
              (key) =>
                send3(
                  `/engineering/dxf-artifacts/${artifact.dxf_artifact_id}/approve-current`,
                  g3.artifact,
                  artifact.purpose === "OTHER" ? { purpose: "DIE" } : {},
                  key,
                  artifact.row_version,
                ),
              [K3.dxf],
            )
          }
          data-testid="dxf-approve"
        >
          تأیید نسخه جاری
        </button>
      )}
      <button
        type="button"
        className="btn btn--danger-outline btn--compact"
        onClick={() => {
          setRejecting(true);
        }}
        data-testid="dxf-reject"
      >
        رد فایل
      </button>
      <ActionError error={action.error} />
      {rejecting ? (
        <ReasonDialog
          title="رد فایل DXF"
          submitLabel="رد فایل"
          danger
          action={action}
          onClose={() => {
            setRejecting(false);
          }}
          onSubmit={async (reason) =>
            !!(await action.run(
              (key) =>
                send3(
                  `/engineering/dxf-artifacts/${artifact.dxf_artifact_id}/reject`,
                  g3.artifact,
                  { reason },
                  key,
                  artifact.row_version,
                ),
              [K3.dxf],
            ))
          }
        />
      ) : null}
    </>
  );
}

/** Register a CLEAN document revision (uploaded on the documents page) as a DXF file of the engineering register. */
function RegisterDxfDialog({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [docId, setDocId] = useState("");
  const [revId, setRevId] = useState("");
  const [purpose, setPurpose] = useState("DIE");
  const [style, setStyle] = useState("");
  const docs = useQuery({
    queryKey: [...K3.dxf, "docs"],
    queryFn: async ({ signal }) =>
      (await read("/documents", docGuards.docPage, { page_size: 50 }, signal))
        .data,
  });
  const revs = useQuery({
    queryKey: [...K3.dxf, "doc-revs", docId],
    enabled: !!docId,
    queryFn: async ({ signal }) =>
      (
        await read(
          `/documents/${docId}/revisions`,
          docGuards.revPage,
          { page_size: 50 },
          signal,
        )
      ).data,
  });
  return (
    <Dialog
      title="ثبت فایل DXF از اسناد"
      onClose={onClose}
      testId="dxf-register-dialog"
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run(
              (key) =>
                send3(
                  "/engineering/dxf-artifacts",
                  g3.artifact,
                  {
                    document_revision_id: revId,
                    purpose,
                    ...(style ? { style_revision_id: style } : {}),
                  },
                  key,
                ),
              [K3.dxf],
            )
            .then((r) => {
              if (r) {
                onClose();
                navigate(`/engineering/dxf/${r.data.dxf_artifact_id}`);
              }
            });
        }}
      >
        <p className="lead">
          فایل ابتدا در صفحه اسناد بارگذاری و پویش می‌شود؛ فقط نسخه پاک (CLEAN)
          ثبت می‌شود. ثبت دوباره همان فایل رکورد قبلی را برمی‌گرداند.
        </p>
        <Field label="سند">
          {(id) => (
            <select
              id={id}
              className="input"
              value={docId}
              onChange={(e) => {
                setDocId(e.target.value);
                setRevId("");
              }}
              data-testid="dxf-doc"
            >
              <option value="">— انتخاب سند —</option>
              {(docs.data?.items ?? []).map((d: DocumentItem) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.title_fa}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="نسخه سند">
          {(id) => (
            <select
              id={id}
              className="input"
              value={revId}
              disabled={!docId}
              onChange={(e) => {
                setRevId(e.target.value);
              }}
              data-testid="dxf-doc-rev"
            >
              <option value="">— انتخاب نسخه —</option>
              {(revs.data?.items ?? []).map((r) => (
                <option
                  key={r.revision_id}
                  value={r.revision_id}
                  disabled={r.scan_status !== "CLEAN"}
                >
                  {toFaDigits(r.revision_no)} · {r.original_name}{" "}
                  {r.scan_status !== "CLEAN" ? "(پویش نشده)" : ""}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="کاربرد فایل">
          {(id) => (
            <select
              id={id}
              className="input"
              value={purpose}
              onChange={(e) => {
                setPurpose(e.target.value);
              }}
              data-testid="dxf-purpose"
            >
              {Object.entries(DXF_PURPOSE).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          )}
        </Field>
        <StyleRevisionField value={style} onChange={setStyle} />
        <p className="field__hint">
          تأیید «نسخه جاری» فقط برای فایلی است که به نسخه استایل وصل شده باشد.
        </p>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button
            type="submit"
            className="btn btn--primary"
            disabled={!revId || action.pending}
            data-testid="dxf-register-submit"
          >
            {action.pending ? "در حال ثبت…" : "ثبت DXF"}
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

// ================================================================================================ page 8
export function DieRegistryPage({ similar = false }: { similar?: boolean }) {
  const { can } = useAuth();
  if (!can(PERM3.dieRead)) {
    return (
      <div className="page p3page p3page--die" data-testid="die-registry">
        <P3Head page="صفحه ۸ · فاز ۳" title="بانک تیغه‌ها و کدگذاری راهکاران" />
        <ForbiddenState />
      </div>
    );
  }
  return <DieRegistry similar={similar} />;
}

function DieRegistry({ similar }: { similar: boolean }) {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [hasCode, setHasCode] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (similar) search.current?.focus();
  }, [similar]);
  const dies = useQuery({
    queryKey: [...K3.dies, "list", term, hasCode],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/dies",
          g3.diePage,
          {
            q: term || undefined,
            has_code: hasCode || undefined,
            page_size: 50,
          },
          signal,
        )
      ).data,
  });
  const counts = useQuery({
    queryKey: [...K3.dies, "counts"],
    queryFn: async ({ signal }) =>
      (await get3("/engineering/dies/counts", g3.dieCounts, undefined, signal))
        .data,
  });
  const c = counts.data;
  const items = useMemo(() => dies.data?.items ?? [], [dies.data]);
  const selected = items.find((d) => d.die_id === picked) ?? items[0] ?? null;
  return (
    <div
      className="page p3page p3page--die p3page--p8"
      data-testid="die-registry"
    >
      <P3Head
        page="صفحه ۸ · فاز ۳"
        title="بانک تیغه‌ها و کدگذاری راهکاران"
        lead="هر تیغه یک پرونده دارد؛ کد ۱۴رقمی تیغه را مهندسی ارشد رزرو و نفر دوم تأیید می‌کند. شرح‌ها عیناً از منبع نمایش داده می‌شوند."
        actions={
          <>
            <HelpButton
              label="راهنمای فرآیند"
              text="کد ۱۴رقمی تیغه (DEC-008): رزرو فقط با engineering_approver و پس از فعال‌شدن قاعده کد؛ تأیید با engineering_approver دیگری؛ لغو و صدور دوباره فقط با دلیل. اگر نام تیغه با تیغه دیگری از همان محصول فقط در «ي/ی»، «ك/ک»، نیم‌فاصله یا فاصله فرق کند، هشدار تکرار نمایش داده می‌شود."
            />
            <button
              type="button"
              className="btn btn--outline btn--compact"
              disabled={items.length === 0}
              onClick={() => {
                exportDies(items);
              }}
              data-testid="dies-export"
            >
              <Icon name="download" size={16} />
              خروجی فهرست
            </button>
            <a
              className="btn btn--primary btn--compact"
              href="#/engineering/dxf"
              data-testid="dies-scan"
            >
              <Icon name="search" size={16} />
              اسکن جدید
            </a>
          </>
        }
      />
      <DieTabs
        active={similar ? "similar" : "registry"}
        dieId={selected?.die_id ?? null}
      />
      <ul className="p3kpis" data-fid="kpis" aria-label="شمارش بانک تیغه">
        <IconKpi
          icon="documents"
          label="ردیف‌های نمونه مرجع"
          value={countText(c?.tracker.entries, counts.isError)}
          note="ردیف‌های فایل پیگیری تیغه (ورود در گام ۰۳.۶)"
          testId="kpi-tracker"
        />
        <IconKpi
          icon="code"
          label="قالب کد راهکاران"
          value={
            c ? (
              c.die_code_rule.active ? (
                "فعال"
              ) : (
                <NotDecided decision={c.die_code_rule.decision_id} />
              )
            ) : (
              countText(undefined, counts.isError)
            )
          }
          note="قاعده کد ۱۴رقمی تیغه"
          tone={c && !c.die_code_rule.active ? "warn" : "good"}
          testId="kpi-rule"
        />
        <IconKpi
          icon="change"
          label="شرح‌های قابل تطبیق"
          value={countText(c?.tracker.with_both_descriptions, counts.isError)}
          note={
            c
              ? `ناهمسان: ${toFaDigits(c.tracker.descriptions_differ)}`
              : "شرح عالیخان و راهکاران"
          }
          testId="kpi-desc"
        />
        <IconKpi
          icon="location"
          label="وضعیت موجودی واقعی"
          value={countText(c?.physical.dies_with_copies, counts.isError)}
          note={
            c?.physical.as_of
              ? `تیغه دارای نسخه فیزیکی · ${formatJalaliDateTime(c.physical.as_of)}`
              : "تیغه دارای نسخه فیزیکی در انبارک"
          }
          testId="kpi-physical"
        />
      </ul>
      <div className="p3grid p3grid--p8a">
        <Panel
          fid="die-list"
          title="۱. فهرست و کدگذاری تیغه‌ها"
          titleId="p8-list"
          testId="die-list"
          actions={
            <form
              className="p3filters"
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                setTerm(q.trim());
              }}
            >
              <label className="sr-only" htmlFor="die-q">
                جستجوی نام تیغه
              </label>
              <input
                id="die-q"
                ref={search}
                className="input"
                value={q}
                placeholder="نام یا شرح تیغه…"
                onChange={(e) => {
                  setQ(e.target.value);
                }}
                data-testid="die-search"
              />
              <label className="sr-only" htmlFor="die-has-code">
                کد
              </label>
              <select
                id="die-has-code"
                className="input"
                value={hasCode}
                onChange={(e) => {
                  setHasCode(e.target.value);
                }}
                data-testid="die-code-filter"
              >
                <option value="">همه</option>
                <option value="true">دارای کد</option>
                <option value="false">بدون کد</option>
              </select>
              <button type="submit" className="btn btn--outline btn--compact">
                جستجو
              </button>
            </form>
          }
        >
          <DataView
            query={dies}
            loading="در حال دریافت تیغه‌ها…"
            errorTitle="فهرست تیغه‌ها دریافت نشد"
            isEmpty={(d) => d.items.length === 0}
            empty={{
              title: term
                ? "تیغه‌ای با این نام پیدا نشد."
                : "بانک تیغه هنوز خالی است.",
              hint: "تیغه‌ها از بررسی موارد DXF (صفحه ۷) یا ورود فایل پیگیری می‌آیند.",
            }}
          >
            {(d) => (
              <TableWrap>
                <table
                  className="p3table p3table--select"
                  data-testid="die-table"
                >
                  <thead>
                    <tr>
                      <th scope="col">کد ۱۴رقمی</th>
                      <th scope="col">کد محصول</th>
                      <th scope="col">نوع تیغه</th>
                      <th scope="col">شرح عالیخان</th>
                      <th scope="col">شرح راهکاران</th>
                      <th scope="col">وضعیت</th>
                      <th scope="col">پرونده</th>
                      <th scope="col">درخواست کد جدید</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((x) => (
                      <tr
                        key={x.die_id}
                        aria-selected={x.die_id === selected?.die_id}
                        onClick={() => {
                          setPicked(x.die_id);
                        }}
                        data-testid="die-row"
                      >
                        <td>
                          <DieCode14
                            code={x.die_code}
                            status={x.code_status}
                            testId="die-code"
                          />
                        </td>
                        <td>
                          {x.product_no ? (
                            <Num value={x.product_no} />
                          ) : (
                            <span className="muted">
                              {x.product_ref_raw || "—"}
                            </span>
                          )}
                        </td>
                        <td>{MATERIAL[x.material] ?? x.material}</td>
                        <td>
                          <button
                            type="button"
                            className="btn btn--link btn--small"
                            onClick={() => {
                              setPicked(x.die_id);
                            }}
                            aria-pressed={x.die_id === selected?.die_id}
                            data-testid="die-pick"
                          >
                            {x.die_name}
                          </button>
                        </td>
                        <td>
                          {x.description_original || (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <StatusChip {...toneLabel(DIE_STATUS, x.status)} />
                        </td>
                        <td>
                          <a
                            href={`#/engineering/dies/${x.die_id}`}
                            className="btn btn--outline btn--small"
                            data-testid="die-open"
                          >
                            پرونده
                          </a>
                        </td>
                        <td>
                          <ReserveButton
                            die={x}
                            rule={c?.die_code_rule.active ?? null}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
        </Panel>
        <SelectedDie die={selected} />
      </div>
      <div className="p3grid p3grid--p8b">
        <Panel
          fid="coding-steps"
          title="۳. مراحل ایجاد و اختصاص کد"
          titleId="p8-steps"
        >
          <ol className="p3flow">
            <li>مورد DXF بررسی و در بانک ثبت می‌شود (مهندسی).</li>
            <li>
              کد ۱۴رقمی رزرو می‌شود (engineering_approver، فقط با قاعده فعال).
            </li>
            <li>نفر دوم کد را تأیید می‌کند (engineering_approver دیگر).</li>
            <li>لغو یا صدور دوباره فقط با دلیل و در ممیزی ثبت می‌شود.</li>
          </ol>
          <p
            className={
              c && !c.die_code_rule.active ? "p3note p3note--warn" : "p3note"
            }
            data-testid="rule-state"
          >
            {c
              ? c.die_code_rule.active
                ? "قاعده کد تیغه فعال است."
                : "قاعده کد تیغه هنوز فعال نیست (DEC-008)؛ رزرو کد با RULE_NOT_APPROVED رد می‌شود."
              : "…"}
          </p>
        </Panel>
        <Panel
          fid="responsibilities"
          title="۴. مسئولیت واحدها"
          titleId="p8-roles"
        >
          <ul className="p3roles">
            <li>
              <strong>مهندسی:</strong> بررسی موارد DXF، ثبت تیغه و نسخه فنی
            </li>
            <li>
              <strong>مهندسی ارشد:</strong> رزرو، تأیید، لغو و صدور دوباره کد
              تیغه؛ تأیید نسخه‌ها
            </li>
            <li>
              <strong>تأمین:</strong> پیگیری ساخت تیغه (صفحه ۱۰)
            </li>
            <li>
              <strong>انبارک:</strong> دریافت، محل و سلامت نسخه فیزیکی
            </li>
          </ul>
          {!can(PERM3.codeIssue) ? (
            <p className="field__hint">
              رزرو و تأیید کد فقط با نقش engineering_approver است.
            </p>
          ) : null}
        </Panel>
      </div>
    </div>
  );
}

function exportDies(items: Die[]) {
  downloadCsv(
    "die-bank.csv",
    ["die_code", "die_name", "material", "product_no", "status", "code_status"],
    items.map((x) => [
      x.die_code ?? "",
      x.die_name,
      x.material,
      x.product_no ?? "",
      x.status,
      x.code_status,
    ]),
  );
}

/** «درخواست کد جدید»: reserve the die code (engineering_approver; ACTIVE rule only - otherwise the honest state). */
export function ReserveButton({
  die,
  rule,
}: {
  die: Die;
  rule: boolean | null;
}) {
  const { can } = useAuth();
  const action = useAction();
  const [warnings, setWarnings] = useState<DieCodeWarning[]>([]);
  // the REV-0339 near-duplicate hint arrives with the reservation response: it stays visible after the list refetch
  if (die.code_status !== "NONE") {
    return (
      <>
        <span className="muted">
          {CODE_STATUS3[die.code_status]?.label ?? die.code_status}
        </span>
        <CodeWarnings warnings={warnings} />
      </>
    );
  }
  if (!can(PERM3.codeIssue))
    return (
      <DisabledAction
        label="درخواست کد"
        reason="رزرو کد تیغه فقط با نقش engineering_approver است."
        testId="die-reserve"
      />
    );
  if (rule === false)
    return (
      <DisabledAction
        label="درخواست کد"
        reason="قاعده کد تیغه هنوز فعال نیست (DEC-008)."
        testId="die-reserve"
      />
    );
  return (
    <>
      <button
        type="button"
        className="btn btn--primary btn--small"
        disabled={action.pending}
        onClick={() =>
          void action
            .run(
              (key) =>
                send3(
                  `/engineering/dies/${die.die_id}/die-codes`,
                  g3.dieCodeIssue,
                  {},
                  key,
                ),
              [K3.dies, K3.codes, K3.dxf],
            )
            .then((r) => {
              if (r) setWarnings(r.data.warnings);
            })
        }
        data-testid="die-reserve"
      >
        درخواست کد
      </button>
      <ActionError error={action.error} />
      <CodeWarnings warnings={warnings} />
    </>
  );
}

export function CodeWarnings({ warnings }: { warnings: DieCodeWarning[] }) {
  if (warnings.length === 0) return null;
  return (
    <div className="p3alert" role="alert" data-testid="near-duplicate">
      {warnings.map((w) => (
        <p key={w.code}>
          {w.message_fa} کدهای مشابه:{" "}
          {w.codes.map((c) => (
            <bdi key={c} dir="ltr" className="code14">
              {c}{" "}
            </bdi>
          ))}
        </p>
      ))}
    </div>
  );
}

function SelectedDie({ die }: { die: Die | null }) {
  return (
    <Panel
      fid="selected-die"
      as="aside"
      title="۲. پرونده تیغه انتخاب‌شده"
      titleId="p8-selected"
      testId="selected-die"
      className="p3side"
    >
      {die ? (
        <>
          <div className="p3hero">
            <span className="p3hero__icon" aria-hidden="true">
              <Icon name="scissors" size={20} />
            </span>
            <div>
              <p className="p3hero__name" data-testid="selected-die-name">
                {die.die_name}
              </p>
              <p className="p3hero__code">
                <DieCode14 code={die.die_code} status={die.code_status} />
              </p>
            </div>
          </div>
          <Facts
            rows={[
              {
                label: "کد محصول",
                value: die.product_no ? (
                  <Num value={die.product_no} />
                ) : (
                  die.product_ref_raw || "—"
                ),
              },
              {
                label: "نوع تیغه",
                value: MATERIAL[die.material] ?? die.material,
              },
              {
                label: "شرح عالیخان",
                value: die.description_fa || die.die_name,
              },
              { label: "شرح راهکاران", value: die.description_original || "—" },
              {
                label: "محل نگهداری",
                value: die.physical_summary?.locations.length
                  ? die.physical_summary.locations.map((l) => l.code).join("، ")
                  : "نسخه فیزیکی ثبت نشده",
              },
              {
                label: "وضعیت سلامت",
                value: die.physical_summary
                  ? `${toFaDigits(die.physical_summary.copies_available)} سالم از ${toFaDigits(die.physical_summary.copies_total)}`
                  : "—",
              },
            ]}
          />
          <DieCodeBox die={die} />
          <div className="actions p3panel__foot">
            <DisabledAction
              label="درخواست بررسی شرح"
              reason="درخواست تغییر شرح با درخواست تغییر مهندسی ثبت می‌شود (پرونده تیغه)."
            />
            <a
              className="btn btn--outline btn--compact"
              href="#/supply/fabrication"
              data-testid="die-toolroom"
            >
              استعلام انبارک
            </a>
          </div>
        </>
      ) : (
        <p className="field__hint">تیغه‌ای انتخاب نشده است.</p>
      )}
    </Panel>
  );
}

/** Codes of one die: confirm by a second engineering approver, cancel / re-issue with a reason (ENG-03). */
export function DieCodeBox({ die }: { die: Die }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [op, setOp] = useState<{
    kind: "cancel" | "reissue";
    code: DieCode;
  } | null>(null);
  const [warnings, setWarnings] = useState<DieCodeWarning[]>([]);
  const codes = useQuery({
    queryKey: [
      ...K3.codes,
      "die",
      die.die_id,
      die.row_version,
      die.die_code_id,
    ],
    queryFn: async ({ signal }) =>
      (
        await get3(
          "/engineering/die-codes",
          g3.dieCodePage,
          { die_id: die.die_id, page_size: 20 },
          signal,
        )
      ).data,
  });
  const issue = can(PERM3.codeIssue);
  const live = (codes.data?.items ?? []).filter(
    (x) => x.status !== "CANCELLED",
  );
  const cancelled = (codes.data?.items ?? []).filter(
    (x) => x.status === "CANCELLED",
  );
  const inv = [K3.dies, K3.codes, K3.dxf];
  return (
    <div className="p3codebox" data-testid="die-codes">
      <h3 className="p3codebox__title">کد ۱۴رقمی تیغه</h3>
      {codes.isError ? <p className="field__hint">کدها دریافت نشد.</p> : null}
      {(codes.data?.items ?? []).length === 0 && codes.isSuccess ? (
        <p className="field__hint">هنوز کدی رزرو نشده است.</p>
      ) : null}
      <ul className="p3codebox__list">
        {[...live, ...cancelled].map((x) => (
          <li
            key={x.die_code_id}
            className="p3codebox__item"
            data-testid="die-code-row"
          >
            <DieCode14 code={x.code} />
            <StatusChip
              {...toneLabel(CODE_STATUS3, x.status)}
              testId="die-code-status"
            />
            {x.reissue_of ? <span className="p3tag">صدور دوباره</span> : null}
            {issue &&
            x.status === "RESERVED" &&
            x.issued_by !== me?.user.user_id ? (
              <button
                type="button"
                className="btn btn--primary btn--small"
                disabled={action.pending}
                onClick={() =>
                  void action.run(
                    (key) =>
                      send3(
                        `/engineering/die-codes/${x.die_code_id}/confirm`,
                        g3.dieCode,
                        {},
                        key,
                        x.row_version,
                      ),
                    inv,
                  )
                }
                data-testid="die-code-confirm"
              >
                تأیید کد
              </button>
            ) : null}
            {issue &&
            x.status === "RESERVED" &&
            x.issued_by === me?.user.user_id ? (
              <span className="field__hint" data-testid="die-code-own">
                تأیید با نفر دوم است.
              </span>
            ) : null}
            {issue && x.status !== "CANCELLED" ? (
              <button
                type="button"
                className="btn btn--danger-outline btn--small"
                onClick={() => {
                  action.reset();
                  setOp({ kind: "cancel", code: x });
                }}
                data-testid="die-code-cancel"
              >
                لغو
              </button>
            ) : null}
            {issue &&
            x.status === "CANCELLED" &&
            live.length === 0 &&
            x === cancelled[0] ? (
              <button
                type="button"
                className="btn btn--outline btn--small"
                onClick={() => {
                  action.reset();
                  setOp({ kind: "reissue", code: x });
                }}
                data-testid="die-code-reissue"
              >
                صدور دوباره
              </button>
            ) : null}
            {x.status === "CANCELLED" && x.cancel_reason ? (
              <span className="field__hint">دلیل لغو: {x.cancel_reason}</span>
            ) : null}
          </li>
        ))}
      </ul>
      {!op ? <ActionError error={action.error} /> : null}
      <CodeWarnings warnings={warnings} />
      {op ? (
        <ReasonDialog
          title={op.kind === "cancel" ? "لغو کد تیغه" : "صدور دوباره کد تیغه"}
          description={
            op.kind === "cancel"
              ? "کد لغوشده حذف نمی‌شود و در سابقه می‌ماند."
              : "کد لغوشده دوباره با همان ۱۴ رقم صادر می‌شود (ردیف جدید، رزرو، نیازمند تأیید نفر دوم)."
          }
          submitLabel={op.kind === "cancel" ? "لغو کد" : "صدور دوباره"}
          danger={op.kind === "cancel"}
          action={action}
          testId={`die-code-${op.kind}-dialog`}
          onClose={() => {
            setOp(null);
          }}
          onSubmit={async (reason) => {
            if (op.kind === "cancel")
              return !!(await action.run(
                (key) =>
                  send3(
                    `/engineering/die-codes/${op.code.die_code_id}/cancel`,
                    g3.dieCode,
                    { reason },
                    key,
                    op.code.row_version,
                  ),
                inv,
              ));
            const r = await action.run(
              (key) =>
                send3(
                  `/engineering/die-codes/${op.code.die_code_id}/reissue`,
                  g3.dieCodeIssue,
                  { reason },
                  key,
                  op.code.row_version,
                ),
              inv,
            );
            if (r) setWarnings(r.data.warnings);
            return !!r;
          }}
        />
      ) : null}
    </div>
  );
}

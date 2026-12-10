// Page 9 «پرونده فنی و سوابق تیغه» (PHASE_03, MOCK_UI_BINDING §8, ENG-03 / ENG-05): one die - its 14-digit code
// (reserve / confirm / cancel / re-issue, DEC-008), technical revisions (draft -> submitted -> approved by a second
// person), product / style compatibilities, the physical copies (toolroom projection) and its history. The
// drawing slot shows the approved dimensions to scale, never an invented drawing (sign-off row 9: geometry only
// from the real file). Serial usage (PHASE_07) and Rahkaran reconciliation (PHASE_06) are later phases.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g3, get3, K3, PERM3, send3, type Die, type DieRevision } from "../api/phase03";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { DisabledAction, JalaliDateField, Num } from "../components/Phase02";
import { DieCode14, Facts, IconKpi, Mm, Panel, TableWrap } from "../components/Phase03";
import { StatusChip } from "../components/StatusChip";
import { countText } from "../lib/p3format";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { CODE_STATUS3, DIE_STATUS, MATERIAL, NEED_TYPE, REV_STATUS } from "../lib/labels03";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { DieCodeBox } from "./DiesPage";
import { P3Head } from "./phase03Shared";

export function DieDetailPage({ dieId }: { dieId: string }) {
  const { can } = useAuth();
  if (!can(PERM3.dieRead)) {
    return (
      <div className="page p3page p3page--wide" data-testid="die-detail">
        <P3Head page="صفحه ۹ · فاز ۳" title="پرونده فنی و سوابق تیغه" />
        <ForbiddenState />
      </div>
    );
  }
  return <DieDetail dieId={dieId} />;
}

function DieDetail({ dieId }: { dieId: string }) {
  const die = useQuery({
    queryKey: [...K3.dies, "one", dieId],
    queryFn: async ({ signal }) => (await get3(`/engineering/dies/${dieId}`, g3.die, undefined, signal)).data,
  });
  return (
    <div className="page p3page p3page--wide p3page--p9" data-testid="die-detail">
      <DataView query={die} loading="در حال دریافت پرونده تیغه…" errorTitle="پرونده تیغه دریافت نشد">
        {(d) => <DieBody d={d} />}
      </DataView>
    </div>
  );
}

function DieBody({ d }: { d: Die }) {
  const { can } = useAuth();
  const [dialog, setDialog] = useState<"revision" | "fabrication" | null>(null);
  const revs = useQuery({
    queryKey: [...K3.dies, "revisions", d.die_id],
    queryFn: async ({ signal }) => (await get3(`/engineering/dies/${d.die_id}/revisions`, g3.dieRevisionPage, { page_size: 50 }, signal)).data,
  });
  const compat = useQuery({
    queryKey: [...K3.dies, "compat", d.die_id],
    queryFn: async ({ signal }) => (await get3(`/engineering/dies/${d.die_id}/compatibilities`, g3.compatPage, { page_size: 50 }, signal)).data,
  });
  const revisions = revs.data?.items ?? [];
  const current = revisions.find((r) => r.die_revision_id === d.current_revision_id) ?? null;
  const ps = d.physical_summary;
  return (
    <>
      <P3Head
        page="صفحه ۹ · فاز ۳"
        title="پرونده فنی و سوابق تیغه"
        lead={
          <>
            {d.die_name} · <DieCode14 code={d.die_code} status={d.code_status} />
          </>
        }
        actions={
          <>
            {can(PERM3.dieManage) ? (
              <button type="button" className="btn btn--outline btn--compact" onClick={() => { setDialog("revision"); }} data-testid="die-new-revision">
                <Icon name="plus" size={16} />
                نسخه فنی جدید
              </button>
            ) : (
              <DisabledAction label="نسخه فنی جدید" reason="فقط مهندسی نسخه فنی تیغه را ثبت می‌کند." icon="plus" />
            )}
            {can(PERM3.fabRequest) ? (
              <button type="button" className="btn btn--primary btn--compact" disabled={!current || current.status !== "APPROVED"} title={!current ? "تیغه نسخه تأییدشده ندارد" : undefined} onClick={() => { setDialog("fabrication"); }} data-testid="die-fabricate">
                درخواست ساخت تیغه
              </button>
            ) : (
              <DisabledAction label="درخواست ساخت تیغه" reason="درخواست ساخت را مهندسی ثبت می‌کند." primary />
            )}
          </>
        }
      />
      <ul className="p3kpis" data-fid="kpis" aria-label="خلاصه پرونده تیغه">
        <IconKpi icon="code" label="کد ۱۴رقمی تیغه" value={d.die_code ? <bdi dir="ltr" className="code14">{d.die_code}</bdi> : "بدون کد"} note={CODE_STATUS3[d.code_status]?.label ?? d.code_status} tone={d.code_status === "CONFIRMED" ? "good" : d.code_status === "RESERVED" ? "warn" : undefined} testId="kpi-die-code" />
        <IconKpi icon="product" label="کد محصول مرتبط" value={d.product_no ? <bdi dir="ltr">{d.product_no}</bdi> : "—"} note={d.product_no ? "محصول اصلی تیغه" : d.product_ref_raw || "به محصول وصل نشده"} testId="kpi-die-product" />
        <IconKpi icon="scissors" label="نوع تیغه" value={MATERIAL[d.material] ?? d.material} note="جنس تیغه" testId="kpi-die-material" />
        <IconKpi icon="clipboard" label="وضعیت پرونده" value={DIE_STATUS[d.status]?.label ?? d.status} note={current ? `Revision ${toFaDigits(current.revision_no)} · ${REV_STATUS[current.status]?.label ?? current.status}` : "بدون نسخه تأییدشده"} tone={d.status === "ACTIVE" ? "good" : undefined} testId="kpi-die-status" />
      </ul>
      <div className="p3grid p3grid--p9a">
        <Panel fid="technical-view" title="نمای فنی و فایل‌های تیغه" titleId="p9-view" testId="die-view">
          <DimensionDrawing rev={current} />
          <ul className="p3cards">
            <li className="p3card"><span>فایل DXF</span><strong>{current?.dxf_artifact_id ? <a href="#/engineering/dxf">مشاهده</a> : "—"}</strong></li>
            <li className="p3card"><span>طول</span><strong><Mm value={current?.length_mm} /></strong></li>
            <li className="p3card"><span>عرض</span><strong><Mm value={current?.width_mm} /></strong></li>
            <li className="p3card"><span>تلرانس</span><strong><Mm value={current?.tolerance_mm} /></strong></li>
            <li className="p3card"><span>Revision</span><strong>{current ? toFaDigits(current.revision_no) : "—"}</strong></li>
            <li className="p3card"><span>اثرانگشت هندسه</span><strong>{current?.geometry_fingerprint ? <bdi dir="ltr">{current.geometry_fingerprint.slice(0, 10)}</bdi> : "—"}</strong></li>
          </ul>
        </Panel>
        <Panel
          fid="identity-card"
          title="شناسنامه فنی و تطبیق کد راهکاران"
          titleId="p9-id"
          testId="die-identity"
          actions={
            <>
              <a className="btn btn--outline btn--small" href="#/engineering/dies"><Icon name="scissors" size={14} />بانک تیغه‌ها</a>
              <a className="btn btn--outline btn--small" href="#/supply/fabrication">ساخت و تأمین</a>
            </>
          }
        >
          <Facts
            rows={[
              { label: "کد ۱۴رقمی", value: <DieCode14 code={d.die_code} status={d.code_status} testId="die-identity-code" /> },
              { label: "نوع تیغه", value: MATERIAL[d.material] ?? d.material },
              { label: "شرح منبع عالیخان", value: d.description_fa || d.die_name },
              { label: "شرح رسمی راهکاران", value: d.description_original || "—" },
              { label: "محصول اصلی", value: d.product_no ? <Num value={d.product_no} /> : "—" },
              { label: "استایل", value: compat.data?.items.some((x) => x.style_id) ? "در جدول ارتباط" : "—" },
              { label: "Revision فعلی", value: current ? toFaDigits(current.revision_no) : "—" },
              { label: "فایل DXF معتبر", value: current?.dxf_artifact_id ? "دارد" : "ندارد" },
              { label: "طول و عرض", value: current ? <><Mm value={current.length_mm} /> × <Mm value={current.width_mm} /></> : "—" },
              { label: "تلرانس", value: <Mm value={current?.tolerance_mm} /> },
              { label: "مسئول تأیید فنی", value: current?.decided_by ? "engineering_approver (در ممیزی)" : "—" },
              { label: "تاریخ تأیید", value: current?.decided_at ? formatJalaliDateTime(current.decided_at) : "—" },
              { label: "کنترل استانداردسازی شرح", value: d.description_original && d.description_original !== d.die_name ? "شرح‌ها متفاوت‌اند" : "—" },
            ]}
          />
          <DieCodeBox die={d} />
        </Panel>
      </div>
      <div className="p3grid p3grid--p9b">
        <Panel
          fid="relations"
          title="ارتباط تیغه با محصولات، استایل‌ها و سریال‌ها"
          titleId="p9-rel"
          testId="die-relations"
          actions={
            <a className="btn btn--outline btn--small" href="#/engineering/packages">
              <Icon name="clipboard" size={14} />
              بسته فنی
            </a>
          }
        >
          <DataView query={compat} loading="در حال دریافت ارتباط‌ها…" errorTitle="ارتباط‌ها دریافت نشد">
            {(c) => (
              <TableWrap>
                <table className="p3table">
                  <thead>
                    <tr>
                      <th scope="col">محصول</th>
                      <th scope="col">استایل</th>
                      <th scope="col">نوع ارتباط</th>
                      <th scope="col">Revision معتبر</th>
                      <th scope="col">تأیید مهندسی</th>
                      <th scope="col">اقدام</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.product_id ? (
                      <tr>
                        <td>{d.product_no ? <Num value={d.product_no} /> : "—"}</td>
                        <td>—</td>
                        <td>محصول اصلی</td>
                        <td>{current ? toFaDigits(current.revision_no) : "—"}</td>
                        <td>{current ? <StatusChip {...toneLabel(REV_STATUS, current.status)} /> : "—"}</td>
                        <td>—</td>
                      </tr>
                    ) : null}
                    {c.items.map((x) => (
                      <CompatRow key={x.die_compatibility_id} x={x} />
                    ))}
                    {!d.product_id && c.items.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="muted">ارتباطی ثبت نشده است.</td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          <p className="field__hint">مصرف تیغه در سریال‌ها با فاز ۷ (اجرای تولید) می‌آید.</p>
        </Panel>
        <Panel fid="physical-copies" title="نسخه‌های فیزیکی و نگهداری در انبارک" titleId="p9-copies" testId="die-copies">
          <div className="p3hero">
            <span className="p3hero__icon" aria-hidden="true"><Icon name="location" size={20} /></span>
            <div>
              <p className="p3hero__name">{ps ? `${toFaDigits(ps.copies_total)} نسخه` : "نسخه فیزیکی ثبت نشده"}</p>
              <p className="field__hint">{ps ? `به‌روزرسانی ${formatJalaliDateTime(ps.as_of)}` : "پس از دریافت در انبارک (صفحه ۱۰) ثبت می‌شود."}</p>
            </div>
          </div>
          <Facts
            rows={[
              { label: "تعداد نسخه‌های فیزیکی", value: countText(ps?.copies_total ?? null) },
              { label: "محل نگهداری", value: ps?.locations.length ? ps.locations.map((l) => `${l.code} (${toFaDigits(l.copies)})`).join("، ") : "—" },
              { label: "سلامت", value: ps ? `سالم ${toFaDigits(ps.copies_available)} · قرنطینه ${toFaDigits(ps.copies_quarantined)} · تعمیر ${toFaDigits(ps.copies_under_repair)} · مفقود ${toFaDigits(ps.copies_missing)}` : "—" },
              { label: "آخرین تحویل", value: ps ? `تحویل به سریال: ${toFaDigits(ps.copies_issued)}` : "—" },
            ]}
          />
          <div className="actions p3panel__foot">
            <a className="btn btn--outline btn--compact" href="#/supply/fabrication" data-testid="die-supply-link">
              پیگیری ساخت و انبارک
            </a>
          </div>
        </Panel>
      </div>
      <DieHistory d={d} revisions={revisions} loading={revs.isPending} />
      {dialog === "revision" ? <NewDieRevision die={d} onClose={() => { setDialog(null); }} /> : null}
      {dialog === "fabrication" && current ? <NewFabrication kind="DIE" revisionId={current.die_revision_id} onClose={() => { setDialog(null); }} /> : null}
    </>
  );
}

function CompatRow({ x }: { x: { die_compatibility_id: string; product_id: string; style_id: string | null; style_revision_id: string | null; status: string; row_version: number } }) {
  const { can } = useAuth();
  const action = useAction();
  const [rejecting, setRejecting] = useState(false);
  const path = `/engineering/die-compatibilities/${x.die_compatibility_id}`;
  return (
    <tr>
      <td><code dir="ltr" className="code-id">{x.product_id.slice(0, 8)}</code></td>
      <td>{x.style_id ? <code dir="ltr" className="code-id">{x.style_id.slice(0, 8)}</code> : "—"}</td>
      <td>سازگاری</td>
      <td>{x.style_revision_id ? "نسخه مشخص" : "—"}</td>
      <td><StatusChip {...toneLabel(REV_STATUS, x.status === "PROPOSED" ? "SUBMITTED" : x.status)} /></td>
      <td>
        {x.status === "PROPOSED" && can(PERM3.dieApprove) ? (
          <>
            <button type="button" className="btn btn--primary btn--small" onClick={() => void action.run((key) => send3(`${path}/approve`, g3.compat, {}, key, x.row_version), [K3.dies])}>تأیید</button>
            <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setRejecting(true); }}>رد</button>
            <ActionError error={action.error} />
            {rejecting ? (
              <ReasonDialog title="رد سازگاری" submitLabel="رد" danger action={action} onClose={() => { setRejecting(false); }} onSubmit={async (reason) => !!(await action.run((key) => send3(`${path}/reject`, g3.compat, { reason }, key, x.row_version), [K3.dies]))} />
            ) : null}
          </>
        ) : (
          "—"
        )}
      </td>
    </tr>
  );
}

/** The approved length x width drawn to scale (a dimension diagram from stored values; no geometry is invented). */
function DimensionDrawing({ rev }: { rev: DieRevision | null }) {
  const l = Number(rev?.length_mm);
  const w = Number(rev?.width_mm);
  if (!rev || !Number.isFinite(l) || !Number.isFinite(w) || l <= 0 || w <= 0) {
    return (
      <div className="p3drawing p3drawing--empty" role="img" aria-label="ابعاد تأییدشده ثبت نشده است" data-testid="die-drawing-empty">
        <span>ابعاد تأییدشده هنوز ثبت نشده است؛ نقشه فقط از فایل واقعی می‌آید.</span>
      </div>
    );
  }
  const k = Math.max(l, w);
  return (
    <div className="p3drawing">
      <svg viewBox={`${String(-k * 0.15)} ${String(-k * 0.15)} ${String(l + k * 0.3)} ${String(w + k * 0.3)}`} role="img" aria-label={`ابعاد تأییدشده: طول ${rev.length_mm ?? ""} و عرض ${rev.width_mm ?? ""} میلی‌متر`} preserveAspectRatio="xMidYMid meet" data-testid="die-drawing">
        <rect x={0} y={0} width={l} height={w} className="p3drawing__box" vectorEffect="non-scaling-stroke" />
        <text x={l / 2} y={-k * 0.05} className="p3drawing__n" fontSize={k / 14} textAnchor="middle">{rev.length_mm} mm</text>
        <text x={-k * 0.05} y={w / 2} className="p3drawing__n" fontSize={k / 14} textAnchor="middle" transform={`rotate(-90 ${String(-k * 0.05)} ${String(w / 2)})`}>{rev.width_mm} mm</text>
      </svg>
      <p className="p3drawing__cap">ابعاد Revision {toFaDigits(rev.revision_no)} به مقیاس</p>
    </div>
  );
}

function DieHistory({ d, revisions, loading }: { d: Die; revisions: DieRevision[]; loading: boolean }) {
  const [tab, setTab] = useState<"history" | "revisions" | "approvals">("revisions");
  const events = revisions
    .flatMap((r) => [
      { at: r.created_at, text: `Revision ${toFaDigits(r.revision_no)} ساخته شد${r.change_reason ? ` · ${r.change_reason}` : ""}` },
      ...(r.submitted_at ? [{ at: r.submitted_at, text: `Revision ${toFaDigits(r.revision_no)} برای تأیید ارسال شد` }] : []),
      ...(r.decided_at ? [{ at: r.decided_at, text: `Revision ${toFaDigits(r.revision_no)}: ${REV_STATUS[r.status]?.label ?? r.status}` }] : []),
    ])
    .concat([{ at: d.created_at, text: "پرونده تیغه ساخته شد" }])
    .sort((a, b) => b.at.localeCompare(a.at));
  return (
    <section className="panel p3panel" aria-labelledby="p9-hist" data-fid="history" data-testid="die-history">
      <div className="p3panel__head">
        <h2 id="p9-hist">Revision، سوابق تصمیم و رخدادها</h2>
        <div className="p3seg" role="tablist" aria-label="نمای سوابق">
          {(
            [
              ["history", "تاریخچه"],
              ["revisions", "نسخه‌های فنی"],
              ["approvals", "تأییدها و مغایرت‌ها"],
            ] as const
          ).map(([id, label]) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id} className="p3seg__item" onClick={() => { setTab(id); }} data-testid={`die-hist-${id}`}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {loading ? <p className="field__hint">در حال دریافت…</p> : null}
      {tab === "history" ? (
        <ul className="p3timeline">
          {events.map((e, i) => (
            <li key={`${e.at}-${String(i)}`} className="p3timeline__item">
              <span className="p3timeline__dot" aria-hidden="true" />
              <span>{e.text}</span>
              <time className="p3timeline__at" dateTime={e.at}>{formatJalaliDateTime(e.at)}</time>
            </li>
          ))}
        </ul>
      ) : tab === "revisions" ? (
        <ul className="p3timeline">
          {revisions.length === 0 ? <li className="muted">نسخه فنی ثبت نشده است.</li> : null}
          {revisions.map((r) => (
            <RevisionRow key={r.die_revision_id} r={r} />
          ))}
        </ul>
      ) : (
        <ul className="p3timeline">
          {revisions.filter((r) => r.decided_at).length === 0 ? <li className="muted">هنوز تصمیمی ثبت نشده است.</li> : null}
          {revisions
            .filter((r) => r.decided_at)
            .map((r) => (
              <li key={r.die_revision_id} className="p3timeline__item">
                <span className="p3timeline__dot" aria-hidden="true" />
                <span>Revision {toFaDigits(r.revision_no)}: {REV_STATUS[r.status]?.label ?? r.status}{r.decision_reason ? ` · ${r.decision_reason}` : ""}</span>
                <time className="p3timeline__at" dateTime={r.decided_at ?? ""}>{r.decided_at ? formatJalaliDateTime(r.decided_at) : ""}</time>
              </li>
            ))}
        </ul>
      )}
    </section>
  );
}

function RevisionRow({ r }: { r: DieRevision }) {
  const { can, me } = useAuth();
  const action = useAction();
  const [rejecting, setRejecting] = useState(false);
  const base = `/engineering/die-revisions/${r.die_revision_id}`;
  const inv = [K3.dies];
  return (
    <li className="p3timeline__item" data-testid="die-revision">
      <span className="p3timeline__dot" aria-hidden="true" />
      <span>
        Revision {toFaDigits(r.revision_no)} · <Mm value={r.length_mm} /> × <Mm value={r.width_mm} />
      </span>
      <StatusChip {...toneLabel(REV_STATUS, r.status)} testId="die-revision-status" />
      {r.status === "DRAFT" && can(PERM3.dieManage) ? (
        <button type="button" className="btn btn--outline btn--small" onClick={() => void action.run((key) => send3(`${base}/submit`, g3.dieRevision, {}, key, r.row_version), inv)} data-testid="die-revision-submit">
          ارسال برای تأیید
        </button>
      ) : null}
      {r.status === "SUBMITTED" && can(PERM3.dieApprove) && r.submitted_by !== me?.user.user_id ? (
        <>
          <button type="button" className="btn btn--primary btn--small" onClick={() => void action.run((key) => send3(`${base}/approve`, g3.dieRevision, {}, key, r.row_version), inv)} data-testid="die-revision-approve">
            تأیید
          </button>
          <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setRejecting(true); }}>
            رد
          </button>
        </>
      ) : null}
      <ActionError error={action.error} />
      {rejecting ? <ReasonDialog title="رد نسخه فنی" submitLabel="رد" danger action={action} onClose={() => { setRejecting(false); }} onSubmit={async (reason) => !!(await action.run((key) => send3(`${base}/reject`, g3.dieRevision, { reason }, key, r.row_version), inv))} /> : null}
    </li>
  );
}

const DIM = /^[0-9]{1,9}(\.[0-9]{1,3})?$/;

function NewDieRevision({ die, onClose }: { die: Die; onClose: () => void }) {
  const action = useAction();
  const [length, setLength] = useState("");
  const [width, setWidth] = useState("");
  const [tol, setTol] = useState("");
  const [artifact, setArtifact] = useState("");
  const [reason, setReason] = useState("");
  const arts = useQuery({
    queryKey: [...K3.dxf, "artifacts", "DIE"],
    queryFn: async ({ signal }) => (await get3("/engineering/dxf-artifacts", g3.artifactPage, { purpose: "DIE", status: "CURRENT_APPROVED", page_size: 50 }, signal)).data,
  });
  const bad = [length, width, tol].some((v) => v !== "" && !DIM.test(v));
  return (
    <Dialog title="نسخه فنی جدید تیغه" onClose={onClose} testId="die-revision-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = {
            ...(reason.trim() ? { change_reason: reason.trim() } : {}),
            ...(artifact ? { dxf_artifact_id: artifact } : {}),
            ...(length ? { length_mm: length } : {}),
            ...(width ? { width_mm: width } : {}),
            ...(tol ? { tolerance_mm: tol } : {}),
          };
          void action.run((key) => send3(`/engineering/dies/${die.die_id}/revisions`, g3.dieRevision, body, key), [K3.dies]).then((r) => {
            if (r) onClose();
          });
        }}
      >
        <Field label="فایل DXF تأییدشده (تیغه)">
          {(id) => (
            <select id={id} className="input" value={artifact} onChange={(e) => { setArtifact(e.target.value); }} data-testid="rev-artifact">
              <option value="">— بدون فایل (پیش‌نویس) —</option>
              {(arts.data?.items ?? []).map((a) => (
                <option key={a.dxf_artifact_id} value={a.dxf_artifact_id}>{a.original_name}</option>
              ))}
            </select>
          )}
        </Field>
        <div className="formgrid">
          <Field label="طول (mm)">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={length} onChange={(e) => { setLength(e.target.value.trim()); }} data-testid="rev-length" />}</Field>
          <Field label="عرض (mm)">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={width} onChange={(e) => { setWidth(e.target.value.trim()); }} data-testid="rev-width" />}</Field>
          <Field label="تلرانس (mm)">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={tol} onChange={(e) => { setTol(e.target.value.trim()); }} data-testid="rev-tol" />}</Field>
        </div>
        {bad ? <p className="field__error" role="alert">عدد اعشاری با حداکثر سه رقم اعشار (مثلاً 120.5).</p> : null}
        <Field label="دلیل تغییر">{(id) => <textarea id={id} className="input" rows={2} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={bad || action.pending} data-testid="rev-submit">{action.pending ? "در حال ثبت…" : "ثبت پیش‌نویس"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

/** «درخواست ساخت»: an engineering need for a tool of an APPROVED revision (stage 1 of the six fabrication stages). */
export function NewFabrication({ kind, revisionId, onClose }: { kind: "DIE" | "CLICHE" | "JIG" | "SKIVING"; revisionId: string; onClose: () => void }) {
  const action = useAction();
  const [need, setNeed] = useState("NEW");
  const [qty, setQty] = useState("1");
  const [due, setDue] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const n = Number(qty);
  const valid = Number.isInteger(n) && n >= 1 && n <= 999;
  return (
    <Dialog title="درخواست ساخت ابزار" onClose={onClose} testId="fab-new-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { tool_kind: kind, revision_id: revisionId, need_type: need, quantity: n, ...(due ? { needed_by: due } : {}), ...(note.trim() ? { similar_check_note: note.trim() } : {}) };
          void action.run((key) => send3("/engineering/tool-fabrication-requests", g3.fabSummary, body, key), [K3.fab, K3.dies, K3.cliches]).then((r) => {
            if (r) {
              onClose();
              navigate(`/supply/fabrication/${r.data.fabrication_request_id}`);
            }
          });
        }}
      >
        <div className="formgrid formgrid--2">
          <Field label="نوع درخواست">
            {(id) => (
              <select id={id} className="input" value={need} onChange={(e) => { setNeed(e.target.value); }} data-testid="fab-need">
                {Object.entries(NEED_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            )}
          </Field>
          <Field label="تعداد">{(id) => <input id={id} className="input" dir="ltr" inputMode="numeric" value={qty} onChange={(e) => { setQty(e.target.value.trim()); }} data-testid="fab-qty" />}</Field>
        </div>
        <JalaliDateField label="نیاز تا تاریخ" value={due} onChange={setDue} testId="fab-due" />
        <Field label="بررسی تیغه مشابه (یادداشت)">{(id) => <textarea id={id} className="input" rows={2} maxLength={2000} value={note} onChange={(e) => { setNote(e.target.value); }} />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!valid || action.pending} data-testid="fab-new-submit">{action.pending ? "در حال ثبت…" : "ثبت درخواست"}</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

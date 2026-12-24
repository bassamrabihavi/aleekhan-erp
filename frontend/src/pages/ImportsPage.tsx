// Page 43 «مرکز ورود فایل‌های راهکاران» (MOCK_UI_BINDING §11 / PHASE_06_DISCOVERY §9.5): Rahkaran stock workbooks go
// raw file → staging → validation → snapshot, never into an operational posting (Rahkaran read only). Import profiles
// (header mapping + unit declarations) are proposed by the data integration officer and approved by another person
// with MFA; a batch is created from a CLEAN xlsx document revision of the documents page with its expected sha256
// (the same file twice returns the first batch). Accounting a snapshot (DEC-016 (c) APPROVED: the warehouse manager,
// not the uploader, after the totals check, with MFA) is a real call; the raw cells with their formula text (DEC-101
// (a) APPROVED: integration.raw_cell.read only - data-integration officer, warehouse manager, owner; formulas are
// never evaluated) are an offset page of the server. The notes come from the one gating table (api/phase06 GATED6).
// Re-validating a batch is PLANNED.
// The «سیاست ورود» of the mockup is shown as the only policy that exists (staging, read only). No price / tax.
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { docGuards, read, type DocumentItem } from "../api/phase01";
import { g6, get6, GATED6, K6, PERM6, PLANNED6, send6, type ImportBatch, type ImportProfile, type Page, type SourceSnapshot } from "../api/phase06";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { DisabledAction, Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { BATCH_STATUS, countOf, PROFILE_STATUS, REVISION_STATUS, ROW_STATUS, SNAPSHOT_STATUS, TARGET_FIELD } from "../lib/labels06";
import { PICK_PAGE } from "../lib/p3pickers";
import { navigate } from "../lib/router";
import { useAction } from "../lib/useAction";
import { useAllPages, usePaging, type Paged } from "../lib/queries06";
import { Section } from "./phase05Shared";
import { FreshnessBanner, GateNote, P6Pager, P6Tabs } from "./phase06Shared";

const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const WIZARD = ["انتخاب پروفایل", "خواندن خام", "تطبیق هدر", "اعتبارسنجی", "Reconciliation", "تأیید ورود"];
const RECENT = 20;
const FLOW = ["راهکاران", "Raw Excel", "Staging", "Validation", "Reconciliation", "Operational Read Model"];

export function ImportsPage({ batchId }: { batchId: string | null }) {
  const { can } = useAuth();
  if (!can(PERM6.importRead)) {
    return (
      <div className="page" data-testid="page-imports">
        <PageHead page="داده و یکپارچگی · صفحه ۴۳" title="مرکز ورود فایل‌های راهکاران" />
        <p className="state" role="status" data-testid="imports-denied">دسترسی به ورود اطلاعات راهکاران برای نقش شما تعریف نشده است.</p>
      </div>
    );
  }
  return (
    <div className="page p5page p5fit p6fit p6fit--p43" data-testid="page-imports">
      <ImportsWorkspace batchId={batchId} />
    </div>
  );
}

function ImportsWorkspace({ batchId }: { batchId: string | null }) {
  const { can, me } = useAuth();
  const [profileId, setProfileId] = useState<string>("");
  const [dialog, setDialog] = useState<"profile" | "revision" | null>(null);
  // REV-0651: the profile list / KPI reads every page; the batch table is cursor-paged; the batch KPIs read the
  // newest page only and say so («۲۰ دسته اخیر»)
  const profiles = useAllPages([...K6.imports, "profiles"], "/integration/import-profiles", g6.profilePage);
  const batchPaging = usePaging("batches");
  const batches = useQuery({
    queryKey: [...K6.imports, "batches", batchPaging.cursor],
    queryFn: async ({ signal }) => (await get6("/integration/import-batches", g6.batchPage, { cursor: batchPaging.cursor, page_size: 20 }, signal)).data,
  });
  const recent = useQuery({
    queryKey: [...K6.imports, "batches", "recent"],
    queryFn: async ({ signal }) => (await get6("/integration/import-batches", g6.batchPage, { page_size: RECENT }, signal)).data,
  });
  const list = profiles.data?.items ?? [];
  const pid = profileId || list.find((p) => p.status === "ACTIVE")?.import_profile_id || list[0]?.import_profile_id || "";
  const profile = useQuery({
    queryKey: [...K6.imports, "profile", pid],
    enabled: !!pid,
    queryFn: ({ signal }) => get6(`/integration/import-profiles/${pid}`, g6.profile, undefined, signal),
  });
  const p: ImportProfile | null = profile.data?.data ?? null;
  const revs = p?.revisions ?? [];
  const current = revs.find((r) => r.import_profile_revision_id === p?.current_revision_id) ?? null;
  const proposed = revs.find((r) => r.status === "PROPOSED") ?? null;
  const shown = proposed ?? current;
  const latest = recent.data?.items[0] ?? null;
  const selBatch = batchId ?? latest?.import_batch_id ?? null;
  const errors = (recent.data?.items ?? []).reduce((s, b) => s + b.error_row_count, 0);
  const action = useAction();
  const mayUpload = can(PERM6.importUpload);
  const mayApprove = can(PERM6.profileApprove);
  const maker = !!proposed && proposed.proposed_by === me?.user.user_id;
  return (
    <>
      <PageHead
        page="داده و یکپارچگی · صفحه ۴۳"
        title="مرکز ورود فایل‌های راهکاران"
        lead="فایل راهکاران فقط خوانده می‌شود؛ هیچ سندی در راهکاران تغییر نمی‌کند."
        actions={
          <>
            <PageInfoButtons
              help={<p>فایل ابتدا در صفحه اسناد بارگذاری و پویش می‌شود. با پروفایل تأییدشده (نگاشت هدر و واحد) خوانده و در Staging اعتبارسنجی می‌شود؛ Snapshot حاصل فقط وقتی موجودی رسمی جاری می‌شود که مدیر انبار (نه بارگذار) پس از کنترل جمع‌ها آن را ثبت کند (DEC-016 مصوب). همان فایل دوباره، همان دسته قبلی را برمی‌گرداند.</p>}
              owner="داده و یکپارچگی · کارشناس یکپارچگی داده"
              sources={[
                { label: "فایل", detail: "نسخه پاک (CLEAN) xlsx از صفحه اسناد با Hash" },
                { label: "پروفایل ورود", detail: "نگاشت هدر و اعلام واحد، با تأیید نفر دوم (MFA)" },
                { label: "خروجی", detail: "دسته ورود، ردیف‌های Staging، یافته‌ها و Snapshot راهکاران" },
              ]}
            />
            {mayUpload ? (
              <button type="submit" form="import-form" className="btn btn--primary btn--compact" data-testid="import-start">شروع واردسازی</button>
            ) : (
              <DisabledAction primary label="شروع واردسازی" reason="ورود فایل نقش کارشناس یکپارچگی داده می‌خواهد." testId="import-start-disabled" />
            )}
          </>
        }
      />
      <P6Tabs current="imports" />
      <ul className="kpis" data-fid="kpis" aria-label="شاخص‌های ورود">
        <Kpi label="پروفایل‌های ورود" value={countOf(profiles.data?.items.length, profiles.isPending)} note={`${toFaDigits(list.filter((x) => x.status === "ACTIVE").length)} فعال`} testId="kpi-profiles" />
        <Kpi label="آخرین فایل بررسی‌شده" value={latest ? formatJalaliDateTime(latest.received_at) : countOf(null, recent.isPending)} note={latest ? latest.original_name : "دسته‌ای ثبت نشده است"} testId="kpi-last-file" />
        <Kpi label="ردیف Staging" value={latest ? toFaDigits(latest.row_count) : countOf(null, recent.isPending)} note="آخرین دسته" testId="kpi-staging" />
        <Kpi label="مورد خطای نمونه" value={countOf(recent.isSuccess ? errors : null, recent.isPending)} note={`ردیف خطادار در ${toFaDigits(RECENT)} دسته اخیر`} tone={errors > 0 ? "critical" : undefined} testId="kpi-errors" />
      </ul>
      <div className="grid-main grid-main--p51">
        <Section fid="wizard" title="جادوگر ورود Excel به Staging" titleId="p43-wizard" testId="import-wizard">
          <ol className="steps5" aria-label="مراحل ورود">
            {WIZARD.map((s, i) => <li key={s} className={i < 4 ? "step5 step5--on" : "step5 step5--later"} data-fid-item>{s}</li>)}
          </ol>
          <ImportForm profiles={list} profileId={pid} onProfile={setProfileId} currentRevision={p?.current_revision_id ?? null} />
          <p className="ruleline ruleline--tight">فایل خام با Hash، نام شیت و آدرس سلول نگهداری می‌شود؛ ستون‌های حساس هرگز ذخیره نمی‌شوند.</p>
        </Section>
        <Section
          fid="mapping"
          title="نگاشت هدرهای راهکاران"
          titleId="p43-mapping"
          testId="import-mapping"
          extra={
            can(PERM6.profileManage) ? (
              <span className="actions6">
                <button type="button" className="btn btn--outline btn--small" onClick={() => { setDialog("profile"); }} data-testid="profile-new">پروفایل جدید</button>
                {p ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setDialog("revision"); }} data-testid="revision-new">پیشنهاد نگاشت</button> : null}
              </span>
            ) : null
          }
        >
          {p ? (
            <p className="field__hint" data-testid="profile-line">
              <bdi dir="ltr">{p.code}</bdi> · {p.name_fa} · <StatusChip {...toneLabel(PROFILE_STATUS, p.status)} />
              {shown ? <> · نسخه {toFaDigits(shown.revision_no)} <StatusChip {...toneLabel(REVISION_STATUS, shown.status)} testId="revision-status" /></> : " · نگاشت تأییدشده‌ای ندارد"}
            </p>
          ) : null}
          <DataView query={profiles} loading="در حال دریافت پروفایل‌ها…" errorTitle="پروفایل‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "پروفایل ورودی تعریف نشده است." }}>
            {() => (
              <TableWrap>
                <table className="table table--plain" data-testid="mapping-table">
                  <thead><tr><th scope="col">هدر نمونه فایل</th><th scope="col">فیلد مقصد</th><th scope="col">وضعیت</th></tr></thead>
                  <tbody>
                    {(shown?.header_mappings ?? []).map((m) => (
                      <tr key={m.source_header} data-testid="mapping-row">
                        <td>{m.source_header}</td>
                        <td>{TARGET_FIELD[m.target_field] ?? m.target_field}</td>
                        <td>{m.target_field.startsWith("IGNORED") ? <StatusChip tone="neutral" label="ذخیره نمی‌شود" /> : <StatusChip {...toneLabel(REVISION_STATUS, shown?.status ?? "")} />}</td>
                      </tr>
                    ))}
                    {!shown ? <tr><td colSpan={3} className="table__empty">برای این پروفایل نگاشتی پیشنهاد نشده است.</td></tr> : null}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </DataView>
          {proposed ? (
            <div className="actions6">
              {mayApprove && !maker ? (
                <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send6(`/integration/import-profile-revisions/${proposed.import_profile_revision_id}/approve`, g6.revision, {}, key, proposed.row_version), [K6.imports])} data-testid="revision-approve">تأیید نگاشت (MFA)</button>
              ) : (
                <DisabledAction label="تأیید نگاشت" reason={maker ? "پیشنهاددهنده نمی‌تواند نگاشت خود را تأیید کند (چهارچشمی)." : "تأیید نگاشت نقش مدیر انبار مواد یا مالک می‌خواهد."} testId="revision-approve-disabled" />
              )}
            </div>
          ) : null}
          <ActionError error={action.error} />
        </Section>
      </div>
      <div className="grid-half">
        <Section fid="load-control" title="کنترل بارگذاری و تکرار" titleId="p43-control" testId="import-control">
          <ul className="bullets bullets--tight">
            <li className="bullet"><strong>تکرار سند</strong><p>همان فایل (همان Hash) همان دسته قبلی را برمی‌گرداند.</p></li>
            <li className="bullet"><strong>اعتبار وضعیت</strong><p>دسته ردشده حفظ می‌شود ولی اثر عملیاتی ندارد.</p></li>
            <li className="bullet"><strong>به‌روز بودن</strong><p>زمان و تازگی Snapshot روی صفحه‌های موجودی آشکار است.</p></li>
          </ul>
        </Section>
        <Section fid="data-flow" title="منبع حقیقت و گردش داده" titleId="p43-flow" testId="import-flow">
          <ol className="steps5" aria-label="گردش داده">
            {FLOW.map((s) => <li key={s} className="step5 step5--on" data-fid-item>{s}</li>)}
          </ol>
          <p className="alert6" role="note">سند رسمی راهکاران اینجا تغییر نمی‌کند؛ مغایرت به صفحه ۴۴ ارجاع می‌شود.</p>
        </Section>
      </div>
      <Batches batches={batches} selected={selBatch} paging={batchPaging} />
      {selBatch ? <BatchDetail id={selBatch} /> : null}
      <Snapshots />
      {dialog === "profile" ? <NewProfileDialog onClose={() => { setDialog(null); }} onDone={(id) => { setDialog(null); setProfileId(id); }} /> : null}
      {dialog === "revision" && p ? <NewRevisionDialog profile={p} base={current ?? proposed} onClose={() => { setDialog(null); }} /> : null}
    </>
  );
}

function ImportForm({ profiles, profileId, onProfile, currentRevision }: { profiles: ImportProfile[]; profileId: string; onProfile: (id: string) => void; currentRevision: string | null }) {
  const { can } = useAuth();
  const action = useAction();
  const [docId, setDocId] = useState("");
  const [revId, setRevId] = useState("");
  const [asOf, setAsOf] = useState("");
  const sha = useRef(new Map<string, string>());
  const ok = can(PERM6.importUpload) && !!currentRevision && !!revId && !!asOf;
  return (
    <form
      id="import-form"
      className="formgrid"
      onSubmit={(e) => {
        e.preventDefault();
        if (!ok || !currentRevision) return;
        const body = { import_profile_revision_id: currentRevision, document_revision_id: revId, expected_sha256: sha.current.get(revId) ?? "", source_as_of: new Date(asOf).toISOString() };
        void action.run((key) => send6("/integration/import-batches", g6.batch, body, key), [K6.imports, K6.snapshots]).then((r) => { if (r) navigate(`/integration/imports/${r.data.import_batch_id}`); });
      }}
    >
      <Field label="پروفایل ورود">
        {(id) => (
          <select id={id} className="input" value={profileId} onChange={(e) => { onProfile(e.target.value); }} data-testid="import-profile">
            {profiles.length === 0 ? <option value="">— پروفایلی نیست —</option> : null}
            {profiles.map((x) => <option key={x.import_profile_id} value={x.import_profile_id}>{x.name_fa} ({toneLabel(PROFILE_STATUS, x.status).label})</option>)}
          </select>
        )}
      </Field>
      <SearchPicker
        label="منبع فایل"
        testId="import-doc"
        value={docId}
        onChange={(v) => { setDocId(v); setRevId(""); }}
        queryKey={[...K6.imports, "docs"]}
        emptyLabel="— سند از صفحه اسناد —"
        searchable={false}
        disabled={!can(PERM6.importUpload)}
        fetchPage={async (_q, cursor, signal) => {
          const page = (await read("/documents", docGuards.docPage, { cursor, page_size: PICK_PAGE }, signal)).data;
          return { options: page.items.map((d: DocumentItem) => ({ id: d.document_id, label: d.title_fa })), next: page.page.next_cursor };
        }}
      />
      <SearchPicker
        key={docId}
        label="نسخه فایل"
        testId="import-doc-rev"
        value={revId}
        onChange={setRevId}
        disabled={!docId}
        queryKey={[...K6.imports, "doc-revs", docId]}
        emptyLabel="— نسخه xlsx پاک —"
        searchable={false}
        fetchPage={async (_q, cursor, signal) => {
          const page = (await read(`/documents/${docId}/revisions`, docGuards.revPage, { cursor, page_size: PICK_PAGE }, signal)).data;
          for (const r of page.items) sha.current.set(r.revision_id, r.sha256);
          return {
            options: page.items.map((r) => ({ id: r.revision_id, label: `${toFaDigits(r.revision_no)} · ${r.original_name}${r.scan_status !== "CLEAN" ? " (پویش نشده)" : r.media_type !== XLSX ? " (xlsx نیست)" : ""}`, disabled: r.scan_status !== "CLEAN" || r.media_type !== XLSX })),
            next: page.page.next_cursor,
          };
        }}
      />
      <Field label="تاریخ Snapshot منبع">
        {(id) => <input id={id} className="input" type="datetime-local" dir="ltr" value={asOf} onChange={(e) => { setAsOf(e.target.value); }} data-testid="import-asof" />}
      </Field>
      <Field label="سیاست ورود">
        {(id) => (
          <select id={id} className="input" value="STAGING" disabled data-testid="import-policy">
            <option value="STAGING">فقط خواندن و ارسال به Staging</option>
          </select>
        )}
      </Field>
      <div className="form__actions">
        <button type="submit" className="btn btn--primary btn--compact" disabled={!ok || action.pending} data-testid="import-submit">خواندن فایل و ورود به Staging</button>
      </div>
      {!currentRevision ? <p className="field__hint" data-testid="import-no-profile">پروفایل انتخاب‌شده نگاشت تأییدشده ندارد؛ ورود فایل ممکن نیست.</p> : null}
      <ActionError error={action.error} />
    </form>
  );
}

function Batches({ batches, selected, paging }: { batches: UseQueryResult<Page<ImportBatch>>; selected: string | null; paging: Paged }) {
  return (
    <Section title="دسته‌های ورود" titleId="p43-batches" testId="import-batches">
      <DataView query={batches} loading="در حال دریافت دسته‌ها…" errorTitle="دسته‌های ورود دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "هنوز فایلی وارد نشده است." }}>
        {(d) => (
          <TableWrap>
            <table className="table table--plain" data-testid="batches-table">
              <thead><tr><th scope="col">فایل</th><th scope="col">دریافت</th><th scope="col">تاریخ منبع</th><th scope="col">ردیف / خطا</th><th scope="col">وضعیت</th></tr></thead>
              <tbody>
                {d.items.map((b) => (
                  <tr key={b.import_batch_id} data-testid="batch-row" aria-selected={b.import_batch_id === selected}>
                    <td><button type="button" className="linkbtn" onClick={() => { navigate(`/integration/imports/${b.import_batch_id}`); }} data-testid="batch-open">{b.original_name}</button><small className="cell-sub" dir="ltr">{b.file_sha256.slice(0, 12)}…</small></td>
                    <td>{formatJalaliDateTime(b.received_at)}</td>
                    <td>{b.source_as_of ? formatJalaliDateTime(b.source_as_of) : "نامشخص"}</td>
                    <td>{toFaDigits(b.row_count)} / {toFaDigits(b.error_row_count)}</td>
                    <td><StatusChip {...toneLabel(BATCH_STATUS, b.status)} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </DataView>
      <P6Pager paging={paging} next={batches.data?.page.next_cursor} />
    </Section>
  );
}

function BatchDetail({ id }: { id: string }) {
  const { can } = useAuth();
  const action = useAction();
  const [reject, setReject] = useState(false);
  const [raw, setRaw] = useState(false);
  const one = useQuery({ queryKey: [...K6.imports, "batch", id], queryFn: ({ signal }) => get6(`/integration/import-batches/${id}`, g6.batch, undefined, signal) });
  const findings = useQuery({ queryKey: [...K6.imports, "findings", id], queryFn: async ({ signal }) => (await get6(`/integration/import-batches/${id}/findings`, g6.findings, undefined, signal)).data });
  const rowPaging = usePaging(id);
  const rows = useQuery({ queryKey: [...K6.imports, "rows", id, rowPaging.cursor], queryFn: async ({ signal }) => (await get6(`/integration/import-batches/${id}/staging-rows`, g6.stagingPage, { cursor: rowPaging.cursor, page_size: 20 }, signal)).data });
  const [rawOffset, setRawOffset] = useState(0);
  const cells = useQuery({ queryKey: [...K6.imports, "raw", id, rawOffset], enabled: raw, retry: false, queryFn: async ({ signal }) => (await get6(`/integration/import-batches/${id}/raw-cells`, g6.rawCells, { limit: 20, offset: rawOffset }, signal)).data });
  const b = one.data?.data ?? null;
  const version = one.data?.version ?? b?.row_version ?? null;
  return (
    <Section title={b ? `دسته ${b.original_name}` : "دسته ورود"} titleId="p43-batch" testId="batch-detail">
      <DataView query={one} loading="در حال دریافت دسته…" errorTitle="دسته دریافت نشد">
        {() => (
          <>
            <p className="field__hint" data-testid="batch-status">{b ? <StatusChip {...toneLabel(BATCH_STATUS, b.status)} /> : null} · Hash <bdi dir="ltr">{b?.file_sha256.slice(0, 16)}</bdi></p>
            <h3 className="panel__sub">یافته‌های اعتبارسنجی</h3>
            <DataView query={findings} loading="…" errorTitle="یافته‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "یافته‌ای ثبت نشده است." }}>
              {(d) => (
                <ul className="plain-list" data-testid="batch-findings">
                  {d.items.map((f) => <li key={f.kind}><StatusChip tone={f.severity === "ERROR" ? "danger" : f.severity === "WARNING" ? "warning" : "info"} label={f.severity} /> {f.kind} · {toFaDigits(f.row_count)} ردیف · <bdi dir="ltr">{f.cell_refs.slice(0, 5).join(", ")}{f.cell_refs_truncated ? " …" : ""}</bdi></li>)}
                </ul>
              )}
            </DataView>
            <h3 className="panel__sub">ردیف‌های Staging</h3>
            <DataView query={rows} loading="…" errorTitle="ردیف‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "ردیفی در Staging نیست." }}>
              {(d) => (
                <TableWrap>
                  <table className="table table--plain" data-testid="staging-table">
                    <thead><tr><th scope="col">ردیف</th><th scope="col">سلول</th><th scope="col">کد کالا</th><th scope="col">مانده</th><th scope="col">واحد</th><th scope="col">وضعیت</th></tr></thead>
                    <tbody>
                      {d.items.map((r) => (
                        <tr key={r.row_no} data-testid="staging-row">
                          <td>{toFaDigits(r.row_no)}</td>
                          <td><bdi dir="ltr">{r.source_cell_ref}</bdi></td>
                          <td><bdi dir="ltr">{r.mapped.item_code ?? "—"}</bdi></td>
                          <td>{r.mapped.closing_qty ? toFaDigits(r.mapped.closing_qty) : "—"}</td>
                          <td>{r.uom ?? r.mapped.uom_label ?? "—"}</td>
                          <td><StatusChip {...toneLabel(ROW_STATUS, r.status)} />{r.error_codes.length > 0 ? <small className="cell-sub">{r.error_codes.join("، ")}</small> : null}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableWrap>
              )}
            </DataView>
            <P6Pager paging={rowPaging} next={rows.data?.page.next_cursor} label="ردیف‌های Staging" />
            <div className="actions6">
              {can(PERM6.rawCellRead) ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setRaw(true); }} data-testid="raw-cells">سلول‌های خام (فرمول)</button> : null}
              <DisabledAction label="اعتبارسنجی دوباره" reason={PLANNED6.validateImportBatch ?? ""} testId="batch-validate-planned" />
              {can(PERM6.importUpload) && b && !["REJECTED", "SUPERSEDED"].includes(b.status) ? <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { action.reset(); setReject(true); }} data-testid="batch-reject">رد دسته</button> : null}
            </div>
            {raw ? (
              <div data-testid="raw-cells-state">
                <GateNote decisions={GATED6.listRawCells ?? []} testId="raw-gate-note" />
                <DataView query={cells} loading="در حال دریافت سلول‌ها…" errorTitle="سلول‌های خام دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "سلولی برای این دسته ذخیره نشده است." }}>
                  {(d) => (
                    <>
                      <TableWrap>
                        <table className="table table--plain" data-testid="raw-cells-table">
                          <thead><tr><th scope="col">برگه</th><th scope="col">سلول</th><th scope="col">نوع</th><th scope="col">مقدار خام</th><th scope="col">متن فرمول</th><th scope="col">مقدار ذخیره‌شده</th></tr></thead>
                          <tbody>
                            {d.items.map((c, i) => (
                              <tr key={`${String(c.sheet_name)}-${String(c.cell_ref)}-${String(i)}`} data-testid="raw-cell-row">
                                <td><bdi dir="ltr">{c.sheet_name ?? "—"}</bdi></td>
                                <td><bdi dir="ltr">{c.cell_ref ?? "—"}</bdi></td>
                                <td>{c.cell_type ?? "—"}</td>
                                <td><bdi dir="ltr">{c.raw_value ?? "—"}</bdi></td>
                                <td>{c.formula_text ? <code dir="ltr">{c.formula_text}</code> : "—"}</td>
                                <td><bdi dir="ltr">{c.cached_value ?? "—"}</bdi></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </TableWrap>
                      <p className="field__hint">فرمول‌ها هرگز اجرا نمی‌شوند؛ مقدار ذخیره‌شده همان مقداری است که اکسل نگه داشته بود (DEC-101 مصوب).</p>
                      <div className="actions6">
                        {d.offset > 0 ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setRawOffset(Math.max(0, d.offset - d.limit)); }} data-testid="raw-prev">قبلی</button> : null}
                        {d.next_offset !== null ? <button type="button" className="btn btn--outline btn--small" onClick={() => { setRawOffset(d.next_offset ?? 0); }} data-testid="raw-next">بعدی</button> : null}
                      </div>
                    </>
                  )}
                </DataView>
              </div>
            ) : null}
            <ActionError error={action.error} />
          </>
        )}
      </DataView>
      {reject ? <ReasonDialog title="رد دسته ورود" submitLabel="رد دسته" danger action={action} testId="batch-reject-dialog" onClose={() => { setReject(false); }} onSubmit={async (reason) => !!(await action.run((key) => send6(`/integration/import-batches/${id}/reject`, g6.batch, { reason }, key, version), [K6.imports]))} /> : null}
    </Section>
  );
}

function Snapshots() {
  const { can } = useAuth();
  const action = useAction();
  const [rejecting, setRejecting] = useState<SourceSnapshot | null>(null);
  const snapPaging = usePaging("snapshots");
  const q = useQuery({
    queryKey: [...K6.snapshots, "list", snapPaging.cursor],
    enabled: can(PERM6.snapshotRead),
    queryFn: async ({ signal }) => (await get6("/warehouse/source-snapshots", g6.snapshotPage, { cursor: snapPaging.cursor, page_size: 20 }, signal)).data,
  });
  if (!can(PERM6.snapshotRead)) return null;
  const mayAccount = can(PERM6.snapshotAccount);
  return (
    <Section title="Snapshotهای راهکاران" titleId="p43-snapshots" testId="snapshots-panel">
      <DataView query={q} loading="در حال دریافت Snapshotها…" errorTitle="Snapshotها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "Snapshotی ثبت نشده است." }}>
        {(d) => (
          <>
            <FreshnessBanner banner={d.banner} />
            <TableWrap>
              <table className="table table--plain" data-testid="snapshots-table">
                <thead><tr><th scope="col">تاریخ منبع</th><th scope="col">ردیف / تطبیق‌نشده</th><th scope="col">وضعیت</th><th scope="col">عملیات</th></tr></thead>
                <tbody>
                  {d.items.map((s) => (
                    <tr key={s.source_snapshot_id} data-testid="snapshot-row">
                      <td>{s.as_of ? formatJalaliDateTime(s.as_of) : "نامشخص"}{s.flags.includes("SAME_AS_OF") ? <small className="cell-sub">هم‌تاریخ (SAME_AS_OF)</small> : null}</td>
                      <td>{toFaDigits(s.line_count)} / {toFaDigits(s.unmatched_line_count)}</td>
                      <td><StatusChip {...toneLabel(SNAPSHOT_STATUS, s.status)} /></td>
                      <td>
                        {s.status === "STAGED" && mayAccount ? (
                          <span className="actions6">
                            <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send6(`/warehouse/source-snapshots/${s.source_snapshot_id}/account`, g6.snapshot, undefined, key, s.row_version), [K6.snapshots])} data-testid="snapshot-account">ثبت به‌عنوان جاری</button>
                            <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { action.reset(); setRejecting(s); }} data-testid="snapshot-reject">رد</button>
                          </span>
                        ) : <span className="muted">—</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </>
        )}
      </DataView>
      <P6Pager paging={snapPaging} next={q.data?.page.next_cursor} />
      <GateNote decisions={GATED6.accountSourceSnapshot ?? []} testId="snapshot-gate-note" />
      <ActionError error={action.error} />
      {rejecting ? <ReasonDialog title="رد Snapshot" submitLabel="رد" danger action={action} testId="snapshot-reject-dialog" onClose={() => { setRejecting(null); }} onSubmit={async (reason) => !!(await action.run((key) => send6(`/warehouse/source-snapshots/${rejecting.source_snapshot_id}/reject`, g6.snapshot, { reason }, key, rejecting.row_version), [K6.snapshots]))} /> : null}
    </Section>
  );
}

function NewProfileDialog({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const action = useAction();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const valid = /^[a-z][a-z0-9_]{2,63}$/.test(code) && name.trim().length >= 2;
  return (
    <Dialog title="پروفایل ورود جدید" onClose={onClose} testId="profile-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send6("/integration/import-profiles", g6.profile, { code, name_fa: name.trim(), target: "RAHKARAN_STOCK_SNAPSHOT" }, key), [K6.imports]).then((r) => { if (r) onDone(r.data.import_profile_id); }); }}>
        <Field label="کد (حروف کوچک لاتین)">{(id) => <input id={id} className="input" dir="ltr" value={code} onChange={(e) => { setCode(e.target.value); }} data-testid="profile-code" />}</Field>
        <Field label="نام فارسی">{(id) => <input id={id} className="input" value={name} onChange={(e) => { setName(e.target.value); }} data-testid="profile-name" />}</Field>
        <p className="field__hint">مقصد: Snapshot موجودی راهکاران (تنها مقصد این فاز).</p>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!valid || action.pending} data-testid="profile-create">ایجاد</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

type MapRow = { source_header: string; target_field: string };
function NewRevisionDialog({ profile, base, onClose }: { profile: ImportProfile; base: { sheet_name: string; header_row: number; header_mappings: MapRow[]; unit_declarations: { source_label: string; uom: string }[] } | null; onClose: () => void }) {
  const action = useAction();
  const [sheet, setSheet] = useState(base?.sheet_name ?? "");
  const [row, setRow] = useState(String(base?.header_row ?? 1));
  const [maps, setMaps] = useState(base ? base.header_mappings.map((m) => `${m.source_header} = ${m.target_field}`).join("\n") : "");
  const [units, setUnits] = useState(base ? base.unit_declarations.map((u) => `${u.source_label} = ${u.uom}`).join("\n") : "");
  const [reason, setReason] = useState("");
  const pairs = (t: string) => t.split("\n").map((l) => l.split("=").map((x) => x.trim())).filter((p) => p.length === 2 && p[0] && p[1]) as [string, string][];
  const hm = pairs(maps).map(([a, b]) => ({ source_header: a, target_field: b }));
  const ud = pairs(units).map(([a, b]) => ({ source_label: a, uom: b.toUpperCase() }));
  const valid = sheet.trim() && /^\d+$/.test(row) && hm.length > 0 && reason.trim().length >= 3;
  return (
    <Dialog title={`پیشنهاد نگاشت برای ${profile.name_fa}`} onClose={onClose} testId="revision-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send6(`/integration/import-profiles/${profile.import_profile_id}/revisions`, g6.revision, { sheet_name: sheet.trim(), header_row: Number(row), header_mappings: hm, unit_declarations: ud, change_reason: reason.trim() }, key), [K6.imports]).then((r) => { if (r) onClose(); }); }}>
        <Field label="نام شیت">{(id) => <input id={id} className="input" dir="ltr" value={sheet} onChange={(e) => { setSheet(e.target.value); }} data-testid="revision-sheet" />}</Field>
        <Field label="ردیف هدر">{(id) => <input id={id} className="input" inputMode="numeric" value={row} onChange={(e) => { setRow(e.target.value); }} />}</Field>
        <Field label="نگاشت هدر (هر خط: هدر فایل = فیلد مقصد)">{(id) => <textarea id={id} className="input" rows={6} value={maps} onChange={(e) => { setMaps(e.target.value); }} data-testid="revision-maps" />}</Field>
        <p className="field__hint">فیلدهای مقصد: {Object.keys(TARGET_FIELD).join("، ")}</p>
        <Field label="اعلام واحد (هر خط: برچسب واحد = کد واحد)">{(id) => <textarea id={id} className="input" rows={3} value={units} onChange={(e) => { setUnits(e.target.value); }} data-testid="revision-units" />}</Field>
        <Field label="دلیل تغییر">{(id) => <input id={id} className="input" value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="revision-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!valid || action.pending} data-testid="revision-submit">ارسال برای تأیید</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

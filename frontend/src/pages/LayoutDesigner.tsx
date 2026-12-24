// Page 42, designer and preview of the form layouts (11.5, DEC-136): five forms only. A DRAFT is edited here field by
// field (place, order, access, mandatory) and saved as a whole; the preview is computed by the server from the saved
// revision with trial values and saves nothing. A layout can only narrow what the module and the security class allow.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { g11, K11, PERM11, send11, type FieldChoice, type FormLayout, type LayoutField, type LayoutPreview, type LayoutRevision } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { JalaliDateField } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { tehranDayStartIso, tehranIsoDate } from "../lib/labels05";
import { FIELD_ACCESS, FIELD_TYPE, FORM_SCOPE, HOME_ZONE, REASON11, REVISION11, ZONE } from "../lib/labels11";
import { added, inZone, moved, replaced, startingFields, without } from "../lib/layoutDraft";
import { useFieldChoices, useLayoutRevisions, useLayouts, useOlderLayoutRevisions } from "../lib/queries11";
import { expressionText, isComplete } from "../lib/ruleExpression";
import { useAction } from "../lib/useAction";
import { DefineFieldDialog } from "./DynamicFields";
import { LayoutHistory } from "./LayoutHistory";
import { Section } from "./phase05Shared";
import { Action11, CutHint, NOT_IN_FORMS } from "./phase11Shared";
import { ExpressionEditor, ReasonField, Submit } from "./RuleEditor";

const NO_LAYOUT_RIGHT = "دیدن چیدمان فرم‌ها مجوز platform.config.layout.read می‌خواهد. تقسیم این مجوزها منتظر تصمیم کارفرما (DEC-134) است.";
const labelOf = (choices: ReadonlyMap<string, FieldChoice> | undefined, key: string) => choices?.get(key)?.label_fa ?? key;

/** `children` (the control table of the mockup) stands between the two panels and the history. */
export function LayoutWorkspace({ children }: { children: ReactNode }) {
  const { can } = useAuth();
  const layouts = useLayouts();
  const [scope, setScope] = useState("order");
  const [zone, setZone] = useState(HOME_ZONE.order ?? "");
  const [picked, setPicked] = useState<string | null>(null);
  const [edit, setEdit] = useState<{ id: string; version: number; fields: LayoutField[] } | null>(null);
  const [dialog, setDialog] = useState<"create" | "draft" | "save" | "add" | "define" | { settings: LayoutField } | null>(null);
  const layout = layouts.data?.items.find((x) => x.entity_scope === scope) ?? null;
  const revisions = useLayoutRevisions(layout?.layout_id ?? null);
  const choices = useFieldChoices(layout?.layout_id ?? null);
  const save = useAction();
  const older = useOlderLayoutRevisions(layout?.layout_id ?? null, revisions.data);
  const rows = [...(revisions.data?.items ?? []), ...older.rows];
  const rev = rows.find((r) => r.revision_id === picked) ?? rows[0] ?? null;
  const dirty = edit !== null && rev?.status === "DRAFT" && edit.id === rev.revision_id;
  const fields = dirty ? edit.fields : (rev?.fields ?? []);
  const zones = [...new Set([...Object.keys(ZONE), ...fields.map((f) => f.zone_key)])];
  const locked = !can(PERM11.layoutRead)
    ? NO_LAYOUT_RIGHT
    : !can(PERM11.layoutDraft)
      ? `مجوز ${PERM11.layoutDraft} را ندارید (DEC-134).`
      : !layout
        ? "برای این فرم هنوز چیدمانی ساخته نشده است."
        : !rev
          ? "نخست پیش‌نویس بسازید."
          : rev.status !== "DRAFT"
            ? `نسخه ${toFaDigits(rev.revision_no)} دیگر پیش‌نویس نیست و تغییر نمی‌کند؛ «پیش‌نویس تازه» بسازید.`
            : null;
  const change = (next: LayoutField[]) => { if (rev) setEdit({ id: rev.revision_id, version: dirty ? edit.version : rev.row_version, fields: next }); };
  const close = () => { setDialog(null); };
  const known = choices.data;

  return (
    <>
      <div className="grid-main">
        <Section
          fid="designer"
          title="طراح فیلد و Zone نمایشی"
          titleId="p42-designer"
          testId="layout-designer"
          extra={
            <span className="rowactions11">
              {rev ? <span className="toolbar11__hint">نسخه {toFaDigits(rev.revision_no)} <StatusChip {...toneLabel(REVISION11, rev.status)} testId="layout-status" /></span> : null}
              {layout ? (
                <Action11 label="پیش‌نویس تازه" perm={PERM11.layoutDraft} blocked={dirty ? "نخست تغییرهای ذخیره‌نشده را ذخیره یا رها کنید." : choices.isSuccess && revisions.isSuccess ? null : "فیلدهای فرم هنوز دریافت نشده است."} onClick={() => { setDialog("draft"); }} testId="layout-draft-new" />
              ) : (
                <Action11 label="ساخت چیدمان این فرم" perm={PERM11.layoutDraft} blocked={layouts.isSuccess ? null : "فهرست چیدمان‌ها هنوز دریافت نشده است."} onClick={() => { setDialog("create"); }} testId="layout-create" />
              )}
            </span>
          }
        >
          <div className="formgrid">
            <Field label="محل نمایش">
              {(id) => (
                <select id={id} className="input" value={zone} onChange={(e) => { setZone(e.target.value); }} data-testid="layout-zone">
                  {zones.map((z) => <option key={z} value={z}>{ZONE[z] ?? z}</option>)}
                </select>
              )}
            </Field>
            <Field label="موجودیت هدف">
              {(id) => (
                <select id={id} className="input" value={scope} disabled={dirty} title={dirty ? "تغییر ذخیره‌نشده دارید." : undefined} onChange={(e) => { setScope(e.target.value); setZone(HOME_ZONE[e.target.value] ?? ""); setPicked(null); setEdit(null); }} data-testid="layout-scope">
                  {Object.entries(FORM_SCOPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              )}
            </Field>
          </div>
          <h3 className="panel__sub">فیلدهای «{ZONE[zone] ?? zone}» — ترتیب نمایش از راست به چپ</h3>
          {!can(PERM11.layoutRead) ? (
            <p className="gatenote" data-testid="layout-forbidden">{NO_LAYOUT_RIGHT}</p>
          ) : (
            <DataView query={layouts} loading="در حال دریافت چیدمان‌ها…" errorTitle="چیدمان فرم‌ها دریافت نشد">
              {() =>
                !layout ? (
                  <p className="field__hint" data-testid="layout-none">برای فرم «{FORM_SCOPE[scope]}» چیدمانی ساخته نشده است.</p>
                ) : (
                  <DataView query={revisions} loading="در حال دریافت نسخه‌ها…" errorTitle="نسخه‌های چیدمان دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "این چیدمان هنوز نسخه‌ای ندارد." }}>
                    {() => <FieldList fields={fields} zone={zone} choices={known} locked={locked} onChange={change} onSettings={(f) => { setDialog({ settings: f }); }} />}
                  </DataView>
                )
              }
            </DataView>
          )}
          {choices.isError ? <p className="notice notice--warning" role="status">نام فیلدها دریافت نشد؛ کلید فنی نشان داده می‌شود.</p> : null}
          {dirty ? (
            <div className="notice notice--warning" data-testid="layout-unsaved">
              تغییرهای این پیش‌نویس هنوز ذخیره نشده است.{" "}
              <button type="button" className="btn btn--primary btn--small" onClick={() => { save.reset(); setDialog("save"); }} data-testid="layout-save">ذخیره پیش‌نویس</button>{" "}
              <button type="button" className="btn btn--outline btn--small" onClick={() => { setEdit(null); }} data-testid="layout-discard">رها کردن تغییرها</button>
            </div>
          ) : null}
          <div className="addrow11">
            <span className="toolbar11__hint">تغییر برچسب فارسی کلید ثابت (System Key) فیلد را تغییر نمی‌دهد.</span>
            <Action11 label="+ افزودن فیلد آزمایشی" perm={PERM11.layoutDraft} blocked={locked ?? (known ? null : "فیلدهای فرم هنوز دریافت نشده است.")} tone="primary" onClick={() => { setDialog("add"); }} testId="layout-add-field" />
          </div>
        </Section>
        <PreviewPanel layout={layout} rev={rev} dirty={dirty} zone={zone} choices={known} />
      </div>
      {dialog === "create" ? <CreateLayoutDialog scope={scope} onClose={close} /> : null}
      {dialog === "draft" && layout && known ? (
        <DraftDialog layout={layout} base={rev?.fields ?? startingFields([...known.values()], HOME_ZONE[scope] ?? zone)} from={rev} onClose={close} onDone={() => { setPicked(null); setEdit(null); close(); }} />
      ) : null}
      {dialog === "save" && rev && dirty ? (
        <SaveDialog rev={rev} version={edit.version} fields={fields} onClose={close} onDone={() => { setEdit(null); close(); }} />
      ) : null}
      {dialog === "add" && known ? (
        <AddFieldDialog choices={[...known.values()].filter((c) => !fields.some((f) => f.field_key === c.field_key))} zone={zone} onDefine={() => { setDialog("define"); }} onClose={close} onAdd={(c) => { change(added(fields, c, zone)); close(); }} />
      ) : null}
      {dialog === "define" ? <DefineFieldDialog scope={scope} onClose={close} /> : null}
      {dialog !== null && typeof dialog === "object" ? (
        <SettingsDialog
          entry={dialog.settings}
          fields={fields}
          zones={zones}
          choices={known}
          onClose={close}
          onSave={(f) => { change(replaced(fields, f)); close(); }}
          onRemove={() => { change(without(fields, dialog.settings.field_key)); close(); }}
        />
      ) : null}
      {children}
      <LayoutHistory key={layout?.layout_id ?? "none"} layout={layout} scope={scope} query={revisions} rows={rows} older={older} rev={rev} choices={known} dirty={dirty} onPick={(id) => { setPicked(id); }} />
    </>
  );
}

const needText = (f: LayoutField) => (f.required ? "اجباری" : f.required_if ? "اجباری به شرط" : "اختیاری");

function FieldList({ fields, zone, choices, locked, onChange, onSettings }: { fields: LayoutField[]; zone: string; choices: ReadonlyMap<string, FieldChoice> | undefined; locked: string | null; onChange: (f: LayoutField[]) => void; onSettings: (f: LayoutField) => void }) {
  const rows = inZone(fields, zone);
  const box = useRef<HTMLUListElement>(null);
  const [last, setLast] = useState<{ key: string; step: -1 | 1; text: string } | null>(null);
  // a moved row is another place in the page: the keyboard stays on the same button of the same field
  useEffect(() => {
    if (!last) return;
    const buttons = [...(box.current?.querySelectorAll<HTMLButtonElement>(`[data-field="${last.key}"]`) ?? [])];
    (buttons.find((b) => b.dataset.step === String(last.step) && !b.disabled) ?? buttons.find((b) => !b.disabled))?.focus();
  }, [last]);
  if (rows.length === 0) return <p className="field__hint" data-testid="zone-empty">در این محل فیلدی نیست.</p>;
  const move = (f: LayoutField, step: -1 | 1, at: number) => {
    onChange(moved(fields, f.field_key, step));
    setLast({ key: f.field_key, step, text: `«${labelOf(choices, f.field_key)}» در جای ${toFaDigits(at + step + 1)} قرار گرفت.` });
  };
  return (
    <>
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrollable list must be reachable by keyboard */}
      <ul className="bullets fields11" ref={box} tabIndex={0} aria-label="فیلدهای این محل" data-testid="layout-fields">
        {rows.map((f, i) => {
          const name = labelOf(choices, f.field_key);
          const type = choices?.get(f.field_key);
          const arrow = (step: -1 | 1, off: boolean, word: string, sign: string) => (
            <button type="button" className="btn btn--outline btn--small" disabled={off || locked !== null} title={locked ?? undefined} aria-label={`${word} ${name}`} data-field={f.field_key} data-step={step} onClick={() => { move(f, step, i); }} data-testid={`field-${step === -1 ? "up" : "down"}-${f.field_key}`}>{sign}</button>
          );
          return (
            <li key={f.field_key} className="bullet" data-testid={`layout-field-${f.field_key}`}>
              <div>
                <strong>{toFaDigits(i + 1)}. {name}</strong>
                <p>کلید ثابت: <code dir="ltr">{f.field_key}</code> · {type ? FIELD_TYPE[type.datatype] : "نوع نامعلوم"} · {needText(f)} · {FIELD_ACCESS[f.access]}{type || !choices ? "" : " · منتشر نیست"}</p>
              </div>
              <span className="rowactions11">
                <button type="button" className="btn btn--outline btn--small" disabled={locked !== null} title={locked ?? undefined} aria-label={`تنظیم ${name}`} onClick={() => { onSettings(f); }} data-testid={`field-settings-${f.field_key}`}>تنظیم</button>
                {arrow(-1, i === 0, "بالا بردن", "↑")}
                {arrow(1, i === rows.length - 1, "پایین بردن", "↓")}
              </span>
            </li>
          );
        })}
      </ul>
      <CutHint what="فیلد" />
      <p className="sr-only" role="status" data-testid="move-status">{last?.text ?? ""}</p>
      {locked ? <p className="field__hint" data-testid="layout-locked">{locked}</p> : null}
    </>
  );
}

// ------------------------------------------------------------------------------------------------- preview
const STEPS = ["Draft", "Preview", "Test", "Approve", "Publish"] as const;
const STEP_FA = ["پیش‌نویس", "پیش‌نمایش", "کنترل قواعد", "تأیید نفر دوم", "انتشار"] as const;
const REACHED: Readonly<Record<string, number>> = { DRAFT: 1, IN_REVIEW: 3, APPROVED: 4, PUBLISHED: 5, SUPERSEDED: 5, REJECTED: 3 };

function PreviewPanel({ layout, rev, dirty, zone, choices }: { layout: FormLayout | null; rev: LayoutRevision | null; dirty: boolean; zone: string; choices: ReadonlyMap<string, FieldChoice> | undefined }) {
  const submit = useAction();
  const [typed, setTyped] = useState<{ of: string; values: Record<string, string> }>({ of: "", values: {} });
  const [asked, setAsked] = useState<{ of: string; values: Record<string, string> }>({ of: "", values: {} });
  const id = rev?.revision_id ?? "";
  const mine = typed.of === id ? typed.values : {};
  const sent = asked.of === id ? asked.values : {};
  const preview = useQuery({
    queryKey: [...K11.config, "preview", id, rev?.row_version, sent],
    enabled: rev !== null && layout !== null,
    queryFn: async (): Promise<LayoutPreview> =>
      (await send11(`/admin/form-layouts/${layout?.layout_id ?? ""}/revisions/${id}/preview`, g11.preview, { values: Object.entries(sent).map(([field_key, value]) => ({ field_key, value })) }, "")).data,
  });
  const ok = preview.data?.problems.length === 0;
  const reached = rev ? Math.max(REACHED[rev.status] ?? 0, rev.status === "DRAFT" && ok ? 3 : 0) : 0;
  const shown = preview.data ? inZone(preview.data.fields, zone) : [];
  const nothing = !layout ? "چیدمانی برای این فرم نیست." : !rev ? "نسخه‌ای برای پیش‌نمایش نیست." : dirty ? "پیش‌نمایش از نسخه ذخیره‌شده ساخته می‌شود؛ نخست ذخیره کنید." : null;
  return (
    <Section fid="preview" title="پیش‌نمایش فرم و قواعد انتشار" titleId="p42-preview" testId="layout-preview">
      <h3 className="panel__sub">پیش‌نمایش Zone: {ZONE[zone] ?? zone}</h3>
      {rev && layout ? (
        <DataView query={preview} loading="در حال ساخت پیش‌نمایش…" errorTitle="پیش‌نمایش ساخته نشد">
          {(p) => (
            <>
              <div className="preview11" role="group" aria-label="پیش‌نمایش فرم؛ چیزی ذخیره نمی‌شود" data-testid="preview-form">
                {shown.map((f) => (
                  <TrialField key={f.field_key} entry={f} choice={choices?.get(f.field_key)} value={mine[f.field_key] ?? ""} onChange={(v) => { setTyped({ of: id, values: v === "" ? Object.fromEntries(Object.entries(mine).filter(([k]) => k !== f.field_key)) : { ...mine, [f.field_key]: v } }); }} />
                ))}
                {shown.length === 0 ? <p className="field__hint">با مجوزهای شما فیلدی در این محل نمایش داده نمی‌شود؛ پیش‌نمایش با مجوزهای خود شما ساخته می‌شود.</p> : null}
              </div>
              <CutHint what="فیلد" />
              {p.problems.length > 0 ? (
                <details className="problems11" data-testid="layout-problems" open>
                  <summary>{toFaDigits(p.problems.length)} مورد مانع ارسال است</summary>
                  <ul className="notice__list">
                    {p.problems.map((x) => <li key={`${x.field_key ?? ""}:${x.code}`}>{x.field_key ? `${labelOf(choices, x.field_key)}: ` : ""}{REASON11[x.code] ?? x.code}</li>)}
                  </ul>
                </details>
              ) : null}
            </>
          )}
        </DataView>
      ) : (
        <p className="field__hint">{nothing}</p>
      )}
      <p className="ruleline ruleline--warning ruleline--tight">هیچ فرمی هنوز فیلد اجباری چیدمان را نمی‌خواهد. وقتی بخواهد، فقط برای رکوردهای پس از تاریخ شروع آن است (DEC-136).</p>
      <ol className="steps5" aria-label="مسیر نسخه" data-testid="layout-steps">
        {STEPS.map((x, i) => (
          <li key={x} className={i < reached ? "step5 step5--on" : "step5"} data-fid-item title={STEP_FA[i]} aria-current={rev && i === Math.min(reached, 5) - 1 ? "step" : undefined}>
            <span lang="en">{x}</span><span className="sr-only"> ({STEP_FA[i]}{i < reached ? "، انجام شد" : ""})</span>
          </li>
        ))}
      </ol>
      <div className="actions11">
        <Action11 label="پیش‌نمایش نسخه" perm={PERM11.layoutRead} blocked={nothing ?? (preview.isFetching ? "در حال ساخت پیش‌نمایش…" : null)} onClick={() => { if (JSON.stringify(sent) === JSON.stringify(mine)) void preview.refetch(); else setAsked({ of: id, values: mine }); }} testId="preview-run" />
        <Action11
          label="درخواست انتشار نسخه"
          perm={PERM11.layoutDraft}
          blocked={nothing ?? (rev?.status !== "DRAFT" ? "فقط پیش‌نویس ارسال می‌شود." : submit.pending ? "در حال ارسال…" : null)}
          tone="primary"
          onClick={() => {
            if (rev && layout) void submit.run((key) => send11(`/admin/form-layouts/${layout.layout_id}/revisions/${rev.revision_id}/submit-review`, g11.layoutRevision, {}, key, rev.row_version), [K11.config]);
          }}
          testId="layout-submit"
        />
      </div>
      <ActionError error={submit.error} />
    </Section>
  );
}

/** A trial input; the values go to the server for the preview only. */
function TrialField({ entry, choice, value, onChange }: { entry: LayoutPreview["fields"][number]; choice: FieldChoice | undefined; value: string; onChange: (v: string) => void }) {
  const label = `${choice?.label_fa ?? entry.field_key}${entry.required_now ? " *" : ""}`;
  const off = entry.access === "READ_ONLY";
  const list = choice?.datatype === "BOOLEAN" ? [["true", "بله"], ["false", "خیر"]] : choice?.datatype === "ENUM" ? (choice.allowed_values ?? []).map((x) => [x, x]) : null;
  if (choice?.datatype === "DATE" && !off) return <JalaliDateField label={label} value={value || null} onChange={(v) => { onChange(v ?? ""); }} hint=" " testId={`trial-${entry.field_key}`} />;
  return (
    <Field label={label}>
      {(id) =>
        list ? (
          <select id={id} className="input" value={value} disabled={off} onChange={(e) => { onChange(e.target.value); }} data-testid={`trial-${entry.field_key}`}>
            <option value="">انتخاب کنید…</option>
            {list.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        ) : (
          <input id={id} className="input" value={value} disabled={off} placeholder={off ? "فقط خواندنی" : "مقدار آزمایشی"} onChange={(e) => { onChange(e.target.value); }} data-testid={`trial-${entry.field_key}`} />
        )
      }
    </Field>
  );
}

// ------------------------------------------------------------------------------------------------- dialogs
function CreateLayoutDialog({ scope, onClose }: { scope: string; onClose: () => void }) {
  const action = useAction();
  return (
    <ReasonDialog
      title={`ساخت چیدمان فرم ${FORM_SCOPE[scope] ?? scope}`}
      description={`برای هر فرم یک چیدمان ساخته می‌شود. ${NOT_IN_FORMS}`}
      submitLabel="ساخت چیدمان"
      action={action}
      onClose={onClose}
      onSubmit={async (reason) => (await action.run((key) => send11("/admin/form-layouts", g11.layout, { entity_scope: scope, label_fa: `فرم ${FORM_SCOPE[scope] ?? scope}`, reason }, key), [K11.config])) !== undefined}
      testId="layout-create-dialog"
    />
  );
}

function DraftDialog({ layout, base, from, onClose, onDone }: { layout: FormLayout; base: LayoutField[]; from: LayoutRevision | null; onClose: () => void; onDone: () => void }) {
  const action = useAction();
  const [day, setDay] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  async function create(): Promise<void> {
    if (day === null) return;
    const body = { fields: base, effective_from: tehranDayStartIso(day), reason: reason.trim() };
    if (await action.run((key) => send11(`/admin/form-layouts/${layout.layout_id}/revisions`, g11.layoutRevision, body, key), [K11.config])) onDone();
  }
  return (
    <Dialog title="پیش‌نویس تازه چیدمان" onClose={onClose} testId="layout-draft-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void create(); }}>
        <p className="lead">{from ? `با ${toFaDigits(base.length)} فیلد نسخه ${toFaDigits(from.revision_no)} شروع می‌شود.` : `با ${toFaDigits(base.length)} فیلد فعلی ماژول شروع می‌شود.`}</p>
        <JalaliDateField label="تاریخ اثر" value={day} onChange={setDay} required testId="layout-date" hint="از ابتدای همان روز به وقت تهران؛ باید در آینده باشد" />
        <ReasonField value={reason} onChange={setReason} />
        <ActionError error={action.error} />
        <Submit label="ساخت پیش‌نویس" pending={action.pending} disabled={day === null || reason.trim() === ""} onClose={onClose} testId="layout-draft-submit" />
      </form>
    </Dialog>
  );
}

function SaveDialog({ rev, version, fields, onClose, onDone }: { rev: LayoutRevision; version: number; fields: LayoutField[]; onClose: () => void; onDone: () => void }) {
  const action = useAction();
  const old = tehranIsoDate(Date.parse(rev.effective_from));
  const [day, setDay] = useState<string | null>(old);
  const [reason, setReason] = useState("");
  async function save(): Promise<void> {
    if (day === null) return;
    // the version of the moment the edit began: if somebody else saved since, the server refuses and nothing is lost
    const body = { fields, reason: reason.trim(), ...(day === old ? {} : { effective_from: tehranDayStartIso(day) }) };
    if (await action.run((key) => send11(`/admin/form-layouts/${rev.layout_id}/revisions/${rev.revision_id}`, g11.layoutRevision, body, key, version, "PATCH"), [K11.config])) onDone();
  }
  return (
    <Dialog title={`ذخیره پیش‌نویس نسخه ${toFaDigits(rev.revision_no)}`} onClose={onClose} testId="layout-save-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <JalaliDateField label="تاریخ اثر" value={day} onChange={setDay} required testId="layout-save-date" hint="از ابتدای همان روز به وقت تهران؛ باید در آینده باشد" />
        <ReasonField value={reason} onChange={setReason} />
        <ActionError error={action.error} />
        <Submit label="ذخیره" pending={action.pending} disabled={day === null || reason.trim() === ""} onClose={onClose} testId="layout-save-submit" />
      </form>
    </Dialog>
  );
}

function AddFieldDialog({ choices, zone, onAdd, onDefine, onClose }: { choices: FieldChoice[]; zone: string; onAdd: (c: FieldChoice) => void; onDefine: () => void; onClose: () => void }) {
  const [key, setKey] = useState("");
  const chosen = choices.find((c) => c.field_key === key);
  return (
    <Dialog title={`افزودن فیلد به «${ZONE[zone] ?? zone}»`} onClose={onClose} testId="layout-add-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (chosen) onAdd(chosen); }}>
        <Field label="فیلد" hint="فیلدهای ماژول و فیلدهای پویای منتشرشده این فرم که هنوز در چیدمان نیستند.">
          {(id, h) => (
            <select id={id} aria-describedby={h} className="input" value={key} onChange={(e) => { setKey(e.target.value); }} data-testid="layout-add-key">
              <option value="">{choices.length === 0 ? "فیلد دیگری نیست" : "— انتخاب —"}</option>
              {choices.map((c) => <option key={c.field_key} value={c.field_key}>{c.label_fa} · {FIELD_TYPE[c.datatype]}{c.source === "MODULE" ? " · ماژول" : ""}</option>)}
            </select>
          )}
        </Field>
        <button type="button" className="linkbtn" onClick={onDefine} data-testid="layout-define-field">فیلد در فهرست نیست؟ تعریف فیلد تازه (پیش از استفاده باید نفر دوم منتشرش کند)</button>
        <Submit label="افزودن به پیش‌نویس" pending={false} disabled={!chosen} onClose={onClose} testId="layout-add-submit" />
      </form>
    </Dialog>
  );
}

const CONDITION_KIND: Readonly<Record<string, "TEXT" | "INTEGER" | "DECIMAL" | "BOOLEAN" | "DATE" | "ENUM">> = { STRING: "TEXT", REFERENCE: "TEXT", INTEGER: "INTEGER", DECIMAL: "DECIMAL", BOOLEAN: "BOOLEAN", DATE: "DATE", ENUM: "ENUM" };

function SettingsDialog({ entry, fields, zones, choices, onSave, onRemove, onClose }: { entry: LayoutField; fields: LayoutField[]; zones: string[]; choices: ReadonlyMap<string, FieldChoice> | undefined; onSave: (f: LayoutField) => void; onRemove: () => void; onClose: () => void }) {
  const [f, setF] = useState(entry);
  const choice = choices?.get(entry.field_key);
  const inputs = fields.filter((x) => x.field_key !== entry.field_key).map((x) => ({ key: x.field_key, value_type: CONDITION_KIND[choices?.get(x.field_key)?.datatype ?? "STRING"] ?? "TEXT", uom: null }));
  const need = f.required ? "always" : f.required_if ? "if" : "never";
  const complete = f.required_if === null || isComplete(f.required_if, inputs.map((x) => x.key));
  const names = new Map([...(choices ?? [])].map(([k, c]) => [k, c.label_fa]));
  return (
    <Dialog title={`تنظیم «${choice?.label_fa ?? entry.field_key}»`} onClose={onClose} testId="field-settings-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); onSave(f); }}>
        {choice?.mandatory ? <p className="notice notice--info">ماژول این فیلد را لازم دارد؛ باید در چیدمان و قابل ویرایش بماند.</p> : null}
        {choice && !choice.editable ? <p className="notice notice--info">ماژول این فیلد را در فرم قابل ویرایش نمی‌کند؛ فقط خواندنی یا مخفی می‌شود.</p> : null}
        <div className="formgrid">
          <Field label="محل نمایش">
            {(id) => (
              <select id={id} className="input" value={f.zone_key} onChange={(e) => { setF({ ...f, zone_key: e.target.value }); }} data-testid="settings-zone">
                {zones.map((z) => <option key={z} value={z}>{ZONE[z] ?? z}</option>)}
              </select>
            )}
          </Field>
          <Field label="دسترسی">
            {(id) => (
              <select id={id} className="input" value={f.access} onChange={(e) => { setF({ ...f, access: e.target.value as LayoutField["access"] }); }} data-testid="settings-access">
                {Object.entries(FIELD_ACCESS).map(([k, v]) => <option key={k} value={k} disabled={k === "EDITABLE" && choice?.editable === false}>{v}</option>)}
              </select>
            )}
          </Field>
          <Field label="اجباری بودن" hint="فقط برای رکوردهایی که پس از تاریخ اثر ساخته شوند">
            {(id, h) => (
              <select id={id} aria-describedby={h} className="input" value={need} onChange={(e) => { setF({ ...f, required: e.target.value === "always", required_if: e.target.value === "if" ? { op: "EQ", args: [{ op: "VARIABLE", variable: "" }, { op: "LITERAL", literal: "" }] } : null }); }} data-testid="settings-need">
                <option value="never">اختیاری</option>
                <option value="always">همیشه اجباری</option>
                <option value="if">اجباری به شرط</option>
              </select>
            )}
          </Field>
        </div>
        {f.required_if ? (
          <>
            <ExpressionEditor value={f.required_if} onChange={(e) => { setF({ ...f, required_if: e }); }} inputs={inputs} names={names} path="0" label="شرط" />
            <p className="ruleline ruleline--tight">شرط: <bdi dir="ltr">{expressionText(f.required_if)}</bdi></p>
          </>
        ) : null}
        <button type="button" className="linkbtn" onClick={onRemove} disabled={choice?.mandatory === true} title={choice?.mandatory ? "ماژول این فیلد را لازم دارد." : undefined} data-testid="settings-remove">برداشتن از چیدمان</button>
        <Submit label="اعمال در پیش‌نویس" pending={false} disabled={!complete} onClose={onClose} testId="settings-submit" />
      </form>
    </Dialog>
  );
}

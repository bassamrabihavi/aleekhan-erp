// Material master, aliases and units (PHASE_04 / 04.5; MOCK_UI_BINDING §9.5 - no catalogue page, shared layout; the
// material parts of pages 5 / 6 and 15). The master is READ-ONLY here (imported from Rahkaran; codes are text in
// their own namespace, never guessed, C-127). Aliases (raw text -> material) and unit conversions are PROPOSED by a
// steward / engineer and approved by another person with fresh MFA (SoD). A match is a suggestion list only - nothing
// is linked automatically (C-144). Conversions across unit groups only per material, never automatic (C-108).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { g4, get4, K4, PERM4, read4, send4, type MaterialAlias, type MaterialItem, type UomConversion } from "../api/phase04";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { DataView, ForbiddenState } from "../components/DataView";
import { Dialog } from "../components/Dialog";
import { Field, ReasonDialog } from "../components/Form";
import { Icon } from "../components/Icon";
import { Panel, TableWrap } from "../components/Phase03";
import { SearchPicker } from "../components/SearchPicker";
import { StatusChip } from "../components/StatusChip";
import { formatJalaliDateTime } from "../lib/format";
import { toneLabel } from "../lib/labels";
import { ALIAS_STATUS, CONVERSION_STATUS, MATCH_BASIS, MATERIAL_STATUS, UNIT_GROUP } from "../lib/labels04";
import { PICK_PAGE } from "../lib/p3pickers";
import { useCursor } from "../lib/queries";
import { useUoms } from "../lib/queries04";
import { useAction } from "../lib/useAction";
import { useDebounced } from "../lib/useDebounced";
import { P3Head } from "./phase03Shared";
import { P4Tabs, Qty, Sid } from "./phase04Shared";
import { Pager } from "./SecurityPage";

export function MaterialsPage() {
  const { can } = useAuth();
  if (!can(PERM4.materialRead)) {
    return (
      <div className="page p3page" data-testid="materials-page">
        <P3Head page="مواد · فاز ۴" title="فهرست مواد، نام مترادف و واحد" />
        <ForbiddenState />
      </div>
    );
  }
  return (
    <div className="page p3page p4page" data-testid="materials-page">
      <P3Head
        page="مواد · فاز ۴"
        title="فهرست مواد، نام مترادف و واحد"
        lead="فهرست مواد از راهکاران (فقط‌خواندنی)؛ نام مترادف و تبدیل واحد پیشنهاد و با نفر دوم تأیید می‌شود."
      />
      <P4Tabs active="materials" />
      <Materials />
      <div className="p3grid p4split">
        <Aliases />
        <Units />
      </div>
      <MatchTester />
    </div>
  );
}

// -------------------------------------------------------------------------------------------- master
function Materials() {
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const q = useDebounced(term.trim());
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K4.materials, "list", q, status, cursor.cursor],
    queryFn: async ({ signal }) => (await get4("/materials/items", g4.materialPage, { q: q || undefined, status: status || undefined, cursor: cursor.cursor, page_size: 50 }, signal)).data,
  });
  return (
    <Panel title="فهرست مواد (راهکاران، فقط‌خواندنی)" titleId="mat-title" fid="materials" testId="mat-panel">
      <div className="p3filterbar">
        <Field label="کد یا نام">{(id) => <input id={id} className="input" value={term} onChange={(e) => { setTerm(e.target.value); cursor.reset(); }} data-testid="mat-search" />}</Field>
        <Field label="وضعیت">
          {(id) => (
            <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value); cursor.reset(); }} data-testid="mat-status">
              <option value="">همه</option>
              {Object.entries(MATERIAL_STATUS).map(([k, x]) => <option key={k} value={k}>{x.label}</option>)}
            </select>
          )}
        </Field>
      </div>
      <DataView query={list} loading="در حال دریافت مواد…" errorTitle="فهرست مواد دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: q ? "ماده‌ای با این جستجو پیدا نشد." : "هنوز ماده‌ای از راهکاران وارد نشده است.", hint: q ? undefined : "ورود فهرست مواد از خروجی راهکاران با گام یکپارچه‌سازی (۰۴.۶) است." }}>
        {(d) => (
          <>
            <TableWrap>
              <table className="p3table" data-testid="mat-table">
                <caption className="sr-only">فهرست مواد</caption>
                <thead>
                  <tr>
                    <th scope="col">کد</th>
                    <th scope="col">نام استاندارد</th>
                    <th scope="col">نوع</th>
                    <th scope="col">واحد پایه</th>
                    <th scope="col">وضعیت</th>
                    <th scope="col">به‌روز تا</th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((m) => (
                    <tr key={m.material_id} data-testid="mat-row">
                      <td><bdi dir="ltr" className="code14">{m.code}</bdi></td>
                      <td>{m.canonical_name_fa}</td>
                      <td><bdi dir="ltr">{m.material_kind}</bdi></td>
                      <td><bdi dir="ltr">{m.base_uom}</bdi></td>
                      <td><StatusChip {...toneLabel(MATERIAL_STATUS, m.status)} /></td>
                      <td>{m.as_of ? formatJalaliDateTime(m.as_of) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
            <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
          </>
        )}
      </DataView>
    </Panel>
  );
}

/** One material picker (server search + paging) shared by the alias / conversion dialogs. */
function MaterialPick({ value, onChange, testId, label = "ماده", emptyLabel = "— انتخاب ماده —" }: { value: string; onChange: (v: string) => void; testId: string; label?: string; emptyLabel?: string }) {
  return (
    <SearchPicker
      label={label}
      testId={testId}
      value={value}
      onChange={onChange}
      queryKey={[...K4.materials, "pick"]}
      emptyLabel={emptyLabel}
      placeholder="کد یا نام…"
      fetchPage={async (q, cursor, signal) => {
        const d = (await get4("/materials/items", g4.materialPage, { q: q || undefined, cursor, page_size: PICK_PAGE }, signal)).data;
        return { options: d.items.map((m: MaterialItem) => ({ id: m.material_id, label: `${m.code} · ${m.canonical_name_fa}` })), next: d.page.next_cursor };
      }}
    />
  );
}

// ------------------------------------------------------------------------------------------- aliases
function Aliases() {
  const { can, me } = useAuth();
  const action = useAction();
  const [status, setStatus] = useState("PROPOSED");
  const [proposing, setProposing] = useState(false);
  const [rejecting, setRejecting] = useState<MaterialAlias | null>(null);
  const cursor = useCursor();
  const list = useQuery({
    queryKey: [...K4.materials, "aliases", status, cursor.cursor],
    queryFn: async ({ signal }) => (await get4("/materials/aliases", g4.aliasPage, { status: status || undefined, cursor: cursor.cursor, page_size: 50 }, signal)).data,
  });
  return (
    <Panel
      title="نام‌های مترادف"
      titleId="alias-title"
      fid="aliases"
      testId="alias-panel"
      actions={can(PERM4.aliasPropose) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setProposing(true); }} data-testid="alias-new"><Icon name="plus" size={16} />پیشنهاد نام مترادف</button> : null}
    >
      <Field label="وضعیت">
        {(id) => (
          <select id={id} className="input" value={status} onChange={(e) => { setStatus(e.target.value); cursor.reset(); }} data-testid="alias-status">
            <option value="">همه</option>
            {Object.entries(ALIAS_STATUS).map(([k, x]) => <option key={k} value={k}>{x.label}</option>)}
          </select>
        )}
      </Field>
      <ActionError error={action.error} />
      <DataView query={list} loading="در حال دریافت نام‌های مترادف…" errorTitle="نام‌های مترادف دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "نام مترادفی با این وضعیت نیست." }}>
        {(d) => (
          <>
            <ul className="p4list" data-testid="alias-rows">
              {d.items.map((a) => (
                <li key={a.material_alias_id} className="p4list__row" data-testid="alias-row">
                  <span>
                    «{a.alias_text_raw}» → ماده <Sid id={a.material_id} /> · <StatusChip {...toneLabel(ALIAS_STATUS, a.status)} />
                    {a.reason ? <small className="muted"> · {a.reason}</small> : null}
                  </span>
                  {a.status === "PROPOSED" && can(PERM4.aliasApprove) ? (
                    a.proposed_by === me?.user.user_id ? (
                      <span className="field__hint">پیشنهاد خودتان است؛ نفر دیگری تصمیم می‌گیرد.</span>
                    ) : (
                      <span className="p4rowactions">
                        <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/materials/aliases/${a.material_alias_id}/approve`, g4.alias, {}, key, a.row_version), [K4.materials])} data-testid="alias-approve">تأیید</button>
                        <button type="button" className="btn btn--danger-outline btn--small" onClick={() => { setRejecting(a); }} data-testid="alias-reject">رد</button>
                      </span>
                    )
                  ) : null}
                </li>
              ))}
            </ul>
            <Pager depth={cursor.depth} next={d.page.next_cursor} onNext={cursor.next} onPrev={cursor.prev} />
          </>
        )}
      </DataView>
      {proposing ? <ProposeAlias onClose={() => { setProposing(false); }} /> : null}
      {rejecting ? <ReasonDialog title="رد نام مترادف" submitLabel="رد" danger action={action} onClose={() => { setRejecting(null); }} onSubmit={async (reason) => !!(await action.run((key) => send4(`/materials/aliases/${rejecting.material_alias_id}/reject`, g4.alias, { reason }, key, rejecting.row_version), [K4.materials]))} /> : null}
    </Panel>
  );
}

function ProposeAlias({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const [text, setText] = useState("");
  const [material, setMaterial] = useState("");
  const [reason, setReason] = useState("");
  return (
    <Dialog title="پیشنهاد نام مترادف" onClose={onClose} testId="alias-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4("/materials/aliases", g4.alias, { alias_text_raw: text.trim(), material_id: material, reason: reason.trim() }, key), [K4.materials]).then((r) => { if (r) onClose(); }); }}>
        <Field label="متن خام (همان‌طور که در منبع آمده؛ فارسی یا فینگلیش)">{(id) => <input id={id} className="input" maxLength={200} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="alias-text" />}</Field>
        <MaterialPick value={material} onChange={setMaterial} testId="alias-material" />
        <Field label="دلیل">{(id) => <textarea id={id} className="input" rows={2} minLength={3} maxLength={1000} value={reason} onChange={(e) => { setReason(e.target.value); }} data-testid="alias-reason" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!text.trim() || !material || reason.trim().length < 3 || action.pending} data-testid="alias-submit">ثبت پیشنهاد</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// --------------------------------------------------------------------------------------------- units
function Units() {
  const { can, me } = useAuth();
  const action = useAction();
  const uoms = useUoms();
  const [proposing, setProposing] = useState(false);
  const conversions = useQuery({
    queryKey: [...K4.materials, "conversions"],
    queryFn: async ({ signal }) => (await get4("/materials/uom-conversions", g4.conversionPage, { page_size: 100 }, signal)).data,
  });
  return (
    <Panel
      title="واحدها و تبدیل واحد"
      titleId="uom-title"
      fid="units"
      testId="uom-panel"
      actions={can(PERM4.conversionPropose) ? <button type="button" className="btn btn--outline btn--compact" onClick={() => { setProposing(true); }} data-testid="conv-new"><Icon name="plus" size={16} />پیشنهاد تبدیل</button> : null}
    >
      <DataView query={uoms} loading="در حال دریافت واحدها…" errorTitle="واحدها دریافت نشد" isEmpty={(d) => d.length === 0} empty={{ title: "واحد مصرفی تعریف نشده است.", hint: "فهرست واحدها از منابع کارخانه می‌آید (داده نمایشی ساخته نمی‌شود)." }}>
        {(d) => (
          <ul className="p4chips" data-testid="uom-list">
            {d.map((u) => (
              <li key={u.code} className="p4chip">
                {u.label_fa} <bdi dir="ltr">({u.code})</bdi> · {UNIT_GROUP[u.unit_group] ?? u.unit_group}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      <ActionError error={action.error} />
      <DataView query={conversions} loading="در حال دریافت تبدیل‌ها…" errorTitle="تبدیل‌های واحد دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: "تبدیل واحدی ثبت نشده است.", hint: "تبدیل خودکار انجام نمی‌شود؛ هر ضریب با تأیید ثبت می‌شود." }}>
        {(d) => (
          <ul className="p4list" data-testid="conv-rows">
            {d.items.map((c: UomConversion) => (
              <li key={c.uom_conversion_id} className="p4list__row" data-testid="conv-row">
                <span>
                  ۱ <bdi dir="ltr">{c.from_uom}</bdi> = <Qty value={c.factor} unit={c.to_uom} /> {c.material_id ? <>· فقط برای ماده <Sid id={c.material_id} /></> : null} · <StatusChip {...toneLabel(CONVERSION_STATUS, c.status)} />
                  <small className="muted"> · {c.basis_note}</small>
                </span>
                {c.status === "PROPOSED" && can(PERM4.conversionApprove) ? (
                  c.proposed_by === me?.user.user_id ? (
                    <span className="field__hint">پیشنهاد خودتان است.</span>
                  ) : (
                    <button type="button" className="btn btn--primary btn--small" disabled={action.pending} onClick={() => void action.run((key) => send4(`/materials/uom-conversions/${c.uom_conversion_id}/approve`, g4.conversion, {}, key, c.row_version), [K4.materials])} data-testid="conv-approve">تأیید</button>
                  )
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </DataView>
      {proposing ? <ProposeConversion onClose={() => { setProposing(false); }} /> : null}
    </Panel>
  );
}

function ProposeConversion({ onClose }: { onClose: () => void }) {
  const action = useAction();
  const uoms = useUoms();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [factor, setFactor] = useState("");
  const [material, setMaterial] = useState("");
  const [basis, setBasis] = useState("");
  const list = uoms.data ?? [];
  const groupOf = (c: string) => list.find((u) => u.code === c)?.unit_group;
  const cross = !!from && !!to && groupOf(from) !== groupOf(to);
  return (
    <Dialog title="پیشنهاد تبدیل واحد" onClose={onClose} testId="conv-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void action.run((key) => send4("/materials/uom-conversions", g4.conversion, { from_uom: from, to_uom: to, factor: factor.trim(), material_id: material || null, basis_note: basis.trim() }, key), [K4.materials]).then((r) => { if (r) onClose(); }); }}>
        <div className="formgrid">
          <Field label="از واحد">
            {(id) => (
              <select id={id} className="input" value={from} onChange={(e) => { setFrom(e.target.value); }} data-testid="conv-from">
                <option value="">—</option>
                {list.map((u) => <option key={u.code} value={u.code}>{u.label_fa} ({u.code})</option>)}
              </select>
            )}
          </Field>
          <Field label="به واحد">
            {(id) => (
              <select id={id} className="input" value={to} onChange={(e) => { setTo(e.target.value); }} data-testid="conv-to">
                <option value="">—</option>
                {list.map((u) => <option key={u.code} value={u.code}>{u.label_fa} ({u.code})</option>)}
              </select>
            )}
          </Field>
          <Field label="ضریب (عدد اعشاری متنی)">{(id) => <input id={id} className="input" dir="ltr" inputMode="decimal" value={factor} onChange={(e) => { setFactor(e.target.value); }} data-testid="conv-factor" />}</Field>
        </div>
        {cross ? <p className="field__hint" role="note">دو واحد از دو گروه متفاوت‌اند: تبدیل فقط برای یک ماده مشخص مجاز است.</p> : null}
        <MaterialPick value={material} onChange={setMaterial} testId="conv-material" label={cross ? "ماده (الزامی برای تبدیل بین‌گروهی)" : "ماده (اختیاری)"} emptyLabel="— همه مواد (فقط داخل یک گروه) —" />
        <Field label="مبنا / منبع ضریب">{(id) => <textarea id={id} className="input" rows={2} minLength={3} maxLength={500} value={basis} onChange={(e) => { setBasis(e.target.value); }} data-testid="conv-basis" />}</Field>
        <ActionError error={action.error} />
        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={!from || !to || !factor.trim() || basis.trim().length < 3 || (cross && !material) || action.pending} data-testid="conv-submit">ثبت پیشنهاد</button>
          <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
        </div>
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------------- matching
function MatchTester() {
  const action = useAction();
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ folded: string; suggestions: { material_id: string; code: string; canonical_name_fa: string; basis: string; score: string }[] } | null>(null);
  return (
    <Panel title="پیشنهاد تطبیق متن خام با فهرست مواد" titleId="match-title" fid="match" testId="match-panel">
      <form className="form p4inline" onSubmit={(e) => { e.preventDefault(); void action.run(() => read4("/materials/items/match", g4.match, { text: text.trim(), limit: 10 })).then((r) => { if (r) setResult(r.data); }); }}>
        <Field label="متن خام (فارسی یا فینگلیش)">{(id) => <input id={id} className="input" maxLength={300} value={text} onChange={(e) => { setText(e.target.value); }} data-testid="match-text" />}</Field>
        <button type="submit" className="btn btn--outline btn--compact" disabled={!text.trim() || action.pending} data-testid="match-run">پیشنهاد</button>
      </form>
      <p className="field__hint">فقط پیشنهاد است؛ هیچ پیوندی خودکار ساخته نمی‌شود. اتصال دائمی = نام مترادف تأییدشده.</p>
      <ActionError error={action.error} />
      {result ? (
        result.suggestions.length === 0 ? (
          <p data-testid="match-empty">پیشنهادی پیدا نشد (متن یکسان‌شده: <bdi dir="auto">{result.folded}</bdi>).</p>
        ) : (
          <ul className="p4list" data-testid="match-rows">
            {result.suggestions.map((x) => (
              <li key={x.material_id}>
                <bdi dir="ltr">{x.code}</bdi> · {x.canonical_name_fa} · {MATCH_BASIS[x.basis] ?? x.basis} · امتیاز <bdi dir="ltr">{x.score}</bdi>
              </li>
            ))}
          </ul>
        )
      ) : null}
    </Panel>
  );
}

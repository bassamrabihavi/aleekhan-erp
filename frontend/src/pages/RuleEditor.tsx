// Page 47 editors (11.5): define a new rule, write or change a DRAFT revision (scope, inputs, formula, effective date) and
// add or change a golden case. The formula is built from the closed operators of the contract; no free text is run. The
// server checks types, units, cycles and dates again and answers with the field that is wrong.
import { useState } from "react";

import { g, get } from "../api/phase02";
import { g11, K11, send11, type Expression, type GoldenCaseResult, type Rule, type RuleContent, type RuleInput, type RuleRevision, type ScopeLevel, type ValueType } from "../api/phase11";
import { useAuth } from "../auth/context";
import { ActionError } from "../components/ActionError";
import { Dialog } from "../components/Dialog";
import { Field } from "../components/Form";
import { JalaliDateField } from "../components/Phase02";
import { SearchPicker } from "../components/SearchPicker";
import { toFaDigits } from "../lib/format";
import { tehranDayStartIso, tehranIsoDate } from "../lib/labels05";
import { GROUP_ORDER, RULE_GROUP, SCOPE_LEVEL, VALUE_TYPE } from "../lib/labels11";
import { useUnitOptions } from "../lib/queries";
import { useLines } from "../lib/queries05";
import { emptyLiteral, expressionText, isComplete, OPS, withOp } from "../lib/ruleExpression";
import { useAction } from "../lib/useAction";
import { ScopeOrderNote } from "./phase11Shared";

const KEY = /^[a-z][a-z0-9_]{2,63}$/;
const DECISION = /^DEC-[0-9]{3}$/;
const PICK = 50;

export function Submit({ label, pending, disabled, onClose, testId }: { label: string; pending: boolean; disabled: boolean; onClose: () => void; testId: string }) {
  return (
    <div className="form__actions">
      <button type="submit" className="btn btn--primary" disabled={pending || disabled} data-testid={testId}>{pending ? "در حال ارسال…" : label}</button>
      <button type="button" className="btn btn--secondary" onClick={onClose}>انصراف</button>
    </div>
  );
}

export function ReasonField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Field label="دلیل (در ممیزی ثبت می‌شود)">
      {(id) => <textarea id={id} className="input" rows={2} required maxLength={500} value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="rule-reason" />}
    </Field>
  );
}

// ---------------------------------------------------------------------------------------------------- new rule
export function NewRuleDialog({ onClose, onDone }: { onClose: () => void; onDone: (r: Rule) => void }) {
  const action = useAction();
  const [f, setF] = useState({ rule_key: "", group: "PLANNING", label_fa: "", owner_module: "", decision_id: "", reason: "" });
  const set = (patch: Partial<typeof f>) => { setF({ ...f, ...patch }); };
  const ready = KEY.test(f.rule_key) && f.label_fa.trim() !== "" && /^[a-z][a-z0-9_]{1,31}$/.test(f.owner_module) && DECISION.test(f.decision_id) && f.reason.trim() !== "";
  return (
    <Dialog title="تعریف قانون تازه" onClose={onClose} testId="new-rule-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void action
            .run((key) => send11("/admin/rules", g11.rule, { ...f, label_fa: f.label_fa.trim(), reason: f.reason.trim() }, key), [K11.rules])
            .then((r) => { if (r) onDone(r.data); });
        }}
      >
        <p className="lead">قانون به تصمیم ثبت‌شده کارفرما تکیه دارد. تا آن تصمیم در فهرست تصویب‌شده نباشد، هیچ نسخه‌ای از قانون منتشر نمی‌شود.</p>
        <div className="formgrid">
          <Field label="نام قانون">{(id) => <input id={id} className="input" required maxLength={200} value={f.label_fa} onChange={(e) => { set({ label_fa: e.target.value }); }} data-testid="rule-label" />}</Field>
          <Field label="خانواده">
            {(id) => (
              <select id={id} className="input" value={f.group} onChange={(e) => { set({ group: e.target.value }); }} data-testid="rule-group">
                {GROUP_ORDER.map((x) => <option key={x} value={x}>{RULE_GROUP[x]}</option>)}
              </select>
            )}
          </Field>
          <Field label="شماره تصمیم" hint="نمونه شکل: DEC-000">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required value={f.decision_id} onChange={(e) => { set({ decision_id: e.target.value.trim().toUpperCase() }); }} data-testid="rule-decision" />}</Field>
          <Field label="کلید فنی" hint="حروف کوچک لاتین، رقم و _؛ بعداً تغییر نمی‌کند">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required value={f.rule_key} onChange={(e) => { set({ rule_key: e.target.value.trim() }); }} data-testid="rule-key" />}</Field>
          <Field label="ماژول مالک" hint="نام فنی ماژول، حروف لاتین">{(id, h) => <input id={id} aria-describedby={h} className="input" dir="ltr" required value={f.owner_module} onChange={(e) => { set({ owner_module: e.target.value.trim() }); }} data-testid="rule-module" />}</Field>
        </div>
        <ReasonField value={f.reason} onChange={(reason) => { set({ reason }); }} />
        <ActionError error={action.error} />
        <Submit label="ثبت قانون" pending={action.pending} disabled={!ready} onClose={onClose} testId="new-rule-submit" />
      </form>
    </Dialog>
  );
}

// --------------------------------------------------------------------------------------------------- formula
export function ExpressionEditor({ value, onChange, inputs, path, label, names }: { value: Expression; onChange: (e: Expression) => void; inputs: readonly RuleInput[]; path: string; label: string; names?: ReadonlyMap<string, string> | undefined }) {
  const def = OPS[value.op];
  const args = value.args ?? [];
  const setArg = (i: number, a: Expression) => { onChange({ ...value, args: args.map((x, k) => (k === i ? a : x)) }); };
  const part = (i: number) => (value.op === "IF" ? (["شرط", "آنگاه", "وگرنه"][i] ?? "بخش") : `بخش ${toFaDigits(i + 1)}`);
  return (
    <fieldset className="expr11" data-testid={`expr-${path}`}>
      <legend>{label}</legend>
      <div className="expr11__row">
        <Field label="نوع">
          {(id) => (
            <select id={id} className="input" value={value.op} onChange={(e) => { onChange(withOp(value, e.target.value)); }} data-testid={`expr-op-${path}`}>
              {Object.entries(OPS).map(([op, d]) => <option key={op} value={op}>{d.sign ? `${d.label} (${d.sign})` : d.label}</option>)}
            </select>
          )}
        </Field>
        {value.op === "LITERAL" ? (
          <>
            <Field label="مقدار">{(id) => <input id={id} className="input" dir="ltr" maxLength={100} value={value.literal ?? ""} onChange={(e) => { onChange({ ...value, literal: e.target.value }); }} data-testid={`expr-literal-${path}`} />}</Field>
            <Field label="واحد (اختیاری)">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={value.uom ?? ""} onChange={(e) => { onChange({ op: "LITERAL", literal: value.literal ?? "", ...(e.target.value ? { uom: e.target.value } : {}) }); }} />}</Field>
          </>
        ) : null}
        {value.op === "VARIABLE" ? (
          <Field label="ورودی">
            {(id) => (
              <select id={id} className="input" value={value.variable ?? ""} onChange={(e) => { onChange({ ...value, variable: e.target.value }); }} data-testid={`expr-variable-${path}`}>
                <option value="">— انتخاب —</option>
                {inputs.map((x) => <option key={x.key} value={x.key}>{names?.get(x.key) ?? x.key}</option>)}
              </select>
            )}
          </Field>
        ) : null}
      </div>
      {args.map((a, i) => (
        // the position is the identity of an argument
        <div key={i} className="expr11__arg">
          <ExpressionEditor value={a} onChange={(x) => { setArg(i, x); }} inputs={inputs} path={`${path}.${String(i)}`} label={part(i)} names={names} />
          {def && args.length > def.min ? (
            <button type="button" className="linkbtn" onClick={() => { onChange({ ...value, args: args.filter((_, k) => k !== i) }); }}>حذف {part(i)}</button>
          ) : null}
        </div>
      ))}
      {def && def.max > args.length && def.max > 0 ? (
        <button type="button" className="linkbtn" onClick={() => { onChange({ ...value, args: [...args, emptyLiteral()] }); }} data-testid={`expr-add-${path}`}>افزودن بخش</button>
      ) : null}
    </fieldset>
  );
}

// ----------------------------------------------------------------------------------------------------- scope
function ScopeFields({ level, entity, onChange }: { level: ScopeLevel; entity: string; onChange: (level: ScopeLevel, entity: string) => void }) {
  const { can } = useAuth();
  const units = useUnitOptions(level === "UNIT" && can("platform.org.read"));
  const lines = useLines(level === "LINE");
  const [product, setProduct] = useState("");
  const choices = level === "UNIT" ? units.data?.items.map((u) => [u.unit_id, u.name_fa] as const) : level === "LINE" ? lines.data?.items.map((l) => [l.line_id, l.title_fa] as const) : undefined;
  const fetchProducts = async (q: string, cursor: string | undefined, signal: AbortSignal) => {
    const d = (await get("/identity/products", g.productPage, { q: q || undefined, cursor, page_size: PICK }, signal)).data;
    return { options: d.items.map((p) => ({ id: p.product_id, label: p.name_fa })), next: d.page.next_cursor };
  };
  return (
    <>
      <Field label="دامنه اثر">
        {(id) => (
          <select id={id} className="input" value={level} onChange={(e) => { onChange(e.target.value as ScopeLevel, ""); }} data-testid="scope-level">
            {Object.entries(SCOPE_LEVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        )}
      </Field>
      {level === "UNIT" || level === "LINE" ? (
        <Field label={SCOPE_LEVEL[level]} {...(choices === undefined ? { hint: "فهرست دریافت نشد یا مجوز دیدن آن را ندارید." } : {})}>
          {(id) => (
            <select id={id} className="input" value={entity} onChange={(e) => { onChange(level, e.target.value); }} data-testid="scope-entity">
              <option value="">— انتخاب —</option>
              {entity && !choices?.some(([k]) => k === entity) ? <option value={entity}>{entity.slice(0, 8)}</option> : null}
              {choices?.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
        </Field>
      ) : null}
      {level === "PRODUCT" ? (
        <SearchPicker label="محصول" testId="scope-product" value={entity} onChange={(id) => { onChange(level, id); }} queryKey={[...K11.rules, "products"]} fetchPage={fetchProducts} emptyLabel="— انتخاب —" current={entity ? { id: entity, label: entity.slice(0, 8) } : null} />
      ) : null}
      {level === "STYLE" ? (
        <>
          <SearchPicker label="محصول استایل" testId="scope-style-product" value={product} onChange={(id) => { setProduct(id); onChange(level, ""); }} queryKey={[...K11.rules, "products"]} fetchPage={fetchProducts} emptyLabel="— انتخاب —" />
          <SearchPicker
            label="استایل"
            testId="scope-style"
            value={entity}
            onChange={(id) => { onChange(level, id); }}
            queryKey={[...K11.rules, "styles", product]}
            disabled={product === ""}
            searchable={false}
            emptyLabel="— انتخاب —"
            current={entity ? { id: entity, label: entity.slice(0, 8) } : null}
            fetchPage={async (_q, cursor, signal) => {
              const d = (await get(`/identity/products/${product}/styles`, g.stylePage, { cursor, page_size: PICK }, signal)).data;
              return { options: d.items.map((s) => ({ id: s.style_id, label: s.name_fa })), next: d.page.next_cursor };
            }}
          />
        </>
      ) : null}
    </>
  );
}

// -------------------------------------------------------------------------------------------------- revision
/** A new DRAFT of a registry rule, or a change of the DRAFT `edit`. */
export function RevisionDialog({ rules, ruleId, edit, onClose, onDone, onNewRule }: { rules: readonly Rule[]; ruleId: string; edit: RuleRevision | null; onClose: () => void; onDone: (ruleId: string) => void; onNewRule?: () => void }) {
  const action = useAction();
  const [rule, setRule] = useState(ruleId);
  const [scope, setScope] = useState<{ level: ScopeLevel; entity: string }>({ level: edit?.scope.level ?? "FACTORY", entity: edit?.scope.entity_id ?? "" });
  const [inputs, setInputs] = useState<RuleInput[]>(edit?.inputs ?? []);
  const [expression, setExpression] = useState<Expression>(edit?.expression ?? emptyLiteral());
  const [type, setType] = useState<ValueType>(edit?.result_type ?? "DECIMAL");
  const [uom, setUom] = useState(edit?.result_uom ?? "");
  const oldDay = edit ? tehranIsoDate(Date.parse(edit.effective_from)) : null;
  const [day, setDay] = useState<string | null>(oldDay);
  const [reason, setReason] = useState("");
  const keys = inputs.map((x) => x.key);
  const inputsOk = keys.every((k) => KEY.test(k)) && new Set(keys).size === keys.length;
  const complete = isComplete(expression, keys);
  const ready = rule !== "" && (scope.level === "FACTORY" || scope.entity !== "") && inputsOk && complete && day !== null && reason.trim() !== "";
  const setInput = (i: number, patch: Partial<RuleInput>) => { setInputs(inputs.map((x, k) => (k === i ? { ...x, ...patch } : x))); };

  async function save(): Promise<void> {
    if (day === null) return;
    const content: Omit<RuleContent, "effective_from"> = { scope: { level: scope.level, entity_id: scope.level === "FACTORY" ? null : scope.entity }, inputs, expression, result_type: type, result_uom: uom || null };
    // a changed DRAFT keeps its exact start time unless another day is chosen
    const body = { ...content, reason: reason.trim(), ...(edit && day === oldDay ? {} : { effective_from: tehranDayStartIso(day) }) };
    const base = `/admin/rules/${rule}/revisions`;
    const done = await action.run(
      (key) => (edit ? send11(`${base}/${edit.revision_id}`, g11.revision, body, key, edit.row_version, "PATCH") : send11(base, g11.revision, body, key)),
      [K11.rules],
    );
    if (done) onDone(rule);
  }

  return (
    <Dialog title={edit ? `تغییر پیش‌نویس نسخه ${toFaDigits(edit.revision_no)}` : "ایجاد نسخه قانون"} onClose={onClose} testId="revision-dialog">
      <form className="form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        {edit ? null : (
          <Field label="قانون" hint="فقط قانون‌های تازه این‌جا نسخه می‌گیرند؛ قاعده هر ماژول در صفحه خودش تغییر می‌کند.">
            {(id, h) => (
              <select id={id} aria-describedby={h} className="input" value={rule} onChange={(e) => { setRule(e.target.value); }} data-testid="revision-rule">
                <option value="">— انتخاب —</option>
                {rules.filter((r) => r.origin === "REGISTRY").map((r) => <option key={r.rule_id} value={r.rule_id}>{r.label_fa}</option>)}
              </select>
            )}
          </Field>
        )}
        {onNewRule ? <button type="button" className="linkbtn" onClick={onNewRule} data-testid="open-new-rule">قانون در فهرست نیست؟ تعریف قانون تازه</button> : null}
        <div className="formgrid">
          <ScopeFields level={scope.level} entity={scope.entity} onChange={(level, entity) => { setScope({ level, entity }); }} />
          <JalaliDateField label="تاریخ اثر" value={day} onChange={setDay} required testId="revision-date" hint="از ابتدای همان روز به وقت تهران؛ باید در آینده باشد" />
        </div>
        <ScopeOrderNote testId="scope-order-hint" />
        <fieldset className="expr11">
          <legend>ورودی‌ها</legend>
          {inputs.map((x, i) => (
        // the key text is being edited, the position is stable
            <div key={i} className="expr11__row">
              <Field label="کلید ورودی">{(id) => <input id={id} className="input" dir="ltr" value={x.key} aria-invalid={!KEY.test(x.key)} onChange={(e) => { setInput(i, { key: e.target.value.trim() }); }} data-testid={`input-key-${String(i)}`} />}</Field>
              <Field label="نوع مقدار">
                {(id) => (
                  <select id={id} className="input" value={x.value_type} onChange={(e) => { setInput(i, { value_type: e.target.value as ValueType }); }}>
                    {Object.entries(VALUE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                )}
              </Field>
              <Field label="واحد (اختیاری)">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={x.uom ?? ""} onChange={(e) => { setInput(i, { uom: e.target.value || null }); }} />}</Field>
              <button type="button" className="linkbtn" onClick={() => { setInputs(inputs.filter((_, k) => k !== i)); }}>حذف ورودی</button>
            </div>
          ))}
          {inputs.length < 32 ? <button type="button" className="linkbtn" onClick={() => { setInputs([...inputs, { key: "", value_type: "DECIMAL", uom: null }]); }} data-testid="input-add">افزودن ورودی</button> : null}
        </fieldset>
        <ExpressionEditor value={expression} onChange={setExpression} inputs={inputs} path="0" label="فرمول" />
        <p className="ruleline ruleline--tight">خلاصه فرمول: <bdi dir="ltr" data-testid="expression-text">{expressionText(expression)}</bdi>{complete ? null : " — ورودی انتخاب‌نشده یا تعریف‌نشده دارد"}</p>
        <p className="field__hint">مقدارها با رقم لاتین: عدد مثل 2.5، تاریخ میلادی مثل 2030-01-31 و بله/خیر به شکل true یا false.</p>
        <div className="formgrid">
          <Field label="نوع نتیجه">
            {(id) => (
              <select id={id} className="input" value={type} onChange={(e) => { setType(e.target.value as ValueType); }} data-testid="result-type">
                {Object.entries(VALUE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            )}
          </Field>
          <Field label="واحد نتیجه (اختیاری)">{(id) => <input id={id} className="input" dir="ltr" maxLength={32} value={uom} onChange={(e) => { setUom(e.target.value); }} />}</Field>
        </div>
        <ReasonField value={reason} onChange={setReason} />
        <ActionError error={action.error} />
        <Submit label={edit ? "ثبت تغییر" : "ثبت پیش‌نویس"} pending={action.pending} disabled={!ready} onClose={onClose} testId="revision-submit" />
      </form>
    </Dialog>
  );
}

// ----------------------------------------------------------------------------------------------- golden case
export function GoldenCaseDialog({ rev, edit, nextNo, onClose }: { rev: RuleRevision; edit: GoldenCaseResult | null; nextNo: number; onClose: () => void }) {
  const action = useAction();
  const [inputs, setInputs] = useState<Record<string, string>>(() => Object.fromEntries(rev.inputs.map((x) => [x.key, edit?.inputs[x.key] ?? ""])));
  const [expected, setExpected] = useState(edit?.expected ?? "");
  const [source, setSource] = useState(edit?.source_ref ?? "");
  const no = edit?.case_no ?? nextNo;
  return (
    <Dialog title={`${edit ? "تغییر" : "افزودن"} نمونه آزمون ${toFaDigits(no)}`} onClose={onClose} testId="case-dialog">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { cases: [{ case_no: no, inputs, expected, source_ref: source.trim() }] };
          void action
            .run((key) => send11(`/admin/rules/${rev.rule_id}/revisions/${rev.revision_id}/golden-cases`, g11.revision, body, key, rev.row_version, edit ? "PATCH" : "POST"), [K11.rules])
            .then((r) => { if (r) onClose(); });
        }}
      >
        <p className="lead">فقط داده ساختگی یا ناشناس‌شده وارد کنید؛ نام مشتری، قیمت یا داده واقعی کارخانه ننویسید. نمونه آزمون حذف نمی‌شود.</p>
        <div className="formgrid">
          {rev.inputs.map((x) => (
            <Field key={x.key} label={`ورودی ${x.key} (${VALUE_TYPE[x.value_type]}${x.uom ? `، ${x.uom}` : ""})`}>
              {(id) => <input id={id} className="input" dir="ltr" maxLength={100} value={inputs[x.key] ?? ""} onChange={(e) => { setInputs({ ...inputs, [x.key]: e.target.value }); }} data-testid={`case-input-${x.key}`} />}
            </Field>
          ))}
          <Field label="نتیجه مورد انتظار">{(id) => <input id={id} className="input" dir="ltr" maxLength={100} value={expected} onChange={(e) => { setExpected(e.target.value); }} data-testid="case-expected" />}</Field>
          <Field label="منبع نمونه">{(id) => <input id={id} className="input" required maxLength={200} value={source} onChange={(e) => { setSource(e.target.value); }} data-testid="case-source" />}</Field>
        </div>
        <ActionError error={action.error} />
        <Submit label="ثبت نمونه" pending={action.pending} disabled={source.trim() === ""} onClose={onClose} testId="case-submit" />
      </form>
    </Dialog>
  );
}

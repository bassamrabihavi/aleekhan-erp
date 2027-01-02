// Shared parts of the PHASE_07 pages 22 / 23 / 28 (07.5): the 21_28 production template (catalogue pages 21-28, as page 24)
// with its operating cycle, alerts, events and rules panels, the time of the data, and the honest texts of a lost
// connection. Nothing is stored on the device (DEC-018 (a)): an unanswered request is «ذخیره نشد» until the server says so.
import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { ApiError } from "../api/client";
import type { ReasonKind } from "../api/phase07";
import { ActionError } from "../components/ActionError";
import { Field } from "../components/Form";
import { Icon, type IconName } from "../components/Icon";
import { DataView, STALE_AFTER_MS } from "../components/DataView";
import { LoadingState, StaleBadge } from "../components/States";
import { Dialog } from "../components/Dialog";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { useNow, useOnline } from "../lib/hooks";
import { clockFa, MARK_FA, NO_SWU, NO_SWU_WHY, NO_TWIN_MARK, pieces, TWIN_SHORT, type MarkKind } from "../lib/labels07";
import { notAllowed, readingNow, unread, useReasons, type Source } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Notice } from "../lib/useSaver";
import { others, type Changed } from "../lib/useSeen";
import { Kpis } from "./engTemplate";
import { P3Head } from "./phase03Shared";
import { ProductionChips } from "./phase06Shared";

/** Refresh of a page that people watch while they work. */
export const LIVE_MS = 30_000;

export function T7Page({ page, testId, eyebrow, title, lead, actions, bar, kpis, kpiLabel, side, main, bottom, children }: { page: "22" | "23" | "28"; testId: string; eyebrow: string; title: string; lead: string; actions: ReactNode; bar: ReactNode; kpis: ReactNode; kpiLabel: string; side: ReactNode; main: ReactNode; bottom: ReactNode; children?: ReactNode }) {
  return (
    <div className={`page p3page p3page--t p3page--p${page} p7t p7t--p${page}`} data-testid={testId}>
      <P3Head page={eyebrow} title={title} lead={lead} actions={actions} />
      <ProductionChips active={page} />
      <Kpis label={kpiLabel}>{kpis}</Kpis>
      {/* the side column comes first in the document: on a phone the work of the person stands before the cycle */}
      <div className="p7t__grid">
        <div className="p7t__side">{side}</div>
        <div className="p7t__main">{main}</div>
        <div className="p7t__bottom">{bottom}</div>
      </div>
      {bar}
      {children}
    </div>
  );
}

/** A KPI card of the 21_28 render: no icon, the figure large and centred (G-1), a coloured lower edge as status. */
export function Kpi7({ label, value, note, tone, testId }: { label: string; value: ReactNode; note: ReactNode; tone?: "good" | "warn" | "bad" | undefined; testId: string }) {
  const busy = value === "…";
  return (
    <li className={tone ? `p3kpi p7kpi p7kpi--${tone}` : "p3kpi p7kpi"} data-fid-item data-testid={testId}>
      <span className="p3kpi__label">{label}</span>
      <strong className={busy ? "p3kpi__value state--loading" : "p3kpi__value"} aria-busy={busy ? true : undefined}>{value}</strong>
      <small className="p3kpi__note">{note}</small>
    </li>
  );
}

// ------------------------------------------------------------------------------------------- time, connection
/** When the shown data was made, by the clock of the server; stale after two minutes. */
export function DataTime({ query, at }: { query: UseQueryResult; at: string | undefined }) {
  const now = useNow(5000);
  const online = useOnline();
  const stale = !!at && (query.isError || !online || now - query.dataUpdatedAt > STALE_AFTER_MS);
  return (
    <span className={stale ? "p7time p7time--stale" : "p7time"} data-testid="data-time" data-stale={stale ? "yes" : "no"}>
      {at ? <>داده ساعت <time dateTime={at}>{formatJalaliDateTime(at)}</time>{stale ? " — قدیمی" : ""}</> : "زمان داده: هنوز دریافت نشده"}
    </span>
  );
}

export function RefreshButton({ query }: { query: UseQueryResult }) {
  return (
    <button type="button" className="btn btn--outline btn--compact" onClick={() => void query.refetch()} disabled={query.isFetching} data-testid="refresh">
      بازخوانی داده
    </button>
  );
}

/** Persian names of the fields and sentences for the refusals of one action (components/ActionError). */
export interface Words {
  fields?: Readonly<Record<string, string>> | undefined;
  says?: Readonly<Record<string, string>> | undefined;
}

/** An action without a final answer: not confirmed, send the same one again (one key), or drop it after the server has
 * said what it holds (lib/useIntent). A refusal of the server is an ordinary error message. */
export function SaveState({ intent, fields, says }: { intent: Intent } & Words) {
  if (!intent.unsaved) return intent.error ? <ActionError error={intent.error} fields={fields} says={says} /> : null;
  const busy = intent.pending || intent.checking;
  const status = intent.error instanceof ApiError ? intent.error.status : null;
  return (
    <div className="p7msg p7msg--bad p7msg--ask" data-testid="not-saved">
      <Icon name="alert" size={22} />
      <div className="p7msg__text">
        <strong>{intent.unknown ? "ذخیره نشد؛ نتیجه معلوم نیست." : "ذخیره نشد."}</strong>{" "}
        {intent.stuck ? <span data-testid="stuck">{intent.stuck} </span> : null}
        {intent.what}{intent.at ? ` (ساعت ${clockFa(new Date(intent.at).toISOString())})` : ""}:{" "}
        {intent.unknown ? "جواب سرور نرسید." : status === 429 ? "سرور شلوغ بود." : "جلسه شما تمام شده بود."} همین ثبت را دوباره بفرستید؛ دو بار حساب نمی‌شود.
      </div>
      <div className="p7msg__do">
        <button type="button" className="btn btn--primary" onClick={() => void intent.retry()} disabled={busy} title="ارسال دوباره همین ثبت" data-testid="retry-same">
          ارسال دوباره<span className="p7msg__long"> همین ثبت</span>
        </button>
        <button type="button" className="btn btn--outline" onClick={() => void intent.abandon()} disabled={busy} title="رها کردن و دیدن آنچه ثبت شده" data-testid="abandon">
          {intent.checking ? <>در حال پرسیدن<span className="p7msg__long"> از سرور…</span></> : <>رها کردن<span className="p7msg__long"> و دیدن آنچه ثبت شده</span></>}
        </button>
      </div>
    </div>
  );
}

/** What the page has to say about a record and about the connection, in one place (REV-2161): a bar at the lower edge of the
 * window that is always there, also when it is empty, so nothing ever stands behind it that could be read or pressed before
 * the message came; at the end of the page it is the last part of it. It keeps its height: a text that does not fit is opened
 * by the person («متن کامل»). «ذخیره نشد» stays until it is sent again or dropped, a refusal until it is closed, «ثبت شد»
 * until the next record or until it is closed. Both halves are there from the start, so a screen reader says what comes into
 * them. The band of the shell about the connection is off while this bar is on the page (styles/phase07.css). */
export function MessageBar({ intent, inDialog = false, saved = null, onClose, fields, says, children }: { intent?: Intent; inDialog?: boolean; saved?: Notice | null; onClose?: () => void; children?: ReactNode } & Words) {
  const online = useOnline();
  const ref = useRef<HTMLDivElement>(null);
  const [whole, setWhole] = useState(false);
  const [cut, setCut] = useState(false);
  const unsaved = intent?.unsaved === true && !inDialog;
  const refusal = intent && !inDialog && !intent.unsaved ? intent.error : null;
  const other = unsaved || !!refusal || saved !== null;
  const empty = online && !other && !children;
  useEffect(() => {
    const texts = [...(ref.current?.querySelectorAll<HTMLElement>(".p7msg__text") ?? [])];
    if (texts.length === 0 || typeof ResizeObserver === "undefined") return undefined;
    const look = () => { setCut(texts.some((t) => t.scrollHeight > t.clientHeight + 1)); };
    const sizes = new ResizeObserver(look);
    for (const t of texts) sizes.observe(t);
    return () => { sizes.disconnect(); };
  });
  if (empty && whole) setWhole(false);
  // a button of the bar goes away with its message; the focus then goes back to where the person was before (REV-2166)
  const before = useRef<HTMLElement | null>(null);
  const inBar = useRef(false);
  useEffect(() => {
    const keep = (e: FocusEvent) => {
      const at = e.target instanceof HTMLElement ? e.target : null;
      inBar.current = !!at && !!ref.current?.contains(at);
      if (at && !inBar.current && !at.closest('[role="dialog"]')) before.current = at;
    };
    document.addEventListener("focusin", keep);
    return () => { document.removeEventListener("focusin", keep); };
  }, []);
  useEffect(() => {
    if (!inBar.current || (document.activeElement !== null && document.activeElement !== document.body)) return;
    const back = before.current;
    const on = back?.isConnected && !back.matches(":disabled") ? back : document.getElementById("main");
    if (!on || (back?.matches(":disabled") && intent?.settling)) return; // the lists are still read; then the button is on again
    inBar.current = false;
    on.focus({ preventScroll: true });
  });
  const text = (children: ReactNode) => <div className="p7msg__text">{children}</div>;
  const X = (onClick: () => void) => <button type="button" className="iconbtn" onClick={onClick} aria-label="بستن پیام" data-testid="message-close"><Icon name="close" size={16} /></button>;
  return (
    <div ref={ref} className={`p7bar${whole ? " p7bar--whole" : ""}${empty ? " p7bar--empty" : ""}`} data-testid="message-bar">
      {empty ? <span className="p7bar__idle">پیام‌های ثبت و ارتباط اینجا می‌آید.</span> : null}
      {cut || whole ? <button type="button" className="iconbtn p7bar__more" aria-expanded={whole} aria-label={whole ? "کوتاه کردن پیام" : "متن کامل پیام"} title={whole ? "کوتاه" : "متن کامل"} onClick={() => { setWhole((x) => !x); }} data-testid="message-whole"><Icon name="chevronDown" size={18} /></button> : null}
      <div className="p7bar__live" aria-live="assertive">
        {online ? null : (
          <div className={`p7msg p7msg--bad${other ? " p7msg--short" : ""}`} data-testid="offline-strip">
            {other ? null : <Icon name="alert" size={22} />}
            {text(<><strong>ارتباط قطع است.</strong>{other ? null : " تا وصل شدن شبکه هیچ کاری ثبت و هیچ چیزی روی این دستگاه نگه داشته نمی‌شود."}</>)}
          </div>
        )}
        {unsaved ? <SaveState intent={intent} /> : null}
        {refusal ? <div className="p7msg p7msg--bad" data-testid="refused"><Icon name="alert" size={22} />{text(<ActionError error={refusal} fields={fields} says={says} />)}{X(() => { intent?.reset(); })}</div> : null}
      </div>
      <div className="p7bar__live" aria-live="polite">
        {saved ? <div className={`p7msg ${saved.warn ? "p7msg--warn" : "p7msg--good"}`} data-testid={saved.warn ? "dropped" : "saved"}><Icon name={saved.warn ? "alert" : "check"} size={22} />{text(saved.text)}{X(() => { onClose?.(); })}</div> : null}
        {children ? <div className="p7msg p7msg--warn">{text(children)}</div> : null}
      </div>
    </div>
  );
}

/** Why buttons are off, in words that a touch screen shows too (REV-1063); each reason once. */
export function WhyLine({ why, testId = "why" }: { why: readonly (string | null)[]; testId?: string }) {
  const said = [...new Set(why.filter((x) => x !== null))];
  return said.length === 0 ? null : <p className="field__hint p7why" data-testid={testId}>{said.join(" ")}</p>;
}

// ------------------------------------------------------------------------------------------- what changed meanwhile
function ChangedBox({ changed, refused }: { changed: Changed; refused: boolean }) {
  const lines = changed.lines.filter((x) => x !== null);
  return (
    <div className="notice notice--warning" role="alert" data-testid="changed">
      <strong>{refused ? "ثبت نشد؛ این داده در این فاصله عوض شده است." : "این داده در این فاصله عوض شده است."}</strong>
      <ul className="notice__list">{(lines.length > 0 ? lines : ["کس دیگری روی همین مورد چیزی ثبت کرده است."]).map((x) => <li key={x}>{x}</li>)}</ul>
      <span>اگر هنوز درست است، وضعیت تازه را تأیید کنید و دوباره بزنید.</span>
    </div>
  );
}

/** The record of an open dialog is gone from the fresh lists (somebody else ended or decided it). */
export function GoneDialog({ title, intent, onClose, children }: { title: string; intent: Intent; onClose: () => void; children: ReactNode }) {
  return (
    <Dialog title={title} onClose={onClose} testId="gone-dialog">
      {intent.unsaved ? null : <p className="lead" role="status">{intent.pending ? "در حال ارسال…" : children}</p>}
      <div role="alert"><SaveState intent={intent} /></div>
      <div className="form__actions"><button type="button" className="btn btn--secondary p7step__go" onClick={onClose}>بستن</button></div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- numbers
/** «تعیین نشده» with its reason, in the place of a figure that waits for the SWU number (DEC-113). */
export function NoSwu({ testId }: { testId?: string }) {
  return <span className="p7none" title={NO_SWU_WHY} data-testid={testId}>{NO_SWU}</span>;
}

/** The number of a batch as it is printed: Latin letters and digits, kept together inside a Persian line (REV-1222). */
export function BatchNo({ no }: { no: string }) {
  return <bdi dir="ltr" data-testid="batch-no">{no}</bdi>;
}

/** The name of a person to choose, with what tells him apart when somebody else has the same name: his username or his crew,
 * each with the word for it (REV-1964, REV-2168). `twin`: another person of the same list has this name and the server knows
 * nothing that tells them apart; `brief`: in a narrow column. */
export function Name({ name, mark, kind, twin = false, brief = false }: { brief?: boolean; name: string; mark?: string | null | undefined; kind?: MarkKind | undefined; twin?: boolean }) {
  if (mark) return <>{name} <span className="p7mark">{MARK_FA[kind ?? "UNKNOWN"]} <bdi dir="ltr" data-testid="name-mark">{mark}</bdi></span></>;
  return twin ? <>{name} <span className="p7mark" data-testid="name-twin">{brief ? TWIN_SHORT : NO_TWIN_MARK}</span></> : <>{name}</>;
}

/** Pieces: a large field for Persian or Latin digits with − / + (one hand, gloves). */
export function PiecesField({ label, value, onChange, max, min = 1, testId = "pieces" }: { label: string; value: string; onChange: (v: string) => void; max?: number | undefined; min?: number; testId?: string }) {
  const now = pieces(value, 0);
  const bad = value.trim() !== "" && pieces(value, min) === null;
  const step = (d: number) => { onChange(toFaDigits(Math.max(min, (now ?? 0) + d))); };
  const hint = max === undefined ? undefined : `مانده این عملیات: ${toFaDigits(max)} عدد`;
  return (
    <Field label={label} {...(hint ? { hint } : {})}>
      {(id, hintId) => (
        <>
          <div className="p7pieces">
            <button type="button" className="p7pieces__step" onClick={() => { step(1); }} aria-label="یکی بیشتر" data-testid={`${testId}-plus`}>+</button>
            <input id={id} className="input p7pieces__input" inputMode="numeric" autoComplete="off" maxLength={8} value={value} aria-invalid={bad} aria-describedby={hintId} onChange={(e) => { onChange(toFaDigits(e.target.value)); }} data-testid={testId} />
            <button type="button" className="p7pieces__step" onClick={() => { step(-1); }} disabled={now === null || now <= min} aria-label="یکی کمتر" data-testid={`${testId}-minus`}>−</button>
          </div>
          {bad ? <p className="field__hint p7bad" role="alert">فقط عدد صحیح{min > 0 ? " بزرگ‌تر از صفر" : ""} بنویسید.</p> : null}
        </>
      )}
    </Field>
  );
}

/** One choice of a short list as large buttons (radio group: arrow keys move, space selects). */
export function Choices({ legend, options, value, onChange, testId, empty }: { legend: string; options: { id: string; label: ReactNode; note?: ReactNode; disabled?: boolean }[]; value: string; onChange: (id: string) => void; testId: string; empty: string }) {
  const name = useId();
  if (options.length === 0) return <p className="p6warn" role="status" data-testid={`${testId}-empty`}>{empty}</p>;
  return (
    <fieldset className="p7choices" data-testid={testId}>
      <legend className="field__label">{legend}</legend>
      {options.map((o) => (
        <label key={o.id} className={o.disabled ? "p7choices__item p7choices__item--off" : "p7choices__item"}>
          <input type="radio" name={name} value={o.id} checked={value === o.id} disabled={o.disabled} onChange={() => { onChange(o.id); }} data-testid={`${testId}-option`} />
          <span className="p7choices__text"><strong>{o.label}</strong>{o.note ? <small>{o.note}</small> : null}</span>
        </label>
      ))}
    </fieldset>
  );
}

// ------------------------------------------------------------------------------------------- scrolling inside a panel
/** How many entries of a scrolling list are not whole in view, above and below. */
interface Hidden { above: number; below: number; urgentAbove: number; urgentBelow: number }
const NOTHING: Hidden = { above: 0, below: 0, urgentAbove: 0, urgentBelow: 0 };
const same = (a: Hidden, b: Hidden) => a.above === b.above && a.below === b.below && a.urgentAbove === b.urgentAbove && a.urgentBelow === b.urgentBelow;
function hiddenIn(box: HTMLElement, items: string, urgent: string | undefined, line: HTMLElement | null): Hidden {
  // the line itself takes room: when everything fits without it, it goes
  const room = box.clientHeight + (line ? line.offsetTop + line.offsetHeight - box.offsetTop - box.offsetHeight : 0);
  if (box.scrollHeight <= Math.max(room, box.clientHeight + 1)) return NOTHING;
  const top = box.getBoundingClientRect().top + box.clientTop;
  const head = box.querySelector("thead")?.getBoundingClientRect().height ?? 0; // it stays in view and covers the rows behind it
  const out = { ...NOTHING };
  for (const e of box.querySelectorAll(items)) {
    const r = e.getBoundingClientRect();
    const hot = urgent !== undefined && e.matches(urgent) ? 1 : 0;
    if (r.top < top + head - 2) { out.above += 1; out.urgentAbove += hot; }
    if (r.bottom > top + box.clientHeight + 2) { out.below += 1; out.urgentBelow += hot; }
  }
  return out;
}

/** A list that keeps to the room of its panel and scrolls inside (REV-1961). As long as an entry is cut or out of view, a line
 * under the list says how many there are above and below; the list can then be reached and moved with the keyboard. A panel
 * without a limited height shows everything and no line. `items`: selector of the entries; `what`: their name; `urgent`:
 * selector of those the line names apart (REV-2122).
 * The list may shrink while somebody is in it (REV-2123): it stays focusable as long as it has the focus, and when the entry
 * with the focus is gone, the focus goes to the list and not to the page. */
export function ScrollBox({ label, what, items, urgent, className = "", table = false, testId = "scroll-box", children }: { label: string; what: string; items: string; urgent?: string; className?: string; table?: boolean; testId?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const lineRef = useRef<HTMLParagraphElement>(null);
  const [hidden, setHidden] = useState<Hidden>(NOTHING);
  const [held, setHeld] = useState(false);
  const inside = useRef<Element | null>(null); // the element of the list that has the focus
  useEffect(() => {
    const box = ref.current;
    if (!box || !inside.current || inside.current.isConnected) return;
    if (document.activeElement?.closest('[role="dialog"]')) return; // his dialog is still open
    inside.current = null;
    if (document.activeElement !== null && document.activeElement !== document.body) return;
    box.tabIndex = 0; // React sets the same value below, once the list is held
    box.focus({ preventScroll: true });
  });
  // after every render: the entries may have changed; an observer reports once when it starts, and then on every new size
  useEffect(() => {
    const box = ref.current;
    if (!box || typeof ResizeObserver === "undefined") return undefined;
    const look = () => { const h = hiddenIn(box, items, urgent, lineRef.current); setHidden((was) => (same(was, h) ? was : h)); };
    const sizes = new ResizeObserver(look);
    sizes.observe(box);
    for (const e of box.children) sizes.observe(e);
    box.addEventListener("scroll", look, { passive: true });
    return () => { sizes.disconnect(); box.removeEventListener("scroll", look); };
  });
  const more = hidden.above > 0 || hidden.below > 0;
  return (
    <>
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex, jsx-a11y/no-noninteractive-element-interactions -- a scrollable region must be reachable by keyboard; the handlers only watch where the focus is */}
      <div ref={ref} className={`p7scroll ${className}`.trim()} role="region" aria-label={label} tabIndex={table || more || held ? 0 : undefined} data-testid={testId}
        onFocus={(e) => { inside.current = e.target === e.currentTarget ? null : e.target; setHeld(e.target === e.currentTarget); }}
        onBlur={(e) => { if (e.target.isConnected && !e.relatedTarget?.closest('[role="dialog"]')) inside.current = null; setHeld(false); }}>
        {children}
      </div>
      {more ? (
        <p ref={lineRef} className="p7scroll__more" data-testid="scroll-more">
          {hidden.above > 0 ? <span><span aria-hidden="true">↑ </span>{toFaDigits(hidden.above)} {what} بالاتر{hidden.urgentAbove > 0 ? `، ${toFaDigits(hidden.urgentAbove)} فوری` : ""}</span> : null}
          {hidden.below > 0 ? <span><span aria-hidden="true">↓ </span>{toFaDigits(hidden.below)} {what} پایین‌تر{hidden.urgentBelow > 0 ? `، ${toFaDigits(hidden.urgentBelow)} فوری` : ""}</span> : null}
        </p>
      ) : null}
    </>
  );
}

/** The class of a table cell by the length of its text: a long name gets a wider column and not a higher row; the table
 * scrolls sideways then (REV-2164). */
export function cellFor(...texts: readonly (string | null | undefined)[]): string | undefined {
  const n = Math.max(0, ...texts.map((t) => t?.length ?? 0));
  return n > 110 ? "p7long p7long--3" : n > 50 ? "p7long p7long--2" : n > 30 ? "p7long" : undefined;
}

// ------------------------------------------------------------------------------------------- what could not be read
const listed = (names: readonly string[]) => [...new Set(names)].join("، ");
/** What a panel needs and could not read, by its name, with the way to try again; then how old the rest is. Nothing when all
 * of it is there (REV-2163). The panel itself stays and shows «—» or «معلوم نیست», never «nothing»; the box stands in the
 * scrolling part, so it never leaves the panel (REV-2162). */
export function ReadNote({ sources }: { sources: readonly Source[] }) {
  const now = useNow(5000);
  const missing = sources.filter((x) => unread(x.q));
  const closed = missing.length > 0 && missing.every((x) => notAllowed(x.q));
  const error = missing.map((x) => x.q.error).find((e) => e instanceof ApiError);
  const main = sources[0]?.q;
  const old = sources.map((x) => x.q).filter((q) => q.data !== undefined && (q.isError || (q === main && now - q.dataUpdatedAt > STALE_AFTER_MS))).sort((a, b) => a.dataUpdatedAt - b.dataUpdatedAt)[0];
  return (
    <>
      {missing.length === 0 ? null : (
        <div className="p7unread" data-testid={closed ? "state-forbidden" : "state-error"}>
          <p className="p7unread__text">
            <strong>{listed(missing.map((x) => x.name))} {closed ? "برای نقش شما باز نیست." : "دریافت نشد."}</strong>{" "}
            {closed ? null : <span data-testid="error-message">{error?.messageFa ?? "پاسخی از سرور نرسید."}</span>}
            {error ? <small> کد خطا <code dir="ltr" data-testid="error-code">{error.code ?? (error.kind === "network" ? "NETWORK" : "CONTRACT")}</code>{error.requestId ? <> · شناسه <code dir="ltr" data-testid="error-request-id">{error.requestId}</code></> : null}</small> : null}
          </p>
          {closed ? null : <RetryButton sources={missing} />}
        </div>
      )}
      {old ? <StaleBadge updatedAt={old.dataUpdatedAt} now={now} reason={old.isError ? "failed" : "age"} /> : null}
    </>
  );
}
function RetryButton({ sources }: { sources: readonly Source[] }) {
  const busy = sources.some((x) => x.q.fetchStatus === "fetching");
  return <button type="button" className="btn btn--outline btn--small" onClick={() => { for (const x of sources) void x.q.refetch(); }} disabled={busy} data-testid="unread-retry">{busy ? "در حال تلاش…" : "تلاش مجدد"}</button>;
}
/** The content of a panel: while its first source is read for the first time the loading line, afterwards always its frame,
 * with the note for its scrolling part. */
export function Read7({ sources, loading, children }: { sources: readonly [Source, ...Source[]]; loading: string; children: (note: ReactNode) => ReactNode }) {
  const main = sources[0].q;
  return main.isPending && !unread(main) ? <LoadingState label={loading} /> : children(<ReadNote sources={sources} />);
}

// ------------------------------------------------------------------------------------------- panels
export interface CycleStep {
  label: string;
  icon: IconName;
  state: "done" | "now" | "todo" | "unknown";
  note: string;
}
const STEP_WORD = { done: "انجام شده", now: "در حال انجام", todo: "انجام نشده", unknown: "معلوم نیست" } as const;

export const NOT_KNOWN = "معلوم نیست";
/** The steps of a cycle whose sources could not be read: nothing is said to be «not done». */
export const cycleUnknown = (steps: CycleStep[], known: readonly boolean[]): CycleStep[] => steps.map((s, i) => (known[i] === false ? { ...s, state: "unknown" as const, note: NOT_KNOWN } : s));

export function CyclePanel({ steps, hint, strip, sources = [] }: { steps: CycleStep[]; hint: string; strip?: ReactNode; sources?: readonly Source[] }) {
  const missing = sources.filter((x) => unread(x.q));
  return (
    <section className="panel p3panel p7cyclepanel" aria-labelledby="p7-cycle" data-fid="flow" data-testid="cycle">
      <div className="p3panel__head">
        <h2 id="p7-cycle">چرخه و جریان عملیاتی</h2>
        <span className="muted">{hint}</span>
      </div>
      {missing.length > 0 ? <p className="p6trace p7strip p7strip--unread" data-testid="cycle-unread"><strong>{listed(missing.map((x) => x.name))} دریافت نشد.</strong> <RetryButton sources={missing} /></p> : strip}
      <ol className="p6cycle p7cycle" aria-label="چرخه و جریان عملیاتی">
        {steps.map((s) => (
          <li key={s.label} className={`p6cycle__step p7cycle__step--${s.state}`} data-fid-item data-state={s.state}>
            <span className="p6cycle__dot" aria-hidden="true"><Icon name={s.state === "done" ? "check" : s.icon} size={16} /></span>
            <span className="p6cycle__label">{s.label}</span>
            <span className="sr-only">{STEP_WORD[s.state]}</span>
            <small className="p6cycle__note">{s.note}</small>
          </li>
        ))}
      </ol>
      <p className="p6trace"><span className="p3pill">ردیابی</span> هر ثبت با شخص، زمان و سریال در ممیزی می‌ماند.</p>
    </section>
  );
}

export interface Alert7 {
  key: string;
  tone: "danger" | "decision" | "info";
  text: ReactNode;
  action?: ReactNode;
}
/** The text of an alert. Beside the table the list is low, so a long text ends there after three lines with «…» and a button
 * opens it: then one whole alert is always in view (REV-2164). */
function AlertText({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [whole, setWhole] = useState(false);
  const [cut, setCut] = useState(false);
  useEffect(() => {
    const e = ref.current;
    if (!e || typeof ResizeObserver === "undefined") return undefined;
    const sizes = new ResizeObserver(() => { setCut(e.scrollHeight > e.clientHeight + 1); });
    sizes.observe(e);
    return () => { sizes.disconnect(); };
  }, [children]);
  return (
    <>
      <span ref={ref} className={whole ? "p7alerts__text p7alerts__text--whole" : "p7alerts__text"}>{children}</span>
      {cut || whole ? <button type="button" className="iconbtn p7alerts__more" aria-expanded={whole} aria-label={whole ? "کوتاه کردن هشدار" : "متن کامل هشدار"} title={whole ? "کوتاه" : "متن کامل"} onClick={() => { setWhole((x) => !x); }} data-testid="alert-whole"><Icon name="chevronDown" size={16} /></button> : null}
    </>
  );
}
/** What is urgent comes first: red, then decisions, then information; within one kind the order of the page stays (REV-2122). */
const URGENCY: Record<Alert7["tone"], number> = { danger: 0, decision: 1, info: 2 };
const byUrgency = (items: readonly Alert7[]): Alert7[] => [...items].sort((a, b) => URGENCY[a.tone] - URGENCY[b.tone]);
/** `sources`: the lists the alerts are made of. Without one of them the panel does not know whether there are more: that is
 * the first and an urgent entry, and «هشداری نیست» is said only when every list is there and fresh (REV-2163). */
export function AlertsPanel({ items, sources }: { items: Alert7[]; sources: readonly Source[] }) {
  const online = useOnline();
  const loading = sources.some((x) => readingNow(x.q));
  const missing = sources.filter((x) => unread(x.q) && !notAllowed(x.q));
  const old = sources.filter((x) => x.q.isError && x.q.data !== undefined);
  const all: Alert7[] = [
    ...(missing.length > 0 ? [{ key: "unread", tone: "danger" as const, text: <span data-testid="alerts-unread">{listed(missing.map((x) => x.name))} دریافت نشد؛ شاید هشدار دیگری هم باشد.</span>, action: <RetryButton sources={missing} /> }] : []),
    ...byUrgency([...items, ...(old.length > 0 ? [{ key: "old", tone: "decision" as const, text: <span data-testid="alerts-old">{listed(old.map((x) => x.name))} تازه نشد؛ هشدارها از داده قدیمی است.</span>, action: <RetryButton sources={old} /> }] : [])]),
  ];
  const count = loading ? "…" : missing.length > 0 ? (items.length > 0 ? `${toFaDigits(items.length)} مورد؛ ناقص` : NOT_KNOWN) : `${toFaDigits(items.length)} مورد`;
  return (
    <section className="panel p3panel" aria-labelledby="p7-alerts" data-fid="alerts" data-testid="alerts">
      <div className="p3panel__head">
        <h2 id="p7-alerts">هشدارها و تصمیم‌های لازم</h2>
        <span className="p3pill" data-testid="alerts-count">{count}</span>
      </div>
      <ScrollBox label="فهرست هشدارها" what="هشدار" items=".p6alerts__item" urgent="[data-urgent]">
        <ul className="p6alerts p7alerts">
          {all.length === 0 ? <li className="p6alerts__item p6alerts__item--info"><Icon name={loading ? "clock" : "check"} size={16} /><span>{loading ? "در حال دریافت…" : online ? "هشداری نیست." : "در آخرین داده هشداری نبود؛ اکنون معلوم نیست."}</span></li> : null}
          {all.map((a) => (
            <li key={a.key} data-urgent={a.tone === "danger" ? "" : undefined} className={a.tone === "danger" ? "p6alerts__item" : `p6alerts__item p6alerts__item--${a.tone}`} data-testid={a.key === "unread" || a.key === "old" ? "alert-source" : "alert"}>
              <Icon name={a.tone === "info" ? "check" : "alert"} size={16} />
              <AlertText>{a.text}</AlertText>
              {a.action}
            </li>
          ))}
        </ul>
      </ScrollBox>
    </section>
  );
}

export interface Event7 {
  key: string;
  text: ReactNode;
  at: ReactNode;
  tone?: "ok" | "warn";
}
/** The last three events in the room of the picture, one line each; a text that does not fit ends with «…». «مشاهده تاریخچه»
 * opens all events with their whole text, so it is there as soon as there is an event (REV-2121); they scroll in the same
 * room, so the page stays as it is. */
export function EventsPanel({ items, empty, sources }: { items: Event7[]; empty: string; sources: readonly Source[] }) {
  const [all, setAll] = useState(false);
  const loading = sources.some((x) => readingNow(x.q));
  const missing = sources.filter((x) => unread(x.q));
  const shown = all ? items : items.slice(0, missing.length > 0 ? 2 : 3);
  const list = (
    <ul className={all ? "p3tasks p7tasks p7tasks--all" : "p3tasks p7tasks p7tasks--short"}>
      {missing.length > 0 ? <li className="p3tasks__item p7tasks__unread" data-testid="events-unread"><span className="p3tasks__dot" aria-hidden="true" /><span className="p7tasks__text">{listed(missing.map((x) => x.name))} دریافت نشد.</span>{missing.every((x) => notAllowed(x.q)) ? null : <RetryButton sources={missing} />}</li> : null}
      {loading && items.length === 0 ? <li className="p3tasks__item">در حال دریافت…</li> : null}
      {!loading && missing.length === 0 && items.length === 0 ? <li className="p3tasks__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" />{empty}</li> : null}
      {shown.map((e) => (
        <li key={e.key} className="p3tasks__item" data-testid="event">
          <span className={e.tone === "ok" ? "p3tasks__dot p3tasks__dot--ok" : "p3tasks__dot"} aria-hidden="true" />
          <span className="p7tasks__text">{e.text}</span>
          <span className="muted">{e.at}</span>
        </li>
      ))}
    </ul>
  );
  return (
    <section className="panel p3panel" aria-labelledby="p7-events" data-fid="tasks" data-testid="events">
      <div className="p3panel__head">
        <h2 id="p7-events">تسک‌ها و رویدادهای اخیر</h2>
        {items.length > 0 ? <button type="button" className="btn btn--link btn--small" aria-expanded={all} onClick={() => { setAll((x) => !x); }} data-testid="events-all">{all ? "کمتر" : "مشاهده تاریخچه"}</button> : null}
      </div>
      {all ? <ScrollBox label="همه رویدادها" what="رویداد" items=".p3tasks__item" testId="events-box">{list}</ScrollBox> : list}
    </section>
  );
}

export function RulesPanel({ items }: { items: string[] }) {
  return (
    <section className="panel p3panel" aria-labelledby="p7-rules" data-fid="rules" data-testid="rules">
      <div className="p3panel__head"><h2 id="p7-rules">قواعد تخصصی این صفحه</h2><span className="muted">همیشه برقرار</span></div>
      <ul className="p3tasks p7tasks">
        {items.map((t) => (
          <li key={t} className="p3tasks__item"><span className="p3tasks__dot p3tasks__dot--ok" aria-hidden="true" /><span className="p7tasks__text">{t}</span></li>
        ))}
      </ul>
    </section>
  );
}

export function Table7({ title, titleId, actions, filters, note, children }: { title: string; titleId: string; actions?: ReactNode; filters?: ReactNode; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="panel p3panel" aria-labelledby={titleId} data-fid="table" data-testid="main-table">
      <div className="p3panel__head">
        <h2 id={titleId}>{title}</h2>
        {actions ? <div className="p3panel__actions">{actions}</div> : null}
      </div>
      {filters || note ? <div className="p6qa__filters p7filters">{filters}{note ? <span className="p7filters__note muted">{note}</span> : null}</div> : null}
      {children}
    </section>
  );
}

/** One bar of a side panel. `null`: there is no figure, the bar stays empty and says why. */
export function Bar7({ label, value, none, tone = "good" }: { label: string; value: number | null; none: string; tone?: "good" | "info" | "gold" }) {
  const percent = value === null ? 0 : Math.round(value * 100);
  return (
    <li className="p7bars__row">
      <span className="p7bars__label" title={label}>{label}</span>
      <span className="p7bars__rail" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} {...(value === null ? { "aria-valuetext": none } : { "aria-valuenow": percent })}>
        <span className={`p7bars__fill p7bars__fill--${tone}`} style={{ inlineSize: `${String(percent)}%` }} />
      </span>
      <span className={value === null ? "p7bars__value p7bars__value--none" : "p7bars__value"}>{value === null ? none : `${toFaDigits(percent)}٪`}</span>
    </li>
  );
}

/** Label / value lines of a side panel (the mockup's fact list). */
export function FactLines({ rows }: { rows: { label: string; value: ReactNode; testId?: string }[] }) {
  return (
    <dl className="p7facts">
      {rows.map((r) => (
        <div key={r.label} className="p7facts__row">
          <dt>{r.label}</dt>
          <dd data-testid={r.testId}>{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

// ------------------------------------------------------------------------------------------- one action per step

/** The frame of one action: content, the answer of the server, one large button. While an answer is missing only
 * «ارسال دوباره» and «رها کردن» are offered, so nobody types the same number twice. */
export function StepDialog({ title, onClose, intent, testId, submit, onSubmit, disabled = false, changed: news = null, fields, says, goTestId = "step-go", children }: { title: string; onClose: () => void; intent: Intent; testId: string; submit: string; onSubmit: () => Promise<boolean>; disabled?: boolean; changed?: Changed | null; goTestId?: string; children: ReactNode } & Words) {
  const changed = others(intent, news);
  // the dialog of a next step may open while the lists of the step before are still read again: nothing is being sent then
  const sending = intent.pending && !intent.settling;
  return (
    <Dialog title={title} onClose={onClose} testId={testId}>
      <form className="form p7step" onSubmit={(e) => { e.preventDefault(); if (!changed) void onSubmit(); }}>
        {intent.unsaved ? null : children}
        <Answer intent={intent} changed={changed} fields={fields} says={says} />
        <div className="form__actions">
          {intent.unsaved || changed ? null : <button type="submit" className="btn btn--primary p7step__go" disabled={disabled || intent.pending} data-testid={goTestId}>{sending ? "در حال ارسال…" : intent.settling ? "فهرست‌ها تازه می‌شود…" : submit}</button>}
          {changed ? <LookButton changed={changed} intent={intent} /> : null}
          <button type="button" className="btn btn--secondary p7step__go" onClick={onClose} disabled={sending}>بستن</button>
        </div>
      </form>
    </Dialog>
  );
}

/** The answer of the server under a dialog; a 412 becomes the list of what changed. */
export function Answer({ intent, changed, fields, says }: { intent: Intent; changed: Changed | null } & Words) {
  const conflict = intent.error instanceof ApiError && intent.error.code === "VERSION_CONFLICT";
  if (!changed) return <div aria-live="assertive"><SaveState intent={intent} fields={fields} says={says} /></div>;
  return <ChangedBox changed={changed} refused={conflict} />;
}
/** The button goes away with the question; the focus then goes to the first field of the dialog, or to its first button that
 * works, and not to the page behind (REV-1224). */
export function LookButton({ changed, intent }: { changed: Changed; intent: Intent }) {
  const pressedIn = useRef<Element | null>(null);
  useEffect(() => () => {
    const box = pressedIn.current;
    if (!box?.isConnected || box.contains(document.activeElement)) return;
    const first = (what: string) => [...box.querySelectorAll<HTMLElement>(what)].find((x) => !x.matches(":disabled"));
    (first("input, select, textarea") ?? first('[type="submit"]') ?? first("button"))?.focus();
  }, []);
  return <button key="look" type="button" className="btn btn--primary p7step__go" disabled={intent.pending} onClick={(e) => { pressedIn.current = e.currentTarget.closest('[role="dialog"]'); intent.reset(); changed.look(); }} data-testid="look">وضعیت تازه را دیدم</button>;
}

/** The reason of a correction or a withdrawal. */
export function WhyField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return <Field label="دلیل (در ممیزی ثبت می‌شود)">{(id) => <textarea id={id} className="input" rows={3} maxLength={500} value={value} onChange={(e) => { onChange(e.target.value); }} data-testid="reason-input" />}</Field>;
}

export function ReasonChoices({ kind, value, onChange, legend, empty }: { kind: ReasonKind; value: string; onChange: (id: string) => void; legend: string; empty: string }) {
  const q = useReasons(kind);
  return (
    <DataView query={q} loading="در حال دریافت علت‌ها…" errorTitle="فهرست علت‌ها دریافت نشد">
      {(rows) => <Choices legend={legend} value={value} onChange={onChange} testId="reason-choice" empty={empty} options={rows.map((r) => ({ id: r.reason_code_id, label: r.title_fa }))} />}
    </DataView>
  );
}

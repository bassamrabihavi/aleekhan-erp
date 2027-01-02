// Page 28: the supervisor starts and resumes work for other people on his line (DEC-160).
//   * who works on another line than his own does not start by himself; the supervisor of that line does it for him;
//   * the ready work of a batch comes with what stops it now, so a refusal is read before the button is pressed;
//   * people of other lines are found by a part of the name (findLineHelpers): name, home line, at work now or not;
//   * the server says before what the start will check (getStartNeeds): how many people, which kind of machine, and of each
//     chosen person whether he has the skill, only yes or no. What would be refused is said in the dialog and the button is
//     off; without that answer the button stays on and the start itself decides. At work, absent or without a line are notes
//     and no block: the server allows two works at once and marks them.
import { useState } from "react";

import type { Machine } from "../api/phase05";
import { g7, K7, send7, type Activity, type BatchOperation, type LineRow, type PerformanceRow, type PresenceBoard, type StartNeeds, type Station } from "../api/phase07";
import { DataView } from "../components/DataView";
import { Field } from "../components/Form";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { clockFa, ltr, markKind, nameText, reason7, twinsOf, type MarkKind } from "../lib/labels07";
import { useBatchWork, useLineBatches, useLineHelpers, useMachines7, useMachineStops, useMembers, useOpenActivities, usePausedWork, useStartNeeds, type BatchWork, type Source } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Save } from "../lib/useSaver";
import { BatchNo, Choices, FactLines, Name, ReadNote, StepDialog } from "./phase07Shared";

interface Act { intent: Intent; save: Save; onClose: () => void }

const FIELDS: Readonly<Record<string, string>> = { batch_operation_id: "کار", rework_order_id: "دوباره‌کاری", activity_id: "کار", member_ids: "نفرات", station_id: "ایستگاه", machine_id: "ماشین", state: "وضعیت کار" };
const SAYS: Readonly<Record<string, string>> = {
  "machine_id:REQUIRED": "این عملیات ماشین لازم دارد؛ ماشین را انتخاب کنید.",
  "machine_id:INVALID": "این ماشین از نوعی نیست که این عملیات لازم دارد؛ ماشین دیگری انتخاب کنید.",
  "member_ids:INVALID": "یکی از این نفرات دیگر فعال نیست.",
  TOO_MANY_PERSONS: "تعداد نفرات از حد این عملیات بیشتر است؛ نفر کمتری انتخاب کنید.",
  SKILL_NOT_APPROVED: "مهارت لازم این عملیات برای همه این نفرات ثبت و تأیید نشده است.",
  SKILL_NOT_VALID: "مهارت لازم این عملیات برای یکی از این نفرات معتبر نیست.",
};
const NOTHING_LEFT = "OUTPUT_EXCEEDS_INPUT";
/** Units that are done once more are on the line already: these two say nothing about them (backend production/facts.py). */
const NOT_FOR_REWORK: readonly string[] = [NOTHING_LEFT, "TRANSFER_NOT_RECEIVED"];

interface Startable {
  id: string;
  operation: string;
  rework: string | null;
  path: string;
  title: string;
  note: string;
  blockers: readonly string[];
}
/** The work of a batch that can begin on this line, or would if nothing stopped it. Work without a line belongs to nobody
 * yet and is shown with that reason. */
function startables(work: BatchWork, lineId: string): Startable[] {
  const here = (o: BatchOperation | undefined): o is BatchOperation => o !== undefined && (o.line_id === lineId || o.line_id === null);
  const again = work.reworks.flatMap((w): Startable[] => {
    const op = work.operations.find((o) => o.batch_operation_id === w.batch_operation_id);
    if (!here(op)) return [];
    return [{ id: w.rework_order_id, operation: op.batch_operation_id, rework: w.rework_order_id, path: `/production/rework-orders/${w.rework_order_id}/activities`, title: `دوباره‌کاری ${op.title_fa}`, note: `${toFaDigits(w.qty - w.returned_qty - w.scrapped_qty)} عدد باز`, blockers: op.start_blockers.filter((x) => !NOT_FOR_REWORK.includes(x)) }];
  });
  const first = work.operations.filter((o) => here(o) && (o.state === "OPEN" || o.state === "IN_PROGRESS") && !o.quality_gate && !o.start_blockers.includes(NOTHING_LEFT));
  return [
    ...first.map((o) => ({ id: o.batch_operation_id, operation: o.batch_operation_id, rework: null, path: `/production/batch-operations/${o.batch_operation_id}/activities`, title: o.title_fa, note: o.wip_ready_qty > 0 ? `${toFaDigits(o.wip_ready_qty)} عدد آماده` : "بدون شمارش قطعه", blockers: o.start_blockers })),
    ...again,
  ];
}
const whyNot = (blockers: readonly string[]) => blockers.map(reason7).join(" ");

interface Helper {
  id: string;
  name: string;
  /** Known only for people of the own lines. */
  line: string | null | undefined;
  absent: boolean;
  /** Found by name on another line: the title of his line, and whether he is at work now. */
  far?: { title: string | null; busy: boolean };
  /** His username or his crew, when the server says that somebody else has the same name; which of the two is known for
   * people of the own lines only. */
  mark?: string | null | undefined;
  kind?: MarkKind;
}
/** For a comparison of names as they are typed: one kind of yeh, kaf, space and digit. */
const foldName = (s: string) => toFaDigits(s).replace(/ي/g, "ی").replace(/ك/g, "ک").replace(/\u200c/g, " ").toLowerCase();
/** Everybody this role can name without a search: the people of the line today, those of his other lines, who has worked on this shift. */
function useHelpers(presence: PresenceBoard | undefined, worked: readonly PerformanceRow[]) {
  const members = useMembers();
  const out = new Map<string, Helper>();
  for (const m of members.data ?? []) out.set(m.member_id, { id: m.member_id, name: m.display_label, line: m.home_line_id, absent: false, mark: m.name_mark, kind: markKind(m, m.name_mark) });
  for (const p of presence?.people ?? []) out.set(p.member_id, { id: p.member_id, name: p.display_label, line: out.get(p.member_id)?.line, absent: p.present === false, mark: p.name_mark ?? out.get(p.member_id)?.mark, kind: markKind((members.data ?? []).find((m) => m.member_id === p.member_id), p.name_mark ?? out.get(p.member_id)?.mark) });
  for (const r of worked) if (!out.has(r.member_id)) out.set(r.member_id, { id: r.member_id, name: r.display_label, line: undefined, absent: false });
  return { members, people: [...out.values()].sort((a, b) => a.name.localeCompare(b.name, "fa")) };
}

/** What the start would refuse, in the words of the supervisor; nothing while the server has not said it. */
function refusedAlready(needs: StartNeeds | undefined, who: readonly Helper[], machine: string): string[] {
  if (!needs) return [];
  const unskilled = who.filter((p) => needs.people.some((x) => x.member_id === p.id && !x.skill_approved));
  const [kind, ...more] = needs.machine_classes;
  return [
    ...(who.length > needs.max_persons ? [needs.max_persons === 0 ? "این کار زمان انتظار است و نفر نمی‌گیرد؛ کسی را انتخاب نکنید." : `این کار حداکثر ${toFaDigits(needs.max_persons)} نفر می‌گیرد؛ نفر کمتری انتخاب کنید.`] : []),
    ...(unskilled.length > 0 ? [`${unskilled.map((p) => nameText(p.name, p.mark, p.kind)).join("، ")} مهارت لازم این کار را ${unskilled.length > 1 ? "ندارند" : "ندارد"}؛ نفر دیگری انتخاب کنید.`] : []),
    ...(more.length > 0 ? ["این کار چند نوع ماشین می‌خواهد و سامانه با یک ماشین آن را شروع نمی‌کند."] : kind && !machine ? [`این کار ماشین می‌خواهد (${kind.label_fa})؛ ماشین را انتخاب کنید.`] : []),
  ];
}

export function StartForDialog({ line, lines, rows, stations, presence, worked, sources, paused, onResume, intent, save, onClose }: Act & { line: LineRow; lines: readonly LineRow[]; rows: readonly LineRow[]; stations: readonly Station[]; presence: PresenceBoard | undefined; worked: readonly PerformanceRow[]; sources: readonly Source[]; paused: number; onResume: () => void }) {
  const lineId = line.line_id;
  const [term, setTerm] = useState("");
  const digits = toLatinDigits(term).replace(/\D/g, "").slice(0, 14);
  const list = useLineBatches(lineId, digits.length >= 3 ? digits : "");
  const onLine = new Set(rows.map((r) => r.work_batch_id));
  const batches = [...(list.data?.items ?? [])].sort((a, b) => Number(onLine.has(b.work_batch_id)) - Number(onLine.has(a.work_batch_id)));
  const [chosen, setChosen] = useState("");
  const batch = batches.find((b) => b.work_batch_id === chosen) ?? batches[0];
  const work = useBatchWork(batch?.work_batch_id ?? "");
  const [picked, setPicked] = useState("");
  const [at, setAt] = useState<"work" | "people">("work");
  const items = work.data ? startables(work.data, lineId) : [];
  const item = items.find((x) => x.id === picked);

  const { members, people: near } = useHelpers(presence, worked);
  const open = useOpenActivities([...K7.shift, "helpers"]);
  const running = open.data?.filter((a) => a.state === "RUNNING") ?? [];
  const [name, setName] = useState("");
  const wanted = name.trim();
  const found = useLineHelpers(lineId, wanted);
  const searched = wanted.length >= 2;
  const far = (found.data?.items ?? []).filter((h) => !near.some((p) => p.id === h.member_id)).map((h): Helper => ({ id: h.member_id, name: h.display_label, line: h.home_line_id, absent: false, mark: h.name_mark, far: { title: h.home_line_title_fa, busy: h.busy } }));
  // a chosen person stays in the list, also when the search is about another name; who is taken out again stays until that
  // name changes, so the focus stays on his line (REV-1963)
  const [who, setWho] = useState<readonly Helper[]>([]);
  const [left, setLeft] = useState<readonly Helper[]>([]);
  const isIn = (id: string) => who.some((p) => p.id === id);
  const needs = useStartNeeds(at === "people" ? item?.operation ?? "" : "", item?.rework ?? null, who.map((p) => p.id));
  const [station, setStation] = useState("");
  const [machine, setMachine] = useState("");
  const kinds = needs.data?.machine_classes ?? [];
  const allMachines = useMachines7();
  const machines = (allMachines.data?.items ?? []).filter((m) => m.home_line_id === lineId && m.status !== "RETIRED" && (kinds.length === 0 || kinds.some((k) => k.resource_class_id === m.resource_class_id)));
  const useMachine = machines.some((m) => m.machine_id === machine) ? machine : "";
  const machineStops = useMachineStops();
  const stops = machineStops.data?.items ?? [];
  const lists: Source[] = [...sources, { name: "کارهای باز نفرات", q: open }, { name: "ماشین‌ها", q: allMachines }, { name: "توقف ماشین‌ها", q: machineStops }];

  if (at === "work" || !batch) {
    return (
      <StepDialog key="work" title="شروع کار برای نفرات — کار" onClose={onClose} intent={intent} testId="start-for-dialog" submit="بعدی: نفرات" disabled={!item || item.blockers.length > 0} onSubmit={() => { setAt("people"); return Promise.resolve(true); }}>
        {paused > 0 ? <button type="button" className="btn btn--link" onClick={onResume} data-testid="resume-for-open">ادامه کار متوقف ({toFaDigits(paused)})</button> : null}
        <Field label="جستجوی سریال (سه رقم یا بیشتر)">{(id) => <input id={id} className="input p7select" inputMode="numeric" autoComplete="off" maxLength={14} value={term} onChange={(e) => { setTerm(toFaDigits(e.target.value)); setPicked(""); }} data-testid="start-for-serial" />}</Field>
        <DataView query={list} loading="در حال دریافت دسته‌ها…" errorTitle="دسته‌ها دریافت نشد" isEmpty={(d) => d.items.length === 0} empty={{ title: digits.length >= 3 ? "دسته‌ای با این سریال روی این خط نیست." : "هنوز کاری به این خط نیامده است." }}>
          {(d) => (
            <>
              <Field label="دسته">{(id) => <select id={id} className="input p7select" value={batch?.work_batch_id ?? ""} onChange={(e) => { setChosen(e.target.value); setPicked(""); }} data-testid="start-for-batch">{batches.map((b) => <option key={b.work_batch_id} value={b.work_batch_id}>{`سریال ${toFaDigits(b.serial_number)} · ${ltr(b.batch_no)}${onLine.has(b.work_batch_id) ? "" : " · کار آماده ندارد"}`}</option>)}</select>}</Field>
              {d.page.next_cursor ? <p className="field__hint">فقط ۵۰ دسته تازه‌تر آمده است؛ بقیه را با سریال پیدا کنید.</p> : null}
              <DataView query={work} loading="در حال دریافت کارها…" errorTitle="کارهای این دسته دریافت نشد">
                {() => (
                  <Choices
                    legend={`کارهای این دسته روی ${line.line_title_fa}`}
                    value={picked}
                    onChange={setPicked}
                    testId="start-for-work"
                    empty="از این دسته کار آماده‌ای روی این خط نیست."
                    options={items.map((x) => ({ id: x.id, label: x.title, disabled: x.blockers.length > 0, note: x.blockers.length > 0 ? `قابل شروع نیست: ${whyNot(x.blockers)}` : x.note }))}
                  />
                )}
              </DataView>
            </>
          )}
        </DataView>
      </StepDialog>
    );
  }

  const title = (id: string) => lines.find((l) => l.line_id === id)?.line_title_fa ?? "خط دیگر";
  const notes = (p: Helper): string[] => {
    const busy = running.filter((a) => a.participants.some((x) => x.member_id === p.id && x.to_at === null));
    const here = busy.some((a) => a.batch_operation_id === picked || a.rework_order_id === picked);
    const skill = needs.data?.skill_needed ? needs.data.people.find((x) => x.member_id === p.id)?.skill_approved : undefined;
    return [
      ...(p.line && p.line !== lineId ? [`از ${p.far?.title ?? title(p.line)}.`] : []),
      ...(here ? ["همین کار را اکنون در دست دارد."] : busy.length > 0 || p.far?.busy ? ["اکنون مشغول کار دیگری است؛ دو کار هم‌زمان علامت می‌خورد."] : []),
      ...(p.absent ? ["امروز غایب ثبت شده است."] : []),
      ...(p.line === null ? ["خطی برای او ثبت نشده است؛ خودش کاری را شروع نمی‌کند."] : []),
      ...(skill === undefined ? [] : [skill ? "مهارت لازم این کار را دارد." : "مهارت لازم این کار را ندارد."]),
    ];
  };
  // who is chosen stays where he stands, so the focus stays with him; what was typed last filters both parts at once
  const stays = (id: string) => isIn(id) || left.some((p) => p.id === id);
  const matches = (p: Helper) => stays(p.id) || !wanted || foldName(p.name).includes(foldName(wanted));
  const gone = [...who, ...left.filter((p) => !isIn(p.id))].filter((p) => !near.some((x) => x.id === p.id) && !far.some((x) => x.id === p.id));
  const others = [...(searched ? far : far.filter((p) => stays(p.id))), ...gone].sort((a, b) => a.name.localeCompare(b.name, "fa"));
  const shown = [...near, ...others].filter(matches);
  const twins = twinsOf(shown);
  const stopped = item ? whyNot(item.blockers) : "این کار دیگر آماده نیست؛ کار دیگری انتخاب کنید.";
  const checking = needs.isFetching && (needs.isPending || needs.isPlaceholderData);
  const refused = refusedAlready(needs.data, who, useMachine);
  const nobody = needs.data?.max_persons === 0; // waiting time begins without people
  const names = who.map((p) => nameText(p.name, p.mark, p.kind)).join("، ");
  const done = (out: unknown) => {
    const a = (out as { data: Activity }).data;
    return [`${item?.title ?? "کار"}${names ? ` برای ${names}` : ""} شروع شد.`, ...(a.overlap_flag ? ["یکی از نفرات هم‌زمان کار باز دیگری هم دارد؛ این کار علامت خورد."] : []), ...a.warnings.map(reason7)].join(" ");
  };
  return (
    <StepDialog key="people" title="شروع کار برای نفرات — نفرات" onClose={onClose} intent={intent} testId="start-for-dialog" fields={FIELDS} says={SAYS} submit={who.length > 1 ? `شروع برای ${toFaDigits(who.length)} نفر` : "شروع کن"} disabled={(who.length === 0 && !nobody) || stopped !== "" || checking || refused.length > 0} onSubmit={() => save("شروع کار برای نفرات", done, (key) => send7(item?.path ?? "", g7.activity, { member_ids: who.map((p) => p.id), ...(station ? { station_id: station } : {}), ...(useMachine ? { machine_id: useMachine } : {}) }, key))}>
      <p className="lead" data-testid="start-for-what">سریال <bdi dir="ltr">{toFaDigits(batch.serial_number)}</bdi> · دسته <BatchNo no={batch.batch_no} />{item ? <> · {item.title} · {item.note}</> : null}</p>
      {stopped ? <p className="p6warn" role="status" data-testid="start-for-stopped">{stopped}</p> : null}
      <button type="button" className="btn btn--link" onClick={() => { intent.reset(); setAt("work"); }} data-testid="start-for-back">انتخاب کار دیگر</button>
      {stopped ? null : (
        <DataView query={needs} loading="در حال پرسیدن شرط‌های این کار…" errorTitle="شرط‌های این کار از سرور نرسید؛ سرور هنگام شروع بررسی می‌کند">
          {(n) => (
            <div data-testid="start-for-needs">
              <FactLines
                rows={[
                  { label: "تعداد نفرات", value: n.max_persons === 0 ? "زمان انتظار؛ بدون نفر شروع می‌شود" : `حداکثر ${toFaDigits(n.max_persons)} نفر` },
                  { label: "مهارت", value: n.skill_needed ? "هر نفر باید مهارت تأییدشده این کار را داشته باشد" : "مهارت خاصی لازم نیست" },
                  { label: "ماشین", value: n.machine_classes.length > 0 ? n.machine_classes.map((k) => k.label_fa).join("، ") : "لازم نیست" },
                ]}
              />
            </div>
          )}
        </DataView>
      )}
      <Field label="جستجوی نام" hint="با دو حرف یا بیشتر، نفرات خط‌های دیگر هم پیدا می‌شوند.">{(id, hintId) => <input id={id} className="input p7select" autoComplete="off" maxLength={64} aria-describedby={hintId} value={name} onChange={(e) => { setName(e.target.value); setLeft([]); }} data-testid="start-for-name" />}</Field>
      <DataView query={members} loading="در حال دریافت نفرات…" errorTitle="نفرات این خط دریافت نشد">
        {() => (
          <fieldset className="p7choices" data-testid="start-for-people">
            <legend className="field__label">چه کسانی کار می‌کنند؟{nobody ? "" : " (یک نفر یا بیشتر)"}</legend>
            {shown.map((p) => {
              const said = notes(p);
              return (
                <label key={p.id} className="p7choices__item">
                  <input type="checkbox" checked={isIn(p.id)} disabled={!isIn(p.id) && who.length >= 20} onChange={(e) => { setWho((w) => (e.target.checked ? [...w, p] : w.filter((x) => x.id !== p.id))); if (!e.target.checked) setLeft((l) => [...l.filter((x) => x.id !== p.id), p]); }} data-testid="start-for-person" />
                  <span className="p7choices__text"><strong><Name name={p.name} mark={p.mark} kind={p.kind} twin={twins.has(p.id)} /></strong>{said.length > 0 ? <small data-testid="start-for-note">{said.join(" ")}</small> : null}</span>
                </label>
              );
            })}
            {shown.length === 0 ? <p className="field__hint">{searched && found.isFetching ? "در حال جستجو…" : wanted ? "نفری با این نام پیدا نشد." : "نفری برای این خط ثبت نشده است؛ نفر خط دیگر را با نام پیدا کنید."}</p> : null}
          </fieldset>
        )}
      </DataView>
      <p className="field__hint" role="status" data-testid="start-for-found">
        {!searched ? "" : found.isError ? "نفرات خط‌های دیگر از سرور نرسید؛ فقط نفرات این خط نشان داده شده‌اند." : found.isPending || found.isPlaceholderData ? "در حال جستجو در خط‌های دیگر…" : found.data.truncated ? "نفرات بیشتری با این نام هستند؛ نام را کامل‌تر بنویسید." : ""}
      </p>
      <ReadNote sources={lists} />
      {stations.some((s) => s.status === "ACTIVE") ? <Field label="ایستگاه (اختیاری)">{(id) => <select id={id} className="input p7select" value={station} onChange={(e) => { setStation(e.target.value); }} data-testid="start-for-station"><option value="">بدون ایستگاه</option>{stations.filter((s) => s.status === "ACTIVE").map((s) => <option key={s.station_id} value={s.station_id}>{s.title_fa}</option>)}</select>}</Field> : null}
      {machines.length > 0 ? <Field label={kinds.length > 0 ? "ماشین (لازم)" : "ماشین (اختیاری)"}>{(id) => <select id={id} className="input p7select" value={useMachine} onChange={(e) => { setMachine(e.target.value); }} data-testid="start-for-machine"><option value="">{kinds.length > 0 ? "انتخاب کنید" : "بدون ماشین"}</option>{machines.map((m) => <option key={m.machine_id} value={m.machine_id} disabled={m.status !== "IN_SERVICE"}>{`${m.title_fa}${machineNote(m, stops)}`}</option>)}</select>}</Field>
        : kinds.length > 0 && allMachines.data ? <p className="p6warn" role="status" data-testid="start-for-no-machine">ماشینی از این نوع برای این خط ثبت نشده است.</p> : null}
      {refused.length > 0 && !stopped ? <p className="p6warn" role="status" data-testid="start-for-refused">{refused.join(" ")}</p> : null}
    </StepDialog>
  );
}
/** What Maintenance says of a machine; a stop may lie ahead, so its time is given and the server decides. */
const machineNote = (m: Machine, stops: readonly { machine_id: string; start_at: string }[]) => {
  const stop = stops.find((s) => s.machine_id === m.machine_id);
  return m.status !== "IN_SERVICE" ? " · متوقف" : stop ? ` · توقف از ${formatJalaliDateTime(stop.start_at)}` : "";
};

/** The same people go on at the same station; everything that stops a start stops this too. */
export function ResumeForDialog({ rows, acts, presence, worked, intent, save, onClose }: Act & { rows: readonly LineRow[]; acts: ReturnType<typeof useOpenActivities>; presence: PresenceBoard | undefined; worked: readonly PerformanceRow[] }) {
  const paused = (acts.data ?? []).filter((a) => a.state === "PAUSED");
  const about = usePausedWork(paused, new Map(rows.flatMap((r) => (r.batch_operation_id && r.work_batch_id ? [[r.batch_operation_id, r.work_batch_id] as const] : []))));
  const { people } = useHelpers(presence, worked);
  const [picked, setPicked] = useState<Activity | null>(null);
  const now = paused.find((a) => a.activity_id === picked?.activity_id);
  const gone = picked !== null && !now;
  const news = gone || (now && picked && now.row_version !== picked.row_version) ? { lines: gone ? ["این کار در این فاصله ادامه یافته یا بسته شده است."] : [], look: () => { setPicked(now ?? null); } } : null;
  const names = (a: Activity) => [...new Set(a.participants.map((p) => p.member_id))].map((id) => people.find((p) => p.id === id)).map((p) => (p ? nameText(p.name, p.mark, p.kind) : "یک نفر خارج از فهرست شما")).join("، ");
  const blockers = (a: Activity): readonly string[] => {
    const all = about.data?.get(a.activity_id)?.operation?.start_blockers ?? [];
    return a.pass_kind === "REWORK" ? all.filter((x) => !NOT_FOR_REWORK.includes(x)) : all;
  };
  return (
    <StepDialog title="ادامه کار متوقف" onClose={onClose} intent={intent} changed={news} testId="resume-for-dialog" fields={FIELDS} says={{ ...SAYS, "machine_id:REQUIRED": "این عملیات ماشین لازم دارد؛ کار را ببندید و با ماشین دوباره شروع کنید." }} submit="ادامه کار" disabled={!now || blockers(now).length > 0} onSubmit={() => save("ادامه کار", `کار برای ${now ? names(now) : "نفرات"} ادامه یافت.`, (key) => send7(`/production/activities/${picked?.activity_id ?? ""}/resume`, g7.activity, undefined, key, picked?.row_version ?? null))}>
      <p className="lead">همان نفرات در همان ایستگاه ادامه می‌دهند. اگر نفرات عوض شده‌اند، کار باید بسته و از نو شروع شود.</p>
      <DataView query={acts} loading="در حال دریافت کارها…" errorTitle="کارهای متوقف دریافت نشد">
        {() => (
          <Choices
            legend="کارهای متوقف این خط"
            value={picked?.activity_id ?? ""}
            onChange={(id) => { setPicked(paused.find((a) => a.activity_id === id) ?? null); }}
            testId="resume-for-work"
            empty="کار متوقفی روی این خط نیست."
            options={paused.map((a) => {
              const w = about.data?.get(a.activity_id);
              const why = blockers(a);
              return {
                id: a.activity_id,
                label: names(a),
                disabled: why.length > 0,
                note: <>{a.pass_kind === "REWORK" ? "دوباره‌کاری " : ""}{w?.operation?.title_fa ?? (about.isLoading ? "…" : "عملیات نامشخص")}{w ? <> · سریال <bdi dir="ltr">{toFaDigits(w.serial_number)}</bdi> · دسته <BatchNo no={w.batch_no} /></> : null} · شروع {clockFa(a.started_at)}{why.length > 0 ? <> · قابل ادامه نیست: {whyNot(why)}</> : null}</>,
              };
            })}
          />
        )}
      </DataView>
    </StepDialog>
  );
}

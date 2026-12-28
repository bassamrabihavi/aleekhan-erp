// Page 28: the supervisor starts and resumes work for other people on his line (packet part 4, question 7, provisional).
//   * who works on another line than his own does not start by himself; the supervisor of that line does it for him;
//   * the ready work of a batch comes with what stops it now, so a refusal is read before the button is pressed;
//   * of a person the page says what this role may read: at work on something, marked absent, no line, no approved skill. None
//     of it forbids a start here: the server allows two works at once and marks them, and it alone knows which skill, how
//     many people and which machine an operation asks for. No read of a supervisor gives these, and none gives him the
//     people of another line who are not assigned to his; the dialog says both.
import { useState } from "react";

import type { Machine } from "../api/phase05";
import { g7, K7, send7, type Activity, type BatchOperation, type LineRow, type PerformanceRow, type PresenceBoard, type Station } from "../api/phase07";
import { DataView } from "../components/DataView";
import { Field } from "../components/Form";
import { formatJalaliDateTime, toFaDigits } from "../lib/format";
import { toLatinDigits } from "../lib/jalali";
import { clockFa, ltr, reason7 } from "../lib/labels07";
import { useBatchWork, useLineBatches, useMachines7, useMachineStops, useMembers, useOpenActivities, usePausedWork, useSkilled, type BatchWork } from "../lib/queries07";
import type { Intent } from "../lib/useIntent";
import type { Save } from "../lib/useSaver";
import { BatchNo, Choices, StepDialog } from "./phase07Shared";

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
    return [{ id: w.rework_order_id, path: `/production/rework-orders/${w.rework_order_id}/activities`, title: `دوباره‌کاری ${op.title_fa}`, note: `${toFaDigits(w.qty - w.returned_qty - w.scrapped_qty)} عدد باز`, blockers: op.start_blockers.filter((x) => !NOT_FOR_REWORK.includes(x)) }];
  });
  const first = work.operations.filter((o) => here(o) && (o.state === "OPEN" || o.state === "IN_PROGRESS") && !o.quality_gate && !o.start_blockers.includes(NOTHING_LEFT));
  return [
    ...first.map((o) => ({ id: o.batch_operation_id, path: `/production/batch-operations/${o.batch_operation_id}/activities`, title: o.title_fa, note: o.wip_ready_qty > 0 ? `${toFaDigits(o.wip_ready_qty)} عدد آماده` : "بدون شمارش قطعه", blockers: o.start_blockers })),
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
}
/** Everybody this role can name: the people of the line today, those of his other lines, who has worked on this shift. */
function useHelpers(presence: PresenceBoard | undefined, worked: readonly PerformanceRow[]) {
  const members = useMembers();
  const out = new Map<string, Helper>();
  for (const m of members.data ?? []) out.set(m.member_id, { id: m.member_id, name: m.display_label, line: m.home_line_id, absent: false });
  for (const p of presence?.people ?? []) out.set(p.member_id, { id: p.member_id, name: p.display_label, line: out.get(p.member_id)?.line, absent: p.present === false });
  for (const r of worked) if (!out.has(r.member_id)) out.set(r.member_id, { id: r.member_id, name: r.display_label, line: undefined, absent: false });
  return { members, people: [...out.values()].sort((a, b) => a.name.localeCompare(b.name, "fa")) };
}

export function StartForDialog({ line, lines, rows, stations, presence, worked, today, paused, onResume, intent, save, onClose }: Act & { line: LineRow; today: string; lines: readonly LineRow[]; rows: readonly LineRow[]; stations: readonly Station[]; presence: PresenceBoard | undefined; worked: readonly PerformanceRow[]; paused: number; onResume: () => void }) {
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

  const { members, people } = useHelpers(presence, worked);
  const running = useOpenActivities([...K7.shift, "helpers"]).data?.filter((a) => a.state === "RUNNING") ?? [];
  const [who, setWho] = useState<readonly string[]>([]);
  const [name, setName] = useState("");
  const skilled = useSkilled(who, today);
  const [station, setStation] = useState("");
  const [machine, setMachine] = useState("");
  const machines = (useMachines7().data?.items ?? []).filter((m) => m.home_line_id === lineId && m.status !== "RETIRED");
  const stops = useMachineStops().data?.items ?? [];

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
    return [
      ...(p.line && p.line !== lineId ? [`از ${title(p.line)}.`] : []),
      ...(busy.length > 0 ? [busy.some((a) => a.batch_operation_id === picked || a.rework_order_id === picked) ? "همین کار را اکنون در دست دارد." : "اکنون مشغول کار دیگری است؛ دو کار هم‌زمان علامت می‌خورد."] : []),
      ...(p.absent ? ["امروز غایب ثبت شده است."] : []),
      ...(p.line === null ? ["خطی برای او ثبت نشده است؛ خودش کاری را شروع نمی‌کند."] : []),
      ...(skilled.get(p.id) === false ? ["مهارت تأییدشده و معتبری برای او ثبت نشده است؛ اگر این عملیات مهارت بخواهد، شروع رد می‌شود."] : []),
    ];
  };
  const wanted = name.trim();
  const shown = people.filter((p) => who.includes(p.id) || !wanted || toFaDigits(p.name).includes(toFaDigits(wanted)));
  const stopped = item ? whyNot(item.blockers) : "این کار دیگر آماده نیست؛ کار دیگری انتخاب کنید.";
  const names = who.flatMap((id) => people.find((p) => p.id === id)?.name ?? []).join("، ");
  const done = (out: unknown) => {
    const a = (out as { data: Activity }).data;
    return [`${item?.title ?? "کار"} برای ${names} شروع شد.`, ...(a.overlap_flag ? ["یکی از نفرات هم‌زمان کار باز دیگری هم دارد؛ این کار علامت خورد."] : []), ...a.warnings.map(reason7)].join(" ");
  };
  return (
    <StepDialog key="people" title="شروع کار برای نفرات — نفرات" onClose={onClose} intent={intent} testId="start-for-dialog" fields={FIELDS} says={SAYS} submit={who.length > 1 ? `شروع برای ${toFaDigits(who.length)} نفر` : "شروع کن"} disabled={who.length === 0 || stopped !== ""} onSubmit={() => save("شروع کار برای نفرات", done, (key) => send7(item?.path ?? "", g7.activity, { member_ids: who, ...(station ? { station_id: station } : {}), ...(machine ? { machine_id: machine } : {}) }, key))}>
      <p className="lead" data-testid="start-for-what">سریال <bdi dir="ltr">{toFaDigits(batch.serial_number)}</bdi> · دسته <BatchNo no={batch.batch_no} />{item ? <> · {item.title} · {item.note}</> : null}</p>
      {stopped ? <p className="p6warn" role="status" data-testid="start-for-stopped">{stopped}</p> : null}
      <button type="button" className="btn btn--link" onClick={() => { intent.reset(); setAt("work"); }} data-testid="start-for-back">انتخاب کار دیگر</button>
      {people.length > 8 ? <Field label="جستجوی نام">{(id) => <input id={id} className="input p7select" autoComplete="off" value={name} onChange={(e) => { setName(e.target.value); }} data-testid="start-for-name" />}</Field> : null}
      <DataView query={members} loading="در حال دریافت نفرات…" errorTitle="نفرات دریافت نشد">
        {() => people.length === 0 ? <p className="p6warn" role="status">نفری برای این خط ثبت نشده است.</p> : (
          <fieldset className="p7choices" data-testid="start-for-people">
            <legend className="field__label">چه کسانی کار می‌کنند؟ (یک نفر یا بیشتر)</legend>
            {shown.map((p) => {
              const said = notes(p);
              return (
                <label key={p.id} className="p7choices__item">
                  <input type="checkbox" checked={who.includes(p.id)} disabled={!who.includes(p.id) && who.length >= 20} onChange={(e) => { setWho((w) => (e.target.checked ? [...w, p.id] : w.filter((x) => x !== p.id))); }} data-testid="start-for-person" />
                  <span className="p7choices__text"><strong>{p.name}</strong>{said.length > 0 ? <small data-testid="start-for-note">{said.join(" ")}</small> : null}</span>
                </label>
              );
            })}
            {shown.length === 0 ? <p className="field__hint">نفری با این نام نیست.</p> : null}
          </fieldset>
        )}
      </DataView>
      <p className="field__hint" data-testid="start-for-limits">
        نفر خط دیگری که امروز به این خط تخصیص ندارد در این فهرست نیست؛ تخصیص او با مدیر تولید یا مدیر برنامه‌ریزی است.{presence ? "" : " تا شیفت امروز باز نشود، نفرات تخصیص‌یافته از خط‌های دیگر هم دیده نمی‌شوند."} مهارت لازم، حد نفرات و نوع ماشین هر عملیات را سرور هنگام شروع بررسی می‌کند.
      </p>
      {stations.some((s) => s.status === "ACTIVE") ? <Field label="ایستگاه (اختیاری)">{(id) => <select id={id} className="input p7select" value={station} onChange={(e) => { setStation(e.target.value); }} data-testid="start-for-station"><option value="">بدون ایستگاه</option>{stations.filter((s) => s.status === "ACTIVE").map((s) => <option key={s.station_id} value={s.station_id}>{s.title_fa}</option>)}</select>}</Field> : null}
      {machines.length > 0 ? <Field label="ماشین (اگر این عملیات ماشین می‌خواهد)">{(id) => <select id={id} className="input p7select" value={machine} onChange={(e) => { setMachine(e.target.value); }} data-testid="start-for-machine"><option value="">بدون ماشین</option>{machines.map((m) => <option key={m.machine_id} value={m.machine_id} disabled={m.status !== "IN_SERVICE"}>{`${m.title_fa}${machineNote(m, stops)}`}</option>)}</select>}</Field> : null}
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
  const names = (a: Activity) => [...new Set(a.participants.map((p) => p.member_id))].map((id) => people.find((p) => p.id === id)?.name ?? "یک نفر خارج از فهرست شما").join("، ");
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

// Page 48 «تابلوی زنده عملکرد سالن تولید» (07.5; PHASE_07_DISCOVERY.md section 10; DEC-121 (a), PROVISIONAL).
//   * getPublicProductionBoard answers with lines, their state and alerts: no person, serial, customer, quantity or price,
//     and nothing else is asked for the board; the page keeps to that also where the mockup shows more;
//   * the percent waits for the SWU number: «تعیین نشده»; «سریال‌های در خطر» has no approved definition: «تعیین نشده»;
//   * one shift a day: the mockup's «شیفت ۱ / ۲» does not exist; the buttons of that place turn the pages of the board
//     (four lines each, turned by themselves in full screen);
//   * full screen is the browser's own; the session of the signed-in person stays as it is (DEC-052): no display account.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { PERM5 } from "../api/phase05";
import { g7, get7, K7, PERM7, type HallBoard, type HallLine } from "../api/phase07";
import { useAuth } from "../auth/context";
import { DataView, ForbiddenState } from "../components/DataView";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { useNow } from "../lib/hooks";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { clockFa, HALL_ALERT, HALL_STATE } from "../lib/labels07";
import { fetchAllOptions } from "../lib/paging";
import { Section, ToggleBar } from "./phase05Shared";
import { DataTime, NoSwu, OfflineStrip } from "./phase07Shared";

const OWNER_LINE = "تولید · نمایشگر عمومی سالن · صفحه ۴۸";
const TITLE = "تابلوی زنده عملکرد سالن تولید";
const TABS: readonly (readonly [string | null, string, string])[] = [
  ["#/production/lines", "اجرای خطوط (۲۲)", PERM7.batchRead],
  ["#/production/terminal", "ترمینال اپراتور (۲۳)", PERM7.activityRecord],
  ["#/production/supervisor", "سرپرست خط (۲۸)", PERM7.shiftRead],
  [null, "تابلوی سالن (۴۸)", PERM7.boardRead],
  ["#/maintenance/machines", "ماشین‌ها (۵۱)", PERM5.machineRead],
];
const PER_PAGE = 4;
const TURN_MS = 15_000;

export function HallBoardPage() {
  const { can } = useAuth();
  if (!can(PERM7.boardRead)) {
    return (
      <div className="page" data-testid="hall-page">
        <PageHead page={OWNER_LINE} title={TITLE} />
        <ForbiddenState />
      </div>
    );
  }
  return <Hall />;
}

function useHallBoard() {
  return useQuery({
    queryKey: [...K7.hall, "board"],
    queryFn: async ({ signal }) => (await get7("/production/public-board", g7.hallBoard, undefined, signal)).data,
    refetchInterval: 30_000,
    refetchIntervalInBackground: true, // a wall screen is never the focused window
    refetchOnReconnect: true,
  });
}

/** The planned end of today's running shifts; null when the lines end at different times (no invented common end). */
function useShiftEnd(day: string | undefined, now: number): string | null | undefined {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: [...K7.hall, "shift-end", day],
    enabled: !!day && can(PERM7.shiftRead),
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get7("/production/shifts", g7.shiftPage, { business_date: day, ...p }, signal)).data, 5)).items,
    refetchInterval: 60_000,
  });
  if (!q.data) return undefined;
  const ends = new Set(q.data.filter((s) => s.status !== "WITHDRAWN" && Date.parse(s.planned_start_at) <= now && Date.parse(s.planned_end_at) > now).map((s) => s.planned_end_at));
  return ends.size === 1 ? [...ends][0] ?? null : null;
}

function useFullScreen() {
  const ref = useRef<HTMLDivElement>(null);
  const [full, setFull] = useState(false);
  const [refused, setRefused] = useState(false);
  useEffect(() => {
    const on = () => { setFull(document.fullscreenElement !== null); };
    document.addEventListener("fullscreenchange", on);
    return () => { document.removeEventListener("fullscreenchange", on); };
  }, []);
  const toggle = async () => {
    setRefused(false);
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await ref.current?.requestFullscreen();
    } catch {
      setRefused(true);
    }
  };
  return { ref, full, refused, toggle };
}

function Hall() {
  const { can } = useAuth();
  const board = useHallBoard();
  const b = board.data;
  const tick = useNow(15_000);
  // the clock of the server, moved on by the time since the answer came
  const now = b ? Date.parse(b.as_of) + Math.max(0, tick - board.dataUpdatedAt) : tick;
  const end = useShiftEnd(b?.business_date, now);
  const shift = !b ? (board.isPending ? "…" : "—") : b.shift_title_fa ?? (b.lines.some((l) => l.state !== "NO_SHIFT") ? "چند شیفت" : "باز نیست");
  const { ref, full, refused, toggle } = useFullScreen();
  return (
    <div className={full ? "page p5page p5fit p7hall p7hall--full" : "page p5page p5fit p7hall"} ref={ref} data-testid="hall-page">
      <PageHead
        page={OWNER_LINE}
        title={TITLE}
        lead="وضعیت و هشدار هر خط برای دیدن از دور، بدون نام افراد، مشتری، سریال و قیمت."
        actions={
          <>
            {full ? null : (
              <PageInfoButtons
                help={<p>هر کارت یک خط است: در حال کار، متوقف یا بدون شیفت باز. هشدارها فقط توقف باز، خرابی ماشین و توقف کیفی است. درصد تحقق تا رسیدن عدد SWU خالی می‌ماند (DEC-113). داده هر ۳۰ ثانیه تازه می‌شود و ساعت آن بالای کارت‌هاست.</p>}
                owner="تولید"
                sources={[
                  { label: "وضعیت خط", detail: "شیفت باز امروز و توقف‌های باز" },
                  { label: "هشدارها", detail: "توقف‌ها، خرابی ماشین و دسته‌های در توقف کیفی" },
                  { label: "حدود نمایش", detail: "DEC-121 (موقت): نام، مشتری، سریال، قیمت و تعداد هرگز از سرور برای این تابلو فرستاده نمی‌شود" },
                ]}
              />
            )}
            <button type="button" className="btn btn--primary btn--compact" onClick={() => void toggle()} aria-pressed={full} data-testid="full-screen">{full ? "خروج از تمام‌صفحه" : "نمایش تمام‌صفحه آزمایشی"}</button>
          </>
        }
      />
      {full ? null : (
        <nav className="pagetabs" aria-label="صفحه‌های تولید" data-testid="p7-tabs">
          {TABS.map(([href, label, perm]) => (href === null ? <span key={label} className="pagetabs__item" aria-current="page">{label}</span> : can(perm) ? <a key={label} href={href} className="pagetabs__item">{label}</a> : null))}
        </nav>
      )}
      <OfflineStrip />
      {refused ? <p className="p6warn" role="status" data-testid="full-refused">مرورگر اجازه تمام‌صفحه نداد؛ کلید F11 را بزنید.</p> : null}
      <ul className="kpis" data-fid="kpis" aria-label="خلاصه سالن">
        <Kpi label="شیفت فعلی" value={<span className="p7hall__shift" title={shift}>{shift}</span>} note={b ? formatJalaliDate(b.business_date) : "—"} testId="kpi-shift" />
        <Kpi label="تحقق کل خروجی" value={<NoSwu />} note="منتظر عدد SWU" testId="kpi-achieved" />
        <Kpi label="سریال‌های در خطر" value={<span className="p7none">تعیین نشده</span>} note="تعریف «در خطر» داده نشده" tone="critical" testId="kpi-risk" />
        <Kpi label="مانده شیفت" value={end ? remaining(Date.parse(end) - now) : "—"} note={end ? `پایان ساعت ${clockFa(end)}` : end === null ? "پایان مشترک ندارد" : "ساعت:دقیقه"} testId="kpi-left" />
      </ul>
      <Wall board={board} full={full} />
      <div className="p7hall__pair">
        <Section fid="hall-alerts" title="هشدارهای مهم سالن" titleId="hall-alerts-title" testId="hall-alerts">
          <DataView query={board} loading="در حال دریافت هشدارها…" errorTitle="هشدارها دریافت نشد">
            {(d) => <Alerts board={d} />}
          </DataView>
        </Section>
        <Section fid="public-data" title="داده مجاز برای نمایشگر عمومی" titleId="hall-public" testId="hall-public-data">
          <ul className="p7hall__notes">
            <li><strong>مجاز</strong><span>وضعیت خط، توقف و هشدار تولید، شیفت و مانده آن، و زمان داده.</span></li>
            <li><strong>غیرمجاز</strong><span>نام و کارکرد افراد، مشتری، سریال، قیمت، حقوق و تعداد هر خط.</span></li>
          </ul>
        </Section>
      </div>
    </div>
  );
}

function remaining(ms: number): string {
  const m = Math.max(0, Math.floor(ms / 60_000));
  return toFaDigits(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
}

function Wall({ board, full }: { board: ReturnType<typeof useHallBoard>; full: boolean }) {
  const lines = board.data?.lines ?? [];
  const pages = Math.max(1, Math.ceil(lines.length / PER_PAGE));
  const [picked, setPicked] = useState(0);
  const page = picked % pages;
  useEffect(() => {
    if (!full || pages < 2) return undefined;
    const t = setInterval(() => { setPicked((x) => x + 1); }, TURN_MS);
    return () => { clearInterval(t); };
  }, [full, pages, setPicked]);
  const range = (i: number) => {
    const last = Math.min(lines.length, (i + 1) * PER_PAGE);
    return i * PER_PAGE + 1 === last ? `خط ${toFaDigits(last)}` : `${toFaDigits(i * PER_PAGE + 1)} تا ${toFaDigits(last)}`;
  };
  return (
    <Section fid="wall" title="تابلوی خوانا از فاصله دور" titleId="hall-wall" testId="hall-wall" extra={<DataTime query={board} at={board.data?.as_of} />}>
      <div className="p7hall__bar">
        {pages > 1 ? <ToggleBar value={String(page)} options={Array.from({ length: pages }, (_, i) => ({ id: String(i), label: range(i) }))} onChange={(v) => { setPicked(Number(v)); }} label="خط‌های این صفحه تابلو" testId="hall-pages" /> : null}
        <ul className="p7hall__key" aria-label="راهنمای رنگ">
          <li className="p7hall__key--plan" title="تا رسیدن عدد SWU هیچ خطی این رنگ را نمی‌گیرد (DEC-113).">طبق برنامه</li>
          <li className="p7hall__key--run">در جریان</li>
          <li className="p7hall__key--risk">ریسک</li>
        </ul>
      </div>
      <DataView query={board} loading="در حال دریافت خط‌ها…" errorTitle="تابلو دریافت نشد" isEmpty={(d) => d.lines.length === 0} empty={{ title: "خط فعالی در حوزه شما ثبت نشده است." }}>
        {() => (
          <ul className="p7hall__grid" aria-label="خط‌ها" data-testid="hall-grid">
            {lines.slice(page * PER_PAGE, (page + 1) * PER_PAGE).map((l) => <Line key={l.line_code} line={l} />)}
          </ul>
        )}
      </DataView>
      {board.data?.truncated ? <p className="field__hint">همه خط‌ها نشان داده نشده‌اند.</p> : null}
    </Section>
  );
}

function Line({ line }: { line: HallLine }) {
  const risk = line.state === "STOPPED" || line.alert_codes.length > 0;
  return (
    <li className={`p7hall__line p7hall__line--${risk ? "risk" : line.state === "RUNNING" ? "run" : "idle"}`} data-testid="hall-line" data-state={line.state}>
      <div className="p7hall__top"><h3>{line.line_title_fa}</h3><StatusChip {...toneLabel(HALL_STATE, line.state)} /></div>
      <strong className="p7hall__big" aria-label="تحقق: تعیین نشده">—</strong>
      <p className="p7hall__micro">تحقق SWU: <NoSwu />{line.alert_codes.length > 0 ? <> · <b>{alertsText(line)}</b></> : null}</p>
      <span className="p7bars__rail p7hall__rail" role="progressbar" aria-label={`تحقق ${line.line_title_fa}`} aria-valuemin={0} aria-valuemax={100} aria-valuetext="تعیین نشده"><span className="p7bars__fill" style={{ inlineSize: "0%" }} /></span>
    </li>
  );
}

const alertsText = (l: HallLine) => l.alert_codes.map((a) => HALL_ALERT[a] ?? a).join("، ");

function Alerts({ board }: { board: HallBoard }) {
  const hot = board.lines.filter((l) => l.alert_codes.length > 0);
  if (hot.length === 0) return <ul className="p7hall__notes"><li data-testid="hall-no-alert"><strong>هشداری نیست</strong><span>توقف باز، خرابی ماشین یا توقف کیفی ثبت نشده است.</span></li></ul>;
  return (
    <ul className="p7hall__notes">
      {hot.slice(0, 6).map((l) => <li key={l.line_code} data-testid="hall-alert"><strong>{l.line_title_fa}</strong><span>{alertsText(l)}</span></li>)}
      {hot.length > 6 ? <li><span>و {toFaDigits(hot.length - 6)} خط دیگر</span></li> : null}
    </ul>
  );
}

// Page 48 «تابلوی زنده عملکرد سالن تولید» (07.5; PHASE_07_DISCOVERY.md section 10; DEC-121 (a), APPROVED).
//   * getPublicProductionBoard answers with lines, their state and alerts: no person, serial, customer, quantity or price,
//     and nothing else is asked for the board; the page keeps to that also where the mockup shows more;
//   * the percent waits for the SWU number: «تعیین نشده»; «سریال‌های در خطر» has no approved definition: «تعیین نشده»;
//   * one shift a day: the mockup's «شیفت ۱ / ۲» does not exist; the buttons of that place turn the pages of the board
//     (four lines each);
//   * the page keeps the heights of the picture whatever the names and the number of lines are (REV-1161): names are never
//     cut, they get the whole width of their card; more alerts than fit scroll inside their panel, their number is in its head;
//   * the hall screen signs in with an account of its own that reaches this page only. Nobody can scroll a wall: everything
//     fits into the height of the screen, and the lines and the alerts that do not fit come page by page, turned by
//     themselves (REV-1162). This wall layout is on in the full screen of the button, with F11 and in a kiosk browser, and
//     for the account of the hall screen always, also after every new sign-in (REV-1221). Without room for it (phone,
//     tablet) the ordinary page stays, which can be scrolled; its lines turn by themselves for that account.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { PERM5 } from "../api/phase05";
import { g7, get7, K7, PERM7, type HallBoard, type HallLine } from "../api/phase07";
import { useAuth } from "../auth/context";
import { ForbiddenState } from "../components/DataView";
import { EmptyState } from "../components/States";
import { Kpi, PageHead, PageInfoButtons } from "../components/Phase02";
import { StatusChip } from "../components/StatusChip";
import { toFaDigits } from "../lib/format";
import { useMediaQuery, useNow } from "../lib/hooks";
import { formatJalaliDate } from "../lib/jalali";
import { toneLabel } from "../lib/labels";
import { clockFa, HALL_ALERT, HALL_STATE } from "../lib/labels07";
import { unread, type Source } from "../lib/queries07";
import { Section, ToggleBar } from "./phase05Shared";
import { DataTime, MessageBar, NoSwu, NOT_KNOWN, Read7, ScrollBox } from "./phase07Shared";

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
const ALERTS_PER_PAGE = 3; // wall layout only
const TURN_MS = 15_000;
/** Up to so many pages have a button each; more of them would need a second row, so they are turned one by one. */
const MAX_BUTTONS = 3;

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

/** Room for the wall layout at all; and in the ordinary window of the hall screen's account, where a tablet must stay readable. */
const ROOM = "(min-width: 1000px) and (min-height: 500px)";
const WALL_ROOM = "(min-width: 1280px) and (min-height: 560px), (min-width: 1080px) and (min-height: 1400px)";

/** `byBrowser`: full screen without the button (F11, kiosk). While the wall is on, the menu and the bars of the page are off
 * (class of the document, styles/phase07.css). */
function useWall(full: boolean, display: boolean) {
  const byBrowser = useMediaQuery("(display-mode: fullscreen)") && !full;
  const room = useMediaQuery(ROOM);
  const wide = useMediaQuery(WALL_ROOM);
  const wall = display && wide ? true : room && (full || byBrowser);
  useLayoutEffect(() => {
    document.documentElement.classList.toggle("p7wall", wall);
    return () => { document.documentElement.classList.remove("p7wall"); };
  }, [wall]);
  return { wall, byBrowser };
}

function Hall() {
  const { can, me, logout } = useAuth();
  const display = me?.user.account_kind === "DISPLAY";
  const board = useHallBoard();
  const b = board.data;
  const tick = useNow(15_000);
  // the clock of the server, moved on by the time since the answer came
  const now = b ? Date.parse(b.as_of) + Math.max(0, tick - board.dataUpdatedAt) : tick;
  const end = b?.shift_end_at ?? null; // null too when the lines end at different times (no invented common end)
  const shift = !b ? (board.isPending ? "…" : "—") : b.shift_title_fa ?? (b.lines.some((l) => l.state !== "NO_SHIFT") ? "چند شیفت" : "باز نیست");
  const { ref, full, refused, toggle } = useFullScreen();
  const { wall, byBrowser } = useWall(full, display);
  const failed = unread(board);
  const source: Source = { name: "تابلوی سالن", q: board };
  const hot = b ? alarmed(b).length : 0;
  return (
    <div className={wall ? "page p5page p5fit p7hall p7hall--full" : "page p5page p5fit p7hall"} ref={ref} data-testid="hall-page">
      <PageHead
        page={OWNER_LINE}
        title={TITLE}
        lead="وضعیت و هشدار هر خط برای دیدن از دور، بدون نام افراد، مشتری، سریال و قیمت."
        actions={
          <>
            {wall ? null : (
              <PageInfoButtons
                help={<p>هر کارت یک خط است: در حال کار، متوقف یا بدون شیفت باز. هشدارها فقط توقف باز، خرابی ماشین و توقف کیفی است. درصد تحقق تا رسیدن عدد SWU خالی می‌ماند. داده هر ۳۰ ثانیه تازه می‌شود و ساعت آن بالای کارت‌هاست.</p>}
                owner="تولید"
                sources={[
                  { label: "وضعیت خط", detail: "شیفت باز امروز و توقف‌های باز" },
                  { label: "هشدارها", detail: "توقف‌ها، خرابی ماشین و دسته‌های در توقف کیفی" },
                  { label: "حدود نمایش", detail: "نام، مشتری، سریال، قیمت و تعداد هرگز از سرور برای این تابلو فرستاده نمی‌شود" },
                ]}
              />
            )}
            {wall && display ? <button type="button" className="btn btn--outline btn--compact" onClick={() => void logout()} data-testid="wall-logout">خروج از حساب</button> : null}
            {byBrowser ? null : <button type="button" className="btn btn--primary btn--compact" onClick={() => void toggle()} aria-pressed={full} data-testid="full-screen">{full ? "خروج از تمام‌صفحه" : "نمایش تمام‌صفحه آزمایشی"}</button>}
          </>
        }
      />
      {wall ? null : (
        <nav className="pagetabs" aria-label="صفحه‌های تولید" data-testid="p7-tabs">
          {TABS.map(([href, label, perm]) => (href === null ? <span key={label} className="pagetabs__item" aria-current="page">{label}</span> : can(perm) ? <a key={label} href={href} className="pagetabs__item">{label}</a> : null))}
        </nav>
      )}
      <ul className="kpis" data-fid="kpis" aria-label="خلاصه سالن">
        <Kpi label="شیفت فعلی" value={<span className={shift.length > 60 ? "p7hall__shift p7hall__shift--longest" : shift.length > 14 ? "p7hall__shift p7hall__shift--long" : "p7hall__shift"}>{shift}</span>} note={b ? formatJalaliDate(b.business_date) : failed ? "دریافت نشد" : "—"} testId="kpi-shift" />
        <Kpi label="تحقق کل خروجی" value={<NoSwu />} note="منتظر عدد SWU" testId="kpi-achieved" />
        <Kpi label="سریال‌های در خطر" value={<span className="p7none">تعیین نشده</span>} note="تعریف «در خطر» داده نشده" tone="critical" testId="kpi-risk" />
        <Kpi label="مانده شیفت" value={end ? remaining(Date.parse(end) - now) : "—"} note={end ? `پایان ساعت ${clockFa(end)}` : b?.lines.some((l) => l.state !== "NO_SHIFT") ? "پایان مشترک ندارد" : failed ? "دریافت نشد" : "ساعت:دقیقه"} testId="kpi-left" />
      </ul>
      <Wall board={board} source={source} wall={wall} turning={wall || display} />
      <div className="p7hall__pair">
        <Section fid="hall-alerts" title="هشدارهای مهم سالن" titleId="hall-alerts-title" testId="hall-alerts" extra={hot > 0 ? <span className="p3pill" data-testid="hall-alerts-count">{toFaDigits(hot)} خط</span> : null}>
          <Read7 sources={[{ name: "هشدارها", q: board }]} loading="در حال دریافت هشدارها…">
            {(missing) => (b ? <>{missing}<Alerts board={b} wall={wall} /></> : missing)}
          </Read7>
        </Section>
        <Section fid="public-data" title="داده مجاز برای نمایشگر عمومی" titleId="hall-public" testId="hall-public-data">
          <ul className="p7hall__notes">
            <li><strong>مجاز</strong><span>وضعیت خط، توقف و هشدار تولید، شیفت و مانده آن، و زمان داده.</span></li>
            <li><strong>غیرمجاز</strong><span>نام و کارکرد افراد، مشتری، سریال، قیمت، حقوق و تعداد هر خط.</span></li>
          </ul>
        </Section>
      </div>
      <MessageBar>{refused ? <span data-testid="full-refused">مرورگر اجازه تمام‌صفحه نداد؛ کلید F11 را بزنید.</span> : null}</MessageBar>
    </div>
  );
}

function remaining(ms: number): string {
  const m = Math.max(0, Math.floor(ms / 60_000));
  return toFaDigits(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
}

/** The page of a list that is shown; `auto`: the next one comes by itself, also after somebody has turned it by hand. */
function useTurns(count: number, perPage: number, auto: boolean) {
  const pages = Math.max(1, Math.ceil(count / perPage));
  const [picked, setPicked] = useState(0);
  useEffect(() => {
    if (!auto || pages < 2) return undefined;
    const t = setTimeout(() => { setPicked((x) => x + 1); }, TURN_MS);
    return () => { clearTimeout(t); };
  }, [auto, pages, picked]);
  const page = picked % pages;
  return { page, pages, from: page * perPage, to: Math.min(count, (page + 1) * perPage), pick: setPicked };
}
const span = (from: number, to: number) => (from + 1 === to ? toFaDigits(to) : `${toFaDigits(from + 1)} تا ${toFaDigits(to)}`);

function LinePages({ count, turns }: { count: number; turns: ReturnType<typeof useTurns> }) {
  const { page, pages, from, to, pick } = turns;
  const label = "خط‌های این صفحه تابلو";
  if (pages < 2) return null;
  if (pages <= MAX_BUTTONS) {
    const name = (i: number) => {
      const last = Math.min(count, (i + 1) * PER_PAGE);
      return i * PER_PAGE + 1 === last ? `خط ${toFaDigits(last)}` : span(i * PER_PAGE, last);
    };
    return <ToggleBar value={String(page)} options={Array.from({ length: pages }, (_, i) => ({ id: String(i), label: name(i) }))} onChange={(v) => { pick(Number(v)); }} label={label} testId="hall-pages" />;
  }
  return (
    <div className="togglebar5 p7hall__turn" role="group" aria-label={label} data-testid="hall-pages">
      <button type="button" className="btn btn--outline btn--small" onClick={() => { pick(page + pages - 1); }} aria-label="خط‌های قبلی" data-testid="hall-prev">‹</button>
      <span data-testid="hall-range">{span(from, to)} از {toFaDigits(count)}</span>
      <button type="button" className="btn btn--outline btn--small" onClick={() => { pick(page + 1); }} aria-label="خط‌های بعدی" data-testid="hall-next">›</button>
    </div>
  );
}

/** From this length on a name needs the whole width of its card; the state then stands beside the figure. */
const LONG_NAME = 20;

function Wall({ board, source, wall, turning }: { source: Source; board: ReturnType<typeof useHallBoard>; wall: boolean; turning: boolean }) {
  const lines = board.data?.lines ?? [];
  const turns = useTurns(lines.length, PER_PAGE, turning);
  const wide = wall || lines.some((l) => l.line_title_fa.length > LONG_NAME); // all cards of the board alike
  return (
    <Section fid="wall" title="تابلوی خوانا از فاصله دور" titleId="hall-wall" testId="hall-wall" extra={<DataTime query={board} at={board.data?.as_of} />}>
      <div className="p7hall__bar">
        <LinePages count={lines.length} turns={turns} />
        <ul className="p7hall__key" aria-label="راهنمای رنگ">
          <li className="p7hall__key--plan" title="تا رسیدن عدد SWU هیچ خطی این رنگ را نمی‌گیرد.">طبق برنامه</li>
          <li className="p7hall__key--run">در جریان</li>
          <li className="p7hall__key--risk">ریسک</li>
        </ul>
      </div>
      <Read7 sources={[source]} loading="در حال دریافت خط‌ها…">
        {(missing) => (
          <>
            {missing}
            {board.data && lines.length === 0 ? <EmptyState title="خط فعالی در حوزه شما ثبت نشده است." /> : (
              <ul className={!board.data ? "p7hall__grid p7hall__grid--unread" : wide ? "p7hall__grid p7hall__grid--wide" : "p7hall__grid"} aria-label="خط‌ها" data-testid="hall-grid">
                {board.data ? lines.slice(turns.from, turns.to).map((l) => <Line key={l.line_code} line={l} />) : Array.from({ length: PER_PAGE }, (_, i) => <NoLine key={i} />)}
              </ul>
            )}
          </>
        )}
      </Read7>
      {board.data?.truncated ? <p className="field__hint">همه خط‌ها نشان داده نشده‌اند.</p> : null}
    </Section>
  );
}

/** The place of a line while the board could not be read: it says so, and no line is named. */
function NoLine() {
  return (
    <li className="p7hall__line p7hall__line--idle" data-testid="hall-line-unread">
      <div className="p7hall__body">
        <div className="p7hall__top"><h3>{NOT_KNOWN}</h3></div>
        <strong className="p7hall__big" aria-hidden="true">—</strong>
        <p className="p7hall__micro">وضعیت این خط از سرور نرسید.</p>
        <span className="p7bars__rail p7hall__rail" aria-hidden="true" />
      </div>
    </li>
  );
}

/** Longer names are set smaller, so that they stay whole in the same card. */
const nameSize = (name: string): string | undefined => (name.length > 100 ? "p7hall__name--l3" : name.length > 60 ? "p7hall__name--l2" : name.length > 34 ? "p7hall__name--l1" : undefined);

function Line({ line }: { line: HallLine }) {
  const risk = line.state === "STOPPED" || line.alert_codes.length > 0;
  return (
    <li className={`p7hall__line p7hall__line--${risk ? "risk" : line.state === "RUNNING" ? "run" : "idle"}`} data-testid="hall-line" data-state={line.state}>
      <div className="p7hall__body">
        <div className="p7hall__top"><h3 className={nameSize(line.line_title_fa)}>{line.line_title_fa}</h3><StatusChip {...toneLabel(HALL_STATE, line.state)} /></div>
        <strong className="p7hall__big" aria-label="تحقق: تعیین نشده">—</strong>
        <p className="p7hall__micro">تحقق SWU: <NoSwu />{line.alert_codes.length > 0 ? <> · <b>{alertsText(line)}</b></> : null}</p>
        <span className="p7bars__rail p7hall__rail" role="progressbar" aria-label={`تحقق ${line.line_title_fa}`} aria-valuemin={0} aria-valuemax={100} aria-valuetext="تعیین نشده"><span className="p7bars__fill" style={{ inlineSize: "0%" }} /></span>
      </div>
    </li>
  );
}

const alertsText = (l: HallLine) => l.alert_codes.map((a) => HALL_ALERT[a] ?? a).join("، ");
/** A stop or a broken machine is urgent, as on pages 22 and 28; a batch on quality hold waits for a decision. */
const urgent = (l: HallLine) => l.alert_codes.some((a) => a === "STOP_OPEN" || a === "MACHINE_DOWN");
/** The urgent ones first, otherwise in the order of the board (REV-2122). */
const alarmed = (b: HallBoard) => b.lines.filter((l) => l.alert_codes.length > 0).sort((x, y) => Number(urgent(y)) - Number(urgent(x)));

function Alerts({ board, wall }: { board: HallBoard; wall: boolean }) {
  const hot = alarmed(board);
  const turns = useTurns(hot.length, ALERTS_PER_PAGE, wall);
  if (hot.length === 0) return <ul className="p7hall__notes"><li data-testid="hall-no-alert"><strong>هشداری نیست</strong><span>توقف باز، خرابی ماشین یا توقف کیفی ثبت نشده است.</span></li></ul>;
  const list = (rows: readonly HallLine[]): ReactNode => (
    <ul className="p7hall__notes">
      {rows.map((l) => <li key={l.line_code} data-testid="hall-alert" data-urgent={urgent(l) ? "" : undefined}><strong>{l.line_title_fa}</strong><span>{alertsText(l)}</span></li>)}
    </ul>
  );
  if (wall) {
    return (
      <>
        {turns.pages > 1 ? <p className="p7hall__turned" data-testid="hall-alerts-range">هشدار {span(turns.from, turns.to)} از {toFaDigits(hot.length)}؛ بقیه به نوبت می‌آید.</p> : null}
        {list(hot.slice(turns.from, turns.to))}
      </>
    );
  }
  return (
    <ScrollBox className="p7hall__scroll" label="فهرست هشدارهای سالن" what="هشدار" items="li" urgent="[data-urgent]" testId="hall-alerts-list">{list(hot)}</ScrollBox>
  );
}

// PHASE_05 / 05.5 UI unit tests (components and pure helpers; the page flows run in e2e/phase05.spec.ts against the
// real stack). Every value is SYNTHETIC. Covered: exact decimal sums where an unknown part keeps the sum unknown
// (never 0), «نامشخص» for unknown minutes / shares, solver wording (never «بهینه» after a time limit), Tehran
// local time helpers, the WHAT_IF banner vs the committed label, TENTATIVE vs FIRM chips, the compact unverified
// constraint chip with its full list for screen readers, the accessible Gantt (region reachable by Tab, arrow keys /
// Home / End move between bars, Enter / click selects, accessible names contain the visible text), the PHASE_05
// page strip (current page marked) and the FastTrack approval closed by DEC-014 with its visible reason.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CLOSED5 } from "./api/phase05";
import { DisabledAction } from "./components/Phase02";
import { decShare, decSub, decSum, faDec, faDelta, localInputToUtc, minutesText, pctText, solverText, tehranDayStartIso, tehranIsoDate, tehranMidnight, UNKNOWN_MIN, utcToLocalInput } from "./lib/labels05";
import { FirmnessChip, Gantt, KindBadge, Minutes, P5Tabs, UnverifiedChips, WhatIfBanner, type GanttBar } from "./pages/phase05Shared";
import { barLabelFits } from "./pages/phase05Gantt";
import { LineLoad } from "./pages/PlanningTowerPage";

describe("labels05 decimals: exact, unknown stays unknown", () => {
  it("sums decimal text exactly and returns null for an empty list or any unknown part", () => {
    expect(decSum(["0.1", "0.2"])).toBe("0.3");
    expect(decSum(["240", "-40.5"])).toBe("199.5");
    expect(decSum([])).toBeNull();
    expect(decSum(["10", null])).toBeNull();
    expect(decSum(["10", "abc"])).toBeNull();
    expect(decSub("10", null)).toBeNull();
    expect(decSub("10", "2.25")).toBe("7.75");
  });
  it("never turns unknown into 0 in shares, minutes and percentages", () => {
    expect(decShare("10", "0")).toBeNull();
    expect(decShare(null, "10")).toBeNull();
    expect(decShare("30", "120")).toBe(0.25);
    expect(pctText(null)).toBe("نامشخص");
    expect(pctText(0.25)).toBe("۲۵٪");
    expect(minutesText(null, "person")).toBe(UNKNOWN_MIN);
    expect(minutesText(undefined, "machine")).toBe(UNKNOWN_MIN);
    expect(minutesText("1200", "person")).toBe("۱٬۲۰۰ نفر-دقیقه");
    expect(minutesText("30", "machine")).toBe("۳۰ ماشین-دقیقه");
  });
  it("formats signed deltas with Persian digits", () => {
    expect(faDec("1234.5")).toBe("۱٬۲۳۴٫۵");
    expect(faDelta("240")).toBe("+۲۴۰");
    expect(faDelta("-40")).toBe("−۴۰");
    expect(faDelta(null)).toBeNull();
  });
});

describe("labels05 solver wording", () => {
  it("states optimality only when proven, and the gap otherwise", () => {
    expect(solverText(null, null, null)).toBe("هنوز نتیجه‌ای ندارد");
    expect(solverText("OPTIMAL", "SOLVED", null)).toBe("بهینه (اثبات‌شده)");
    // a time limit is never reported as optimal (TC14)
    expect(solverText("OPTIMAL", "TIME_LIMIT", "0.05")).toContain("بهینگی اثبات نشده");
    expect(solverText("FEASIBLE", "TIME_LIMIT", "0.05")).toContain("۵٫۰٪");
    expect(solverText("FEASIBLE", "TIME_LIMIT", null)).toContain("فاصله نامشخص");
    expect(solverText("INFEASIBLE", null, null)).toBe("ناممکن با محدودیت‌های فعلی");
  });
});

describe("labels05 Tehran time (UTC stored, Asia/Tehran displayed)", () => {
  it("maps Tehran wall time to UTC and back", () => {
    expect(localInputToUtc("2030-03-04T08:00")).toBe("2030-03-04T04:30:00Z");
    expect(localInputToUtc("")).toBeNull();
    expect(utcToLocalInput("2030-03-04T04:30:00Z")).toBe("2030-03-04T08:00");
    expect(tehranDayStartIso("2030-03-04")).toBe("2030-03-03T20:30:00Z");
    // 23:00 UTC is already the next day in Tehran
    const late = Date.parse("2030-03-04T23:00:00Z");
    expect(tehranIsoDate(late)).toBe("2030-03-05");
    expect(new Date(tehranMidnight(late)).toISOString()).toBe("2030-03-04T20:30:00.000Z");
  });
});

describe("scenario kind, firmness and unverified constraints", () => {
  it("labels a WHAT_IF result as never committing, and a candidate differently", () => {
    const { unmount } = render(<WhatIfBanner kind="WHAT_IF" />);
    expect(screen.getByTestId("whatif-banner")).toHaveTextContent("تعهد نمی‌سازد");
    unmount();
    render(<WhatIfBanner kind="COMMIT_CANDIDATE" />);
    expect(screen.queryByTestId("whatif-banner")).toBeNull();
    expect(screen.getByTestId("commit-banner")).toHaveTextContent("نامزد تعهد");
  });
  it("shows the kind badge text from the API kind", () => {
    render(<KindBadge kind="WHAT_IF_UNVERIFIED" />);
    expect(screen.getByTestId("scenario-kind")).toHaveTextContent("فقط مقایسه");
  });
  it("distinguishes TENTATIVE and FIRM commitments", () => {
    render(
      <>
        <FirmnessChip firmness="TENTATIVE" />
        <FirmnessChip firmness="FIRM" />
      </>,
    );
    expect(screen.getByTestId("firmness-tentative")).toHaveTextContent("موقت (TENTATIVE)");
    expect(screen.getByTestId("firmness-firm")).toHaveTextContent("قطعی (FIRM)");
  });
  it("compact unverified chip: a count, the full list in its title and for screen readers", () => {
    render(<UnverifiedChips items={["MATERIAL", "QUALITY_HOLD", "WIP_PROGRESS"]} compact />);
    const chip = screen.getByTestId("unverified-chips");
    expect(chip).toHaveTextContent("۳ قید بررسی‌نشده");
    expect(chip).toHaveAttribute("title", "مواد هنوز بررسی نشده، کیفیت هنوز بررسی نشده، پیشرفت هنوز بررسی نشده");
    expect(chip).toHaveTextContent("مواد هنوز بررسی نشده");
  });
  it("no unverified constraint -> nothing rendered", () => {
    const { container } = render(<UnverifiedChips items={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
  it("unknown minutes are marked, never shown as 0", () => {
    render(<Minutes value={null} unit="person" testId="m" />);
    expect(screen.getByTestId("m")).toHaveAttribute("data-unknown", "true");
    expect(screen.getByTestId("m")).toHaveTextContent("نامشخص");
  });
});

describe("accessible Gantt", () => {
  const from = Date.parse("2030-03-04T04:30:00Z");
  const to = from + 4 * 3_600_000;
  const bar = (i: number, tone: GanttBar["tone"] = "plan"): GanttBar => ({
    id: `b${String(i)}`,
    lane: "L1",
    start: from + i * 3_600_000,
    end: from + (i + 1) * 3_600_000 - 60_000,
    label: `۱۰ · SYN${String(i)}`,
    describe: `سریال ساختگی ${String(i)}، عملیات ۱۰`,
    tone,
  });
  it("is a keyboard-reachable region; arrows, Home and End move between bars; Enter selects", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<Gantt lanes={[{ key: "L1", label: "خط ساختگی ۱", sub: "۳ عملیات" }]} bars={[bar(0), bar(1), bar(2, "frozen")]} from={from} to={to} label="برنامه ساختگی" testId="g" onSelect={onSelect} selected={null} />);
    const region = screen.getByRole("region", { name: "برنامه ساختگی" });
    expect(region).toHaveAttribute("tabindex", "0");
    const bars = screen.getAllByTestId("gantt-bar");
    expect(bars).toHaveLength(3);
    // the accessible name starts with the visible text (WCAG 2.5.3) and carries the full description
    expect(bars[0]).toHaveAccessibleName("۱۰ · SYN0 — سریال ساختگی 0، عملیات ۱۰");
    bars[0]?.focus();
    await user.keyboard("{ArrowLeft}");
    expect(bars[1]).toHaveFocus();
    await user.keyboard("{End}");
    expect(bars[2]).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(bars[1]).toHaveFocus();
    await user.keyboard("{Home}");
    expect(bars[0]).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith("b0");
    expect(bars[2]).toHaveClass("gbar--frozen");
  });
  it("paints a bar label only when it fits; a narrow bar keeps its name in aria-label and title (REV-0552)", () => {
    const span = 3 * 24 * 3_600_000; // the 3-day window of page 31 at 1440
    const wide: GanttBar = { ...bar(0), end: from + 12 * 3_600_000 };
    const narrow: GanttBar = { ...bar(1), start: from + 13 * 3_600_000, end: from + 13 * 3_600_000 + 20 * 60_000 };
    render(<Gantt lanes={[{ key: "L1", label: "خط ساختگی ۱" }]} bars={[wide, narrow]} from={from} to={from + span} label="برنامه ساختگی" />);
    const [w, n] = screen.getAllByTestId("gantt-bar");
    expect(w).toHaveTextContent("۱۰ · SYN0");
    expect(w).not.toHaveClass("gbar--compact");
    expect(n?.textContent).toBe("");
    expect(n?.querySelector(".gbar__text")).toBeNull();
    expect(n).toHaveClass("gbar--compact");
    expect(n).toHaveAccessibleName("۱۰ · SYN1 — سریال ساختگی 1، عملیات ۱۰");
    expect(n).toHaveAttribute("title", "سریال ساختگی 1، عملیات ۱۰");
    expect(barLabelFits(1, "۱۰ · 0123ab")).toBe(false);
    expect(barLabelFits(25, "۱۰ · 0123ab")).toBe(true);
  });
  it("marks the selected bar as pressed", () => {
    render(<Gantt lanes={[{ key: "L1", label: "خط ساختگی ۱" }]} bars={[bar(0), bar(1)]} from={from} to={to} label="برنامه ساختگی" selected="b1" />);
    const bars = screen.getAllByTestId("gantt-bar");
    expect(bars[0]).toHaveAttribute("aria-pressed", "false");
    expect(bars[1]).toHaveAttribute("aria-pressed", "true");
  });
});

describe("page strip and closed operations", () => {
  it("marks the current PHASE_05 page and links the others", () => {
    render(<P5Tabs current="schedule" />);
    const nav = screen.getByRole("navigation", { name: "صفحه‌های برنامه‌ریزی ظرفیت" });
    expect(nav.querySelector('[aria-current="page"]')).toHaveTextContent("زمان‌بندی (۳۱)");
    expect(screen.getByRole("link", { name: "ماشین‌ها و توقف (۵۱)" })).toHaveAttribute("href", "#/maintenance/machines");
    expect(screen.queryByRole("link", { name: "زمان‌بندی (۳۱)" })).toBeNull();
  });
  it("the FastTrack approval is visibly disabled with the DEC-014 reason (rule not approved)", () => {
    render(<DisabledAction label="تأیید مسیر سریع" reason={CLOSED5.fasttrackApprove.reason} testId="ft-approve" />);
    const b = screen.getByTestId("ft-approve");
    expect(b).toBeDisabled();
    expect(b).toHaveAttribute("title", expect.stringContaining("DEC-014"));
    expect(b).toHaveAccessibleDescription(CLOSED5.fasttrackApprove.reason);
    expect(CLOSED5.fasttrackApprove.decision).toBe("DEC-014");
  });
});

describe("page 3 with many lines (REV-1058)", () => {
  const row = (n: number, demand: string, available: string | null) => ({ line_id: `line-${String(n)}`, demand_person_min: demand, available_person_min: available });
  const tower = (line_load: unknown[]) => ({ isPending: false, isError: false, data: { line_load }, dataUpdatedAt: Date.now() }) as unknown as Parameters<typeof LineLoad>[0]["tower"];
  const names = [1, 2, 3, 4, 5, 6].map((n) => ({ line_id: `line-${String(n)}`, title_fa: `خط ${String(n)}` })) as unknown as Parameters<typeof LineLoad>[0]["lines"];
  const shown = () => screen.getAllByTestId("line-load-row").map((x) => x.querySelector("strong")?.textContent);

  it("up to four lines: as before, in the order of the server, without a button", () => {
    render(<LineLoad tower={tower([row(1, "10", "100"), row(2, "90", "100")])} lines={names} />);
    expect(shown()).toEqual(["خط 1", "خط 2"]);
    expect(screen.queryByTestId("line-load-more")).toBeNull();
  });

  it("more lines: the four fullest, what is unknown before them, how many are not shown, and all on request", async () => {
    render(<LineLoad tower={tower([row(1, "0", "100"), row(2, "10", "100"), row(3, "120", "100"), row(4, "50", "100"), row(5, "5", null), row(7, "0", null), row(6, "20", "100")])} lines={names} />);
    expect(shown()).toEqual(["خط 5", "خط 3", "خط 4", "خط 6"]);
    expect(screen.getByTestId("line-load-more")).toHaveTextContent("۳ خط دیگر");
    await userEvent.setup().click(screen.getByTestId("line-load-more"));
    expect(shown()).toHaveLength(7);
  });
});

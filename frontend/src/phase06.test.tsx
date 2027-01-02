// PHASE_06 / 06.5 UI unit tests (components and pure helpers; the page flows run in e2e/phase06.spec.ts against the
// real stack). Every value is SYNTHETIC. Covered: the WH-01 snapshot banner (FRESH / STALE / UNKNOWN, the threshold
// basis incl. TECHNICAL_DEFAULT, the SAME_AS_OF flag, the open decisions; compact mode keeps them in the tooltip),
// the gate note «در انتظار تصمیم DEC-xxx», the honest PLANNED state, the 409 RULE_NOT_APPROVED inline message with the
// Persian decision topic, a PHASE_06 refusal reason in Persian, and the quantity helpers (unknown is «نامشخص», never 0).
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ApiError } from "./api/client";
import { GATED6, PLANNED6, type SnapshotBanner } from "./api/phase06";
import { ActionError } from "./components/ActionError";
import { countOf, gateText, positive, qty, REASON6, scalarText, shortId } from "./lib/labels06";
import { FreshnessBanner, GateNote, PlannedState } from "./pages/phase06Shared";

const AS_OF = "2026-12-20T06:30:00Z";
const base: SnapshotBanner = {
  snapshot_id: "00000000-0000-4000-8000-000000000001",
  as_of: AS_OF,
  freshness: "FRESH",
  threshold_hours: "24",
  threshold_basis: "PARAMETER",
  threshold_configured: true,
  flags: [],
  blocked_by_decisions: [],
};

describe("WH-01 snapshot banner", () => {
  it("FRESH: date, freshness chip, threshold basis; no flag", () => {
    render(<FreshnessBanner banner={base} />);
    const b = screen.getByTestId("snapshot-banner");
    expect(b).toHaveAttribute("data-freshness", "FRESH");
    expect(screen.getByTestId("snapshot-freshness")).toHaveTextContent("تازه");
    expect(screen.getByTestId("snapshot-basis")).toHaveTextContent("پارامتر مصوب");
    expect(screen.getByTestId("snapshot-basis")).toHaveTextContent("۲۴ ساعت");
    expect(screen.queryByTestId("snapshot-flag-same_as_of")).toBeNull();
  });
  it("STALE with TECHNICAL_DEFAULT and SAME_AS_OF shows both visibly, and the open decisions", () => {
    render(<FreshnessBanner banner={{ ...base, freshness: "STALE", threshold_basis: "TECHNICAL_DEFAULT", threshold_configured: false, flags: ["SAME_AS_OF"], blocked_by_decisions: ["DEC-016"] }} />);
    expect(screen.getByTestId("snapshot-banner")).toHaveAttribute("data-freshness", "STALE");
    expect(screen.getByTestId("snapshot-freshness")).toHaveTextContent("کهنه");
    expect(screen.getByTestId("snapshot-basis")).toHaveTextContent("پیش‌فرض فنی");
    expect(screen.getByTestId("snapshot-basis")).not.toHaveTextContent("TECHNICAL_DEFAULT");
    expect(screen.getByTestId("snapshot-basis")).toHaveAttribute("data-basis", "TECHNICAL_DEFAULT");
    expect(screen.getByTestId("snapshot-flag-same_as_of")).toHaveTextContent("هم‌تاریخ با Snapshot دیگر");
    expect(screen.getByTestId("snapshot-decisions")).toHaveTextContent("DEC-016");
  });
  it("UNKNOWN without any snapshot says so (never a made-up date)", () => {
    render(<FreshnessBanner banner={{ ...base, snapshot_id: null, as_of: null, freshness: "UNKNOWN", threshold_hours: null, threshold_basis: "UNKNOWN" }} />);
    expect(screen.getByTestId("snapshot-banner")).toHaveAttribute("data-freshness", "UNKNOWN");
    expect(screen.getByTestId("snapshot-banner")).toHaveTextContent("ثبت‌شده‌ای نیست");
    expect(screen.getByTestId("snapshot-freshness")).toHaveTextContent("نامعلوم");
  });
  it("06.8: a decision the server still names but that is APPROVED (DEC-016 (c)) is not shown as pending", () => {
    render(<FreshnessBanner banner={{ ...base, threshold_basis: "TECHNICAL_DEFAULT", threshold_configured: false, blocked_by_decisions: ["DEC-016", "DEC-099"] }} />);
    const d = screen.getByTestId("snapshot-decisions");
    expect(d).toHaveTextContent("DEC-016 مصوب است");
    expect(d).toHaveTextContent("پیش‌فرض فنی");
    // 06.8 final wiring: every gate decision is APPROVED; an id outside the table (open P1 DEC-099) stays pending
    expect(d).toHaveTextContent("در انتظار تصمیم DEC-099");
    expect(d).not.toHaveTextContent("در انتظار تصمیم DEC-016");
  });
  it("compact: the basis stays visible, the decisions move to the tooltip", () => {
    render(<FreshnessBanner compact banner={{ ...base, threshold_basis: "TECHNICAL_DEFAULT", blocked_by_decisions: ["DEC-016"] }} />);
    expect(screen.getByTestId("snapshot-basis")).toHaveTextContent("پیش‌فرض فنی");
    expect(screen.getByTestId("snapshot-basis")).not.toHaveTextContent("TECHNICAL_DEFAULT");
    expect(screen.queryByTestId("snapshot-decisions")).toBeNull();
    expect(screen.getByTestId("snapshot-banner")).toHaveAttribute("title", expect.stringContaining("DEC-016") as string);
  });
});

describe("gates, PLANNED operations and refusals", () => {
  it("GateNote names every decision; full mode adds the Persian topic, compact keeps it in the tooltip", () => {
    const { unmount } = render(<GateNote decisions={["DEC-017", "DEC-096"]} />);
    expect(screen.getByTestId("gate-note")).toHaveTextContent("DEC-017");
    expect(screen.getByTestId("gate-note")).toHaveTextContent("DEC-096");
    expect(screen.getByTestId("gate-note")).toHaveTextContent("جدول تبدیل واحد مواد");
    unmount();
    render(<GateNote compact decisions={["DEC-098"]} testId="g" />);
    expect(screen.getByTestId("g")).toHaveTextContent("DEC-098");
    expect(screen.getByTestId("g")).toHaveAttribute("title", "بستن یا لغو پرونده GAP");
    expect(gateText(["DEC-101"])).toBe("DEC-101: نمایش سلول‌های خام و متن فرمول");
  });
  it("GateNote renders nothing for an open gate", () => {
    const { container } = render(<GateNote decisions={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
  it("06.8 final wiring: every gate the employer opened renders no note", () => {
    for (const op of ["accountSourceSnapshot", "createReconciliation", "issueSeparation", "postMaterialReturn", "postOpeningBalance", "postMaterialReceipt", "reserveSeparation", "setLotGrade", "closeGapCase", "cancelGapCase", "allocateGapReceipt", "listRawCells", "startRequirementRun"]) {
      const { container, unmount } = render(<GateNote decisions={GATED6[op] ?? []} />);
      expect(container, op).toBeEmptyDOMElement();
      unmount();
    }
    expect(GATED6).toEqual({});
  });
  it("PlannedState is an honest «not available yet» with the contract's reason, no data", () => {
    render(<PlannedState title="فهرست اجراهای نیاز" reason={PLANNED6.listRequirementRuns ?? ""} />);
    expect(screen.getByTestId("planned-state")).toHaveTextContent("فهرست اجراهای نیاز — هنوز در دسترس نیست.");
    expect(screen.getByTestId("planned-state")).toHaveTextContent("ساخته نشده");
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("409 RULE_NOT_APPROVED names the decision id and its Persian topic", () => {
    render(<ActionError error={new ApiError({ kind: "problem", status: 409, code: "RULE_NOT_APPROVED", decisionId: "DEC-096", requestId: "syn-req-1" })} />);
    expect(screen.getByTestId("rule-blocked")).toHaveTextContent("این قاعده هنوز تصویب نشده است (DEC-096)");
    expect(screen.getByTestId("rule-blocked-topic")).toHaveTextContent("قاعده گرید و مالکیت لات");
  });
  it("PHASE_06 refusal reasons have Persian text", () => {
    expect(REASON6.QUANTITY_FORMAT).toMatch(/مقدار/);
    expect(REASON6.UOM_MISMATCH).toMatch(/واحد/);
  });
});

describe("labels06 quantities: unknown is never 0", () => {
  it("formats decimal text with Persian digits and its unit", () => {
    expect(qty("12.5", "M")).toMatch(/^۱۲.۵ M$/);
    expect(qty(null, "M")).toBe("نامشخص");
    expect(qty(undefined)).toBe("نامشخص");
  });
  it("positive / countOf / shortId / scalarText", () => {
    expect(positive("0")).toBe(false);
    expect(positive("0.001")).toBe(true);
    expect(positive("-1")).toBe(false);
    expect(positive("abc")).toBe(false);
    expect(positive(null)).toBe(false);
    expect(countOf(null)).toBe("—");
    expect(countOf(3)).toBe("۳");
    expect(countOf(3, true)).toBe("…");
    expect(shortId("abcdef0123456789")).toBe("abcdef01");
    expect(shortId(null)).toBe("—");
    expect(scalarText(5)).toBe("5");
    expect(scalarText({ a: 1 })).toBe("—");
  });
});

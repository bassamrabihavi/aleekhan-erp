// 04.5: a modal whose focused submit button became disabled (focus dropped to <body>) still answers the keyboard:
// Escape closes the topmost modal only, Tab brings the focus back inside. Found by the PHASE_04 E2E (OPC cycle
// refusal dialog could not be closed with Escape after the refused submit).
import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { Dialog } from "./Dialog";

describe("Dialog with the focus lost to <body>", () => {
  it("Escape closes it and Tab returns the focus inside", () => {
    const onClose = vi.fn();
    render(
      <Dialog title="آزمون" onClose={onClose} testId="dlg">
        <button type="button">اول</button>
      </Dialog>,
    );
    (document.activeElement as HTMLElement | null)?.blur();
    expect(document.activeElement).toBe(document.body);
    fireEvent.keyDown(document.body, { key: "Tab" });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "اول" }));
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("only the topmost modal reacts; a focused element elsewhere is left alone", () => {
    const outer = vi.fn();
    const inner = vi.fn();
    render(
      <>
        <Dialog title="بیرونی" onClose={outer}>
          <button type="button">ب</button>
        </Dialog>
        <Dialog title="درونی" onClose={inner}>
          <button type="button">د</button>
        </Dialog>
      </>,
    );
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(inner).toHaveBeenCalledTimes(1);
    expect(outer).not.toHaveBeenCalled();
  });

  it("closeOnEscape=false keeps it open", () => {
    const onClose = vi.fn();
    render(
      <Dialog title="رمز یک‌بار مصرف" onClose={onClose} closeOnEscape={false}>
        <button type="button">ادامه</button>
      </Dialog>,
    );
    (document.activeElement as HTMLElement | null)?.blur();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(onClose).not.toHaveBeenCalled();
  });
});

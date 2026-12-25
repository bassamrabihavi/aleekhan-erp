// Accessible modal: role="dialog" + aria-modal, labelled by its title, focus moved inside on open, Tab kept
// inside, Escape closes, focus returned on close to the opener, or to the dialog below when the opener is gone.
import { useEffect, useId, useRef, type ReactNode } from "react";

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  testId?: string;
  /** Escape / backdrop close disabled (e.g. while a one-time password is shown). */
  closeOnEscape?: boolean;
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Dialog({ title, onClose, children, testId, closeOnEscape = true }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const box = ref.current;
    const first = box?.querySelector<HTMLElement>(FOCUSABLE);
    (first ?? box)?.focus();
    return () => {
      opener?.focus();
      // REV-1932: the opener may be gone or disabled by what was done here; then the dialog below gets the focus
      if (document.activeElement !== null && document.activeElement !== document.body) return;
      const modals = document.querySelectorAll<HTMLElement>('[role="dialog"][aria-modal="true"]');
      const below = modals[modals.length - 1];
      (below?.querySelector<HTMLElement>(FOCUSABLE) ?? below)?.focus();
    };
  }, []);

  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const handler = (e: KeyboardEvent): void => {
      onKeyDown(e, box, closeOnEscape, () => {
        onCloseRef.current();
      });
    };
    // 04.5: a submit button that becomes disabled while its request runs drops the focus to <body> (the browser
    // does not move it anywhere else). The modal must still answer the keyboard: while nothing has focus and this
    // is the topmost modal, Escape closes it and Tab brings the focus back inside.
    const orphan = (e: KeyboardEvent): void => {
      const active = document.activeElement;
      if (active && active !== document.body && active !== document.documentElement) return;
      const modals = document.querySelectorAll('[role="dialog"][aria-modal="true"]');
      if (modals[modals.length - 1] !== box) return;
      if (e.key === "Escape" && closeOnEscape) {
        e.preventDefault();
        onCloseRef.current();
      } else if (e.key === "Tab") {
        e.preventDefault();
        (box.querySelector<HTMLElement>(FOCUSABLE) ?? box).focus();
      }
    };
    box.addEventListener("keydown", handler);
    document.addEventListener("keydown", orphan);
    return () => {
      box.removeEventListener("keydown", handler);
      document.removeEventListener("keydown", orphan);
    };
  }, [closeOnEscape]);

  return (
    <div className="dialog-backdrop">
      <div
        ref={ref}
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        data-testid={testId}
      >
        <h2 id={titleId} className="dialog__title">
          {title}
        </h2>
        {children}
      </div>
    </div>
  );
}

function onKeyDown(e: KeyboardEvent, box: HTMLElement, closeOnEscape: boolean, close: () => void): void {
  if (e.key === "Escape" && closeOnEscape) {
    e.stopPropagation();
    close();
    return;
  }
  if (e.key !== "Tab") return;
  const items = Array.from(box.querySelectorAll<HTMLElement>(FOCUSABLE));
  if (items.length === 0) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last?.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first?.focus();
  }
}

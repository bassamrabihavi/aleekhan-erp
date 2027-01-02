// The writes of a PHASE_07 page (07.5): one intent at a time (useIntent), and what the server said about the last one.
import { useCallback, useEffect, useRef, useState } from "react";

import type { CommandOutcome } from "../api/phase07";
import { useIntent, type Meaning, type Next } from "./useIntent";

export type Save = (what: string, done: string | ((out: unknown) => string), fn: (key: string) => Promise<unknown>, next?: Next) => Promise<boolean>;
export interface Notice {
  text: string;
  warn?: boolean;
}

/** The number of the posting (LedgerPostingResult), short, as the person can quote it to the supervisor. */
function receiptOf(out: unknown): string | null {
  const data = (out as { data?: { transaction_id?: unknown } } | undefined)?.data;
  return typeof data?.transaction_id === "string" ? data.transaction_id.slice(0, 8).toUpperCase() : null;
}

/** The dialog closes at the success, when its button on the page is still off, so the browser loses the focus. It goes
 * back to that button as soon as the lists are fresh, unless the person has moved on (keyboard use, REV-1072). */
function useFocusBack(settling: boolean): void {
  const last = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const keep = (e: FocusEvent) => {
      if (e.target instanceof HTMLElement && !e.target.closest('[role="dialog"], .p7bar')) last.current = e.target;
    };
    document.addEventListener("focusin", keep);
    return () => { document.removeEventListener("focusin", keep); };
  }, []);
  const before = useRef(false);
  useEffect(() => {
    if (before.current && !settling && document.activeElement === document.body) last.current?.focus();
    before.current = settling;
  }, [settling]);
}

/** One write of a page: `save` runs it as one intent; its dialog closes when the server has it and stays open with the
 * reason when not. Also after «ارسال دوباره» the page says what was saved, with the receipt number; after «رها کردن» it
 * says whether the server had it. `follow`: this page takes the next step of its own writes; also when the write was made
 * before the person left the page and came back. Any other page says where the step is found. */
export function useSaver(close: () => void, follow?: { page: string; open: (step: unknown) => void }) {
  const [saved, setSaved] = useState<Notice | null>(null);
  const onSaved = useCallback((m: Meaning, out: unknown) => {
    const id = receiptOf(out);
    const text = typeof m.done === "string" ? m.done : m.done(out);
    const here = m.next !== undefined && m.next.page === follow?.page;
    const said = m.next && !here ? `${text} ${m.next.hint}` : text;
    setSaved({ text: id ? `${said} شماره رسید: ${id}` : said });
    close();
    if (m.next && here) follow.open(m.next.step(out));
  }, [close, follow]);
  const onDropped = useCallback((m: Meaning, state: CommandOutcome["state"]) => {
    setSaved(state === "RECORDED" ? { text: `«${m.what}» در سرور ثبت شده بود؛ دوباره ثبت نکنید.${m.next ? ` ${m.next.hint}` : ""} فهرست‌ها تازه شد.`, warn: true } : { text: `«${m.what}» ثبت نشده است. اگر لازم است دوباره ثبت کنید. فهرست‌ها تازه شد.`, warn: true });
    close();
  }, [close]);
  const intent = useIntent(onSaved, onDropped);
  useFocusBack(intent.settling);
  const save: Save = async (what, done, fn, next) => {
    setSaved(null);
    return (await intent.run({ what, done, ...(next ? { next } : {}) }, fn)) !== undefined;
  };
  return { intent, save, saved, setSaved };
}

// The writes of a PHASE_07 page (07.5): one intent at a time (useIntent), and what the server said about the last one.
import { useCallback, useState } from "react";

import type { CommandOutcome } from "../api/phase07";
import { useIntent, type Meaning } from "./useIntent";

export type Save = (what: string, done: string | ((out: unknown) => string), fn: (key: string) => Promise<unknown>) => Promise<boolean>;
export interface Notice {
  text: string;
  warn?: boolean;
}

/** The number of the posting (LedgerPostingResult), short, as the person can quote it to the supervisor. */
function receiptOf(out: unknown): string | null {
  const data = (out as { data?: { transaction_id?: unknown } } | undefined)?.data;
  return typeof data?.transaction_id === "string" ? data.transaction_id.slice(0, 8).toUpperCase() : null;
}

/** One write of a page: `save` runs it as one intent; its dialog closes when the server has it and stays open with the
 * reason when not. Also after «ارسال دوباره» the page says what was saved, with the receipt number; after «رها کردن» it
 * says whether the server had it. */
export function useSaver(close: () => void) {
  const [saved, setSaved] = useState<Notice | null>(null);
  const onSaved = useCallback((m: Meaning, out: unknown) => {
    const id = receiptOf(out);
    const text = typeof m.done === "string" ? m.done : m.done(out);
    setSaved({ text: id ? `${text} شماره رسید: ${id}` : text });
    close();
  }, [close]);
  const onDropped = useCallback((m: Meaning, state: CommandOutcome["state"]) => {
    setSaved(state === "RECORDED" ? { text: `«${m.what}» در سرور ثبت شده بود؛ دوباره ثبت نکنید. فهرست‌ها تازه شد.`, warn: true } : { text: `«${m.what}» ثبت نشده است. اگر لازم است دوباره ثبت کنید. فهرست‌ها تازه شد.`, warn: true });
    close();
  }, [close]);
  const intent = useIntent(onSaved, onDropped);
  const save: Save = async (what, done, fn) => {
    setSaved(null);
    return (await intent.run({ what, done }, fn)) !== undefined;
  };
  return { intent, save, saved, setSaved };
}

// The writes of a PHASE_07 page (07.5): one intent at a time (useIntent), what is being sent and what was saved last.
import type { QueryKey } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { useIntent } from "./useIntent";

export type Save = (what: string, text: string, fn: (key: string) => Promise<unknown>) => Promise<boolean>;

/** The number of the posting (LedgerPostingResult), short, as the person can quote it to the supervisor. */
function receiptOf(out: unknown): string | null {
  const data = (out as { data?: { transaction_id?: unknown } } | undefined)?.data;
  return typeof data?.transaction_id === "string" ? data.transaction_id.slice(0, 8).toUpperCase() : null;
}

/** One write of a page: `save` runs it as one intent; its dialog closes when the server has it and stays open with the
 * reason when not. Also after «ارسال دوباره» the page says what was saved, with the receipt number. */
export function useSaver(invalidate: QueryKey[], close: () => void) {
  const [saved, setSaved] = useState<string | null>(null);
  const [doing, setDoing] = useState("");
  const text = useRef("");
  const onSaved = useCallback((out: unknown) => {
    const id = receiptOf(out);
    setSaved(id ? `${text.current} شماره رسید: ${id}` : text.current);
    close();
  }, [close]);
  const intent = useIntent(onSaved);
  const save: Save = async (what, done, fn) => {
    setSaved(null);
    setDoing(what);
    text.current = done;
    return (await intent.run(fn, invalidate)) !== undefined;
  };
  return { intent, save, saved, setSaved, doing };
}

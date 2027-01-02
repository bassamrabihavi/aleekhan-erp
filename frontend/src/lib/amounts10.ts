// Amounts that the server gives only to a reader of pay with a fresh MFA (P10-D16, PROVISIONAL): total, unit cost and
// lines of an estimate with review_by OWNER, and the margin of an offer on it (price minus margin is the cost). The rule
// follows what a person may read, not one role: somebody can hold several. The page shows them as soon as the server
// sends them, also without a click right after a login; the server logs each such read. They leave the screen and the
// query cache when the MFA is no longer fresh, when the tab is hidden, the page is printed or the session ends, and with
// the page. After that no answer brings them back, however late it comes: only «دیدن مبلغ‌ها» does.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useSyncExternalStore } from "react";

import { auth } from "../api/phase01";
import { K10, PERM10, type Estimate, type Quote, type QuoteRevision } from "../api/phase10";
import { useAuth } from "../auth/context";
import { useDropOnLeave } from "./payReveal";

type Answer = { data?: unknown; items?: readonly unknown[] };
type Item = Partial<Estimate> & Partial<Quote>;

/** Why no amounts are shown: the page was left, hidden or printed; the MFA is too old; its age could not be read. */
export type Closed = "left" | "old" | "unread";
/** One page at a time holds such amounts, so there is one state. `until` 0 = none are held. */
let state: { closed: Closed | null; until: number } = { closed: null, until: 0 };
const listeners = new Set<() => void>();
const listen = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
function set(next: typeof state): void {
  if (next.closed === state.closed && next.until === state.until) return;
  state = next;
  for (const f of listeners) f();
}
export const openAmounts = (): void => { set({ closed: null, until: state.until }); };
export const amountsClosed = (): Closed | null => state.closed;

/** The estimates known as Finance's: a margin on one of them is an ordinary one. Any other counts as hidden. */
function financeIds(qc: QueryClient): ReadonlySet<string> {
  const held = qc.getQueriesData<Answer>({ queryKey: K10.estimates }).flatMap(([, d]) => (d?.items ?? [d?.data]) as (Item | undefined)[]);
  return new Set(held.filter((x) => x?.review_by === "FINANCE").map((x) => x?.id ?? ""));
}

const without = <T extends object>(o: T, keys: readonly (keyof T)[]): T => (keys.some((k) => o[k] !== undefined) ? Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k as keyof T))) as T : o);

function stripItem(x: unknown, finance: ReadonlySet<string>): unknown {
  const i = x as Item | undefined;
  if (i?.review_by === "OWNER") return without(i, ["total_amount_rial", "unit_cost_rial", "lines"]);
  if (!Array.isArray(i?.revisions)) return x;
  const revisions = i.revisions.map((r) => (finance.has(r.estimate_id) ? r : without<QuoteRevision>(r, ["margin_amount_rial", "margin_basis"])));
  return revisions.some((r, n) => r !== i.revisions?.[n]) ? { ...i, revisions } : x;
}
/** The answer as the server gives it without a fresh MFA; the same object when it holds nothing of this kind. */
export function strip<T>(answer: T, qc: QueryClient): T {
  const a = answer as Answer | undefined;
  if (!a) return answer;
  const finance = financeIds(qc);
  if (a.items) {
    const items = a.items.map((x) => stripItem(x, finance));
    return items.some((x, n) => x !== a.items?.[n]) ? { ...answer, items } : answer;
  }
  const data = stripItem(a.data, finance);
  return data === a.data ? answer : { ...answer, data };
}

/** Takes the amounts off the page and out of the cache; answers on their way come in without them. */
export function closeAmounts(qc: QueryClient, why: Closed = "left"): void {
  set({ closed: why, until: 0 });
  for (const queryKey of [K10.estimates, K10.quotes]) qc.setQueriesData<unknown>({ queryKey }, (d: unknown) => strip(d, qc));
}

/** When the MFA of this session is too old: `mfa_fresh_until` of the session answer, which the step-up gate of the server asks too, so a
 * changed `mfa_step_up_window_minutes` counts from the next answer with such amounts on, also when it is shorter (REV-1552; contract 0.24.0-draft, the only use of this field). Null = not fresh.
 * What is left is the difference of two times of the server (`last_seen_at` is this request), so a clock of this computer that is wrong
 * changes nothing (REV-1551). Counted from before the request: late by nothing. */
async function mfaEnds(): Promise<number> {
  const asked = Date.now();
  const s = (await auth.session()).data;
  if (s.mfa_fresh_until === null) return 0;
  const left = Date.parse(s.mfa_fresh_until ?? "") - Date.parse(s.last_seen_at);
  if (Number.isNaN(left)) throw new Error("session without times");
  return asked + left;
}

/** The end by the latest question, also when it is earlier than the one before (REV-1641); an answer that was asked for before it and
 * comes after it says nothing new. */
let questions = 0;
let latest = { asked: 0, ends: 0 };
async function latestEnd(): Promise<number | null> {
  const asked = ++questions;
  const ends = await mfaEnds().catch(() => null); // not known = not shown
  if (ends !== null && asked > latest.asked) latest = { asked, ends };
  return ends === null ? null : latest.ends;
}

/** Lets an answer into the cache: with such amounts only while the page is open for them and the MFA is fresh. */
async function admit<T>(answer: T, qc: QueryClient): Promise<T> {
  if (strip(answer, qc) === answer) return answer;
  if (!amountsClosed()) {
    const ends = await latestEnd();
    if (!amountsClosed() && ends !== null && Date.now() < ends) {
      set({ closed: null, until: ends });
      return answer;
    }
    if (!amountsClosed()) closeAmounts(qc, ends === null ? "unread" : "old");
  }
  return strip(answer, qc);
}

/** For the queries of estimates and offers: `admit` for the answer, `options` for the query. */
export function useGuarded(): { admit: <T>(answer: Promise<T>) => Promise<T>; options: { gcTime?: number; refetchOnWindowFocus?: boolean }; select: <T>(v: T) => T } {
  const qc = useQueryClient();
  const reader = useAuth().can(PERM10.payRead);
  const closed = useSyncExternalStore(listen, amountsClosed);
  return {
    admit: async (answer) => (reader ? admit(await answer, qc) : answer),
    // a window that only gets the focus back makes no further logged read
    options: reader ? { gcTime: 0, refetchOnWindowFocus: false } : {},
    // the screen follows at once (printing does not wait for the cache)
    select: (v) => (reader && closed ? strip(v, qc) : v),
  };
}

/** Once on the page: ends the amounts in time. */
export function useAmountsEnd(): void {
  const qc = useQueryClient();
  const reader = useAuth().can(PERM10.payRead);
  const until = useSyncExternalStore(listen, () => state.until);
  const close = useCallback((why: Closed) => { if (reader) closeAmounts(qc, why); }, [reader, qc]);
  useDropOnLeave(useCallback(() => { close("left"); }, [close]), false);
  useEffect(() => {
    if (until === 0) return;
    const t = setTimeout(() => { close("old"); }, Math.max(0, until - Date.now()));
    return () => { clearTimeout(t); };
  }, [until, close]);
  useEffect(() => () => { set({ closed: null, until: 0 }); }, []);
}

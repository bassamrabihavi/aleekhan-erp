// One intended action = one Idempotency-Key (07.5, WIP-01 / DEC-018 (a)). `useAction` makes a fresh key per attempt; on
// the shop floor that is not enough: a second tap, or a retry after the network was lost, must never count twice.
//
//   * the action keeps its key until the server has given a FINAL answer to that key (`finalAnswer`). A lost answer, a
//     timeout, 429, 5xx or a session that ended in between are not final: `unsaved` is true and `retry()` sends the same
//     request with the same key;
//   * as long as an action is open no other one can be sent (`run` does nothing), so two taps are one request too;
//   * the success is said at once; nothing new can be recorded until the lists that contain it have been read again;
//   * `abandon()` closes the key on the server (closeCommand): either the write is recorded, or it never will be, also when
//     the request arrives later. Then the lists are read again. Only when both have succeeded is the action dropped; until
//     then nothing new can be recorded;
//   * the open action belongs to the signed-in person, not to the page: it is still there after leaving the page or after
//     signing in again, and nobody else sees it. It lives in the memory of the open page only, never on the device.
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useState, useSyncExternalStore } from "react";

import { ApiError } from "../api/client";
import { newIdempotencyKey } from "../api/http";
import { g7, send7, type CommandOutcome } from "../api/phase07";
import { useAuth } from "../auth/context";

/** The step after a write, as data: the page that made it may be gone when the answer comes, so the page that is open then
 * takes it (REV-1167). */
export interface Next {
  /** The page that knows the step. */
  page: string;
  /** Where the person finds the step later. */
  hint: string;
  step: (out: unknown) => unknown;
}
/** What the person meant to do, in words for the messages. */
export interface Meaning {
  what: string;
  /** Said when the server has it. */
  done: string | ((out: unknown) => string);
  /** The next step of the page, also when the write only went through on «ارسال دوباره» (lib/useSaver). */
  next?: Next;
}

interface Open extends Meaning {
  key: string;
  fn: (key: string) => Promise<unknown>;
  at: number;
  /** `settling`: the server has it; the lists are being read again. */
  phase: "sending" | "settling" | "unsaved" | "checking";
  /** At least one request got no answer: the server may have it. */
  missing: boolean;
  error: unknown;
  /** Why it could not be dropped yet. */
  stuck: string | null;
}

export interface Intent {
  /** Sent, or saved and the lists are not fresh yet: nothing else can be recorded. */
  pending: boolean;
  /** Saved already; only the lists are on their way. */
  settling: boolean;
  /** No final answer yet: not confirmed as saved. */
  unsaved: boolean;
  /** The server may have it already (false: it certainly turned the request away, e.g. 429). */
  unknown: boolean;
  checking: boolean;
  stuck: string | null;
  what: string;
  at: number | null;
  /** The final refusal of the last action, or why the open one has no answer. */
  error: unknown;
  run: (meaning: Meaning, fn: (key: string) => Promise<unknown>) => Promise<unknown>;
  retry: () => Promise<unknown>;
  abandon: () => Promise<void>;
  reset: () => void;
}

const NOT_FINAL = new Set(["AUTHENTICATION_REQUIRED", "PASSWORD_CHANGE_REQUIRED", "RATE_LIMITED", "IDEMPOTENCY_IN_PROGRESS"]);

/** Is `e` the last word of the server about this key? `missing`: an earlier request with the key got no answer. Then a
 * refusal that comes before the server looks at the key (session, CSRF, permission, network zone) says nothing about
 * that earlier request. */
export function finalAnswer(e: unknown, missing: boolean): boolean {
  if (!(e instanceof ApiError) || e.kind !== "problem") return false;
  const status = e.status ?? 0;
  if (status >= 500 || status === 408 || status === 429 || NOT_FINAL.has(e.code ?? "")) return false;
  return !missing || (status !== 401 && status !== 403 && e.code !== "IDEMPOTENCY_KEY_REUSED");
}

const mine = new Map<string, Open>();
const watchers = new Set<() => void>();
const put = (who: string, o: Open | null) => {
  if (o) mine.set(who, o);
  else mine.delete(who);
  watchers.forEach((f) => { f(); });
};
const watch = (f: () => void) => {
  watchers.add(f);
  return () => { watchers.delete(f); };
};
/** For tests: a new browser tab. */
export const forgetIntents = () => { mine.clear(); };

export function useIntent(onSaved: (m: Meaning, result: unknown) => void, onDropped: (m: Meaning, state: CommandOutcome["state"]) => void): Intent {
  const { requireStepUp, me } = useAuth();
  const who = me?.user.user_id ?? "";
  const qc = useQueryClient();
  const open = useSyncExternalStore(watch, () => mine.get(who) ?? null);
  const [refusal, setRefusal] = useState<unknown>(null);

  /** Every list of the page is read again; false when one of them got no answer. */
  const reread = useCallback(async (): Promise<boolean> => {
    await qc.invalidateQueries({ queryKey: ["p7"] });
    return qc.getQueryCache().findAll({ queryKey: ["p7"], type: "active" }).every((q) => q.state.error === null || finalAnswer(q.state.error, false));
  }, [qc]);

  const send = useCallback(
    async (o: Open): Promise<unknown> => {
      setRefusal(null);
      let now: Open = { ...o, phase: "sending", error: null, stuck: null };
      put(who, now);
      try {
        let out: unknown;
        try {
          out = await now.fn(now.key);
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "MFA_REQUIRED")) throw e;
          await requireStepUp();
          out = await now.fn(now.key); // the server did not use the key up
        }
        now = { ...now, phase: "settling" };
        put(who, now);
        onSaved(now, out);
        await reread();
        put(who, null);
        return out;
      } catch (e) {
        if (finalAnswer(e, now.missing)) {
          await reread(); // the refusal says that the page shows something old
          put(who, null);
          setRefusal(e);
        } else {
          const status = e instanceof ApiError && e.kind === "problem" ? (e.status ?? 0) : 0;
          now = { ...now, phase: "unsaved", error: e, missing: now.missing || status === 0 || status >= 500 || (e as ApiError).code === "IDEMPOTENCY_IN_PROGRESS" };
          put(who, now);
        }
        return undefined;
      }
    },
    [onSaved, requireStepUp, reread, who],
  );

  const run = useCallback(
    (m: Meaning, fn: (key: string) => Promise<unknown>) => (mine.has(who) ? Promise.resolve(undefined) : send({ ...m, key: newIdempotencyKey(), fn, at: Date.now(), phase: "sending", missing: false, error: null, stuck: null })),
    [send, who],
  );
  const retry = useCallback(() => {
    const o = mine.get(who);
    return o?.phase === "unsaved" ? send(o) : Promise.resolve(undefined);
  }, [send, who]);

  const abandon = useCallback(async () => {
    const o = mine.get(who);
    if (o?.phase !== "unsaved") return;
    put(who, { ...o, phase: "checking", stuck: null });
    let stuck = "سرور هنوز جواب نمی‌دهد. تا معلوم نشود چه چیزی ثبت شده است، ثبت تازه ممکن نیست.";
    try {
      const { state } = (await send7("/production/command-outcome", g7.outcome, undefined, o.key)).data;
      if (state === "IN_PROGRESS") stuck = "سرور هنوز روی همین ثبت کار می‌کند. چند لحظه بعد دوباره بزنید.";
      else if (await reread()) {
        put(who, null);
        setRefusal(null);
        onDropped(o, state);
        return;
      }
    } catch (e) {
      // the action stays open; a refused question is not a silent server
      if (e instanceof ApiError && e.kind === "problem" && e.code === "ACCESS_DENIED") stuck = "نقش شما اجازه ندارد این را از سرور بپرسد، پس رها کردن ممکن نیست. همین ثبت را دوباره بفرستید؛ دو بار حساب نمی‌شود.";
    }
    put(who, { ...o, phase: "unsaved", stuck });
  }, [onDropped, reread, who]);

  return {
    pending: open?.phase === "sending" || open?.phase === "settling",
    settling: open?.phase === "settling",
    unsaved: open?.phase === "unsaved" || open?.phase === "checking",
    unknown: open?.missing ?? false,
    checking: open?.phase === "checking",
    stuck: open?.stuck ?? null,
    what: open?.what ?? "",
    at: open?.at ?? null,
    error: open?.error ?? refusal,
    run,
    retry,
    abandon,
    reset: useCallback(() => { setRefusal(null); }, []),
  };
}

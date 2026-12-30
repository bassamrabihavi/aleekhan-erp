// The ONLY place that holds a pay answer in the browser: the state of the mounted pay box. It is never given to the
// query cache, storage, the URL, the title or the console, and an error keeps no body (api/client.ts). It is dropped
// after PAY_VISIBLE_MS, when the page is hidden / locked / printed, on a route change, at the end of the session and
// on unmount; an answer that arrives after such a moment is thrown away unread. A window that only loses the focus (a
// native dialog, another window beside it) takes the value off the screen but keeps it until its time is over: the
// person who comes back does not have to make a second logged view.
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { AUTH_LOST_EVENT, type ApiResponse } from "../api/http";
import { useAuth } from "../auth/context";

export const PAY_VISIBLE_MS = 30_000;

export interface PayReveal<T> {
  data: T | null;
  /** Row version of the shown record (ETag), for a decision on it. */
  version: number | null;
  /** Seconds until the value disappears. */
  left: number;
  pending: boolean;
  error: unknown;
  /** Why the box is empty again (null = nothing was shown yet). */
  hidden: "time" | "left" | "user" | null;
  /** A value is held but not rendered because the window does not have the focus. */
  away: boolean;
  show: (load: (signal: AbortSignal) => Promise<ApiResponse<T>>) => Promise<void>;
  hide: () => void;
}

const gone = (c: AbortController): boolean => c.signal.aborted;

/** Calls `drop` whenever the value must be gone for good. `route` false: not for another address of the same page. */
export function useDropOnLeave(drop: () => void, route = true): void {
  const ref = useRef(drop);
  useEffect(() => {
    ref.current = drop;
  }, [drop]);
  useEffect(() => {
    const now = (): void => {
      ref.current();
    };
    const onVisibility = (): void => {
      if (document.visibilityState === "hidden") ref.current();
    };
    document.addEventListener("visibilitychange", onVisibility);
    const events = ["pagehide", "beforeprint", AUTH_LOST_EVENT, ...(route ? ["hashchange"] : [])];
    for (const e of events) window.addEventListener(e, now);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      for (const e of events) window.removeEventListener(e, now);
    };
  }, [route]);
}

export function usePayReveal<T>(): PayReveal<T> {
  const { requireStepUp, status } = useAuth();
  const [shown, setShown] = useState<{ data: T; version: number | null; until: number } | null>(null);
  const [now, setNow] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [hidden, setHidden] = useState<PayReveal<T>["hidden"]>(null);
  const [away, setAway] = useState(() => !document.hasFocus());
  const call = useRef<AbortController | null>(null);

  const drop = useCallback((why: "time" | "left" | "user") => {
    call.current?.abort();
    call.current = null;
    setPending(false);
    setShown((s) => {
      if (s) setHidden(why);
      return null;
    });
  }, []);
  const leave = useCallback(() => {
    drop("left");
  }, [drop]);
  useDropOnLeave(leave);
  useEffect(() => () => call.current?.abort(), []);
  useEffect(() => {
    const out = (): void => {
      setAway(true);
    };
    const back = (): void => {
      setAway(false);
    };
    window.addEventListener("blur", out);
    window.addEventListener("focus", back);
    return () => {
      window.removeEventListener("blur", out);
      window.removeEventListener("focus", back);
    };
  }, []);

  useEffect(() => {
    if (!shown) return;
    const t = setInterval(() => {
      const at = Date.now();
      if (at >= shown.until) drop("time");
      else setNow(at);
    }, 500);
    return () => {
      clearInterval(t);
    };
  }, [shown, drop]);

  const show = useCallback(
    async (load: (signal: AbortSignal) => Promise<ApiResponse<T>>) => {
      if (call.current) return; // a second click is not a second logged view
      const ctl = new AbortController();
      call.current = ctl;
      setPending(true);
      setError(null);
      setHidden(null);
      setShown(null);
      try {
        let res: ApiResponse<T>;
        try {
          res = await load(ctl.signal);
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "MFA_REQUIRED") || gone(ctl)) throw e;
          await requireStepUp();
          if (gone(ctl)) return;
          res = await load(ctl.signal);
        }
        if (gone(ctl) || document.visibilityState === "hidden") return;
        const at = Date.now();
        setNow(at);
        setShown({ data: res.data, version: res.version, until: at + PAY_VISIBLE_MS });
      } catch (e) {
        if (!gone(ctl)) setError(e);
      } finally {
        if (call.current === ctl) {
          call.current = null;
          setPending(false);
        }
      }
    },
    [requireStepUp],
  );

  const live = status === "ready" ? shown : null;
  return {
    data: away ? null : (live?.data ?? null),
    away: away && live !== null,
    version: live?.version ?? null,
    left: live ? Math.max(1, Math.ceil((live.until - now) / 1000)) : 0,
    pending,
    error,
    hidden,
    show,
    hide: () => {
      drop("user");
    },
  };
}

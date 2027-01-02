// Mutating actions of the PHASE_10 pages. Unlike lib/useAction (a new key per attempt) the Idempotency-Key is KEPT
// while the outcome of the same request is unknown (no answer, 5xx, 429, still in progress, MFA asked or cancelled):
// a retry is the same request and cannot make a second record. A definite answer (2xx, or a 4xx, which the server
// stores and would replay) or a changed form ends the key. A second click while one is running does nothing.
import { useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { newIdempotencyKey } from "../api/http";
import { K10 } from "../api/phase10";
import { useAuth } from "../auth/context";
import type { Action } from "./useAction";

/** `signature` names the request (path + form). Forms of pay pass an edit counter instead: a value must not be kept. */
export interface Action10 extends Action {
  run: <T>(fn: (idempotencyKey: string) => Promise<T>, invalidate?: QueryKey[], signature?: string) => Promise<T | undefined>;
}

export function outcomeUnknown(e: unknown): boolean {
  if (!(e instanceof ApiError)) return true;
  if (e.kind !== "problem") return true;
  return e.status === null || e.status >= 500 || e.status === 429 || e.code === "MFA_REQUIRED" || e.code === "IDEMPOTENCY_IN_PROGRESS";
}

export function useAction10(): Action10 {
  const { requireStepUp } = useAuth();
  const qc = useQueryClient();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const busy = useRef(false);
  const kept = useRef<{ signature: string; key: string } | null>(null);

  const run = useCallback(
    async <T,>(fn: (key: string) => Promise<T>, invalidate: QueryKey[] = [], signature = ""): Promise<T | undefined> => {
      if (busy.current) return undefined;
      busy.current = true;
      setPending(true);
      setError(null);
      if (kept.current?.signature !== signature) kept.current = { signature, key: newIdempotencyKey() };
      const key = kept.current.key;
      try {
        let out: T;
        try {
          out = await fn(key);
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "MFA_REQUIRED")) throw e;
          await requireStepUp();
          out = await fn(key);
        }
        kept.current = null;
        await Promise.all(invalidate.map((k) => qc.invalidateQueries({ queryKey: k })));
        return out;
      } catch (e) {
        if (!outcomeUnknown(e)) kept.current = null;
        // the estimate on the screen was read before the change: read it again, so that the page warns as well
        // (or it has another reviewer now)
        if (e instanceof ApiError && e.fieldErrors.some((f) => f.code === "ESTIMATE_OUTDATED" || f.code.startsWith("ESTIMATE_REVIEW_BY_"))) void qc.invalidateQueries({ queryKey: K10.estimates });
        setError(e);
        return undefined;
      } finally {
        busy.current = false;
        setPending(false);
      }
    },
    [qc, requireStepUp],
  );
  const reset = useCallback(() => {
    setError(null);
  }, []);
  return { pending, error, run, reset };
}

/** Runs `reload` once per 412 or 404 (somebody else decided in the meantime) or PAY_CANCEL_* (the row is older than the day or the cancellation), for lists that are not in the query cache (the pay requests). */
export function useOnConflict(error: unknown, reload: (() => void) | undefined): void {
  const ref = useRef(reload);
  useEffect(() => {
    ref.current = reload;
  }, [reload]);
  useEffect(() => {
    if (error instanceof ApiError && (error.code === "VERSION_CONFLICT" || error.status === 404 || error.fieldErrors.some((f) => f.code.startsWith("PAY_CANCEL_")))) ref.current?.();
  }, [error]);
}

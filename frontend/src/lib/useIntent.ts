// One intended action = one Idempotency-Key (07.5, WIP-01 / DEC-018 (a)). `useAction` makes a fresh key per attempt; on
// the shop floor that is not enough: a second tap, or a retry after the network was lost, must never count twice.
//
//   * while a request runs, a further `run` is ignored (a ref, so two taps within one frame are one request);
//   * no definitive answer (no connection, 5xx, an unreadable answer, "in progress"): the key is KEPT and `unsaved` is
//     true. `retry()` sends the same request with the same key; a `run` with another content does so too, and if the
//     server did receive the first one it refuses the second (IDEMPOTENCY_PAYLOAD_MISMATCH) instead of counting it;
//   * a definitive answer (success or a refusal) ends the intent: the next `run` gets a new key;
//   * nothing is stored on the device: `abandon()` or leaving the page drops the intent.
import { useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { newIdempotencyKey } from "../api/http";
import { useAuth } from "../auth/context";
import type { Action } from "./useAction";

export interface Intent extends Action {
  /** The last request got no definitive answer: it is not confirmed as saved. */
  unsaved: boolean;
  /** Sends the same request again, with the same key. */
  retry: () => Promise<unknown>;
  /** Forgets the unanswered request (the caller has checked the list of what is recorded). */
  abandon: () => void;
}

/** True when the server may or may not have taken the request. */
export function noAnswer(e: unknown): boolean {
  if (!(e instanceof ApiError)) return true;
  return e.kind !== "problem" || (e.status ?? 0) >= 500 || e.code === "IDEMPOTENCY_IN_PROGRESS";
}

interface Pending {
  key: string;
  fn: (key: string) => Promise<unknown>;
  invalidate: QueryKey[];
}

export function useIntent(onSaved?: (result: unknown) => void): Intent {
  const { requireStepUp } = useAuth();
  const qc = useQueryClient();
  const sending = useRef(false);
  const open = useRef<Pending | null>(null);
  const [pending, setPending] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const send = useCallback(
    async (p: Pending): Promise<unknown> => {
      if (sending.current) return undefined;
      sending.current = true;
      open.current = p;
      setPending(true);
      setError(null);
      try {
        let out: unknown;
        try {
          out = await p.fn(p.key);
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "MFA_REQUIRED")) throw e;
          open.current = null; // refused: nothing was recorded, a cancelled step-up leaves nothing open
          await requireStepUp();
          p.key = newIdempotencyKey();
          open.current = p;
          out = await p.fn(p.key);
        }
        open.current = null;
        setUnsaved(false);
        await Promise.all(p.invalidate.map((k) => qc.invalidateQueries({ queryKey: k })));
        onSaved?.(out);
        return out;
      } catch (e) {
        const lost = open.current !== null && noAnswer(e);
        if (!lost) open.current = null;
        setUnsaved(lost);
        setError(e);
        return undefined;
      } finally {
        sending.current = false;
        setPending(false);
      }
    },
    [onSaved, qc, requireStepUp],
  );

  return {
    pending,
    unsaved,
    error,
    run: useCallback(
      <T,>(fn: (key: string) => Promise<T>, invalidate: QueryKey[] = []) =>
        send({ key: open.current?.key ?? newIdempotencyKey(), fn, invalidate }) as Promise<T | undefined>,
      [send],
    ),
    retry: useCallback(() => (open.current ? send(open.current) : Promise.resolve(undefined)), [send]),
    abandon: useCallback(() => {
      if (sending.current) return;
      open.current = null;
      setUnsaved(false);
      setError(null);
    }, []),
    reset: useCallback(() => {
      if (!open.current) setError(null);
    }, []),
  };
}

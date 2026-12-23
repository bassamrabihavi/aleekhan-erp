// PHASE_09 hooks (09.5 part A): one write with the right Idempotency-Key, and the reads that more than one part of page 27
// needs.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { newIdempotencyKey, type ApiResponse } from "../api/http";
import { fingerprint, g9, get9, isDocumentConflict, K9, outcomeUnknown, send9, type SalesDocument, type Write9 } from "../api/phase09";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";
import type { Action } from "./useAction";

export interface Command9 extends Action {
  /** The last answer was the stored one of an earlier attempt: nothing was written this time. */
  replayed: boolean;
  /** Sends one write. `ifMatch` = the version of the record that the user has in front of him. */
  send: <T>(w: Write9, guard: (v: unknown) => v is T, ifMatch?: number) => Promise<ApiResponse<T> | undefined>;
}

/**
 * Like `useAction`, but the key survives an attempt whose outcome is unknown: the same write is then repeated with the same
 * key and the server answers with the first result instead of writing twice. After every stored answer, accepted or refused
 * (412 included), the key is dropped. Keep the hook in the page and not in a dialog, so closing the dialog does not forget it.
 */
export function useCommand9(): Command9 {
  const { requireStepUp } = useAuth();
  const qc = useQueryClient();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [replayed, setReplayed] = useState(false);
  const keys = useRef(new Map<string, string>());
  const busy = useRef(false);

  const attempt = useCallback(async <T,>(print: string, fn: (key: string) => Promise<T>): Promise<T> => {
    const key = keys.current.get(print) ?? newIdempotencyKey();
    keys.current.set(print, key);
    try {
      const out = await fn(key);
      keys.current.delete(print);
      return out;
    } catch (e) {
      if (!outcomeUnknown(e)) keys.current.delete(print);
      throw e;
    }
  }, []);

  const run = useCallback(
    async <T,>(fn: (key: string) => Promise<T>, print: string): Promise<T | undefined> => {
      if (busy.current) return undefined; // a second click before the button is disabled
      busy.current = true;
      setPending(true);
      setError(null);
      setReplayed(false);
      try {
        let out: T;
        try {
          out = await attempt(print, fn);
        } catch (e) {
          if (!(e instanceof ApiError && e.code === "MFA_REQUIRED")) throw e;
          await requireStepUp();
          out = await attempt(print, fn);
        }
        await qc.invalidateQueries({ queryKey: K9.all });
        return out;
      } catch (e) {
        setError(e);
        // the write may have been stored although the answer was lost, or the refusal stopped the first document
        // (DEC-148): show what the server has now
        if (outcomeUnknown(e) || isDocumentConflict(e)) void qc.invalidateQueries({ queryKey: K9.all });
        return undefined;
      } finally {
        busy.current = false;
        setPending(false);
      }
    },
    [attempt, qc, requireStepUp],
  );

  return {
    pending,
    error,
    replayed,
    reset: useCallback(() => { setError(null); setReplayed(false); }, []),
    run: (fn) => run(fn, "action"),
    send: async (w, guard, ifMatch) => {
      const r = await run((key) => send9(w.method, w.path, guard, w.body, key, ifMatch), fingerprint(w));
      if (r?.replayed) setReplayed(true);
      return r;
    },
  };
}

export function useShipment(id: string | null) {
  return useQuery({
    queryKey: [...K9.shipments, "one", id],
    enabled: id !== null,
    queryFn: async ({ signal }) => (await get9(`/dispatch/shipments/${id ?? ""}`, g9.shipment, undefined, signal)).data,
  });
}

/** Information only; the server never answers "eligible" in part A. */
export function useEligibility(id: string | null) {
  return useQuery({
    queryKey: [...K9.shipments, "eligibility", id],
    enabled: id !== null,
    queryFn: async ({ signal }) => (await get9(`/dispatch/shipments/${id ?? ""}/eligibility`, g9.eligibility, undefined, signal)).data,
  });
}

/** Every sales document that has one of these serials (all pages, without doubles). */
export function useDocumentsOf(serials: readonly string[], enabled = true) {
  const ids = [...new Set(serials)].sort();
  return useQuery({
    queryKey: [...K9.documents, "of", ids],
    enabled: enabled && ids.length > 0,
    queryFn: async ({ signal }) => {
      const found = new Map<string, SalesDocument>();
      for (const serial_id of ids) {
        const all = await fetchAllOptions(async (p) => (await get9("/dispatch/sales-documents", g9.documentPage, { serial_id, ...p }, signal)).data, 20);
        for (const d of all.items) found.set(d.sales_document_id, d);
      }
      return [...found.values()];
    },
  });
}

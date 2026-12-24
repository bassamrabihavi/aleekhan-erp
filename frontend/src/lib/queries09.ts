// PHASE_09 hooks (pages 26 and 27): one write with the right Idempotency-Key, and the reads that more than one part needs.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { newIdempotencyKey, type ApiResponse } from "../api/http";
import { fingerprint, g9, get9, K9, outcomeUnknown, send9, PERM9, type DispatchReturn, type FgStockRow, type SalesDocument, type Write9 } from "../api/phase09";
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
        // the write may have been stored although the answer was lost, or a conflict says that something is not as shown
        // (stock, a hold, a stopped document): show what the server has now. A 412 waits for the user's reload.
        if (outcomeUnknown(e) || (e instanceof ApiError && e.status === 409)) void qc.invalidateQueries({ queryKey: K9.all });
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

/** Information only: pick and departure ask again under their locks. */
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

/** The time of the server, so that a wrong clock of the PC does not become a departure in the future: the server's own time
 * in the eligibility answer plus what has passed here since. It is late by the way of that answer, never early. */
export function serverNow(q: { data: { checked_at: string } | undefined; dataUpdatedAt: number }): Date {
  return new Date(q.data ? Date.parse(q.data.checked_at) + (Date.now() - q.dataUpdatedAt) : Date.now());
}

/** Every location of finished goods, for names and choices; nothing without fg.stock.read. */
export function useFgLocations() {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K9.locations, "all"],
    enabled: can(PERM9.stockRead),
    queryFn: ({ signal }) => fetchAllOptions(async (p) => (await get9("/fg/locations", g9.locationPage, p, signal)).data, 20),
    staleTime: 30_000,
  });
}

/** Every place that holds goods of these serials. */
export function useStockOf(serials: readonly string[]) {
  const { can } = useAuth();
  const ids = [...new Set(serials)].sort();
  return useQuery({
    queryKey: [...K9.store, "stock-of", ids],
    enabled: ids.length > 0 && can(PERM9.stockRead),
    queryFn: async ({ signal }) => {
      const out: FgStockRow[] = [];
      for (const serial_id of ids) out.push(...(await fetchAllOptions(async (p) => (await get9("/fg/stock", g9.stockPage, { serial_id, ...p }, signal)).data, 20)).items);
      return out;
    },
  });
}

/** Every return of these serials (all pages). */
export function useReturnsOf(serials: readonly string[]) {
  const ids = [...new Set(serials)].sort();
  return useQuery({
    queryKey: [...K9.returns, "of", ids],
    enabled: ids.length > 0,
    queryFn: async ({ signal }) => {
      const out: DispatchReturn[] = [];
      for (const serial_id of ids) out.push(...(await fetchAllOptions(async (p) => (await get9("/dispatch/returns", g9.returnPage, { serial_id, ...p }, signal)).data, 20)).items);
      return out;
    },
  });
}

/** Released goods that the store has not received yet; held ones are in the list and cannot be received. */
export function useReceivable() {
  return useQuery({
    queryKey: [...K9.store, "receivable", "all"],
    queryFn: async ({ signal }) => (await fetchAllOptions(async (p) => (await get9("/fg/receivable-releases", g9.releasePage, p, signal)).data, 20)).items,
  });
}

export function useCloseout(serial: string | null) {
  const { can } = useAuth();
  return useQuery({
    queryKey: [...K9.closeout, serial],
    enabled: serial !== null && can(PERM9.shipmentRead),
    queryFn: async ({ signal }) => (await get9(`/dispatch/serials/${serial ?? ""}/closeout`, g9.closeout, undefined, signal)).data,
  });
}

export function useReturn(id: string | null) {
  return useQuery({
    queryKey: [...K9.returns, "one", id],
    enabled: id !== null,
    queryFn: async ({ signal }) => (await get9(`/dispatch/returns/${id ?? ""}`, g9.goodsReturn, undefined, signal)).data,
  });
}

/** The number of a serial for the lists that only name its id: from its receipts for the store, otherwise from its closeout. */
export function useSerialNumber(id: string): string | null {
  const { can } = useAuth();
  const store = can(PERM9.stockRead);
  const q = useQuery({
    queryKey: ["p9-serial-number", id, store],
    staleTime: Infinity, // the number of a serial never changes
    queryFn: async ({ signal }) => {
      if (store) {
        const found = (await get9("/fg/receipts", g9.receiptPage, { serial_id: id, page_size: 1 }, signal)).data.items[0];
        if (found) return found.serial_number;
      }
      return can(PERM9.shipmentRead) ? (await get9(`/dispatch/serials/${id}/closeout`, g9.closeout, undefined, signal)).data.serial_number : null;
    },
  });
  return q.data ?? null;
}

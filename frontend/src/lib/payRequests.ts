// The list of pay change requests (page 38): no value, but an audited read behind MFA. Never prefetched, never cached.
import { useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { g10, get10, type PayRequestSummary } from "../api/phase10";
import { useAuth } from "../auth/context";
import { fetchAllOptions } from "./paging";

export interface PayRequestsState {
  rows: PayRequestSummary[] | null;
  pending: boolean;
  error: unknown;
  load: () => Promise<void>;
}

/** The list is read only after a click (each read is audited and needs MFA) and is kept in the page's state. */
export function usePayRequests(): PayRequestsState {
  const { requireStepUp } = useAuth();
  const [rows, setRows] = useState<PayRequestSummary[] | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const busy = useRef(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const load = async (): Promise<void> => {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    const read = () => fetchAllOptions(async (p) => (await get10("/hr/pay-change-requests", g10.payPage, p)).data, 20);
    try {
      let page;
      try {
        page = await read();
      } catch (e) {
        if (!(e instanceof ApiError && e.code === "MFA_REQUIRED")) throw e;
        await requireStepUp();
        page = await read();
      }
      if (alive.current) setRows([...page.items].sort((a, b) => b.request_no.localeCompare(a.request_no)));
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      busy.current = false;
      if (alive.current) setPending(false);
    }
  };
  return { rows, pending, error, load };
}

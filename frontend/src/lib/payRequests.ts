// The list of pay change requests (page 38): no value, but an audited read behind MFA. Never prefetched, never cached.
import { useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import { auth } from "../api/phase01";
import { g10, get10, type PayRequestItem } from "../api/phase10";
import { useAuth } from "../auth/context";
import { todayTehranIso } from "./jalali";
import { fetchAllOptions } from "./paging";

export interface PayRequestsState {
  rows: PayRequestItem[] | null;
  pending: boolean;
  error: unknown;
  /** Milliseconds that the clock of the server is ahead of this computer, read with the list; null = not known. */
  ahead: number | null;
  load: () => Promise<void>;
}

/** The clock of the server as in REV-1551: `last_seen_at` of the session is this very request. Not readable = not known. */
async function serverAhead(): Promise<number | null> {
  try {
    const ahead = Date.parse((await auth.session()).data.last_seen_at) - Date.now();
    return Number.isNaN(ahead) ? null : ahead;
  } catch {
    return null;
  }
}
/** Today in Tehran by the clock of the server (REV-1578). */
export const serverDay = (ahead: number | null): string | null => (ahead === null ? null : todayTehranIso(new Date(Date.now() + ahead)));

/** The list is read only after a click (each read is audited and needs MFA) and is kept in the page's state. */
export function usePayRequests(): PayRequestsState {
  const { requireStepUp } = useAuth();
  const [rows, setRows] = useState<PayRequestItem[] | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [ahead, setAhead] = useState<number | null>(null);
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
      const now = await serverAhead();
      if (!alive.current) return;
      setAhead(now);
      setRows([...page.items].sort((a, b) => b.request_no.localeCompare(a.request_no)));
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      busy.current = false;
      if (alive.current) setPending(false);
    }
  };
  return { rows, pending, error, ahead, load };
}

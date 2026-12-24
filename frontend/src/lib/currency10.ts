// The unit in which money is SHOWN (P10-D2, answered by the employer on 2026-12-24): amounts are stored, sent and
// entered in rial; the reader may choose toman for reading. One choice for every PHASE_10 page, remembered in this
// browser like the pin of the menu; it is no data and never goes to the server. An issued offer and pay stay in rial.
import { useCallback, useSyncExternalStore } from "react";

import type { QuoteRevision } from "../api/phase10";
import { faNumber, rial, tomanOf } from "./money10";

export type Currency = "IRR" | "IRT";
export const CURRENCY_FA: Record<Currency, string> = { IRR: "ریال", IRT: "تومان" };
export const CURRENCY_KEY = "aleekhan.money.unit";

function read(): Currency {
  try {
    return window.localStorage.getItem(CURRENCY_KEY) === "IRT" ? "IRT" : "IRR";
  } catch {
    return "IRR";
  }
}

let current: Currency | null = null;
const listeners = new Set<() => void>();
const tell = (): void => { for (const f of listeners) f(); };
function onStorage(e: StorageEvent): void {
  if (e.key !== CURRENCY_KEY && e.key !== null) return; // null = everything was cleared
  current = null;
  tell();
}
function subscribe(f: () => void): () => void {
  if (listeners.size === 0) {
    current = null; // another tab may have changed it while nobody listened
    window.addEventListener("storage", onStorage);
  }
  listeners.add(f);
  return () => {
    listeners.delete(f);
    if (listeners.size === 0) window.removeEventListener("storage", onStorage);
  };
}
const snapshot = (): Currency => (current ??= read());

export function setCurrency(c: Currency): void {
  current = c;
  try {
    window.localStorage.setItem(CURRENCY_KEY, c);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
  tell();
}

/** An amount of record (rial, decimal text) in the chosen unit, always with the unit beside it. */
export function moneyParts(amountRial: string, c: Currency): readonly [figure: string, unit: string] {
  const t = c === "IRT" ? tomanOf(amountRial) : null;
  return t === null ? [faNumber(amountRial), CURRENCY_FA.IRR] : [faNumber(t), CURRENCY_FA.IRT];
}
export const moneyText = (amountRial: string, c: Currency): string => moneyParts(amountRial, c).join(" ");
/** Both readings, for a typed amount and for a decision: the rial is what is stored. */
export const bothUnits = (amountRial: string): string => `${rial(amountRial)} (${moneyText(amountRial, "IRT")})`;
export const RIAL_ENTRY = "عدد به ریال؛ تومان وارد نکنید. معادل تومان همین‌جا نوشته می‌شود.";

/** No draft any more: this version is a document of record and stays in rial, whatever unit is chosen. */
export const fixedOffer = (r: Pick<QuoteRevision, "status">): boolean => r.status !== "DRAFT" && r.status !== "REVIEWED";

export function useCurrency(): { currency: Currency; unit: string; text: (amountRial: string) => string } {
  const currency = useSyncExternalStore(subscribe, snapshot);
  const text = useCallback((amountRial: string) => moneyText(amountRial, currency), [currency]);
  return { currency, unit: CURRENCY_FA[currency], text };
}

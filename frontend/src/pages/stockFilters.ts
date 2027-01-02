// REV-0655 (06.6): the page 49 lot filters are answered by the server on the whole list (listMaterialLots
// `held`, `has_expiry`, `sort`, contract 0.18.0-draft), never on the visible page only: «Hold» = ON_HOLD or
// QUARANTINE (both outside free stock); «نزدیک انقضا» = lots with an expiry date, nearest expiry first (the cursor
// follows that order). No threshold for "near" exists (not approved): it is an order, not a cut-off.
export type StockFilter = "all" | "released" | "hold" | "expiry";

export function lotQuery(filter: StockFilter): Record<string, string> {
  switch (filter) {
    case "released":
      return { quality_status: "RELEASED" };
    case "hold":
      return { held: "true" };
    case "expiry":
      return { has_expiry: "true", sort: "expiry" };
    default:
      return {};
  }
}

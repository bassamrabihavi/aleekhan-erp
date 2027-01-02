// Links between the quality pages (08.5d): from a waiting decision on page 24 or 25 to the case on page 50, and back to it.
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const PLACE = new RegExp(`^/qa/(materials/lot|products/(?:sub|return|release))/(${UUID})(?:/(${UUID}))?$`, "i");
export const CASES = "/qa/nonconformity";

export type PlaceKind = "materials/lot" | "products/sub" | "products/return" | "products/release";
/** Where a person was: the lot, the submission or the returned goods, and the inspection that waits. */
export interface Place { kind: PlaceKind; id: string; inspection: string | null }
export const placeOf = (kind: PlaceKind, id: string): string => `/qa/${kind}/${id}`;

/** Only an address of these two pages; anything else is no place. */
export function readPlace(route: string): Place | null {
  const m = PLACE.exec(route);
  return m ? { kind: m[1] as PlaceKind, id: m[2] ?? "", inspection: m[3] ?? null } : null;
}
export const caseHref = (ncrId: string, from?: string | null): string => `#${CASES}/${ncrId}${from ? `/from${from}` : ""}`;

export interface CaseRoute { ncr: string | null; permit: string | null; back: string | null }
export function readCaseRoute(route: string): CaseRoute {
  const rest = route.slice(CASES.length);
  const ncr = new RegExp(`^/(${UUID})(?:/from(/.*))?$`, "i").exec(rest);
  const permit = new RegExp(`^/permit/(${UUID})$`, "i").exec(rest);
  const back = ncr?.[2] && readPlace(ncr[2]) ? ncr[2] : null;
  return { ncr: ncr?.[1] ?? null, permit: permit?.[1] ?? null, back };
}

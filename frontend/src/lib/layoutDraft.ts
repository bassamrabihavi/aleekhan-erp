// Pure edits of the field list of a layout DRAFT (page 42). The order counts inside one zone; after every edit the
// numbers of the zone are 1..n again. Nothing here is saved: the page sends the whole list to the server.
import type { FieldChoice, LayoutField } from "../api/phase11";

export const inZone = <T extends LayoutField>(fields: readonly T[], zone: string): T[] =>
  fields.filter((f) => f.zone_key === zone).sort((a, b) => a.display_order - b.display_order);

function numbered(fields: readonly LayoutField[]): LayoutField[] {
  const place = new Map<string, number>();
  for (const zone of new Set(fields.map((f) => f.zone_key))) inZone(fields, zone).forEach((f, i) => place.set(f.field_key, i + 1));
  return fields.map((f) => ({ ...f, display_order: place.get(f.field_key) ?? f.display_order }));
}

/** One place up (-1) or down (+1) inside its zone; unchanged at the edge. */
export function moved(fields: readonly LayoutField[], key: string, step: -1 | 1): LayoutField[] {
  const all = numbered(fields);
  const one = all.find((f) => f.field_key === key);
  const other = one && inZone(all, one.zone_key)[one.display_order - 1 + step];
  if (!one || !other) return all;
  return all.map((f) => (f === one ? { ...f, display_order: other.display_order } : f === other ? { ...f, display_order: one.display_order } : f));
}

/** The entry changed; in another zone it goes to the end. */
export function replaced(fields: readonly LayoutField[], entry: LayoutField): LayoutField[] {
  const before = fields.find((f) => f.field_key === entry.field_key);
  const last = before && before.zone_key !== entry.zone_key ? { ...entry, display_order: 500 } : entry;
  return numbered(fields.map((f) => (f.field_key === entry.field_key ? last : f)));
}

export const without = (fields: readonly LayoutField[], key: string): LayoutField[] => numbered(fields.filter((f) => f.field_key !== key));

export const added = (fields: readonly LayoutField[], choice: FieldChoice, zone: string): LayoutField[] => numbered([...fields, entryOf(choice, zone, 500)]);

export function entryOf(c: FieldChoice, zone: string, order: number): LayoutField {
  return { field_key: c.field_key, zone_key: zone, display_order: order, required: c.mandatory, required_if: null, access: c.editable ? "EDITABLE" : "READ_ONLY" };
}

/** First DRAFT of a form: the fields its module has today, nothing narrowed. */
export const startingFields = (choices: readonly FieldChoice[], zone: string): LayoutField[] =>
  choices.filter((c) => c.source === "MODULE").map((c, i) => entryOf(c, zone, i + 1));

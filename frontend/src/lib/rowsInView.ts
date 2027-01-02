/** Rows (`tr` of a body, `li`, or a field of the preview) of a scrolling box that are fully in view, or null when nothing is cut. */
export function rowsInView(box: HTMLElement): { seen: number; all: number } | null {
  if (box.scrollHeight <= box.clientHeight + 2) return null;
  const rows = [...box.querySelectorAll<HTMLElement>("tbody > tr, li, :scope > .field")];
  const area = box.getBoundingClientRect();
  const seen = rows.filter((r) => {
    const b = r.getBoundingClientRect();
    return b.top >= area.top - 2 && b.bottom <= area.bottom + 2;
  }).length;
  return { seen, all: rows.length };
}

/** PHASE_05 Gantt helpers (no component: kept out of phase05Shared.tsx for react-refresh). */

// REV-0552 (05.6): a bar shows its label only when the label fits. The time area is at least 490 px wide (grid
// min-width 640 px minus the 150 px lane column, phase05.css), so the bar is at least `width% x 490 px`; a label
// that does not fit in that conservative width is not painted (no truncated "0" / ".0") - the accessible name and
// the tooltip still carry the full text.
const GANTT_MIN_AREA_PX = 490;
const GBAR_PADDING_PX = 8;
const GBAR_CHAR_PX = 6.5; // 10 px font: an upper bound per Latin / Persian digit, letter or separator

export function barLabelFits(widthPct: number, label: string): boolean {
  return (widthPct / 100) * GANTT_MIN_AREA_PX - GBAR_PADDING_PX >= label.length * GBAR_CHAR_PX;
}

// Synthetic PHASE_06 warehouse world for the 06.5 E2E suite and the DEC-061 fidelity run (Python run through
// `manage.py shell -c`, appended after phase05-seed.ts `worldPy`: it needs its `w` / `SYN`). Every value is SYNTHETIC
// «محیط آزمایشی — داده ساختگی»: the separation is opened through the 06.3 engine for a serial of the PHASE_05 world
// (released order, engine-released package and BOM); locations / lots / receipts are the 06.2 synthetic builders
// (devtools/phase06_factories.py: SYN-* codes, small arbitrary quantities); the hold, GAPs, cycle count, import
// profile (proposed by a data integration officer, approved by a warehouse manager) and the workbook import (a
// hand-made synthetic Rahkaran-like workbook of tests/phase06_world.py, its price column mapped IGNORED_SENSITIVE and
// never stored) go through the engine use cases.
//
// TEST-ONLY (seed process only, never the server): accounting the snapshot (DEC-016) and opening a reconciliation
// (DEC-016) are rule-gated; the seed opens exactly those gates in ITS OWN Python process for those two calls (the
// reviewed registry `engine/rules.APPROVED_RULE_DECISIONS`, restored right after), so pages 44 / 49 have an ACCOUNTED
// snapshot and findings to display. The running server keeps every gate closed (the E2E suite asserts its 409s).
// A requirement run cannot be created at all (supply.requirement.run is WITHHELD in matrix v6.0): page 20 is empty.

export interface World6 {
  material_id: string;
  material_code: string;
  uom: string;
  bin_id: string;
  bin_code: string;
  separation_id: string;
  separation_no: string;
  serial_id: string;
  free_serial_id: string;
  gap_ids: string[];
  gap_nos: string[];
  lot_ids: string[];
  lot_nos: string[];
  quarantine_lot_no: string;
  held_lot_no: string;
  hold_id: string;
  count_id: string;
  profile_id: string;
  batch_id: string;
  snapshot_id: string;
  reconciliation_id: string;
}

/** Python that builds the PHASE_06 world after `worldPy` (variables `w`, `SYN`); defines `world6`. */
export function world6Py(run: string): string {
  const R = run.toUpperCase();
  return `
import contextlib as _ctx6
import datetime as _dt6
from types import MappingProxyType as _MP6
from django.utils import timezone as _tz6
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools.phase02_engine import holder as _h6
from platform_core.engine import rules as _rules6
from platform_core.integration import phase06_import as imp6, reconciliation as rec6
from platform_core.material.models import MaterialItem as _Mat6
from platform_core.tests import phase06_world as w6
from platform_core.warehouse import gaps as gaps6, holds as holds6, postings as post6, separations as sep6, snapshots as snap6
from platform_core.warehouse.models import MaterialLot as _Lot6, SeparationLine as _SL6, SourceSnapshot as _Snap6

f6.ensure_phase06_catalogue()
who6, whm6, qa6, dio6 = (_h6(r) for r in ("warehouse_officer", "warehouse_manager", "qa_inspector", "data_integration_officer"))

@_ctx6.contextmanager
def _seed_only_gates(*decisions):
    """TEST-ONLY: the reviewed rule registry of THIS seed process, for one engine call (never the server)."""
    old = _rules6.APPROVED_RULE_DECISIONS
    _rules6.APPROVED_RULE_DECISIONS = _MP6({**old, **{d: "E2E seed only (synthetic, seed process)" for d in decisions}})
    try:
        yield
    finally:
        _rules6.APPROVED_RULE_DECISIONS = old

# page 18: a separation of the first serial (engine: BOM aggregate of its released package)
sep = sep6.create_separation(who6.caller, serial_id=w.serials[0].pk, note=f"جداسازی ساختگی {SYN}")
ln6 = _SL6.objects.filter(separation=sep).order_by("id").first()
mat6 = _Mat6.objects.get(pk=ln6.material_id)
# page 49 / 24: a synthetic bin with lots of the BOM material (released, held, quarantined) and a remnant
bin6 = f6.bin_location(code="SYN-BIN-${R}")
lots6 = []
for i, (q, quality) in enumerate((("12", "RELEASED"), ("5", "RELEASED"), ("3", "QUARANTINE"))):
    lt, _where, _e = f6.received_lot(q, bin6, by=who6.user, material=mat6, lot_no=f"SYN-LOT-${R}-{i + 1}", quality=quality)
    lots6.append(lt)
rem6, _w, _e = f6.received_lot("1.5", bin6, by=who6.user, material=mat6, lot_no="SYN-REM-${R}", lot_kind="REMNANT", parent_lot=lots6[0])
hold6 = holds6.apply_quality_hold(qa6.caller, lot_id=lots6[1].pk, reason=f"توقف کیفی ساختگی {SYN}")
# page 19: two GAPs of the separated serial (one of the separation line, one referred to supply)
gaps = []
try:
    gaps.append(gaps6.raise_gap(who6.caller, serial_id=sep.serial_id, material_id=mat6.pk, qty_="1", uom=mat6.base_uom_id, separation_line_id=ln6.pk, note=f"کسری ساختگی {SYN}"))
except Exception:
    gaps.append(gaps6.raise_gap(who6.caller, serial_id=sep.serial_id, material_id=mat6.pk, qty_="1", uom=mat6.base_uom_id, note=f"کسری ساختگی {SYN}"))
g2 = gaps6.raise_gap(who6.caller, serial_id=sep.serial_id, material_id=mat6.pk, qty_="2", uom=mat6.base_uom_id, note=f"کسری ساختگی دوم {SYN}")
g2 = gaps6.refer_gap(who6.caller, g2.pk, expected_version=g2.row_version, note=f"ارجاع ساختگی {SYN}")
gaps.append(g2)
# page 49: an OPEN cycle count of the bin with one counted line
cnt6 = post6.start_count(who6.caller, kind="CYCLE", scope_location_id=bin6.pk, note=f"شمارش ساختگی {SYN}")
post6.record_count_line(who6.caller, cnt6.pk, material_id=mat6.pk, location_id=bin6.pk, counted_qty="11", uom=mat6.base_uom_id, lot_id=lots6[0].pk)
# page 43: an import profile (maker: data integration officer; approver: warehouse manager) and a synthetic workbook
prof6 = imp6.create_import_profile(dio6.caller, code="syn_stock_${run.toLowerCase()}", name_fa=f"پروفایل موجودی ساختگی {SYN}", target="RAHKARAN_STOCK_SNAPSHOT")
rev6 = imp6.propose_profile_revision(dio6.caller, prof6.pk, sheet_name=w6.SHEET, header_row=2, header_mappings=w6.mapping(), unit_declarations=[{"source_label": w6.UNIT_LABEL, "uom": mat6.base_uom_id}], change_reason=f"نگاشت ساختگی {SYN}")
imp6.decide_profile_revision(whm6.caller, rev6.pk, approve=True, expected_version=rev6.row_version)
rows6 = [
    [mat6.code, "نام ساختگی یک", w6.UNIT_LABEL, "SYN-ST", 10, 8, 2, ("=", 16), 1234],
    ["SYN-NOT-IN-MASTER-${R}", "نام ساختگی دو", w6.UNIT_LABEL, "SYN-ST", 1, 0, 0, 1, 7],
]
as_of6 = _tz6.now().replace(microsecond=0) - _dt6.timedelta(hours=1)
res6 = imp6.import_stock_workbook(dio6.caller, prof6.pk, content=w6.synthetic_stock_workbook(rows6), original_name="syn-stock-${run}.xlsx", source_as_of=as_of6)
snap_id6 = res6.snapshot_id
with _seed_only_gates("DEC-016"):
    s6 = _Snap6.objects.get(pk=snap_id6)
    snap6.account_snapshot(whm6.caller, snap_id6, expected_version=s6.row_version)
    recon6 = rec6.create_reconciliation(who6.caller, snap_id6)

world6 = {
    "material_id": str(mat6.pk), "material_code": mat6.code, "uom": mat6.base_uom_id,
    "bin_id": str(bin6.pk), "bin_code": bin6.code,
    "separation_id": str(sep.pk), "separation_no": sep.separation_no, "serial_id": str(sep.serial_id),
    "free_serial_id": str(w.serials[1].pk),
    "gap_ids": [str(g.pk) for g in gaps], "gap_nos": [g.gap_no for g in gaps],
    "lot_ids": [str(x.pk) for x in lots6], "lot_nos": [x.lot_no for x in lots6],
    "quarantine_lot_no": lots6[2].lot_no, "held_lot_no": lots6[1].lot_no, "hold_id": str(hold6.pk),
    "count_id": str(cnt6.pk), "profile_id": str(prof6.pk), "batch_id": str(res6.batch.pk),
    "snapshot_id": str(snap_id6), "reconciliation_id": str(recon6.pk),
}
`;
}

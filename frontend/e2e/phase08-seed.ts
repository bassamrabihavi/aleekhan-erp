// Synthetic material inspections for page 24 (08.5; Python run through `manage.py shell -c` after phase06-seed.ts: it
// needs its `mat6`, `bin6`, `who6`). Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: the standard, its limits, the
// defect codes, lots and quantities are invented, no criterion of the factory. Lots of the BOM material have an approved
// standard; a second material has none (DEC-156). The rows are written by the builders of the 08.3 tests
// (devtools/phase08_lot_factories.py) and judged by the triggers of 0807; the people of the page act through the UI.
import { expect, type Locator } from "@playwright/test";

import { SCAN_WITH_TEST_DOUBLE } from "./phase01-helpers";
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { ENROL, python7 } from "./phase07-helpers";

export interface World8 {
  /** Lots with a standard: nobody inspected them yet. */
  waiting_lot_no: string;
  reject_lot_no: string;
  /** A lot whose material has no approved standard. */
  bare_lot_no: string;
  /** Inspected and submitted, waits for the decision. */
  submitted_lot_no: string;
  submitted_inspection_no: string;
  /** Released without a standard: carries the mark. */
  marked_lot_no: string;
  draft_lot_no: string;
  minor_defect_id: string;
  critical_defect_id: string;
}

/** Python that finds `mat6`, `bin6` and `who6` of phase06-seed.ts again, for a seed of its own process. */
export const world6Again = (w6: { material_id: string; bin_id: string }): string => `
from platform_core.devtools.phase02_engine import holder as _h8
from platform_core.material.models import MaterialItem as _M8
from platform_core.warehouse.models import WarehouseLocation as _L8
mat6, bin6, who6 = _M8.objects.get(pk="${w6.material_id}"), _L8.objects.get(pk="${w6.bin_id}"), _h8("warehouse_officer")
`;

/** Python that makes the three itself: a page 24 that shares nothing with the world of PHASE_06. */
const OWN = `
from platform_core.devtools import phase06_factories as _f68
from platform_core.devtools.phase02_engine import holder as _h8
mat6, bin6, who6 = _f68.material()[0], _f68.bin_location(), _h8("warehouse_officer")
`;

export const ROLES8 = { qa: "qa_inspector", qm: "quality_manager", viewer: "management_viewer" } as const;
export type Who8 = keyof typeof ROLES8;
export interface Seed8 {
  people: Record<Who8, Person>;
  w8: World8;
}
/** People (TOTP enrolled) and lots of the page 24 tests, in any state of the database. */
export function seedPhase08(run: string): Seed8 {
  return JSON.parse(python7(`
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.identity import mfa, totp
${OWN}
${world8Py(run)}
who = {k: person(username=f"syn.e2e8.{k}.${run}", display_name=f"{k} ساختگی {SYN8}", password="${SYN_PW_P2}") for k in ${JSON.stringify(Object.keys(ROLES8))}}
for k, role in ${JSON.stringify(ROLES8)}.items():
    give_role(who[k], role)
${ENROL}
print("P8SEED:" + json.dumps({"people": people, "w8": world8}))
`, "P8SEED:")) as Seed8;
}

/** A synthetic picture of one pixel. */
const PICTURE = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");

/** DEC-169: the person uploads a picture to the record of this dialog; `row`: how the dialog lists it. It is not usable before
 * the scan. The local run has no ClamAV: the clearly named test double (refused outside dev / test) scans it. */
export async function bringFile(d: Locator, name: string): Promise<void> {
  await d.getByTestId("evidence-upload-file").setInputFiles({ name, mimeType: "image/png", buffer: PICTURE });
  await d.getByTestId("evidence-upload-submit").click();
  await expect(d.getByTestId("file-scan")).toBeVisible();
  python7(SCAN_WITH_TEST_DOUBLE);
  await d.getByTestId("scan-again").click();
  await expect(d.getByTestId("file-scan")).toHaveCount(0);
}

/** Python that defines `world8`. */
export function world8Py(run: string): string {
  const R = run.toUpperCase();
  return `
from django.db import transaction as _tx8
from platform_core.devtools import phase04_factories as f48, phase08_factories as f8, phase08_lot_factories as lf8
from platform_core.devtools.phase01_factories import user as u8

SYN8 = "(محیط آزمایشی — داده ساختگی)"
rv8 = f8.spec_revision(f8.spec(subject="MATERIAL", material=mat6, title_fa=f"استاندارد ساختگی {SYN8}"))
c81 = f8.characteristic(rv8, 1, name_fa="ضخامت ساختگی", kind="MEASURED", lower="1.0", target="1.2", upper="1.4", uom="mm")
c82 = f8.characteristic(rv8, 2, name_fa="ظاهر ساختگی")
f8.approve_revision(f8.submit(rv8))
bare8 = f48.material(mat6.base_uom, code=f"SYN-BR-${R}", canonical_name_fa=f"ماده ساختگی بدون استاندارد {SYN8}")
minor8 = f8.defect(name_fa="لکه ساختگی", severity="MINOR", applies_to="MATERIAL")
worst8 = f8.defect(name_fa="پارگی ساختگی", severity="CRITICAL", applies_to="MATERIAL")
def lot8(tag, material, qty="10"):
    return lf8.quarantined(qty, at=bin6, by=who6.user, material=material, lot_no=f"SYN-{tag}-${R}")
def answered8(lt):
    i = lf8.draft(lt)
    lf8.QualityLotMeasurement.objects.create(inspection=i, characteristic=c81, sample_no=1, value="1.2", uom="mm", instrument_calibration="NOT_REQUIRED", judgement="WITHIN", recorded_by=i.created_by)
    lf8.QualityLotMeasurement.objects.create(inspection=i, characteristic=c82, sample_no=1, visual_result="CONFORMING", instrument_calibration="NOT_REQUIRED", judgement="WITHIN", recorded_by=i.created_by)
    return i
with _tx8.atomic():
    marked8, h8 = lot8("MK", bare8)
    who8 = u8()
    i8 = lf8.submit(lf8.draft(marked8, standard=False), "2")
    lf8.decide(i8, h8, who8, without_standard_reason=f"دلیل ساختگی {SYN8}")
    lf8.lift(h8, who8)
    lf8.lot_status(marked8, who8)
bl8, _h = lot8("BR", bare8)
rj8, _h = lot8("RJ", mat6)
dr8, _h = lot8("DR", mat6)
answered8(dr8)
sb8, _h = lot8("SB", mat6)
si8 = lf8.submit(answered8(sb8), "2")
wt8, _h = lot8("WT", mat6)
world8 = {"waiting_lot_no": wt8.lot_no, "reject_lot_no": rj8.lot_no, "bare_lot_no": bl8.lot_no, "submitted_lot_no": sb8.lot_no,
          "submitted_inspection_no": si8.inspection_no, "marked_lot_no": marked8.lot_no, "draft_lot_no": dr8.lot_no,
          "minor_defect_id": str(minor8.pk), "critical_defect_id": str(worst8.pk)}
`;
}

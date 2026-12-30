// TEST-ONLY seed of the PHASE_09 dispatch permissions and a synthetic store and dispatch world (09.5).
//
// No migration seeds a PHASE_09 permission: in the product every call answers 403 and pages 26 and 27 show the no-access
// state. `seedPermissions9` calls backend `tests/phase09_world.seed_permissions`, which reads the planned roles from the
// contract fragment. The decision of QC on returned goods has no page yet (PHASE_08), so `decideReturn9` plays QC through the
// services of PHASE_08, with the test role of phase08_world (it holds every quality permission).
// It cannot reach a real system: the helpers refuse unless ALEEKHAN_ENV is "test" AND the database is named test_*, they live
// in the test package, and they are started here from a console, never through the API. The E2E server itself runs with
// ALEEKHAN_ENV=dev, so only these short processes get the test environment, and only on a throw-away test_* database.
// Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی».
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

/** Runs Python in `manage.py shell` and returns the JSON after `<tag>:`. */
export function shell9(code: string, tag: string, env: NodeJS.ProcessEnv = process.env): unknown {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env });
  if (r.status !== 0) throw new Error(`${tag} failed (exit ${String(r.status)}): ${r.stderr.slice(-1500)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(`${tag}:`));
  if (!line) throw new Error(`${tag} printed no result`);
  return JSON.parse(line.slice(tag.length + 1));
}

const testEnv = (): NodeJS.ProcessEnv => ({ ...process.env, ALEEKHAN_ENV: "test" });

export function seedPermissions9(): void {
  if (!(process.env.PGDATABASE ?? "").startsWith("test_")) throw new Error("pages 26 and 27 need a throw-away database named test_* (set E2E_DB=test_...): their permission seed refuses any other");
  shell9(`
from platform_core.dispatch.commands import ACTION
from platform_core.identity.models import Permission
from platform_core.tests import phase08_world, phase09_world
assert not Permission.objects.filter(action__in=set(ACTION.values())).exists(), "a PHASE_09 permission is seeded already"
phase09_world.seed_permissions()
phase08_world.seed_permissions()
print('P9PERM:{"ok": true}')
`, "P9PERM", testEnv());
}

const goods9Py = `
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.quality.models import QualityGrade
def goods9(n):
    grades = {g.code: g for g in QualityGrade.objects.filter(applies_to="PRODUCT")}  # made by the first call
    g = f9.shippable(p8.Goods(grades=grades or None))
    rec = g.released(n, "A+")
    g.tell(rec.disposition)
    return g, rec
`;

/** Serials of released orders (10 ordered) in production, each with the given number of pieces that QC released and Production
 * packed. The builders of PHASE_07 / 08 are destructive test helpers: they refuse unless the environment is "test" and the
 * database is a test_* one, so this is a process of its own. */
export function seedGoods9(pieces: readonly number[]): string[] {
  return shell9(`import json
${goods9Py}
print("P9GOODS:" + json.dumps([goods9(n)[0].serial.serial_number for n in ${JSON.stringify(pieces)}]))
`, "P9GOODS", testEnv()) as string[];
}

/** QC inspects a counted return and decides: `good` pieces released again, `scrap` pieces scrapped. TEST-ONLY. */
export function decideReturn9(returnNo: string, good: number, scrap: number): void {
  shell9(`
from types import SimpleNamespace
from platform_core.devtools import phase08_factories as f8
from platform_core.dispatch.delivery_models import DispatchReturn
from platform_core.dispatch.services.returns import _releases
from platform_core.quality import product_models as q
from platform_core.quality.services import inspections, returns
from platform_core.tests import phase08_world
from platform_core.tests.phase08_product_world import Plant
back = DispatchReturn.objects.get(return_no=${JSON.stringify(returnNo)})
rec = q.QualityReleaseRecord.objects.get(pk=_releases(back)[0])
req = q.QualityReturnReinspection.objects.get(return_id=back.pk)
spec = q.QualityInspection.objects.get(pk=rec.inspection_id).spec_revision
w = phase08_world.World()
out = w.call(inspections.start_return_inspection, w.m, return_reinspection_id=req.pk, spec_revision_id=spec.pk)
i = q.QualityInspection.objects.get(pk=out.id)
Plant(w, SimpleNamespace(spec=spec)).answer(i)
w.call(inspections.submit_inspection, w.m, i, inspected_quantity=back.counted_qty, note=f8.NOTE)
parts = []
if ${String(good)}:
    parts.append({"outcome": "RELEASED", "quantity": ${String(good)}, "original_release_record_id": rec.pk, "grade_id": rec.grade_id, "deviation_permit_id": None})
if ${String(scrap)}:
    parts.append({"outcome": "SCRAP", "quantity": ${String(scrap)}, "original_release_record_id": rec.pk, "scrap_confirmed": True})
req.refresh_from_db()
w.call(returns.decide_return, w.a, req, parts=parts, note=f8.NOTE)
print('P9QC:{"ok": true}')
`, "P9QC", testEnv());
}

/** Python: three shipments of one customer: cancelled, planned and matched; and two locations. */
export const fidelity9Py = `
from platform_core.devtools import phase09_factories as f9
l9 = f9.order_lines(3)
f9.location(code="SYN-FG-1"); f9.location(code="SYN-FG-Q", kind="QUARANTINE")
f9.cancel(f9.shipment_for(l9[0], 2))
f9.shipment_for(l9[1], 7)
f9.match(f9.shipment_for(l9[2], 3), [f9.document_for(l9[2], 10)])
`;

/** The store of the fidelity run (after `fidelity9Py`): one receipt with its Rahkaran number, one without, and one short final
 * count with its open discrepancy. */
export function seedStore9(): void {
  shell9(`
import uuid
${goods9Py}
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import SYN
from platform_core.dispatch.models import FgLocation
from platform_core.dispatch.services import receipts
keeper = person(username="syn.fid9.store", display_name=f"انباردار {SYN}")
give_role(keeper, "warehouse_officer")
keeper = caller(keeper)
place = FgLocation.objects.get(code="SYN-FG-1")
def receive(n, got, final=False):
    _g, rec = goods9(n)
    return receipts.post_receipt(keeper, qc_release_id=rec.pk, counted_qty=got, location_id=place.pk, final_count=final, idempotency_key=uuid.uuid4())
first = receive(10, 10)
receipts.match_receipt_document(keeper, first.id, erp_document_ref="SYN-R-1", expected_version=1, idempotency_key=uuid.uuid4())
receive(8, 8)
receive(9, 7, True)
print('P9STORE:{"ok": true}')
`, "P9STORE", testEnv());
}

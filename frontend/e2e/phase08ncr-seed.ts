// Synthetic cases and permits for page 50 (08.5d). Goods, orders and standards come from worldQcPy (phase08qc-seed.ts); the cases
// are written by the builders of the 08.3 tests and judged by the triggers. Every value is SYNTHETIC. The people of the page act
// through the UI.
import { SYN_PW_P2, type Person } from "./phase02-helpers";
import { ENROL, python7 } from "./phase07-helpers";
import { worldQcPy, type WorldQc } from "./phase08qc-seed";

export interface World50 {
  /** A case that an inspector opened on the serial `waiting`. */
  open_no: string;
  /** Its only action was done by the quality manager `qm` himself: he may not check it. */
  own_no: string;
  closed_no: string;
}
export const ROLES_50 = { ins: "qc_inspector", qm: "quality_manager", qm2: "quality_manager", cm: "commercial_manager", viewer: "management_viewer" } as const;
export type Who50 = keyof typeof ROLES_50;
export interface Seed50 {
  people: Record<Who50, Person>;
  wq: WorldQc;
  w50: World50;
}

export function seed50(run: string): Seed50 {
  return JSON.parse(python7(`
import base64, json, time
from urllib.parse import parse_qs, urlparse
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.identity import mfa, totp
${worldQcPy()}
who = {k: person(username=f"syn.e2e50.{k}.${run}", display_name=f"{k} ساختگی {SYNQ}", password="${SYN_PW_P2}") for k in ${JSON.stringify(Object.keys(ROLES_50))}}
for k, role in ${JSON.stringify(ROLES_50)}.items():
    give_role(who[k], role)
${world50Py('who["qm"]')}
${ENROL}
print("SEED50:" + json.dumps({"people": people, "wq": worldqc, "w50": world50}))
`, "SEED50:")) as Seed50;
}

/** Python that defines `world50`; needs worldQcPy before it. `manager`: who did the action of one case himself. */
export function world50Py(manager = "None"): string {
  return `
from django.db import transaction as _tx
def one50(act, *a): # the database looks at a step with its evidence at the end of the transaction
    with _tx.atomic():
        return act(*a)
def case50(g, sev, title):
    return f8q.ncr(g.serial, severity=sev, title_fa=f"{title} {SYNQ}", required_grade_text=g.line.order.required_quality_requirement)
from platform_core.quality.models import QualityNcrDefect as _ND
_c1 = case50(waitq, "MAJOR", "دوخت نامنظم")
_ND.objects.create(ncr=_c1, defect=minorq, created_by=_c1.created_by)
f8q.contain(case50(relq, "CRITICAL", "عدم تطابق یراق"))
_c3 = f8q.investigate(f8q.contain(case50(retq, "MINOR", "رنگ لبه")))
f8q.action(_c3)
one50(f8q.approve_plan, _c3)
_c4 = f8q.investigated(serial=draftq.serial, title_fa=f"اقدام خود مدیر {SYNQ}", required_grade_text="B")
_a4 = f8q.action(_c4, owner=${manager})
one50(f8q.approve_plan, _c4)
_a4.refresh_from_db()
one50(f8q.complete, _a4)
_c5 = f8q.investigated(serial=draftq.serial, title_fa=f"پرونده بسته {SYNQ}", required_grade_text="B")
_a5 = f8q.action(_c5)
one50(f8q.approve_plan, _c5)
_a5.refresh_from_db()
one50(f8q.check, one50(f8q.complete, _a5))
one50(f8q.close, one50(f8q.verify, _c5))
world50 = {"open_no": _c1.ncr_no, "own_no": _c4.ncr_no, "closed_no": _c5.ncr_no}
`;
}

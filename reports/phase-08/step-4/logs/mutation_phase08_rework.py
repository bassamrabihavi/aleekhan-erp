"""Used for 12_mutation_rework.log: mutation_phase08_rework.py <copy of the repository>. Breaks one rule that
the rework (REV-1240 .. REV-1245, DEC-019 Q6) added or tested, in the COPY, and expects the named tests
to fail. Where engine and database refuse with the same reason, both are broken at once."""

import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
Q = "backend/platform_core/quality/"
DB = "backend/platform_core/migrations/0057_wa08b_quality_core_guards.py"
ST, PE, SA, GR, IN = (
    Q + x
    for x in (
        "services/standards.py",
        "services/permits.py",
        "services/sampling.py",
        "services/grades.py",
        "inputs.py",
    )
)
API = "backend/platform_core/api/phase08/common.py"
DECIDED = (DB, "OLD.code IN ('A+', 'A', 'B', 'C')", "OLD.code = '-'", 0)
IN_USE = (DB, "WHERE c.grade_id = NEW.id AND r.status = 'APPROVED'", "WHERE false", 0)
LOCK = (
    DB,
    "WHERE spec_revision_id = NEW.id)\n          ORDER BY id FOR SHARE;",
    "WHERE spec_revision_id = NEW.id);",
    0,
)
SUBMITTER = ", r.submitted_by_id"
P_SUBMITTER = ", p.submitted_by_id"
SCHEMA, RACES, ENGINE, FLOWS = (
    "phase08_schema",
    "phase08_db_races",
    "phase08_engine_services",
    "api_phase08_flows",
)
# name, tests, edits (file, old text, new text, number of the occurrence)
MUTANTS = [
    ("db: decided grade may be retired", SCHEMA, [DECIDED]),
    ("db: used grade may be retired", SCHEMA, [IN_USE]),
    ("db: approval does not lock its grades", RACES, [LOCK]),
    (
        "db: product type of the standard",
        SCHEMA,
        [(DB, "(s.product_class_id IS NULL OR s.product_class_id = p.product_type_id)", "true", 0)],
    ),
    (
        "db: period of standard and permit",
        SCHEMA,
        [
            (
                DB,
                "tstzrange(r.effective_from, r.effective_to) && tstzrange(NEW.valid_from, NEW.valid_to)",
                "true",
                0,
            )
        ],
    ),
    ("engine + db: decided grade", ENGINE, [DECIDED, (GR, "g.code in DECIDED_PRODUCT_GRADES", "False", 0)]),
    ("engine + db: used grade", ENGINE, [IN_USE, (GR, "used.exists()", "False", 0)]),
    (
        "engine: product type of the standard",
        ENGINE,
        [(PE, "spec.product_class_id not in (None, ", "None not in (None, ", 0)],
    ),
    (
        "engine: standard starts after the permit",
        ENGINE,
        [(PE, 'rev.effective_from >= values["valid_to"]', "False", 0)],
    ),
    (
        "engine: standard ends before the permit",
        ENGINE,
        [(PE, 'rev.effective_to <= values["valid_from"]', "False", 0)],
    ),
    ("engine: broken text", ENGINE, [(IN, "        value.encode()\n", "        pass\n", 0)]),
    ("engine: time bounds", ENGINE, [(IN, "if not MOMENT_MIN <= at < MOMENT_MAX:", "if False:", 0)]),
    ("api: broken text", FLOWS, [(API, "    _check_unicode(view.request)\n", "", 0)]),
    *((f"submitter decides a standard, place {i}", ENGINE, [(ST, SUBMITTER, "", i)]) for i in range(3)),
    *((f"submitter decides a permit, place {i}", ENGINE, [(PE, P_SUBMITTER, "", i)]) for i in range(3)),
    ("older sampling revision", ENGINE, [(SA, "old.revision_no > r.revision_no", "False", 0)]),
    (
        "db: consent of the customer",
        SCHEMA,
        [(DB, "IF NEW.customer_consent_document_revision_id IS NULL THEN", "IF false THEN", 0)],
    ),
    (
        "db: capacity quality or commercial",
        SCHEMA,
        [(DB, " AND q.capacity = 'QA' AND c.capacity = 'COMMERCIAL'", "", 0)],
    ),
    ("db: two different approvers", SCHEMA, [(DB, " AND c.approved_by_id <> q.approved_by_id", "", 0)]),
    (
        "db: one person approves twice",
        SCHEMA,
        [(DB, "IF p.kind = 'GRADE_DIFFERENCE' AND EXISTS (", "IF false AND EXISTS (", 0)],
    ),
    (
        "engine: consent of the customer",
        ENGINE,
        [(PE, "p.customer_consent_document_revision_id is None", "False", 0)],
    ),
    (
        "engine: commercial not needed",
        ENGINE,
        [
            (
                PE,
                "{DeviationCapacity.QA.value, DeviationCapacity.COMMERCIAL.value}",
                "{DeviationCapacity.QA.value}",
                0,
            )
        ],
    ),
    (
        "engine: capacity not checked against the role",
        ENGINE,
        [(PE, "if not roles & CAPACITY_ROLES[cap]:", "if False:", 0)],
    ),
    (
        "engine + db: one person in two capacities",
        ENGINE,
        [
            (PE, "if c.by in given.values():", "if False:", 0),
            (DB, "IF p.kind = 'GRADE_DIFFERENCE' AND EXISTS (", "IF false AND EXISTS (", 0),
            (DB, " AND c.approved_by_id <> q.approved_by_id", "", 0),
        ],
    ),
    (
        "gate N8-8 open for other kinds",
        ENGINE,
        [(PE, "if p.kind != DeviationKind.GRADE_DIFFERENCE:", "if False:", 0)],
    ),
    ("planned end ignored", ENGINE, [(ST, "if planned is not None:", "if False:", 0)]),
    ("planned end in the past", ENGINE, [(ST, "planned <= max(now, r.effective_from)", "False", 0)]),
]


def failed(tests: str) -> list[str]:
    command = [sys.executable, "-m", "pytest", "-q", "-x", "--create-db", "--show-capture=no", "--tb=no"]
    command.append(f"platform_core/tests/test_{tests}.py")
    run = subprocess.run(command, cwd=root / "backend", capture_output=True, text=True)  # noqa: S603
    assert "passed" in run.stdout or "failed" in run.stdout, run.stdout + run.stderr
    return [x for x in run.stdout.splitlines() if x.startswith(("FAILED", "ERROR"))]


def broken(text: str, old: str, new: str, place: int) -> str:
    parts = text.split(old)
    assert len(parts) > place + 1, old
    return old.join(parts[: place + 1]) + new + old.join(parts[place + 1 :])


missed = 0
for name, tests, edits in MUTANTS:
    before = {rel: (root / rel).read_text(encoding="utf-8") for rel, *_ in edits}
    for rel, old, new, place in edits:
        path = root / rel
        path.write_text(broken(path.read_text(encoding="utf-8"), old, new, place), encoding="utf-8")
    try:
        bad = failed(tests)
    finally:
        for rel, text in before.items():
            (root / rel).write_text(text, encoding="utf-8")
    missed += not bad
    print("DETECTED" if bad else "MISSED", "|", name, "|", bad[0].split("::")[-1] if bad else "", flush=True)
print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} detected")
sys.exit(bool(missed))

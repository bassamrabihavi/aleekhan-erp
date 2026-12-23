"""Mutation check of the 08.3 engine: break one rule at a time in a COPY of the repository and expect a red
test. Usage: ``python mutation_phase08_engine.py <copy of the repository>`` (never the working tree)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() / "backend"
Q = ROOT / "platform_core" / "quality"
SERVICES = "platform_core/tests/test_phase08_engine_services.py"
PURE = "platform_core/tests/test_phase08_engine_pure.py"
RACES = "platform_core/tests/test_phase08_engine_races.py"
MUTATIONS = [
    ("lower grade passes", "pure.py", "actual.rank <= required.rank", "actual.rank >= required.rank", PURE),
    ("window end included", "pure.py", "<= now < permit.valid_to", "<= now <= permit.valid_to", PURE),
    ("withdrawn release counts", "pure.py", 'if state != "WITHDRAWN"', "if state", PURE),
    ("operation gates ignored", "commands.py", "    gates.require_operation(operation)\n", "", SERVICES),
    (
        "editor may approve",
        "commands.py",
        "if self.by in (*obj.content_editors, *others)",
        "if self.by in others",
        SERVICES,
    ),
    ("version not compared", "commands.py", "        check_version(obj, expected)\n", "", SERVICES),
    (
        "permission not asked",
        "commands.py",
        "    authorize(caller, PERMISSION[operation]",
        "    (lambda *a, **k: 0)(caller, PERMISSION[operation]",
        SERVICES,
    ),
    ("standard without criteria", "services/standards.py", "        _check_criteria(r)\n", "", SERVICES),
    (
        "material gate ignored",
        "services/grades.py",
        'gates.require_condition(c.operation, "material_grade", field="grade_id")',
        "pass",
        SERVICES,
    ),
    (
        "kind gate ignored",
        "services/permits.py",
        'gates.require_condition(c.operation, "kind_not_grade", field=',
        "str(",
        SERVICES,
    ),
    (
        "one person, two capacities",
        "services/permits.py",
        "if c.by in given.values():",
        "if False:",
        SERVICES,
    ),
    (
        "approval keeps the version",
        "services/permits.py",
        "            c.update(p)  #",
        "            #",
        SERVICES,
    ),
    (
        "standard row not locked",
        "services/standards.py",
        "s = c.lock(QualitySpec, ",
        "s = inputs.exists(QualitySpec, ",
        RACES,
    ),
    (
        "gap before the next standard",
        "services/standards.py",
        "    elif start <= now:",
        "    elif True:",
        SERVICES,
    ),
    (
        "ended standard still valid",
        "services/standards.py",
        ".filter(Q(effective_to__isnull=True) | Q(effective_to__gt=now))",
        "",
        SERVICES,
    ),
    (
        "withdrawn successor leaves a gap",
        "services/standards.py",
        "if before.effective_to == r.effective_from:",
        "if False:",
        SERVICES,
    ),
    (
        "permit on an ended standard",
        "services/permits.py",
        'if rev.status != "APPROVED" or',
        "if False and",
        SERVICES,
    ),
    (
        "hold state unknown is clear",
        "services/holds.py",
        "return HoldState.UNKNOWN\n    authorize",
        "return HoldState.CLEAR\n    authorize",
        SERVICES,
    ),
]
missed = 0
for name, file, old, new, tests in MUTATIONS:
    path = Q / file
    source = path.read_text(encoding="utf-8")
    if old not in source:
        print(f"NOT APPLIED  {name}")
        missed += 1
        continue
    path.write_text(source.replace(old, new), encoding="utf-8")
    command = [sys.executable, "-m", "pytest", "-q", "-x", "--reuse-db", tests]
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603
    finally:
        path.write_text(source, encoding="utf-8")
    red = done.returncode == 1 and "failed" in done.stdout
    missed += not red
    print(f"{'DETECTED' if red else 'MISSED  '}  {name}: {done.stdout.strip().splitlines()[-1]}", flush=True)
print(f"{len(MUTATIONS) - missed} of {len(MUTATIONS)} detected")
sys.exit(1 if missed else 0)

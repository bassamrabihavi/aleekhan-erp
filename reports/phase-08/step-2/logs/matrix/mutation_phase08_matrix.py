"""Used for 09_mutation.log: mutation_phase08_matrix.py <copy of the repository>. Breaks one property of the
quality permission matrix in the COPY and expects test_phase08_matrix.py to fail."""

import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
FILE = root / "backend/platform_core/migrations/0057_wa08d_quality_matrix.py"
ENABLE = '    schema_editor.execute("ALTER TABLE platform_role{} ENABLE TRIGGER {}")\n'
GRANTS_ON = ENABLE.format("_permission", "trg_role_permission_guard")
# name, old text, new text, number of the occurrence (-1 = last)
MUTANTS = [
    ("rollback guard off", "    if assigned:\n", "    if False:\n", 0),
    (
        "ended assignment ignored",
        '"WHERE r.code = ANY(%s) GROUP BY',
        "\"WHERE a.status = 'ACTIVE' AND r.code = ANY(%s) GROUP BY",
        0,
    ),
    (
        "inspector approves a grade",
        '"quality.grade.approve": (QM,),',
        '"quality.grade.approve": (QM, QCI),',
        0,
    ),
    ("manager drafts", '"quality.defect.manage": (QAI, QCI),', '"quality.defect.manage": (QAI, QCI, QM),', 0),
    (
        "commercial manager without the permit",
        '"quality.deviation.approve": (QM, CM),',
        '"quality.deviation.approve": (QM,),',
        0,
    ),
    (
        "owner gets an approval",
        '"quality.deviation.approve": (QM, CM),',
        '"quality.deviation.approve": (QM, CM, OWNER),',
        0,
    ),
    (
        "operator reads all reports",
        '        ("quality.defect_report.read", OPERATOR),\n',
        "",
        0,
    ),
    ("no MFA for closing", '("بستن پرونده", *_FULL)', '("بستن پرونده", *_NONE)', 0),
    (
        "a later permission is seeded",
        '    "quality.deviation.revoke": ("لغو مجوز انحراف", *_FULL),\n}',
        '    "quality.deviation.revoke": ("لغو مجوز انحراف", *_FULL),\n'
        '    "quality.summary.read": ("x", *_NONE),\n}\nMATRIX_EXTRA = 1',
        0,
    ),
    (
        "previous versions not restored",
        "            role.filter(code=code).update(matrix_version=version)\n",
        "            role.filter(code=code).count()\n",
        0,
    ),
    ("grant guard stays off after forward", GRANTS_ON, "", 0),
    ("grant guard stays off after reverse", GRANTS_ON, "", 1),
]


def failed() -> list[str]:
    command = [sys.executable, "-m", "pytest", "-q", "-x", "--create-db", "--show-capture=no", "--tb=line"]
    command.append("platform_core/tests/test_phase08_matrix.py")
    run = subprocess.run(command, cwd=root / "backend", capture_output=True, text=True)  # noqa: S603
    out = run.stdout + run.stderr
    assert run.returncode in (0, 1, 2, 4), out
    lines = [x for x in out.splitlines() if x.startswith(("FAILED", "ERROR", "E   "))]
    return lines[-1:] if run.returncode else []


missed = 0
original = FILE.read_text(encoding="utf-8")
assert not failed(), "the unchanged copy must pass"
print("PASS | unchanged copy", flush=True)
for name, old, new, place in MUTANTS:
    parts = original.split(old)
    assert len(parts) > place + 1, old
    FILE.write_text(old.join(parts[: place + 1]) + new + old.join(parts[place + 1 :]), encoding="utf-8")
    try:
        bad = failed()
    finally:
        FILE.write_text(original, encoding="utf-8")
    missed += not bad
    print("DETECTED" if bad else "MISSED", "|", name, "|", bad[0][:150] if bad else "", flush=True)
print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} detected")
sys.exit(bool(missed))

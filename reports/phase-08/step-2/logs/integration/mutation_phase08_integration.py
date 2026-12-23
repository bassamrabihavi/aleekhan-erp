"""Used for 10_mutation.log: mutation_phase08_integration.py <copy of the repository>. Breaks one rule of the
integration (N8-3, N8-6, REV-1260, -1261, -1263, hold read, matrix cells) in the COPY; its tests must fail."""

# ruff: noqa: E501
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
CORE = root / "backend/platform_core"
M, G = "migrations/0803_phase08_matrix_v80.py", "migrations/0801_phase08_quality_core_guards.py"
STD, NCR = "quality/services/standards.py", "quality/services/ncr.py"
MX, EN, FL = "test_phase08_matrix.py", "test_phase08_engine_services.py", "test_api_phase08_flows.py"
SC, PU = "test_phase08_schema.py", "test_phase08_engine_pure.py"
# name, file, old text, new text, test file, -k expression
MUTANTS = [
    ("REV-1260 own end lost", STD, "[*ends, before.planned_effective_to]", "[*ends]", EN, "rev1260"),
    ("REV-1260 next start ignored", STD, "[*ends, before.planned_effective_to]", "[before.planned_effective_to]", EN, "rev1260"),
    ("REV-1261 end before the start", STD, "planned <= max(now, r.effective_from)", "planned <= now", EN, "rev1260"),
    ("REV-1261 revisions of every standard", "api/phase08/standard_views.py", '{"spec_id": parent.pk}', "{}", FL, "rev1261"),
    ("REV-1261 revisions of every plan", "api/phase08/standard_views.py", '{"sample_plan_id": parent.pk}', "{}", FL, "rev1261"),
    ("REV-1261 passed end ignored", "api/phase08/serializers.py", ".filter(Q(effective_to__isnull=True) | Q(effective_to__gt=now))", "", FL, "rev1261"),
    ("REV-1261 closure shows other files", "api/phase08/serializers.py", "EvidenceStage.CLOSURE)", "EvidenceStage.VERIFICATION)", FL, "from_report"),
    ("REV-1261 foreign consent file", "quality/services/permits.py", '            inputs.file_of(caller, consent, "customer_consent_document_revision_id")\n        p = c.create(', "            pass\n        p = c.create(", FL, "two_people"),
    ("REV-1263 no file for the commercial manager", M, "for r in (QAI, QCI, QM, CM) for verb", "for r in (QAI, QCI, QM) for verb", MX, "rev1263 or migrated_rows"),
    ("grade stays with the inspector", M, 'TAKEN: tuple[tuple[str, str], ...] = ((QAI, "qa.material_grade.set"),)', "TAKEN: tuple[tuple[str, str], ...] = ()", MX, "loses_only"),
    ("reverse does not give the grade back", M, "    for code, action in TAKEN:\n        schema_editor", "    for code, action in ():\n        schema_editor", MX, "reverse_restores"),
    ("hold release granted", M, '    (QM, "qa.material_grade.set"): "",\n', '    (QM, "qa.material_grade.set"): "",\n    (QM, "qa.material_hold.release"): "",\n', MX, "migrated_rows"),
    ("active hold ignored", "quality/services/holds.py", "if facts.has_active_hold:", "if False:", EN, "hold_state"),
    ("N8-3 less than all without a table", "quality/pure.py", "return submitted if sample_size is None", "return 1 if sample_size is None", PU, "decided_gate"),
    ("N8-6 gate closed again", "quality/gates.py", '        "N8-6": (\n            "employer', '        "N8-6x": (\n            "employer', MX, "n86"),
    ("N8-6 preventive is enough to close", "quality/pure.py", 'a.state == "EFFECTIVE" and a.kind == "CORRECTIVE"', 'a.state == "EFFECTIVE"', PU, "verify_rule"),
    ("N8-6 plan without a corrective action", "quality/pure.py", 'a.kind == "CORRECTIVE" and a.state not in', "a.state not in", PU, "verify_rule"),
    ("N8-6 who did it verifies", NCR, "if any(c.by in (a.owner_id, a.completed_by_id) for a in actions):", "if False:", EN, "who_acted"),
    ("N8-6 who did it checks", "quality/services/capa.py", "if c.by in (a.owner_id, a.completed_by_id):", "if False:", EN, "who_acted"),
    ("N8-6 no evidence for the verification", NCR, "files = inputs.files_of(caller, evidence_document_revision_ids, required=True)\n        case = c.versioned(QualityNcr, inputs.ident(ncr_id, \"ncr_id\"), expected_version)\n        actions", "files = inputs.files_of(caller, evidence_document_revision_ids, required=False)\n        case = c.versioned(QualityNcr, inputs.ident(ncr_id, \"ncr_id\"), expected_version)\n        actions", EN, "failed_and_an_impossible"),
    ("N8-6 inspector closes", M, '"quality.ncr.close": (QM,)', '"quality.ncr.close": (QM, QAI)', MX, "n86"),
    ("DB: verified without a corrective action", G, "AND state = 'EFFECTIVE' AND kind = 'CORRECTIVE'", "AND state = 'EFFECTIVE'", SC, "n86"),
    ("DB: plan without a corrective action", G, "WHERE ncr_id = NEW.id AND kind = 'CORRECTIVE'\n", "WHERE ncr_id = NEW.id\n", SC, "n86"),
    ("DB: who did it for the owner verifies", G, "step_by IN (owner_id, completed_by_id)", "step_by = owner_id", SC, "inv26"),
    ("DB: closed while the hold is active", G, "id = NEW.quality_hold_id AND status = 'ACTIVE') THEN\n        RAISE EXCEPTION 'ck_quality_ncr_hold_released", "id = NEW.quality_hold_id AND false) THEN\n        RAISE EXCEPTION 'ck_quality_ncr_hold_released", MX, "n86"),
]  # fmt: skip


def failed(test: str, expression: str) -> list[str]:
    command = [sys.executable, "-m", "pytest", "-q", "-x", "--create-db", "--show-capture=no", "--tb=line"]
    command += [f"platform_core/tests/{test}", "-k", expression]
    run = subprocess.run(command, cwd=root / "backend", capture_output=True, text=True)  # noqa: S603
    out = run.stdout + run.stderr
    assert run.returncode in (0, 1), out[-2000:]
    lines = [x for x in out.splitlines() if x.startswith(("FAILED", "ERROR", "E   "))]
    return lines[-1:] if run.returncode else []


missed = 0
only = sys.argv[2:]  # part of a name: a second run of single mutants
MUTANTS = [x for x in MUTANTS if not only or any(o in x[0] for o in only)]
for test, expression in sorted({(t, k) for *_, t, k in MUTANTS}):
    assert not failed(test, expression), f"the unchanged copy must pass: {test} {expression}"
print("PASS | unchanged copy, every selection", flush=True)
for name, file, old, new, test, expression in MUTANTS:
    path = CORE / file
    original = path.read_text(encoding="utf-8")
    assert original.count(old) == 1, (name, original.count(old))
    path.write_text(original.replace(old, new), encoding="utf-8")
    try:
        bad = failed(test, expression)
    finally:
        path.write_text(original, encoding="utf-8")
    missed += not bad
    print("DETECTED" if bad else "MISSED", "|", name, "|", bad[0][:130] if bad else "", flush=True)
print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} detected")
sys.exit(bool(missed))

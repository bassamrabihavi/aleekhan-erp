"""PHASE_03 / 03.6 golden run THROUGH the server-side importers on the private factory sources (REV-0334,
REV-0336, ENG-04; phase Gate: golden tracker rows, no destructive overwrite, cliche conflict block).

Same rules as ``test_phase03_golden_harness.py``: the real files are read at test time from
``ALEEKHAN_PRIVATE_DIR`` (outside the repository, read-only); without it every test is SKIPPED with a reason.
Output is counts only - no code, prefix, type, name or file name is printed or asserted on.

The test database has no real catalogue, so the product type -> T table of the rule revision is DERIVED here
(test only, never stored in Git): one synthetic product type per distinct type text of the imported register,
T = the most frequent digits 5-6 of that type's valid formula codes, prefix P = the most frequent first four
digits (or ``ALEEKHAN_DIE_CODE_PREFIX``). What is under test is the server path: import -> golden run from the
APPLIED batch (hash-bound) -> activation by a second approver.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from typing import Any

import pytest

from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase02_factories import free_type_segment, product_type
from platform_core.engine.redaction import normalize_key
from platform_core.engineering import cliche_import, die_codes, diecode, tracker_import
from platform_core.engineering.models import (
    Cliche,
    ClicheConflict,
    ClicheConflictVariant,
    DieCode,
    DieTrackerEntry,
)
from platform_core.integration.models import ConflictItem

from .test_phase03_golden_harness import CLICHE_DEFAULT, PASSWORD_ENV, TRACKER_DEFAULT, _file

pytestmark = pytest.mark.django_db


def _report(name: str, payload: dict[str, Any]) -> None:
    print(f"PHASE03_GOLDEN_IMPORT {name} " + json.dumps(payload, ensure_ascii=True, sort_keys=True))


def _sha(path: Any) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def eng() -> dict[str, Who]:
    return {"enga": holder("engineering_approver"), "enga2": holder("engineering_approver")}


def test_tracker_import_golden_run_and_activation_from_the_server_reader(eng: dict[str, Who]) -> None:
    path = _file("ALEEKHAN_DIE_TRACKER_FILE", TRACKER_DEFAULT)
    digest = _sha(path)
    password = os.environ.get(PASSWORD_ENV) or None
    preview = tracker_import.import_tracker_workbook(
        path, expected_sha256=digest, password=password, dry_run=True
    )
    assert not DieTrackerEntry.objects.exists()  # dry run: nothing kept
    report = tracker_import.import_tracker_workbook(path, expected_sha256=digest, password=password)
    assert report.status == "APPLIED" and report.batch_id == preview.batch_id
    register = DieTrackerEntry.objects.filter(import_batch_id=report.batch_id, source_kind="CODE_REGISTER")
    rows = list(register.values_list("product_type_raw", "die_code", "formula_built"))
    # derive (test only) the type table and the prefix from the valid formula codes
    t_by_type: dict[str, Counter[str]] = defaultdict(Counter)
    prefixes: Counter[str] = Counter()
    for ptype, code, formula in rows:
        if formula and code and diecode.is_valid_die_code(code):
            t_by_type[normalize_key(ptype or "")][code[4:6]] += 1
            prefixes[code[:4]] += 1
    prefix = os.environ.get("ALEEKHAN_DIE_CODE_PREFIX", "").strip() or prefixes.most_common(1)[0][0]
    labels: dict[str, str] = {}
    for ptype, _code, _formula in rows:
        labels.setdefault(normalize_key(ptype or ""), ptype or "")
    segments: dict[Any, str] = {}
    for key, counter in t_by_type.items():
        pt = product_type(free_type_segment(), label_fa=labels[key])
        segments[pt.pk] = counter.most_common(1)[0][0]
    a, b = eng["enga"].caller, eng["enga2"].caller
    rule = die_codes.create_rule_revision(
        a, prefix_segment=prefix, seq_scope="PRODUCT", type_segments=segments, source_workbook_sha256=digest
    )
    rule, result = die_codes.record_golden_run(
        a, rule.pk, batch_id=report.batch_id, expected_version=rule.row_version
    )
    _report(
        "tracker",
        {
            "import": {k: v for k, v in sorted(report.counts.items())},
            "types": len(segments),
            "golden": result.summary(),
            "rule": {
                "golden_formula_rows": rule.golden_formula_rows,
                "golden_invalid_code_rows": rule.golden_invalid_code_rows,
                "golden_total": rule.golden_total,
                "golden_matched": rule.golden_matched,
                "golden_skipped": rule.golden_skipped,
            },
        },
    )
    assert result.complete, result.summary()
    assert rule.golden_source_sha256 == digest and rule.golden_batch_id == report.batch_id
    active = die_codes.activate_rule_revision(b, rule.pk, expected_version=rule.row_version)
    assert active.status == "ACTIVE"
    # re-import of the same file: a no-op; the registry is never overwritten
    codes_before = DieCode.objects.count()
    again = tracker_import.import_tracker_workbook(path, expected_sha256=digest, password=password)
    assert again.already_applied and DieCode.objects.count() == codes_before


def test_cliche_import_blocks_conflicting_codes(eng: dict[str, Who]) -> None:
    path = _file("ALEEKHAN_CLICHE_FILE", CLICHE_DEFAULT)
    digest = _sha(path)
    password = os.environ.get(PASSWORD_ENV) or None
    report = cliche_import.import_cliche_workbook(path, expected_sha256=digest, password=password)
    assert report.status == "APPLIED"
    disputed = Cliche.objects.filter(status="DISPUTED")
    open_conflicts = ClicheConflict.objects.filter(status="OPEN")
    in_conflict = set(
        ClicheConflictVariant.objects.filter(conflict__in=open_conflicts).values_list("cliche_id", flat=True)
    )
    _report(
        "cliche",
        {
            "import": {k: v for k, v in sorted(report.counts.items())},
            "cliches": Cliche.objects.count(),
            "disputed": disputed.count(),
            "open_conflicts": open_conflicts.count(),
            "platform_conflicts": dict(
                sorted(Counter(ConflictItem.objects.values_list("kind", flat=True)).items())
            ),
        },
    )
    assert open_conflicts.exists(), "the cliche book has codes on several rows with different data"
    assert set(disputed.values_list("pk", flat=True)) <= in_conflict  # ENG-04: every DISPUTED row is blocked
    again = cliche_import.import_cliche_workbook(path, expected_sha256=digest, password=password)
    assert again.already_applied

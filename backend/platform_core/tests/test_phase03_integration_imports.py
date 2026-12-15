"""PHASE_03 / 03.6: server-side die tracker + cliche workbook imports (DEC-007 C, DEC-008 B, DEC-009 A;
ENG-03, ENG-04; REV-0334 / REV-0336). Synthetic workbooks only (``devtools.phase03_workbooks``), written to
a temporary folder outside the repository."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase02_factories import product, product_type
from platform_core.devtools.phase03_workbooks import RegisterRow, sha, write_cliche_book, write_tracker
from platform_core.engine.errors import AleekhanError
from platform_core.engineering import cliche_import, die_codes, tracker_import
from platform_core.engineering.models import (
    Cliche,
    ClicheConflict,
    ClicheConflictVariant,
    DieCode,
    DieTrackerEntry,
)
from platform_core.engineering.refusals import Reason
from platform_core.integration.models import ConflictItem, ImportBatch
from platform_core.models import AuditEvent

pytestmark = pytest.mark.django_db
P = f3.SYN_PREFIX


def refused(fn: Callable[[], Any], code: str, reason: str | None = None) -> AleekhanError:
    with pytest.raises(AleekhanError) as exc:
        fn()
    assert str(exc.value.code) == code, (exc.value.code, getattr(exc.value, "errors", None))
    if reason is not None:
        assert reason in [e.code for e in exc.value.errors], exc.value.errors
    return exc.value


@pytest.fixture
def eng() -> dict[str, Who]:
    return {"enga": holder("engineering_approver"), "enga2": holder("engineering_approver")}


def _code(seg: str, product_no: str, mat: str, seq: int) -> str:
    return f"{P}{seg}{product_no}{mat}{seq:02d}"


def _tracker(tmp_path: Path, label: str, seg: str = "07") -> Path:
    """Register: 3 formula codes of 0001 (a, b, metal a), a static legacy row, a repeated identical code,
    a formula row whose output is not a code, an invalid static cell and a code on two disagreeing rows."""
    reg = [
        RegisterRow(
            "0001", "a", ptype=label, code=_code(seg, "0001", "01", 1), formula=True, desc="ت ساختگی"
        ),
        RegisterRow(1, "b", ptype=label, code=_code(seg, "0001", "01", 2), formula=True),  # numeric product
        RegisterRow("0001", "a", material="فلز", ptype=label, code=_code(seg, "0001", "02", 3), formula=True),
        RegisterRow("0001", "old", ptype=label, code=_code(seg, "0001", "01", 7)),  # static legacy row
        RegisterRow(
            "0001", "a", ptype=label, code=_code(seg, "0001", "01", 1), formula=True
        ),  # same key again
        RegisterRow("0002", "c", ptype=label, code="9999", formula=True),  # formula built no code
        RegisterRow("0003", "d", ptype=label, code="99991"),  # invalid static cell
        RegisterRow("0004", "e", ptype=label, code=_code(seg, "0004", "01", 1)),
        RegisterRow("0005", "f", ptype=label, code=_code(seg, "0004", "01", 1)),  # same code, other product
    ]
    supply = [{"کد": 1, "نوع محصول": label, "نوع تیغه": "چوب", "تامین کننده": "تامین ساختگی", "وضعیت": "باز"}]
    rahkaran = [("عنوان ساختگی", _code(seg, "0001", "01", 1)), ("", "")]
    return write_tracker(tmp_path / "tracker.xlsx", reg, supply=supply, rahkaran=rahkaran)


# ------------------------------------------------------------------------------------------ die tracker
def test_tracker_dry_run_then_apply_is_idempotent_and_never_overwrites(tmp_path: Path) -> None:
    t = product_type()
    path = _tracker(tmp_path, t.label_fa)
    digest = sha(path)
    preview = tracker_import.import_tracker_workbook(path, expected_sha256=digest, dry_run=True)
    assert preview.dry_run and preview.status == "VALIDATED"
    assert preview.counts["register_entries"] == 9 and preview.counts["supply_entries"] == 1
    assert not DieTrackerEntry.objects.exists() and not DieCode.objects.exists()  # rolled back
    assert not ConflictItem.objects.exists()

    report = tracker_import.import_tracker_workbook(path, expected_sha256=digest)
    assert report.status == "APPLIED" and report.batch_id == preview.batch_id and report.attempts == 1
    batch = ImportBatch.objects.get(pk=report.batch_id)
    reg = list(
        DieTrackerEntry.objects.filter(import_batch=batch, source_kind="CODE_REGISTER").order_by(
            "source_row_no"
        )
    )
    assert [e.source_row_no for e in reg] == list(range(2, 11))
    assert [e.formula_built for e in reg] == [True, True, True, False, True, True, False, False, False]
    assert reg[1].register_product_no == "0001"  # a numeric cell is zero-padded like the formula reads it
    assert reg[2].register_material == "METAL" and reg[0].register_material == "WOOD"
    assert reg[0].rahkaran_description == "عنوان ساختگی" and reg[0].is_duplicate_code
    assert (
        reg[5].code_validation == "WRONG_LENGTH" and reg[5].die_code is None and reg[5].die_code_raw == "9999"
    )
    assert DieTrackerEntry.objects.filter(import_batch=batch, source_kind="SUPPLY_LOG").count() == 1
    rk = DieTrackerEntry.objects.get(import_batch=batch, source_kind="RAHKARAN_EXPORT")
    assert rk.die_code == _code("07", "0001", "01", 1)

    codes = {c.code: c for c in DieCode.objects.all()}
    assert len(codes) == 5  # distinct valid register codes
    assert {c.status for c in codes.values()} == {"LEGACY", "DISPUTED"}
    assert codes[_code("07", "0004", "01", 1)].status == "DISPUTED"
    assert codes[_code("07", "0001", "01", 1)].status == "LEGACY"  # same key twice: duplicate, not dispute
    kinds = sorted(ConflictItem.objects.values_list("kind", flat=True))
    assert kinds == ["legacy_die_code_conflicting_rows", "tracker_code_invalid", "tracker_code_invalid"]
    assert AuditEvent.objects.filter(action="engineering.die_tracker.import").count() == 1

    again = tracker_import.import_tracker_workbook(path, expected_sha256=digest)
    assert again.already_applied and DieCode.objects.count() == 5
    assert DieTrackerEntry.objects.count() == 11


def test_a_newer_tracker_never_overwrites_the_registry(tmp_path: Path) -> None:
    t = product_type()
    first = write_tracker(
        tmp_path / "t1.xlsx", [RegisterRow("0001", "a", ptype=t.label_fa, code=_code("07", "0001", "01", 1))]
    )
    tracker_import.import_tracker_workbook(first, expected_sha256=sha(first))
    second = write_tracker(
        tmp_path / "t2.xlsx",
        [RegisterRow("0009", "z", material="فلز", ptype=t.label_fa, code=_code("07", "0001", "01", 1))],
    )
    rep = tracker_import.import_tracker_workbook(second, expected_sha256=sha(second))
    assert rep.status == "APPLIED" and rep.counts["codes_already_registered"] == 1
    code = DieCode.objects.get()
    assert code.material == "WOOD" and code.name_key == "a"  # first reading kept, never overwritten
    assert ConflictItem.objects.filter(kind="legacy_die_code_already_registered").count() == 1


def test_tracker_file_guards(tmp_path: Path) -> None:
    t = product_type()
    path = _tracker(tmp_path, t.label_fa)
    refused(
        lambda: tracker_import.import_tracker_workbook(path, expected_sha256="0" * 64), "VALIDATION_FAILED"
    )
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"not a workbook")
    refused(
        lambda: tracker_import.import_tracker_workbook(bad, expected_sha256=sha(bad)), "VALIDATION_FAILED"
    )
    assert not ImportBatch.objects.filter(source__code="legacy_die_tracker_xlsx").exists()


def test_tracker_apply_failure_rolls_back_and_can_be_applied_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = product_type()
    path = _tracker(tmp_path, t.label_fa)

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(tracker_import, "_register_codes", boom)
    with pytest.raises(RuntimeError):
        tracker_import.import_tracker_workbook(path, expected_sha256=sha(path))
    batch = ImportBatch.objects.get(source__code="legacy_die_tracker_xlsx")
    assert batch.status == "VALIDATED" and not DieTrackerEntry.objects.exists()  # compensation = rollback
    assert AuditEvent.objects.filter(action="platform.integration.batch.apply_failed").exists()
    monkeypatch.undo()
    rep = tracker_import.import_tracker_workbook(path, expected_sha256=sha(path))
    assert rep.status == "APPLIED" and rep.batch_id == batch.pk


# ------------------------------------------------------------------------- golden run from the server reader
def test_golden_run_replays_the_imported_register_and_counts_invalid_formula_outputs(
    tmp_path: Path, eng: dict[str, Who]
) -> None:
    t = product_type()
    reg = [
        RegisterRow("0001", "a", ptype=t.label_fa, code=_code("07", "0001", "01", 1), formula=True),
        RegisterRow("0001", "old", ptype=t.label_fa, code=_code("07", "0001", "01", 5)),  # static
        RegisterRow("0001", "b", ptype=t.label_fa, code=_code("07", "0001", "01", 3), formula=True),
        RegisterRow("0001", "c", ptype=t.label_fa, code="9999", formula=True),  # not a code (seq 4 used)
        RegisterRow("0001", "d", ptype=t.label_fa, code=_code("07", "0001", "01", 5), formula=True),
    ]
    batch = f3.golden_tracker_batch(tmp_path, t.label_fa, "07", reg)
    a, b = eng["enga"].caller, eng["enga2"].caller
    rule = die_codes.create_rule_revision(
        a,
        prefix_segment=P,
        seq_scope="PRODUCT",
        type_segments={t.pk: "07"},
        source_workbook_sha256=batch.file_sha256,
    )
    rule, res = die_codes.record_golden_run(a, rule.pk, batch_id=batch.pk, expected_version=rule.row_version)
    assert (res.formula_rows, len(res.invalid_code_indexes), res.formula_codes, res.formula_matched) == (
        4,
        1,
        3,
        3,
    )
    assert res.complete and (rule.golden_formula_rows, rule.golden_invalid_code_rows) == (4, 1)
    rule = die_codes.activate_rule_revision(b, rule.pk, expected_version=rule.row_version)
    # REV-0336: the next code of product 0001 continues the imported register in row order
    die = f3.die(eng["enga"].user, die_name="e", product=product(t, "0001"))
    code = die_codes.issue_die_code(a, die.pk, idempotency_key=uuid.uuid4())[0]
    assert code.code == _code("07", "0001", "01", 6)


def test_golden_run_with_unmapped_type_is_incomplete(tmp_path: Path, eng: dict[str, Who]) -> None:
    t, other = product_type(), product_type()
    batch = f3.golden_tracker_batch(tmp_path, other.label_fa, "07")  # tracker rows name another type
    a = eng["enga"].caller
    rule = die_codes.create_rule_revision(
        a,
        prefix_segment=P,
        seq_scope="PRODUCT",
        type_segments={t.pk: "07"},
        source_workbook_sha256=batch.file_sha256,
    )
    rule, res = die_codes.record_golden_run(a, rule.pk, batch_id=batch.pk, expected_version=rule.row_version)
    assert not res.complete and rule.golden_skipped == 2
    refused(
        lambda: die_codes.activate_rule_revision(
            eng["enga2"].caller, rule.pk, expected_version=rule.row_version
        ),
        "STATE_TRANSITION_NOT_ALLOWED",
        Reason.GOLDEN_RUN_INCOMPLETE,
    )


# -------------------------------------------------------------------------------------------- cliches
def _cliche_rows() -> list[dict[str, Any]]:
    return [
        {
            "برند": "برند ساختگی",
            "علامت اختصاری": "SB",
            "طول cm": 4.5,
            "عرض cm": 2,
            "سایز": 40,
            "کد کلیشه": "SYN-001",
            "مدل": 300,
            "تعداد": 2,
        },
        {
            "برند": "برند ساختگی",
            "علامت اختصاری": "SB",
            "طول cm": 5,
            "عرض cm": 2,
            "سایز": 40,
            "کد کلیشه": "SYN-002",
            "مدل": 300,
            "تعداد": 1,
        },
        {
            "برند": "برند ساختگی",
            "علامت اختصاری": "SB",
            "طول cm": 6,
            "عرض cm": 2,
            "سایز": 40,
            "کد کلیشه": "SYN-002",
            "مدل": 300,
            "تعداد": 1,
        },  # same code, other length -> conflict
        {"برند": "برند ساختگی", "طول cm": 3, "عرض cm": 1, "کد کلیشه": "SYN-003"},
        {"برند": "برند ساختگی", "طول cm": 3, "عرض cm": 1, "کد کلیشه": "SYN-003"},  # identical repeat
        {"برند": "برند ساختگی", "کد کلیشه": "SYN 004"},  # invalid code (space)
        {"برند": "برند ساختگی", "طول cm": 3},  # no code
        {"برند": "برند ساختگی", "طول cm": 3, "کد کلیشه": "SYN-005"},  # only one dimension
        {"برند": "ب" * 201, "کد کلیشه": "SYN-006"},  # a label longer than the column: never cut
    ]


def test_cliche_import_conflict_queue_and_no_destructive_overwrite(tmp_path: Path) -> None:
    path = write_cliche_book(tmp_path / "cliche.xlsx", _cliche_rows())
    preview = cliche_import.import_cliche_workbook(path, expected_sha256=sha(path), dry_run=True)
    assert preview.counts["cliches_imported"] == 6 and not Cliche.objects.exists()
    assert preview.counts["identical_rows_in_file"] == 1

    rep = cliche_import.import_cliche_workbook(path, expected_sha256=sha(path))
    assert rep.status == "APPLIED"
    assert Cliche.objects.count() == 6
    disputed = Cliche.objects.filter(cliche_code="SYN-002")
    assert {c.status for c in disputed} == {"DISPUTED"}
    conflict = ClicheConflict.objects.get(cliche_code="SYN-002")
    assert (
        conflict.raised_by_system and conflict.status == "OPEN" and conflict.import_batch_id == rep.batch_id
    )
    assert conflict.differences == ["length"]
    assert ClicheConflictVariant.objects.filter(conflict=conflict).count() == 2
    assert Cliche.objects.get(cliche_code="SYN-003").status == "IMPORTED_UNVERIFIED"  # one cliche
    one = Cliche.objects.get(cliche_code="SYN-001")
    assert (one.length_mm, one.source_length, one.source_dim_unit) == (Decimal(45), Decimal("4.5"), "CM")
    half = Cliche.objects.get(cliche_code="SYN-005")
    assert half.length_mm is None
    kinds = sorted(ConflictItem.objects.values_list("kind", flat=True))
    assert kinds == [
        "cliche_code_format",
        "cliche_dimension_invalid",
        "cliche_row_without_code",
        "value_too_long",
    ]

    # a newer file: identical rows are unchanged; a changed row of SYN-001 becomes a new variant + conflict
    rows = _cliche_rows()
    rows[0] = {**rows[0], "عرض cm": 3}
    newer = write_cliche_book(tmp_path / "cliche2.xlsx", rows)
    rep2 = cliche_import.import_cliche_workbook(newer, expected_sha256=sha(newer))
    assert rep2.counts["unchanged"] == 6 and rep2.counts["cliches_imported"] == 1
    assert Cliche.objects.filter(cliche_code="SYN-001").count() == 2  # the old row is never overwritten
    assert {c.status for c in Cliche.objects.filter(cliche_code="SYN-001")} == {"DISPUTED"}
    assert ClicheConflict.objects.filter(cliche_code="SYN-001", status="OPEN").count() == 1
    # the same file again: a no-op
    assert cliche_import.import_cliche_workbook(newer, expected_sha256=sha(newer)).already_applied
    assert Cliche.objects.count() == 7

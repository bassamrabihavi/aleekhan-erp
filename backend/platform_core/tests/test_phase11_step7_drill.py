"""PHASE_11 / 11.7: the scripts of the backup drill find what they are there to find (REV-1212, REV-1213)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
from django.db import connection, transaction
from django.db.models.functions import Now

from platform_core.devtools import phase11_factories as f
from platform_core.devtools.phase01_factories import user

BACKUP = Path(__file__).resolve().parents[3] / "ops/backup"


def script(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, BACKUP / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_scan_of_the_dump_finds_a_key_in_every_spelling() -> None:
    d = script("drill_phase11")
    planted = d.controls(d.CONTROL_KEY)
    assert {n for n in planted if "base64" in n} == {
        f"{alphabet} {pad}" for alphabet in ("base64", "base64url") for pad in ("padded", "unpadded")
    }
    for name, text in planted.items():
        assert d.times(d.CONTROL_KEY, text) == 1, name
    assert d.spellings(d.CONTROL_KEY)["base64"] != d.spellings(d.CONTROL_KEY)["base64url"]
    assert d.times(d.CONTROL_KEY, b"INSERT 'something else' ;") == 0


@pytest.mark.django_db
def test_the_guard_list_is_the_list_of_the_migrated_database() -> None:
    v = script("drill_verify_phase11")
    listed = v.GUARD_LIST.read_text(encoding="utf-8").splitlines()
    assert listed == sorted(v.guards()) and v.broken_guards() == []


def run(v: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> tuple[int, Any]:
    """The whole script on the test database; only its check of the database name is told another name."""
    monkeypatch.setenv("VERIFY_EXPECT_PHASE11", "0")
    monkeypatch.setattr(v.sys, "argv", ["drill_verify_phase11.py"])
    monkeypatch.setitem(connection.settings_dict, "NAME", "test_aleekhan_drill_syn")
    code = v.main()
    return code, json.loads(capsys.readouterr().out)


BREAK = {
    "DROP TRIGGER trg_platform_dynamic_field_retirement_h_two_people ON platform_dynamic_field_retirement": (
        "trigger platform_dynamic_field_retirement trg_platform_dynamic_field_retirement_h_two_people "
        "phase11_two_people"
    ),
    "ALTER TABLE platform_rule_revision DISABLE TRIGGER trg_platform_rule_revision_i_two_people": (
        "trigger platform_rule_revision trg_platform_rule_revision_i_two_people phase11_two_people"
    ),
    "ALTER TABLE platform_ai_tool_permission DROP CONSTRAINT ck_ai_tool_permission_decided_by_other": (
        "constraint platform_ai_tool_permission ck_ai_tool_permission_decided_by_other"
    ),
    "DROP INDEX uq_dynamic_field_retirement_one_pending": (
        "unique platform_dynamic_field_retirement uq_dynamic_field_retirement_one_pending"
    ),
}


@pytest.mark.django_db
@pytest.mark.parametrize("sql", BREAK)
def test_a_missing_or_disabled_guard_fails_the_check_by_name(
    sql: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    v = script("drill_verify_phase11")
    code, good = run(v, monkeypatch, capsys)
    assert (code, good["status"], good["broken_guards"]) == (0, "PASS", [])
    with connection.cursor() as cur:
        cur.execute(sql)
    code, bad = run(v, monkeypatch, capsys)
    assert (code, bad["status"], bad["broken_guards"]) == (1, "FAIL", [BREAK[sql]])
    assert [k for k, ok in bad["checks"].items() if not ok] == ["guards_present_and_enabled"]


@pytest.mark.django_db
def test_rows_against_the_two_people_fail_the_check(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rows the guards refuse, written with the guards off for one statement each."""
    v, checker = script("drill_verify_phase11"), user()
    good, half = f.dynamic_field(), f.dynamic_field()
    f.retire(good, checker)
    tool = f.tool_permission()
    type(tool).objects.filter(pk=tool.pk).update(status="ACTIVE", decided_by=checker, decided_at=Now())
    f.retirement(half)
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # no check may wait when a table is altered below
    code, out = run(v, monkeypatch, capsys)
    assert code == 0, out
    cases = (
        (
            "a_retirement_has_two_people",
            "UPDATE platform_dynamic_field_retirement SET created_by_id = decided_by_id WHERE field_id = %s",
            good.pk,
        ),
        (
            "a_field_is_retired_exactly_by_its_approved_request",
            "UPDATE platform_dynamic_field_definition SET status = 'RETIRED', retired_by_id = created_by_id, "
            "retired_at = now() WHERE id = %s",
            half.pk,
        ),
        (
            "a_tool_permission_has_two_people",
            "UPDATE platform_ai_tool_permission SET proposed_by_id = decided_by_id WHERE id = %s",
            tool.pk,
        ),
    )
    for check, sql, key in cases:
        with transaction.atomic(), connection.cursor() as cur:
            if check == "a_tool_permission_has_two_people":  # a CHECK holds it, not a trigger
                cur.execute(
                    "ALTER TABLE platform_ai_tool_permission "
                    "DROP CONSTRAINT ck_ai_tool_permission_decided_by_other"
                )
            cur.execute("SET LOCAL session_replication_role = replica")
            cur.execute(sql, [key])
            assert cur.rowcount == 1
            cur.execute("SET LOCAL session_replication_role = origin")
            cur.execute(v.CHECKS[check])
            assert cur.fetchone()[0] is False, check
            transaction.set_rollback(True)

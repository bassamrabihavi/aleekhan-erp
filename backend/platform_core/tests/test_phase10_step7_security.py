"""PHASE_10 / 10.7: what the earlier PHASE_10 tests do not cover: what the audit pages tell about pay, the
rate limits of every route, no export, and the privileges and service template of the operation. SYNTHETIC
data."""

from __future__ import annotations

import datetime as dt
import re
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

from platform_core.api.phase10.urls import urlpatterns
from platform_core.api.throttling import PayViewThrottle, PayWriteThrottle, PrincipalThrottle
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import network
from platform_core.devtools.phase02_engine import holder
from platform_core.engine.context import db_now
from platform_core.jobs import phase10
from platform_core.tests import phase01_api as api
from platform_core.tests.phase10_api import OPS, Session, resolved

ROOT = Path(__file__).resolve().parents[3]
GUARDS = import_module("platform_core.migrations.1002_phase10_db_guards")
VALUE = "918273645"
NAME = "نام ساختگی محرمانه"


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_the_audit_pages_tell_whose_pay_was_read_but_no_value_and_no_name(settings: Any) -> None:
    """Accepted and named in the checklist: who may read the audit learns the id of the person."""
    network(settings)
    person = f5.member(display_label=NAME)
    f.pay_record(f.approved_pay_request(person, value=VALUE))
    owner = Session.of(holder("owner_admin"))
    assert VALUE in str(owner.ask("getMemberPay", {"purpose": f"{NAME} {VALUE}"}, target=person.pk))

    now = db_now()
    window = {
        f"occurred_{k}": (now + n * dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for k, n in (("from", -1), ("to", 1))
    }
    auditor = Session.of(holder("security_auditor"))
    for one in (auditor, owner):
        answer = api.get(one.client, "/audits", {**window, "action": "hr.pay.read"})
        assert answer.status_code == 200, answer.content
        rows = api.body(answer)["items"]
        assert [(r["resource_type"], r["resource_id"]) for r in rows] == [("hr.pay", str(person.pk))]
        assert set(rows[0]["changes"]["after"]) == {"access_log_id"} and rows[0]["reason"] is None
        everything = api.get(one.client, "/audits", {**window, "page_size": 100}).content.decode()
        assert VALUE not in everything and NAME not in everything
    # the auditor cannot go on from the id to the pay
    auditor.fail("getMemberPay", {"purpose": "synthetic"}, target=person.pk, status=403)
    for role in ("it_ops", "finance_manager", "cost_officer", "hr_manager", "production_manager"):
        c = Session.of(holder(role)).client
        assert api.get(c, "/audits", {**window, "action": "hr.pay.read"}).status_code == 403, role


def test_every_route_is_limited_per_person_and_pay_has_limits_of_its_own() -> None:
    views = {p.callback.view_class for p in urlpatterns}  # type: ignore[attr-defined]
    assert len(views) > 20
    for view in views:
        assert any(issubclass(t, PrincipalThrottle) for t in view.throttle_classes), view
    limits = [set(view.throttle_classes) & {PayViewThrottle, PayWriteThrottle} for view in views]
    assert sum(PayViewThrottle in found for found in limits) == 2  # the only two answers with a pay value
    assert any(PayWriteThrottle in found for found in limits)


def test_there_is_no_export() -> None:
    for op_id, (_method, _path, op) in OPS.items():
        for status, node in op["responses"].items():
            media = set(resolved(node).get("content", {}))
            assert media <= {"application/json", "application/problem+json"}, (op_id, status)


def _revoked(what: str, role: str) -> set[str]:
    sql = (ROOT / "ops/db/grants.sql").read_text(encoding="utf-8")
    found = re.findall(rf'REVOKE {what} ON\s+([\w,\s]+?)\s+FROM :"{role}";', sql)
    return {t.strip() for part in found for t in part.split(",")}


def test_the_privileges_name_every_table_of_the_phase() -> None:
    later = {"hr_pay_change_cancellation"}  # 1012
    tables = set(GUARDS.PHASE10_TABLES) | later
    assert _revoked("UPDATE, DELETE", "app") & tables == set(GUARDS.APPEND_ONLY)
    assert _revoked("DELETE", "app") & tables == set(GUARDS.MUTABLE) | later
    pay = {t for t in tables if t.startswith(("hr_pay", "hr_labour_rate"))}
    hidden_rate = {
        "costing_rate_revision",
        "costing_estimate",
        "costing_estimate_line",
        "costing_quote_revision",
    }
    # stored answers repeat rates and prices (REV-1338)
    others = {"hr_pay_record_period_v", "platform_idempotency_record"}
    assert _revoked("SELECT", "ro") == {*pay, *hidden_rate, *others}


def test_the_service_template_ends_a_pass_before_it_counts_as_dead() -> None:
    unit = (ROOT / "ops/systemd/aleekhan-phase10-jobs.service").read_text(encoding="utf-8")
    limit = re.search(r"^TimeoutStartSec=(\d+)min$", unit, re.M)
    assert limit and dt.timedelta(minutes=int(limit[1])) < phase10.LEASE
    for line in ("User=aleekhan", "NoNewPrivileges=yes", "ProtectSystem=full", "PrivateTmp=yes"):
        assert f"\n{line}\n" in unit
    assert not re.search(r"(?i)password|DATA_KEYS|postgres://", unit)

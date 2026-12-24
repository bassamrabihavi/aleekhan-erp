#!/usr/bin/env python3
"""SYNTHETIC PHASE_10 rows for the drill and rollback rehearsal of ``phase10_drill.sh`` and for the check of
the application role (``ops/db/phase10_role_checks.sh``). Every rate, price, person and pay value is invented.

``full``  the engine does the work, each step by a person with the real role: a pay change through its three
          stages and the job that applies it, a logged read of pay, a labour rate run and the rate from it, an
          estimate, an offer up to its issue; the jobs expire a certificate; a metric value.
``rows``  rows of the tables only: no labour rate run, no overhead line, nobody holds a new role.
``role``  one person holds a new role, no row.

Writes the ids and the invented pay values to the file that ``phase10_verify.py`` reads.
Usage: PGDATABASE=<throw-away database> phase10_seed.py full|rows|role <file>
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ["DJANGO_SETTINGS_MODULE"] = "aleekhan.settings_test"

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

from platform_core.authz.policy import Caller  # noqa: E402
from platform_core.costing import estimates, quotes, rates, read  # noqa: E402
from platform_core.costing.models import QuoteRevision  # noqa: E402
from platform_core.costing.p10common import today  # noqa: E402
from platform_core.devtools import phase02_factories as f2  # noqa: E402
from platform_core.devtools import phase05_factories as f5  # noqa: E402
from platform_core.devtools import phase10_factories as f  # noqa: E402
from platform_core.devtools.engine_fixtures import caller, give_role, person  # noqa: E402
from platform_core.hr import labour_runs, pay  # noqa: E402
from platform_core.hr.models import Certificate, PayChangeRequest, PayRecord  # noqa: E402
from platform_core.jobs import phase10  # noqa: E402
from platform_core.tests import phase10_world as w  # noqa: E402
from platform_core.tests import test_phase10_labour as labour  # noqa: E402

PREFIXES = ("aleekhan_roles_", "aleekhan_drill_", "test_")
PAYS = ("918273645", "927364518", "936455427", "945546336")  # SYNTHETIC, easy to find when one leaks


def by(role: str) -> Caller:
    who = person()
    give_role(who, role)
    return caller(who)


def full() -> dict[str, Any]:
    now = today()
    cost, finance, officer, manager, owner = map(
        by, ("cost_officer", "finance_manager", "hr_officer", "hr_manager", "owner_admin")
    )
    production, seller, chief = map(by, ("production_manager", "commercial_officer", "commercial_manager"))

    # pay: three stages, then the job
    cls, members = labour.group(*[None] * 4)  # type: ignore[arg-type]
    values: dict[str, str] = {}
    for m, value in zip(members, PAYS, strict=True):
        req = pay.create_pay_request(
            officer,
            member_id=str(m.pk),
            proposed_salary_value=value,
            effective_from=str(f.D0),
            reason="synthetic",
        )
        pay.submit_pay_request(officer, req.pk, expected_version=req.row_version)
        for who in (production, manager, owner):
            req.refresh_from_db()
            pay.decide_pay_request(
                who, req.pk, decision="APPROVE", note="synthetic", expected_version=req.row_version
            )
        values[str(m.pk)] = value
    cert = Certificate.objects.create(
        member=members[0],
        resource_class=cls,
        title="synthetic",
        issued_on=f.D0,
        valid_until=f.D0 + dt.timedelta(1),
    )
    done = phase10.run_due()
    assert {r["result"] for r in done.values()} == {"SUCCEEDED"}, done
    cert.refresh_from_db()
    assert cert.status == "EXPIRED" and PayRecord.objects.count() == len(PAYS)
    pay.get_member_pay(owner, members[0].pk, purpose="synthetic drill")
    waiting = pay.create_pay_request(
        officer, member_id=str(members[1].pk), proposed_salary_value="1", effective_from="2099-01-01",
        reason="synthetic",
    )  # fmt: skip
    assert waiting.stage == "DRAFT"

    # a labour rate from real pay; Finance decides on it
    run = labour_runs.create_labour_rate_run(officer, resource_class_id=cls.pk, as_of=str(labour.ON))
    card = rates.create_rate_card(
        cost, code="SYN-DRILL", name_fa=f.SYN, kind="LABOUR", resource_class_id=str(cls.pk)
    )
    rate = rates.propose_rate(
        cost, card.pk, labour_rate_run_id=str(run.pk), effective_from=str(labour.ON), reason="synthetic"
    )
    rates.decide_rate(
        finance, rate.pk, decision="APPROVE", note="synthetic", expected_version=rate.row_version
    )

    # an estimate and an offer, with the shipped policy
    world = w.world(members=3)
    overhead = rates.create_rate_card(
        cost, code="SYN-DRILL-O", name_fa=f.SYN, kind="OVERHEAD", overhead_driver="LABOUR_MINUTE"
    )
    row = rates.propose_rate(
        cost, overhead.pk, amount_rial="10", effective_from=str(w.AS_OF), reason="synthetic"
    )
    rates.decide_rate(finance, row.pk, decision="APPROVE", note="synthetic", expected_version=row.row_version)
    est = estimates.create_estimate(cost, **{**world.body, "as_of": str(now)})
    assert est.completeness == "COMPLETE", read.get_estimate(cost, est.pk)
    estimates.review_estimate(finance, est.pk, note="synthetic", expected_version=est.row_version)
    quote = quotes.create_quote(
        seller, customer_id=str(f2.customer().pk), estimate_id=str(est.pk), unit_price_rial="100",
        margin_basis="synthetic",
    )  # fmt: skip
    rev = QuoteRevision.objects.get(quote=quote)
    quotes.review_quote_revision(chief, rev.pk, note="synthetic", expected_version=rev.row_version)
    rev.refresh_from_db()
    quotes.issue_quote_revision(
        by("commercial_manager"), rev.pk, valid_until=str(now + dt.timedelta(30)), note="synthetic",
        expected_version=rev.row_version,
    )  # fmt: skip
    metric()
    return {"reader": str(owner.user_id), "pay": values}


def metric() -> None:
    """Rows only: no metric is approved, so the engine refuses every one."""
    from django.db import transaction

    source = f5.resource_class("SKILL")
    with transaction.atomic():
        snap = f.snapshot(f.publish(f.metric_revision()))
        f.lineage(
            snap, source_type="engineering_resource_class", source_id=source.pk, contribution=Decimal(2)
        )


def rows() -> dict[str, Any]:
    f.quote_revision(f.reviewed_estimate())
    f.assessment()
    f.pay_record(req := f.approved_pay_request(value=PAYS[0]))
    metric()
    return {"reader": None, "pay": {str(req.member_id): PAYS[0]}}


def role() -> dict[str, Any]:
    by("hr_manager")
    assert not PayChangeRequest.objects.exists()
    return {"reader": None, "pay": {}}


if __name__ == "__main__":
    name = str(connection.settings_dict["NAME"])
    if not name.startswith(PREFIXES):
        sys.exit(f"refused: {name} is not a throw-away database")
    mode, target = sys.argv[1:]
    Path(target).write_text(json.dumps({"full": full, "rows": rows, "role": role}[mode]()), encoding="utf-8")
    print(f"seeded {mode}")

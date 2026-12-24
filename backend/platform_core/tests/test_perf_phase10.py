"""PHASE_10 / 10.7 performance evidence (marker ``perf``; ``pytest -m perf``). SYNTHETIC people, pay, rates
and offers.

As in ``test_perf_phase01`` to ``05``: real PostgreSQL, in process, numbers of the machine that ran them;
every budget is a TECHNICAL DEFAULT against gross regressions, no promise. ``ALEEKHAN_PERF_OUT=<file>``
writes them as JSON.

1. A labour rate run for 300 people after years of monthly runs of ten groups, and how long another write of
   the platform waits meanwhile. The run calculates without the audit chain lock and only checks and stores
   under it (REV-1336). Every month every sixth person gets a rise with a percentage of his own, and
   every earlier rate counts as visible (the engine would hide some): so nothing ends the search early.
2. Reads over HTTP: full pages of 100 from lists of 500 to 1,000 rows, and the logged read of a person's pay.
3. Writes: an estimate with 200 BOM lines and 60 operations; the daily jobs with 300 pay changes and 500
   certificates.
"""

from __future__ import annotations

import datetime as dt
import random
import time
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from platform_core.costing import estimates
from platform_core.costing.models import Estimate, EstimateLine, RateRevision
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase10_factories as f
from platform_core.devtools.engine_fixtures import network
from platform_core.engine.context import Actor, RequestContext
from platform_core.engine.uow import unit_of_work
from platform_core.hr import pay, policy, skills
from platform_core.hr.models import Certificate, PayRecord
from platform_core.tests import phase06_world
from platform_core.tests import phase10_world as w
from platform_core.tests import test_phase10_labour as labour
from platform_core.tests.phase10_api import Session, call
from platform_core.tests.test_perf_phase01 import RATES, _latency, _record
from platform_core.tests.threads import run_concurrently

pytestmark = [pytest.mark.perf]
PEOPLE, GROUPS = 300, 10
DAY = dt.timedelta(days=1)
RUN_BUDGET_S = 20.0
WAIT_BUDGET_S = 2.0
LIST_P95_BUDGET_MS = 5000.0
ESTIMATE_BUDGET_S = 20.0
JOBS_BUDGET_S = 120.0


def _timed(fn: Callable[[], Any]) -> tuple[float, Any]:
    start = time.perf_counter()
    got = fn()
    return round(time.perf_counter() - start, 2), got


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("audit_cleanup")
@pytest.mark.parametrize(("size", "years"), [(30, 3), (60, 3), (60, 5)])
def test_perf_labour_rate_run_and_the_wait_of_another_write(size: int, years: int) -> None:
    """``size`` 30: every person in one group; 60: every person in two groups."""
    phase06_world.catalogue()
    rng = random.Random(107)  # noqa: S311 - synthetic values
    cal, first_year, per_person = labour.calendar(), 2020 - years, size * GROUPS // PEOPLE
    classes = [f5.resource_class("SKILL") for _ in range(GROUPS)]
    people = [f5.member() for _ in range(PEOPLE)]
    worth = [rng.randint(10**9, 4 * 10**9) for _ in people]
    newest: list[PayRecord] = []
    for n, m in enumerate(people):
        labour.assign(m, cal)
        for extra in range(per_person):
            labour.skilled(m, classes[(n + extra) % GROUPS])
        newest.append(labour.raise_pay(m, str(worth[n]), dt.date(first_year, 1, 1)))
    for month in range(12 * years):
        year, on = first_year + month // 12, month % 12 + 1
        for n in range(PEOPLE) if month else ():
            if (n // GROUPS + month) % 6 == 0:
                worth[n] = round(worth[n] * rng.uniform(1.05, 1.4))
                newest[n] = labour.raise_pay(people[n], str(worth[n]), dt.date(year, on, 2))
        for g, cls in enumerate(classes):
            records = [r for n, r in enumerate(newest) if (g - n) % GROUPS < per_person]
            f.labour_run(cls, records, pay_as_of=dt.date(year, on, 15))

    who = labour.hr()
    seconds: dict[int, float] = {}

    def small_write() -> None:
        with unit_of_work(RequestContext(Actor.system()), require_event=False) as uow:
            uow.audit(action="platform.synthetic.perf", resource_type="platform.synthetic")

    def work(n: int) -> None:
        if n == 0:
            seconds[0], made = _timed(lambda: labour.run(who, classes[0]))
            assert made.member_count == size
        else:
            waits = []
            while 0 not in seconds:  # all the time, so also while the run stores
                waits.append(_timed(small_write)[0])
                time.sleep(0.02)
            seconds[1] = max(waits)

    assert run_concurrently(work, 2, timeout=300) == [None, None]
    _record(
        f"labour_rate_run_groups_of_{size}_after_{years}_years",
        {
            "people": PEOPLE,
            "earlier_runs": 12 * years * GROUPS,
            "run_s": seconds[0],
            "other_write_waited_s": seconds[1],  # the longest of the writes sent meanwhile
            "wait_budget_s": WAIT_BUDGET_S,
            "budget_s": RUN_BUDGET_S,
        },
    )
    assert seconds[0] < RUN_BUDGET_S <= policy.RUN_TIME_LIMIT_S and seconds[1] < WAIT_BUDGET_S


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_perf_reads(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    w.close_policy(monkeypatch)  # an estimate that needs no overhead rate
    network(settings)
    settings.ALEEKHAN_THROTTLE_RATES = {**settings.ALEEKHAN_THROTTLE_RATES, **RATES, "pay_view": "100000/min"}
    world = w.world(members=3)
    assert world.labour is not None
    boss = w.holder(*w.PERMISSIONS)
    model = estimates.create_estimate(boss.caller, **world.body)
    f.review(model)
    lines = list(EstimateLine.objects.filter(estimate=model).values())
    for n in range(499):
        e = f.estimate(world.bom, world.opc, as_of=w.AS_OF, quantity=Decimal(3), estimate_no=f"SYN-P-{n}")
        for line in lines:
            EstimateLine.objects.create(**{**line, "id": uuid.uuid4(), "estimate_id": e.pk})
        f.calculate(e, str(model.total_amount_rial) if model.total_amount_rial is not None else None)
        f.quote_revision(model)
    card = world.machine.card
    for n in range(499):  # rejected ones: a card has few in force
        f.decide(f.rate(card, no=n + 2, start=w.FAR), status="REJECTED")
    person = f5.member()
    for n in range(20):
        labour.raise_pay(person, str(10**9 + n), f.D0 + n * DAY)
    for _ in range(1000):
        f.pay_request(person, start=w.FAR)
        Certificate.objects.create(
            member=person,
            resource_class=f5.resource_class(),
            title="synthetic",
            issued_on=f.D0,
            valid_until=w.FAR,
        )
    assert (Estimate.objects.count(), RateRevision.objects.filter(card=card).count()) == (500, 500)

    reader = Session.of(boss)
    asked: dict[str, dict[str, Any]] = {
        "listEstimates": {}, "listQuotes": {}, "listCostRateRevisions": {"target": card.pk},
        "listPayChangeRequests": {}, "listCertificates": {},
    }  # fmt: skip
    out: dict[str, Any] = {}
    for op, kw in asked.items():
        first = reader.ask(op, query={"page_size": 100}, **kw)
        assert len(first["items"]) == 100, op
        out[op] = _latency(lambda op=op, kw=kw: call(reader.client, op, query={"page_size": 100}, **kw), 10)  # type: ignore[misc]
    body = {"purpose": "synthetic"}
    assert len(reader.ask("getMemberPay", body, target=person.pk)["records"]) == 20
    out["getMemberPay (20 records)"] = _latency(
        lambda: call(reader.client, "getMemberPay", body, target=person.pk), 10
    )
    _record("reads_page_of_100", {**out, "budget_p95_ms": LIST_P95_BUDGET_MS})
    assert all(m["p95_ms"] < LIST_P95_BUDGET_MS for m in out.values())


@pytest.mark.django_db
def test_perf_estimate_and_jobs() -> None:
    bom, opc, first = f.approved_inputs(more_lines=199, operations=[{} for _ in range(60)])
    for line in type(first).objects.filter(node__bom_revision=bom):
        f.decide(f.price(line))
    who = w.holder(*w.COSTING)
    body: dict[str, Any] = {
        "style_revision_id": str(bom.style_revision_id), "bom_revision_id": str(bom.pk),
        "opc_revision_id": str(opc.pk), "quantity": "500", "as_of": w.AS_OF.isoformat(),
    }  # fmt: skip
    estimate_s, made = _timed(lambda: estimates.create_estimate(who.caller, **body))
    count = EstimateLine.objects.filter(estimate=made).count()
    assert count >= 260

    today = f.D0 + 30 * DAY
    for _ in range(PEOPLE):
        f.approved_pay_request(f5.member(), today)
    owner = f5.member()
    for _ in range(500):
        Certificate.objects.create(
            member=owner, resource_class=f5.resource_class(), title="synthetic", issued_on=f.D0,
            valid_until=today,
        )  # fmt: skip
    pay_s, applied = _timed(pay.apply_due_pay)
    certificates_s, expired = _timed(skills.expire_certificates)
    assert (applied, expired) == (PEOPLE, 500)
    _record(
        "writes",
        {"estimate_lines": count, "estimate_s": estimate_s, "estimate_budget_s": ESTIMATE_BUDGET_S,
         "pay_changes_applied": applied, "pay_sweep_s": pay_s, "certificates_expired": expired,
         "certificate_sweep_s": certificates_s, "jobs_budget_s": JOBS_BUDGET_S},
    )  # fmt: skip
    assert estimate_s < ESTIMATE_BUDGET_S and pay_s < JOBS_BUDGET_S and certificates_s < JOBS_BUDGET_S

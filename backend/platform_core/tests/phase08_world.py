"""Synthetic PHASE_08 world for the 08.3 engine tests (not a test module). Every value is SYNTHETIC
(«محیط آزمایشی — داده ساختگی»); only the four product grades are decided values (DEC-019 Q2).

* :func:`seed_permissions` - TEST-ONLY, on top of the product's matrix (``test_phase08_matrix.py`` tests that
  one): the permissions of the operations that are not routed yet, a role ``syn_quality_all`` with every
  quality permission, so that one engine test can take both sides of a case, a role for the own records of a
  person outside quality, and the engineering capacity. Nothing here is a proposal for the matrix.
* :func:`open_gates` - TEST-ONLY: the named rule gates open for one test; the product constant is unchanged.
* :class:`World` - people and :meth:`World.do`, which runs a command and at once proves for this very call:
  audit and event written, the same key replays without a second effect, and **every** changed argument is
  refused with 422.
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Callable
from types import MappingProxyType
from typing import Any

import pytest
import yaml
from django.conf import settings
from django.db import connection, models, transaction

from platform_core.devtools import phase08_factories as f8
from platform_core.devtools.engine_fixtures import ensure_upload_types
from platform_core.devtools.phase01_factories import SYN
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.engine.errors import AleekhanError, IdempotencyKeyReused
from platform_core.identity.models import Permission, Role, RolePermission
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.quality import gates
from platform_core.quality.commands import Outcome
from platform_core.quality.models import QualityNcr
from platform_core.quality.product_models import QualityInspection, QualityProductHold
from platform_core.quality.production_port import RIGHTS
from platform_core.quality.refusals import GATE_REASON, R8, REASON_CODE

from .openapi_contract import REPO_ROOT
from .phase08_names import V80

CONTRACT = REPO_ROOT / "docs" / "api" / "planned" / "phase-08.yaml"
OWN_ONLY = ("quality.capa.complete", "quality.defect_report.create", "quality.defect_report.read")
LATER = V80.LATER
HAND_OVER = RIGHTS.hand_over  # asked by Production, no operation of ours has it
TEST_ROLES = ("syn_quality_all", "syn_action_owner")
ALL_GATES = tuple(GATE_REASON)
NOTE = f8.NOTE


def planned() -> dict[str, Any]:
    doc: dict[str, Any] = yaml.load(CONTRACT.read_text(encoding="utf-8"), Loader=yaml.CSafeLoader)
    return doc


def _find(node: Any, key: str) -> Any:
    if isinstance(node, dict):
        if key in node:
            return node[key]
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            found = _find(child, key)
            if found is not None:
                return found
    return None


def planned_block() -> dict[str, Any]:
    block: dict[str, Any] = _find(planned(), "planned_phase08")
    return block


def seed_permissions() -> None:
    """TEST-ONLY (module docstring)."""
    from .conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    block = planned_block()
    for action in (*LATER, HAND_OVER):
        Permission.objects.create(
            action=action,
            module="quality",
            description_fa=f"مجوز ساختگی {SYN}",
            mfa_step_up=action in block["mfa_permissions"],
            business_approval=False,
            maker_checker=True,
            matrix_version="99.0",
            decision_id="DEC-032",
        )
    for code in TEST_ROLES:
        Role.objects.create(
            code=code,
            name_fa=f"نقش ساختگی {SYN}",
            kind="BUSINESS",
            status="DRAFT",
            matrix_version="99.0",
            decision_id="DEC-032",
        )
    grants = [("syn_quality_all", a, "SCOPE") for a in block["permissions"]]
    grants.append(("syn_quality_all", HAND_OVER, "SCOPE"))
    grants += [("syn_action_owner", a, "OWN") for a in OWN_ONLY]
    grants.append(("engineering_approver", "quality.deviation.approve", "SCOPE"))
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        try:
            for role, action, mode in grants:
                RolePermission.objects.create(
                    role=Role.objects.get(code=role), permission_id=action, grant_mode=mode
                )
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")
    Role.objects.filter(code__in=TEST_ROLES).update(status="ACTIVE")


def open_gates(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    assert set(names) <= set(GATE_REASON)
    monkeypatch.setattr(
        gates,
        "APPROVED_GATES",
        MappingProxyType({**gates.APPROVED_GATES, **{n: "08.3 test (synthetic)" for n in names}}),
    )


def _quality_rows() -> tuple[int, int]:
    """Builders of other phases inside a refused call may write their own events."""
    return (
        AuditEvent.objects.filter(resource_type__startswith="quality.").count(),
        OutboxEvent.objects.filter(aggregate_type__startswith="quality.").count(),
    )


def refused(
    fn: Callable[[], Any], reason: R8 | None = None, *, code: str | None = None, at: str | None = None
) -> AleekhanError:
    """``fn`` is refused with this reason (or top-level code) and leaves no audit row and no event.

    ``at``: the field that the engine names. The database behind it gives the same reason but cannot say which
    input is wrong, so only this shows that the rule of the engine works."""
    before = _quality_rows()
    with pytest.raises(AleekhanError) as exc:
        fn()
    expected = code or str(REASON_CODE[R8(str(reason))])
    assert str(exc.value.code) == expected, (exc.value.code, exc.value.errors)
    if reason is not None:
        assert [e.code for e in exc.value.errors] == [reason.value], exc.value.errors
    if at is not None:
        assert [e.field for e in exc.value.errors] == [at], (exc.value.errors, exc.value.detail)
    assert _quality_rows() == before
    return exc.value


class World:
    """``m`` writes, ``a`` decides, ``a2`` and ``o`` are further people; all hold every quality permission
    and the role ``quality_manager`` (the QA capacity). ``op``
    acts on his own records only, ``com`` and ``eng`` approve permits, ``nobody`` holds another role."""

    def __init__(self) -> None:
        self.m, self.a, self.a2, self.o = (holder("syn_quality_all", "quality_manager") for _ in range(4))
        self.op = holder("syn_action_owner")
        self.com, self.eng = holder("commercial_manager"), holder("engineering_approver")
        self.nobody = holder("employee")

    def call(self, fn: Callable[..., Outcome], who: Who, *args: Any, **kw: Any) -> Outcome:
        """Run ``fn`` with a new key and, where it takes one, the current version of its record."""
        kw.setdefault("idempotency_key", uuid.uuid4())
        self.versions(fn, args, kw)
        return fn(who.caller, *[a.pk if isinstance(a, models.Model) else a for a in args], **kw)

    @staticmethod
    def versions(fn: Callable[..., Outcome], args: tuple[Any, ...], kw: dict[str, Any]) -> None:
        """The versions that somebody who looked just now would send."""
        wanted = inspect.signature(fn).parameters
        if "expected_version" in wanted and "expected_version" not in kw:
            if args and isinstance(args[0], QualityNcr):
                args[0].refresh_from_db()  # the writes of its actions raise the version of a case
            hold = kw.get("product_hold_id", "")  # a decision on blocked goods names its hold
            kw["expected_version"] = (
                args[0] if args else QualityProductHold.objects.get(pk=hold)
            ).row_version
        if "inspection_version" in wanted and "inspection_version" not in kw:
            seen = QualityInspection.objects.filter(return_reinspection_id=args[0].pk).order_by("-created_at")
            kw["inspection_version"] = next((i.row_version for i in seen if i.status != "CANCELLED"), 1)

    def do(self, fn: Callable[..., Outcome], who: Who, *args: Any, **kw: Any) -> Outcome:
        key = uuid.uuid4()
        self.versions(fn, args, kw)
        events = OutboxEvent.objects.count()
        audit = AuditEvent.objects.count()
        out = self.call(fn, who, *args, **kw, idempotency_key=key)
        with connection.cursor() as cur:  # what a real commit would check
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")
        done = OutboxEvent.objects.count(), AuditEvent.objects.count()
        assert done[0] > events and done[1] - audit == done[0] - events and not out.replayed
        again = self.call(fn, who, *args, **kw, idempotency_key=key)
        assert again.replayed and again.as_body() == out.as_body()
        given = inspect.signature(fn).bind(
            who.caller, *[a.pk if isinstance(a, models.Model) else a for a in args], **kw, idempotency_key=key
        )
        given.apply_defaults()
        for name in given.arguments:
            if name in ("caller", "idempotency_key", "request_id"):
                continue
            if fn.__name__ == "complete_action" and name == "capa_action_id":
                continue  # its record scope is checked before the key: 404
            other = {**given.arguments, name: "SYN-OTHER"}
            with pytest.raises(IdempotencyKeyReused):
                fn(**other)
        assert (OutboxEvent.objects.count(), AuditEvent.objects.count()) == done
        for obj in args[:1]:
            if isinstance(obj, models.Model):
                obj.refresh_from_db()
        return out


def world() -> World:
    seed_permissions()
    return World()


def catalogue() -> None:
    """The catalogues after a transactional flush (race tests)."""
    from . import phase06_world

    phase06_world.catalogue()
    ensure_upload_types()

"""Synthetic world of the assistant tests (PHASE_11 / 11.3; not a test module). «محیط آزمایشی — داده ساختگی»

Every switch is opened for one test only, with invented decision numbers and the scripted fake provider."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest
from django.db.models.functions import Now

from platform_core.ai import budget, conversations, gateway, policy, runner, tool_policy
from platform_core.ai.models import AiConversation, AiGateway, AiRequest, AiToolPermission
from platform_core.ai.provider import FinalAnswer, OutboundMessage, ToolRequest, use_test_provider
from platform_core.commercial.models import CustomerOrder, CustomerOrderLine
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools.ai_fake_provider import FakeProvider, Step
from platform_core.devtools.engine_fixtures import ensure_catalogue, give_role
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.identity.models import RoleAssignment, RolePermission
from platform_core.product_identity.models import Customer, CustomerBrand, Serial

from . import phase11_world as w

__all__ = ["give_role", "holder"]
GATES = ("N11-1", "N11-6", "N11-7", "N11-9", "DEC-110")
CUSTOMER, LEGAL, BRAND = "شرکت آلفاپوش پارس", "Alfapoosh Leather Co", "نیلگون"
SEES, BLIND, OWNER = "commercial_officer", "production_manager", "owner_admin"
_USE = ("ai.assistant.use", "ai.proposal.create")
_READ = ("ai.gateway.read", "ai.tool_policy.read", "ai.usage.read", "ai.audit.read")
_ADMIN = (
    "ai.gateway.enable",
    "ai.gateway.disable",
    "ai.budget.set",
    "ai.tool_policy.propose",
    "ai.tool_policy.approve",
    "ai.tool_policy.revoke",
)
TOOL_READS = (
    "commercial.order.read",
    "identity.serial.read",
    "planning.schedule.read",
    "warehouse.stock.read",
    "material.master.read",
)


@dataclass(frozen=True)
class AiWorld:
    seer: Who  # may see customers
    blind: Who  # may use the assistant and read orders, but no customer
    plain: Who  # may use the assistant, no business right at all
    owner: Who
    owner2: Who
    customer: Customer
    brand: CustomerBrand
    order: CustomerOrder
    serial: Serial


def world(monkeypatch: pytest.MonkeyPatch, *gates: str) -> AiWorld:
    ensure_catalogue()
    f2.ensure_phase02_catalogue()
    everybody = (*_USE, *_READ, *_ADMIN)
    w.grant_planned(everybody, (), {SEES: _USE, BLIND: _USE, "employee": _USE, OWNER: everybody})
    w.grant(SEES, *TOOL_READS, "identity.customer.read")
    w.grant(BLIND, *TOOL_READS)
    assert not RolePermission.objects.filter(
        role__code__in=(BLIND, "employee"), permission_id="identity.customer.read"
    ).exists()
    w.open_gates(monkeypatch, *(gates or GATES))
    customer = f2.customer(display_name_fa=CUSTOMER, legal_name_fa=LEGAL)
    brand = f2.brand(customer, brand_name_fa=BRAND)
    order, serial = new_order(customer, brand)
    return AiWorld(
        seer=holder(SEES),
        blind=holder(BLIND),
        plain=holder("employee"),
        owner=holder(OWNER),
        owner2=holder(OWNER),
        customer=customer,
        brand=brand,
        order=order,
        serial=serial,
    )


def new_order(customer: Customer, brand: CustomerBrand | None = None) -> tuple[CustomerOrder, Serial]:
    _t, _c, _p, style, rev = f2.styled()
    maker = user()
    o = f2.order(
        customer,
        maker,
        brand=brand,
        external_po_number="PO-ALFA-77",
        customer_representative_name="نماینده ساختگی",
        requested_due_date=date(2030, 3, 1),
    )
    line = f2.line(o, style, rev, requested_due_date=date(2030, 3, 1))
    CustomerOrder.objects.filter(pk=o.pk).update(status="VALIDATED")
    f2.confirm_order(o.pk, user())
    o.refresh_from_db()
    line = CustomerOrderLine.objects.get(pk=line.pk)
    assert line.serial_id is not None
    return o, Serial.objects.get(pk=line.serial_id)


def set_budget(who: Who, ceiling: str = "100000", **over: Any) -> Any:
    values: dict[str, Any] = {
        "expected_version": budget.row_version(budget.newest()),
        "period": "DAY",
        "ceiling_amount": ceiling,
        "currency": "XTS",
        "input_price": "1",
        "output_price": "2",
        "tariff_unit_tokens": 1000,
        "reason": "synthetic",
    }
    return budget.set_budget(who.caller, **{**values, **over})


def take_roles(who: Who) -> None:
    RoleAssignment.objects.filter(user=who.user).update(
        status="REVOKED", revoked_at=Now(), revoke_reason="synthetic"
    )


def grant_tools(aw: AiWorld, *keys: str, roles: tuple[str, ...] = (SEES, BLIND, "employee")) -> None:
    for key in keys or tuple(k for k in policy.TOOLS if k not in policy.NOT_APPROVED):
        for role in roles:
            if AiToolPermission.objects.filter(tool_key=key, role__code=role, status="ACTIVE").exists():
                continue
            p = tool_policy.propose(
                aw.owner.caller, tool_key=key, role_code=role, max_security_class="S1", reason="synthetic"
            )
            tool_policy.approve(aw.owner2.caller, p.pk, expected_version=p.row_version, reason="synthetic")


def enable(who: Who, key: str = "syn_provider") -> dict[str, Any]:
    return gateway.enable(
        who.caller,
        provider_key=key,
        expected_version=AiGateway.objects.get().row_version,
        reason="synthetic",
    )


@contextmanager
def running(
    aw: AiWorld, *steps: Step, tools: bool = True, ceiling: str = "100000", **kw: Any
) -> Iterator[FakeProvider]:
    """Gateway ON with the scripted provider."""
    provider = FakeProvider(*steps, **kw)
    with pytest.MonkeyPatch.context() as mp, use_test_provider(provider):
        mp.setattr(policy, "RETENTION_DAYS", 30)
        if budget.newest() is None:
            set_budget(aw.owner, ceiling)
        if tools:
            grant_tools(aw)
        if AiGateway.objects.get().state != "ON":
            enable(aw.owner)
        yield provider


def talk(who: Who, title: str = "گزارش هفته") -> AiConversation:
    return conversations.create_conversation(who.caller, title=title)


def ask(who: Who, question: str, *, confirm: bool = True, talk_id: uuid.UUID | None = None) -> AiRequest:
    r = conversations.ask(who.caller, talk_id or talk(who).pk, question=question)
    if confirm and r.state == "NEEDS_CONFIRMATION":
        r = conversations.confirm(who.caller, r.pk, expected_version=r.row_version)
    return r


def answered(who: Who, question: str, **kw: Any) -> AiRequest:
    """Ask, confirm and run."""
    r = ask(who, question, **kw)
    runner.run_question(r.pk)
    r.refresh_from_db()
    return r


# ------------------------------------------------------------------------------------ steps of the model
def use(tool_key: str, **arguments: Any) -> ToolRequest:
    return ToolRequest(tool_key, arguments)


def say(text: str = "پاسخ ساختگی", *sources: int) -> FinalAnswer:
    return FinalAnswer(text, sources or (1,))


def last_result(message: OutboundMessage) -> Mapping[str, Any]:
    result: Mapping[str, Any] = json.loads(message.exchanges[-1].result)
    return result

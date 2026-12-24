"""Synthetic builders of the PHASE_11 / 11.2 database tests. Invented keys and values only: no factory rule,
price, ceiling, retention period, provider or name. The "cipher texts" are fixed bytes; encryption is 11.3."""

from __future__ import annotations

import itertools
import secrets
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import F
from django.db.models.functions import Now
from django.utils import timezone

from platform_core.ai.models import (
    AiActionProposal,
    AiBudget,
    AiConversation,
    AiGateway,
    AiPseudonym,
    AiRequest,
    AiSourceReference,
    AiToolCall,
    AiToolPermission,
    AiUsage,
)
from platform_core.identity.models import Role, User
from platform_core.params.layout_models import DynamicFieldRetirement, FormLayout, FormLayoutRevision
from platform_core.params.models import DynamicFieldDefinition
from platform_core.product_identity.jalali import TEHRAN
from platform_core.rules.models import RuleDefinition, RuleGoldenCase, RuleRevision

from .phase01_factories import user

_seq = itertools.count(1)
SEALED = b"synthetic-sealed-bytes"
PROVIDER = "syn_provider"


def key(prefix: str = "syn") -> str:
    return f"{prefix}_{secrets.token_hex(4)}"


def today() -> date:
    """The day of the budget: Tehran, as in 1102."""
    return timezone.localtime(timezone.now(), TEHRAN).date()


def later(hours: int = 1) -> Any:
    return timezone.now() + timedelta(hours=hours)


def lit(value: str) -> dict[str, Any]:
    return {"op": "LITERAL", "literal": value}


def var(name: str) -> dict[str, Any]:
    return {"op": "VARIABLE", "variable": name}


def inp(name: str, value_type: str = "DECIMAL", uom: str | None = None) -> dict[str, Any]:
    return {"key": name, "value_type": value_type, "uom": uom}


# ---------------------------------------------------------------------- rules
def rule(**over: Any) -> RuleDefinition:
    values: dict[str, Any] = {
        "rule_key": key("syn_rule"),
        "group": "PLATFORM",
        "label_fa": "قاعده ساختگی",
        "owner_module": "platform",
        "decision_id": "DEC-999",
        "created_by": user(),
    }
    return RuleDefinition.objects.create(**{**values, **over})


def rule_draft(
    r: RuleDefinition | None = None, *, depends_on: str = "syn_input", author: User | None = None, **over: Any
) -> RuleRevision:
    r = r or rule()
    values: dict[str, Any] = {
        "rule": r,
        "revision_no": RuleRevision.objects.filter(rule=r).count() + 1,
        "scope_level": "FACTORY",
        "inputs": [inp(depends_on)],
        "expression": {"op": "ADD", "args": [var(depends_on), lit("1")]},
        "result_type": "DECIMAL",
        "effective_from": later(),
        "reason": "synthetic",
        "created_by": author or user(),
    }
    return RuleRevision.objects.create(**{**values, **over})


def golden(rev: RuleRevision, case_no: int = 1, author: User | None = None) -> RuleGoldenCase:
    return RuleGoldenCase.objects.create(
        revision=rev,
        case_no=case_no,
        inputs={"syn_input": "1"},
        expected="2",
        source_ref="synthetic",
        created_by=author or rev.created_by,
    )


def _set(rev: Any, **values: Any) -> None:
    type(rev).objects.filter(pk=rev.pk).update(**values)
    rev.refresh_from_db()


def submit(rev: Any, by: User | None = None) -> None:
    extra = {"golden_checked_at": Now()} if isinstance(rev, RuleRevision) else {}
    _set(rev, status="IN_REVIEW", submitted_by=by or rev.created_by, submitted_at=Now(), **extra)


def approve(rev: Any, by: User | None = None) -> None:
    _set(rev, status="APPROVED", decided_by=by or user(), decided_at=Now())


def publish(rev: Any, by: User | None = None) -> None:
    """Supersedes the current publication of the same owner (and scope), then publishes."""
    same = (
        {"layout": rev.layout_id}
        if isinstance(rev, FormLayoutRevision)
        else {
            k: getattr(rev, k)
            for k in (
                "rule_id",
                "scope_level",
                "scope_unit_id",
                "scope_line_id",
                "scope_product_id",
                "scope_style_id",
            )
        }
    )
    same = {k if v is not None else f"{k}__isnull": v if v is not None else True for k, v in same.items()}
    type(rev).objects.filter(status="PUBLISHED", **same).update(status="SUPERSEDED", superseded_at=Now())
    _set(rev, status="PUBLISHED", published_by=by or user(), published_at=Now())


def published_rule(r: RuleDefinition | None = None, **over: Any) -> RuleRevision:
    rev = rule_draft(r, **over)
    golden(rev)
    submit(rev)
    approve(rev)
    publish(rev)
    return rev


RULE_CONTENT = (
    "scope_level",
    "scope_unit_id",
    "scope_line_id",
    "scope_product_id",
    "scope_style_id",
    "inputs",
    "expression",
    "result_type",
    "result_uom",
)


def rollback_values(target: Any, by: User) -> dict[str, Any]:
    """The values of a restored revision: same content, waiting for a second person (DEC-135, 1104)."""
    if isinstance(target, RuleRevision):
        content = {"rule": target.rule, **{c: getattr(target, c) for c in RULE_CONTENT}}
        count = RuleRevision.objects.filter(rule=target.rule).count()
    else:
        content = {"layout": target.layout, "fields": target.fields}
        count = FormLayoutRevision.objects.filter(layout=target.layout).count()
    return {
        **content,
        "revision_no": count + 1,
        "effective_from": Now(),
        "status": "IN_REVIEW",
        "reason": "synthetic rollback",
        "restored_from": target,
        "created_by": by,
        "submitted_by": by,
        "submitted_at": Now(),
    }


def put_back(target: Any, by: User | None = None) -> Any:
    """``by`` puts it back, two others approve and publish."""
    rev = type(target).objects.create(**rollback_values(target, by or user()))
    rev.refresh_from_db()
    approve(rev)
    publish(rev)
    return rev


# ---------------------------------------------------------------------- layout, fields
def dynamic_field(
    *, published: bool = True, author: User | None = None, **over: Any
) -> DynamicFieldDefinition:
    values: dict[str, Any] = {
        "field_key": key("syn_field"),
        "entity_scope": "customer",
        "label_fa": "فیلد ساختگی",
        "datatype": "STRING",
        "security_class": "S1",
        "created_by": author or user(),
    }
    f = DynamicFieldDefinition.objects.create(**{**values, **over})
    if published:
        _set(f, status="PUBLISHED", published_by=user(), published_at=Now())
    return f


def retirement(field: DynamicFieldDefinition, by: User | None = None) -> DynamicFieldRetirement:
    r = DynamicFieldRetirement.objects.create(field=field, reason="synthetic", created_by=by or user())
    r.refresh_from_db()
    return r


def close_retirement(r: DynamicFieldRetirement, status: str, by: User) -> None:
    _set(r, status=status, decided_by=by, decided_at=Now(), decision_reason="synthetic")


def retire(field: DynamicFieldDefinition, by: User | None = None) -> None:
    """One person asks, ``by`` approves; the field follows."""
    who = by or user()
    close_retirement(retirement(field), "APPROVED", who)
    _set(field, status="RETIRED", retired_by=who, retired_at=Now())


def layout(scope: str = "customer") -> FormLayout:
    return FormLayout.objects.get_or_create(
        entity_scope=scope, defaults={"label_fa": "فرم ساختگی", "created_by": user()}
    )[0]


def entry(field_key: str, order: int = 1, **over: Any) -> dict[str, Any]:
    base = {
        "field_key": field_key,
        "zone_key": "syn_zone",
        "display_order": order,
        "required": False,
        "required_if": None,
        "access": "EDITABLE",
    }
    return {**base, **over}


def layout_draft(
    lay: FormLayout | None = None, fields: list[Any] | None = None, **over: Any
) -> FormLayoutRevision:
    lay = lay or layout()
    values: dict[str, Any] = {
        "layout": lay,
        "revision_no": FormLayoutRevision.objects.filter(layout=lay).count() + 1,
        "fields": [entry("builtin_name")] if fields is None else fields,
        "effective_from": later(),
        "reason": "synthetic",
        "created_by": user(),
    }
    return FormLayoutRevision.objects.create(**{**values, **over})


def published_layout(lay: FormLayout | None = None, fields: list[Any] | None = None) -> FormLayoutRevision:
    rev = layout_draft(lay, fields)
    submit(rev)
    approve(rev)
    publish(rev)
    return rev


# ---------------------------------------------------------------------- AI
def budget(ceiling: str = "100", **over: Any) -> AiBudget:
    values: dict[str, Any] = {
        "version_no": AiBudget.objects.count() + 1,
        "period": "DAY",
        "ceiling_amount": Decimal(ceiling),
        "currency": "XTS",  # ISO 4217 test code
        "input_price": Decimal("1"),
        "output_price": Decimal("1"),
        "tariff_unit_tokens": 1000,
        "set_by": user(),
        "reason": "synthetic",
    }
    return AiBudget.objects.create(**{**values, **over})


def gateway_on(**over: Any) -> AiGateway:
    if not AiBudget.objects.exists():
        budget()
    values: dict[str, Any] = {
        "state": "ON",
        "provider_kind": "EXTERNAL",
        "provider_key": PROVIDER,
        "provider_decision_id": "DEC-998",
        "retention_decision_id": "DEC-997",
        "text_retention_days": 0,
        "enabled_by": user(),
        "enabled_at": Now(),
    }
    AiGateway.objects.filter(pk=1).update(**{**values, **over})
    return AiGateway.objects.get()


def gateway_stop() -> None:
    AiGateway.objects.filter(pk=1).update(state="SUSPENDED", suspended_by=user(), suspended_at=Now())


def conversation(owner: User | None = None) -> AiConversation:
    return AiConversation.objects.create(owner=owner or user(), title_ciphertext=SEALED, key_ref="syn-key")


def ai_request(state: str = "QUEUED", **over: Any) -> AiRequest:
    values: dict[str, Any] = {
        "conversation": over.pop("conversation", None) or conversation(),
        "state": state,
        "question_ciphertext": SEALED,
        "outbound_question_ciphertext": SEALED,
        "key_ref": "syn-key",
        "policy_version": "syn-1",
    }
    if state == "QUEUED":
        values["confirmed_at"] = Now()
    if state == "REFUSED":
        values |= {"refusal_reason": "PROVIDER_DISABLED", "finished_at": Now()}
    return AiRequest.objects.create(**{**values, **over})


def usage(**over: Any) -> AiUsage:
    values: dict[str, Any] = {
        "day": today(),
        "provider_key": PROVIDER,
        "currency": "XTS",
        "budget": AiBudget.objects.order_by("-version_no").first(),
        "period_started_on": today(),
    }
    return AiUsage.objects.create(**{**values, **over})


def running_request(**over: Any) -> AiRequest:
    """Gateway ON, the upper bound reserved, the request RUNNING."""
    if AiGateway.objects.get().state != "ON":
        gateway_on()
    use = AiUsage.objects.filter(day=today()).first() or usage()
    AiUsage.objects.filter(pk=use.pk).update(reserved_amount=F("reserved_amount") + 1)
    req = ai_request(**over)
    _set(
        req,
        state="RUNNING",
        started_at=Now(),
        provider_key=PROVIDER,
        usage=use,
        reserved_amount=Decimal("1"),
    )
    return req


def tool_call(req: AiRequest, call_no: int = 1, **over: Any) -> AiToolCall:
    values: dict[str, Any] = {
        "request": req,
        "call_no": call_no,
        "tool_key": "order_lookup",
        "outcome": "RETURNED",
        "permission_checked": "commercial.order.read",
        "record_count": 1,
        "fields_sent": ["order_no", "lines.quantity"],
        "started_at": Now(),
        "duration_ms": 5,
    }
    return AiToolCall.objects.create(**{**values, **over})


def source(req: AiRequest, call: AiToolCall, source_no: int = 1, **over: Any) -> AiSourceReference:
    values: dict[str, Any] = {
        "request": req,
        "source_no": source_no,
        "tool_call": call,
        "entity_type": "commercial.customer_order",
        "entity_id": "00000000-0000-4000-8000-000000000001",
        "revision": "3",
        "as_of": Now(),
        "stale": False,
    }
    return AiSourceReference.objects.create(**{**values, **over})


def answered_request() -> AiRequest:
    req = running_request()
    source(req, tool_call(req))
    _set(req, state="ANSWERED", answer_ciphertext=SEALED, finished_at=Now())
    return req


def pseudonym(req: AiRequest, **over: Any) -> AiPseudonym:
    return AiPseudonym.objects.create(**{"request": req, "placeholder": f"CUSTOMER_{next(_seq):08d}", **over})


def proposal(req: AiRequest) -> AiActionProposal:
    return AiActionProposal.objects.create(
        request=req, text_ciphertext=SEALED, key_ref="syn-key", target_page=12
    )


def tool_permission(
    tool: str = "order_lookup", role: str = "management_viewer", **over: Any
) -> AiToolPermission:
    values: dict[str, Any] = {
        "tool_key": tool,
        "role": Role.objects.get(code=role),
        "max_security_class": "S1",
        "reason": "synthetic",
        "proposed_by": user(),
    }
    return AiToolPermission.objects.create(**{**values, **over})

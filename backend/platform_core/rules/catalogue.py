"""Read-only catalogue of page 47 (P11-C-01, N11-2 (a)): the rules other modules own, next to the registry.

A module rule keeps its table, its approval and its history. This file reads which revision is in force and
says where the rule is changed; it holds no write path, and every write of the registry on such a rule is
refused ``RULE_OWNED_BY_MODULE``. Only the existence and the revision are shown, never the content of the rule
(a prefix, a rate, a method): that needs the read permission of the owning module, on its own page.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from platform_core.engineering.models import DieCodeRuleRevision
from platform_core.engineering.time_models import TimePolicy
from platform_core.product_identity.models import CodeRuleRevision

from .models import RuleGroup

_NAMESPACE: Final = uuid.UUID("3f0c7a52-7f0e-5d1b-9a43-6f2b1c0d1101")  # fixed, so an id never changes


@dataclass(frozen=True)
class ModuleRule:
    rule_key: str
    group: str
    label_fa: str
    owner_module: str
    decision_id: str
    owner_reference: str  # path of the owning resource
    current: Callable[[], Any | None]  # the one revision in force, or None (several / none / kept in code)

    @property
    def rule_id(self) -> uuid.UUID:
        return uuid.uuid5(_NAMESPACE, self.rule_key)

    def view(self) -> dict[str, Any]:
        row = self.current()
        return {
            "rule_id": str(self.rule_id),
            "rule_key": self.rule_key,
            "group": str(self.group),
            "label_fa": self.label_fa,
            "owner_module": self.owner_module,
            "decision_id": self.decision_id,
            "origin": "MODULE",
            "owner_reference": self.owner_reference,
            "current_revision_id": None if row is None else str(row.pk),
            "in_review_count": None,  # counted and decided in the owning module
            "row_version": 1 if row is None else row.row_version,
        }


def _none() -> None:
    return None


_RULES: Final = (
    ModuleRule(
        "product_code_rule",
        RuleGroup.CODING,
        "قاعده کد ۱۴ رقمی محصول",
        "product_identity",
        "DEC-005",
        "/identity/code-rule-revisions",
        lambda: CodeRuleRevision.objects.filter(status="ACTIVE").first(),
    ),
    ModuleRule(
        "die_code_rule",
        RuleGroup.CODING,
        "قاعده کد ۱۴ رقمی قالب",
        "engineering",
        "DEC-008",
        "/engineering/die-code-rules",
        lambda: DieCodeRuleRevision.objects.filter(status="ACTIVE").first(),
    ),
    ModuleRule(  # one rule per role, kind or material: the list is on the owning page
        "waste_rules",
        RuleGroup.PRODUCTION,
        "قواعد ضایعات مواد",
        "engineering",
        "DEC-031",
        "/engineering/waste-rules",
        _none,
    ),
    ModuleRule(
        "time_policy",
        RuleGroup.PRODUCTION,
        "روش زمان‌سنجی",
        "engineering",
        "DEC-011",
        "/engineering/time-policies",
        lambda: TimePolicy.objects.filter(status="APPROVED").first(),
    ),
    ModuleRule(  # planning/snapshot.py: a labelled technical default in code, no row
        "capacity_solver_rule_set",
        RuleGroup.PLANNING,
        "قواعد حل‌کننده ظرفیت",
        "planning",
        "DEC-088",
        "/planning/capacity-scenarios",
        _none,
    ),
)
MODULE_RULES: Final[Mapping[uuid.UUID, ModuleRule]] = MappingProxyType({r.rule_id: r for r in _RULES})
MODULE_KEYS: Final = frozenset(r.rule_key for r in _RULES)


def rules_of(group: str | None = None) -> list[ModuleRule]:
    return [r for r in _RULES if group is None or r.group == group]


def module_views(group: str | None = None) -> list[dict[str, Any]]:
    return [r.view() for r in rules_of(group)]

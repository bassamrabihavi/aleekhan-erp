"""Which rule applies, and its result (PHASE_11, D10). Internal service for the modules: no caller, no
permission check; the read operation of page 47 is ``registry.effective_rule``.

* **At a time.** A revision applies from ``effective_from`` until the next one of the same scope starts. The
  start is never before the publication, so a new revision cannot reach a result of the past: asking for an
  old time gives the revision of that time. The result names every revision it used (:class:`RuleResult`); the
  consumer stores them.
* **Missing = stop.** No revision in force, or a decision that is not (or no longer) in the reviewed registry:
  ``RULE_NOT_APPROVED``. There is no default value.
* **Scope.** One fitting scope: it applies. Two or more: the more specific one wins, style > product > line >
  unit > factory: DEC-144 (a), PROVISIONAL (DEC-068 default, a later answer of the employer wins). While that
  decision is not in the registry the lookup stops at the gate ``scope_precedence``. A unit fits only itself,
  not the units below it. A style belongs to one product and a line to at most one unit: a place that names
  only the style or the line is completed from the master data (:func:`scopes_of`, REV-1254). A version of a
  narrower scope, once started, hides the wider one there for good: no operation ends a scope.
* **Rules inside rules.** An input that carries the key of a registry rule is the result of that rule, looked
  up at the same time and place. The caller cannot supply it.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from django.db.models import Q

from platform_core.engine.context import db_now
from platform_core.engine.rules import is_rule_approved
from platform_core.org.models import OrgUnit
from platform_core.product_identity.models import Product, Style
from platform_core.resources.models import LineInstance

from . import expression as X
from . import gates
from .common import RELEASED
from .lifecycle import Kind, in_force_each
from .models import SCOPE_COLUMNS, RuleDefinition, RuleRevision, RuleScopeLevel
from .refusals import R11, refuse

L = RuleScopeLevel
MOST_SPECIFIC_FIRST: Final = (L.STYLE, L.PRODUCT, L.LINE, L.UNIT, L.FACTORY)  # DEC-144 (a), PROVISIONAL
SCOPE_ID_COLUMNS: Final = tuple(f"{c}_id" for c in SCOPE_COLUMNS.values())
RULES: Final = Kind(
    model=RuleRevision,
    owner_model=RuleDefinition,
    owner="rule",
    resource="platform.rule_revision",
    content=(
        "scope_level",
        *SCOPE_ID_COLUMNS,
        "inputs",
        "expression",
        "result_type",
        "result_uom",
    ),
    scope=("scope_level", *SCOPE_ID_COLUMNS),
    past_start=R11.RULE_EFFECTIVE_IN_PAST,
)


@dataclass(frozen=True)
class Place:
    """Where a rule is asked for. An empty place matches only FACTORY rules."""

    style_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    line_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None


Scope = tuple[str, uuid.UUID | None]  # level and entity; the entity of FACTORY is None
NOWHERE: Final = Place()


def scopes_of(place: Place) -> list[Scope]:
    """Every scope that fits the place, in the order of the lookup. A product or unit that the caller left out
    is read from the style or line: without it a version of that product would be skipped in silence."""
    product_id, unit_id = place.product_id, place.unit_id
    if place.style_id is not None and product_id is None:
        product_id = Style.objects.filter(pk=place.style_id).values_list("product_id", flat=True).first()
        if product_id is None:
            refuse(R11.RULE_SCOPE_INVALID, field="style_id", detail="no such style")
    if place.line_id is not None and unit_id is None:  # a line may have no unit
        line = LineInstance.objects.filter(pk=place.line_id).only("org_unit_id").first()
        if line is None:
            refuse(R11.RULE_SCOPE_INVALID, field="line_id", detail="no such line")
        unit_id = line.org_unit_id
    ids = {L.STYLE: place.style_id, L.PRODUCT: product_id, L.LINE: place.line_id, L.UNIT: unit_id}
    return [(lv, ids.get(lv)) for lv in MOST_SPECIFIC_FIRST if lv == L.FACTORY or ids[lv] is not None]


def place_of(entity_id: uuid.UUID | None) -> Place:
    """The place of one style, product, line or unit (contract ``scope_entity_id``)."""
    if entity_id is None:
        return Place()
    style = Style.objects.filter(pk=entity_id).values_list("product_id", flat=True).first()
    if style is not None:
        return Place(style_id=entity_id, product_id=style)
    if Product.objects.filter(pk=entity_id).exists():
        return Place(product_id=entity_id)
    line = LineInstance.objects.filter(pk=entity_id).first()
    if line is not None:
        return Place(line_id=line.pk, unit_id=line.org_unit_id)
    if OrgUnit.objects.filter(pk=entity_id).exists():
        return Place(unit_id=entity_id)
    refuse(R11.RULE_SCOPE_INVALID, field="scope_entity_id", detail="no such style, product, line or unit")


def scope_filter(level: str, entity_id: uuid.UUID | None) -> dict[str, Any]:
    return {"scope_level": level} if level == L.FACTORY else {
        "scope_level": level,
        SCOPE_COLUMNS[L(level)] + "_id": entity_id,
    }  # fmt: skip


def scope_entity(rev: RuleRevision) -> uuid.UUID | None:
    if rev.scope_level == L.FACTORY:
        return None
    value: uuid.UUID | None = getattr(rev, SCOPE_COLUMNS[L(rev.scope_level)] + "_id")
    return value


def scope_key(rev: RuleRevision) -> tuple[Any, ...]:
    return tuple(getattr(rev, c) for c in RULES.scope)


def scope_of(rev: RuleRevision) -> Scope:
    return rev.scope_level, scope_entity(rev)


def versions(
    rule_id: uuid.UUID, at: datetime, only: Iterable[Scope] | None = None
) -> dict[Scope, RuleRevision]:
    """The revision in force of every scope of the rule (or of the scopes ``only``), in one query."""
    rows = RULES.rows.filter(rule_id=rule_id)
    if only is not None:
        fits = Q()
        for level, entity_id in only:
            fits |= Q(**scope_filter(level, entity_id))
        rows = rows.filter(fits)
    return {scope_of(rev): rev for rev in in_force_each(RULES, rows, at)}


def choose(scopes: Iterable[Scope], among: Mapping[Scope, RuleRevision]) -> RuleRevision | None:
    """The one place that says which of the fitting revisions applies (DEC-144)."""
    found = [among[scope] for scope in scopes if scope in among]
    if len(found) > 1:
        gates.require_condition("scope_precedence")
    return found[0] if found else None


def find(rule_id: uuid.UUID, place: Place, at: datetime) -> RuleRevision | None:
    scopes = scopes_of(place)
    return choose(scopes, versions(rule_id, at, scopes))


def compiled(rev: Any) -> X.Compiled:
    return X.compile_expression(
        rev.expression, X.parse_inputs(rev.inputs), X.result_type(rev.result_type, rev.result_uom)
    )


@dataclass(frozen=True)
class RuleResult:
    value: str  # canonical text of ``kind``
    kind: str
    uom: str | None
    revision_id: uuid.UUID
    at: datetime
    used: Mapping[str, str] = field(default_factory=dict)  # rule key -> revision id, this rule included


class RuleBook:
    """Rules as of one moment. Caches lookups, so many records are judged by the same revisions.
    ``many_places``: read every scope of a rule at once, so that a further place needs no further query."""

    def __init__(self, at: datetime, *, many_places: bool = False) -> None:
        self.at = at
        self._many = many_places
        self._versions: dict[uuid.UUID, dict[Scope, RuleRevision]] = {}
        self._ids: dict[str, RuleDefinition | None] = {}
        self._found: dict[tuple[str, Place], RuleRevision | None] = {}
        self._compiled: dict[uuid.UUID, X.Compiled] = {}
        self._external: dict[tuple[uuid.UUID, Place], dict[str, X.Ty]] = {}

    def definition(self, rule_key: str) -> RuleDefinition | None:
        if rule_key not in self._ids:
            self._ids[rule_key] = RuleDefinition.objects.filter(rule_key=rule_key).first()
        return self._ids[rule_key]

    def versions(self, rule_id: uuid.UUID) -> dict[Scope, RuleRevision]:
        if rule_id not in self._versions:
            self._versions[rule_id] = versions(rule_id, self.at)
        return self._versions[rule_id]

    def _find(self, rule_id: uuid.UUID, place: Place) -> RuleRevision | None:
        if self._many:
            return choose(scopes_of(place), self.versions(rule_id))
        return find(rule_id, place, self.at)

    def revision(self, rule_key: str, place: Place) -> RuleRevision:
        rule = self.definition(rule_key)
        if rule is None:
            refuse(R11.INVALID, field="rule_key", detail="no such rule in the registry")
        if not is_rule_approved(rule.decision_id):
            refuse(
                R11.RULE_DECISION_NOT_APPROVED,
                detail="the decision of the rule is not approved",
                decision_id=rule.decision_id,
            )
        if (rule_key, place) not in self._found:
            self._found[(rule_key, place)] = self._find(rule.pk, place)
        rev = self._found[(rule_key, place)]
        if rev is None:
            refuse(
                R11.RULE_NOT_IN_FORCE,
                detail="no published revision applies here at this time",
                decision_id=rule.decision_id,
            )
        return rev

    def tree(self, rev: Any) -> X.Compiled:
        if rev.pk not in self._compiled:
            self._compiled[rev.pk] = compiled(rev)
        return self._compiled[rev.pk]

    def external(self, rev: Any, place: Place, path: tuple[str, ...] = ()) -> dict[str, X.Ty]:
        """The inputs that must come from outside, here and in every rule used."""
        if (rev.pk, place) in self._external:
            return self._external[(rev.pk, place)]
        out: dict[str, X.Ty] = {}
        for spec in self.tree(rev).inputs:
            if self.definition(spec.key) is None:
                self._merge(out, spec.key, spec.ty)
                continue
            if spec.key in path:
                refuse(R11.RULE_EXPRESSION_CYCLE, field=spec.key)
            for key, ty in self.external(self.revision(spec.key, place), place, (*path, spec.key)).items():
                self._merge(out, key, ty)
        self._external[(rev.pk, place)] = out
        return out

    @staticmethod
    def _merge(out: dict[str, X.Ty], key: str, ty: X.Ty) -> None:
        if out.setdefault(key, ty) != ty:
            refuse(R11.RULE_TYPE_MISMATCH, field=key, detail="two rules declare this input differently")

    def run(
        self,
        rev: Any,
        values: Mapping[str, X.Value],
        place: Place,
        used: dict[str, str] | None = None,
        path: tuple[str, ...] = (),
        done: dict[str, X.Value] | None = None,
    ) -> X.Value:
        done = {} if done is None else done  # a rule used twice is computed once
        tree = self.tree(rev)
        full: dict[str, X.Value] = {}
        for spec in tree.inputs:
            if self.definition(spec.key) is not None:
                if spec.key in path:  # impossible after the checks of publication
                    refuse(R11.RULE_EXPRESSION_CYCLE, field=spec.key)
                if spec.key not in done:
                    inner = self.revision(spec.key, place)
                    if used is not None:
                        used[spec.key] = str(inner.pk)
                    done[spec.key] = self.run(inner, values, place, used, (*path, spec.key), done)
                full[spec.key] = done[spec.key]
            elif spec.key in values:
                full[spec.key] = values[spec.key]
            else:
                refuse(R11.RULE_INPUT_INVALID, field=spec.key, detail="an input is missing")
        out = X.evaluate(tree, full)
        assert out is not None  # every input is known
        return out


def evaluate_rule(
    rule_key: str, inputs: Mapping[str, str], *, place: Place = NOWHERE, at: datetime | None = None
) -> RuleResult:
    """The result of the rule in force at ``at`` (default: now). ``inputs`` = canonical texts, exactly the
    ones the rule needs."""
    book = RuleBook(at or db_now())
    rev = book.revision(rule_key, place)
    needed = book.external(rev, place, (rule_key,))
    if set(inputs) != set(needed):
        wrong = sorted(set(inputs) ^ set(needed))[0]
        refuse(R11.RULE_INPUT_INVALID, field=wrong, detail="missing or unknown input")
    values = {k: X.parse_value(v, needed[k].kind, where=k) for k, v in inputs.items()}
    used = {rule_key: str(rev.pk)}
    out = book.run(rev, values, place, used, (rule_key,))
    return RuleResult(
        X.format_value(out, rev.result_type), rev.result_type, rev.result_uom, rev.pk, book.at, used
    )


# --------------------------------------------------------------------------------- dependencies of a revision
def live_revisions(at: datetime) -> list[RuleRevision]:
    """Released revisions in effect at ``at`` or later (same set as ``phase11_rule_cycle``)."""
    rows = RuleRevision.objects.filter(status__in=RELEASED).order_by("published_at")
    groups: dict[tuple[Any, ...], list[RuleRevision]] = {}
    for r in rows:
        groups.setdefault((r.rule_id, *scope_key(r)), []).append(r)
    out: list[RuleRevision] = []
    for revs in groups.values():
        started = [i for i, r in enumerate(revs) if r.effective_from <= at]
        out += revs[started[-1] if started else 0 :]
    return out


def _fits(given: X.Ty, declared: X.Ty, where: str) -> None:
    if given.kind != declared.kind and (given.kind, declared.kind) != ("INTEGER", "DECIMAL"):
        refuse(R11.RULE_TYPE_MISMATCH, field=where, detail="the used rule gives another type")
    if given.uom != declared.uom:
        refuse(R11.RULE_UOM_MISMATCH, field=where, detail="the used rule gives another unit")


def check_dependencies(rule: RuleDefinition, rev: Any) -> None:
    """No cycle through the rules in force now or later, and equal types and units at every joint."""
    live = live_revisions(db_now())
    keys = dict(RuleDefinition.objects.values_list("rule_key", "id"))
    uses: dict[uuid.UUID, set[uuid.UUID]] = {}
    for r in live:
        uses.setdefault(r.rule_id, set()).update(_used_rules(r.inputs, keys))
    todo, seen = list(_used_rules(rev.inputs, keys)), set[uuid.UUID]()
    while todo:
        rule_id = todo.pop()
        if rule_id == rule.pk:
            refuse(R11.RULE_EXPRESSION_CYCLE, field="inputs", detail="the rule would depend on itself")
        if rule_id not in seen:
            seen.add(rule_id)
            todo += uses.get(rule_id, ())
    own = X.Ty(rev.result_type, rev.result_uom)
    declared = {keys[s.key]: s.ty for s in X.parse_inputs(rev.inputs) if s.key in keys}
    for r in live:
        if r.rule_id in declared:
            _fits(X.Ty(r.result_type, r.result_uom), declared[r.rule_id], "inputs")
        for s in X.parse_inputs(r.inputs):
            if s.key == rule.rule_key:
                _fits(own, s.ty, "result_type")


def _used_rules(inputs: Iterable[Mapping[str, Any]], keys: Mapping[str, uuid.UUID]) -> set[uuid.UUID]:
    return {keys[i["key"]] for i in inputs if i["key"] in keys}


def used_as_input(rule_key: str) -> bool:
    return RuleRevision.objects.filter(~Q(status="REJECTED"), inputs__contains=[{"key": rule_key}]).exists()

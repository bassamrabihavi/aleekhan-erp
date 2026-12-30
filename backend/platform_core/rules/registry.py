"""Rule registry service (PHASE_11 / 11.3 part A, D10): the operations tagged ``rules`` of
``docs/api/planned/phase-11.yaml`` (simulation: ``simulation.py``).

Order of the checks in every write: permission (403), fresh MFA where the permission is flagged (401), gate
(409 ``RULE_NOT_APPROVED``), then inside one unit of work the row locks, the version (412), state, authors and
content. Each write leaves an audit row and an event. Idempotency is the API's ``run_idempotent``, which wraps
these functions like those of every other module.

The permission keys are the planned ones (N11-1 is open). No migration creates them, so today every call ends
with ``ACCESS_DENIED``. What the rule needs besides: DEC-111 for approve / publish, the decision named by the
rule in the reviewed registry for publish, DEC-135 (N11-3) for a rollback, DEC-133 (N11-2, approved)
for a new rule (``gates.py``).
Publishing changes the content of a rule; it never unlocks a decision (P11-C-02).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Final

from django.db import models

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.rules import is_rule_approved
from platform_core.engine.uow import unit_of_work
from platform_core.schema_common import DECISION_ID_PATTERN, MODULE_PATTERN

from . import catalogue, diffs, gates, golden, lifecycle
from . import effective as E
from . import expression as X
from .common import RELEASED
from .common import ConfigRevisionStatus as S
from .models import SCOPE_COLUMNS, RuleDefinition, RuleGoldenCase, RuleGroup, RuleRevision, RuleScopeLevel
from .p11common import (
    authorize,
    check_version,
    clean,
    db_guard,
    future_start,
    iso,
    lock,
    reason_of,
    record11,
    uuid_of,
)
from .refusals import R11, refuse

READ: Final = "platform.rule.read"
DRAFT: Final = "platform.rule.draft"
APPROVE: Final = "platform.rule.approve"
PUBLISH: Final = "platform.rule.publish"
RULE: Final = "platform.rule"
MAX_CASES: Final = 500  # TECHNICAL DEFAULT per revision; the contract allows 100 per request
RULES: Final = E.RULES
UNSET: Final[Any] = object()


# ----------------------------------------------------------------------------------------------- views
def _currents(rules: Sequence[RuleDefinition]) -> dict[uuid.UUID, RuleRevision | None]:
    """Per rule the factory-wide revision in force; without one the only scoped one, if there is exactly
    one."""
    last: dict[uuid.UUID, dict[Any, RuleRevision]] = {r.pk: {} for r in rules}
    started = RuleRevision.objects.filter(rule__in=last, status__in=RELEASED, effective_from__lte=db_now())
    for rev in started.order_by("published_at", "revision_no"):
        last[rev.rule_id][E.scope_key(rev)] = rev
    out: dict[uuid.UUID, RuleRevision | None] = {}
    for pk, by_scope in last.items():
        factory = [rev for rev in by_scope.values() if rev.scope_level == RuleScopeLevel.FACTORY]
        rows = factory or list(by_scope.values())
        out[pk] = rows[0] if len(rows) == 1 else None
    return out


def rule_views(rules: Sequence[RuleDefinition]) -> list[dict[str, Any]]:
    """The views of a page; the number of statements does not depend on its length."""
    if not rules:
        return []
    current = _currents(rules)
    waiting = RuleRevision.objects.filter(rule__in=list(current), status=S.IN_REVIEW).order_by()
    counts = dict(waiting.values_list("rule_id").annotate(n=models.Count("pk")))
    return [_rule_view(r, current[r.pk], counts.get(r.pk, 0)) for r in rules]


def rule_view(r: RuleDefinition) -> dict[str, Any]:
    return rule_views([r])[0]


def _rule_view(r: RuleDefinition, current: RuleRevision | None, in_review: int) -> dict[str, Any]:
    return {
        "rule_id": str(r.pk),
        "rule_key": r.rule_key,
        "group": r.group,
        "label_fa": r.label_fa,
        "owner_module": r.owner_module,
        "decision_id": r.decision_id,
        "origin": "REGISTRY",
        "owner_reference": None,
        "current_revision_id": None if current is None else str(current.pk),
        "in_review_count": in_review,
        "row_version": r.row_version,
    }


def scope_view(rev: RuleRevision) -> dict[str, Any]:
    entity = E.scope_entity(rev)
    return {"level": rev.scope_level, "entity_id": None if entity is None else str(entity)}


def content_view(rev: RuleRevision) -> dict[str, Any]:
    return {
        "scope": scope_view(rev),
        "inputs": rev.inputs,
        "expression": rev.expression,
        "result_type": rev.result_type,
        "result_uom": rev.result_uom,
        "effective_from": iso(rev.effective_from),
    }


def revision_views(revs: Sequence[RuleRevision]) -> list[dict[str, Any]]:
    """The views of a page; the golden cases of all of them are read at once."""
    cases = golden.cases_by_revision(revs)
    return [revision_view(rev, cases[rev.pk]) for rev in revs]


def revision_view(rev: RuleRevision, cases: list[RuleGoldenCase] | None = None) -> dict[str, Any]:
    total, failed = golden.failures(rev, E.compiled(rev), cases)
    approved = None if rev.status == S.REJECTED else rev.decided_by_id
    return {
        "revision_id": str(rev.pk),
        "rule_id": str(rev.rule_id),
        "revision_no": rev.revision_no,
        **content_view(rev),
        "status": rev.status,
        "restored_from_revision_id": str(rev.restored_from_id) if rev.restored_from_id else None,
        "golden_case_count": total,
        "golden_passed": total > 0 and not failed,
        "created_by": str(rev.created_by_id),
        "author_ids": sorted(rev.author_ids),
        "approved_by": str(approved) if approved else None,
        "published_by": str(rev.published_by_id) if rev.published_by_id else None,
        "published_at": iso(rev.published_at),
        "reason": rev.reason,
        "row_version": rev.row_version,
    }


# ----------------------------------------------------------------------------------------------- reads
def _own(rule_id: uuid.UUID) -> RuleDefinition:
    """The registry rule for a write; a module rule is changed only in its module."""
    if rule_id in catalogue.MODULE_RULES:
        refuse(R11.RULE_OWNED_BY_MODULE, field="rule_id", detail="the rule is changed in its own module")
    r = RuleDefinition.objects.filter(pk=rule_id).first()
    if r is None:
        raise NotFound()
    return r


def list_rules(caller: Caller, *, group: str | None = None) -> list[dict[str, Any]]:
    """Registry and module rules in one stable order (family, key). A family without a rule stays empty."""
    authorize(caller, READ)
    if group is not None and group not in RuleGroup.values:
        refuse(R11.INVALID, field="group")
    rows = RuleDefinition.objects.filter(**({} if group is None else {"group": group}))
    views = rule_views(list(rows)) + catalogue.module_views(group)
    return sorted(views, key=lambda v: (v["group"], v["rule_key"]))


def rule_page(
    caller: Caller, *, group: str | None = None, after: tuple[str, str] | None = None, limit: int = 25
) -> tuple[list[dict[str, Any]], tuple[str, str] | None]:
    """One page of :func:`list_rules` and the (family, key) to continue after. Only the page is evaluated."""
    authorize(caller, READ)
    if group is not None and group not in RuleGroup.values:
        refuse(R11.INVALID, field="group")
    own = {
        (r.group, r.rule_key): r
        for r in RuleDefinition.objects.filter(**({} if group is None else {"group": group}))
    }
    modules = {(v.group, v.rule_key): v for v in catalogue.rules_of(group)}
    keys = [k for k in sorted({*own, *modules}) if after is None or k > after]
    page = keys[:limit]
    mine = [k for k in page if k in own]
    shown = dict(zip(mine, rule_views([own[k] for k in mine]), strict=True))
    rows = [shown[k] if k in own else modules[k].view() for k in page]
    return rows, page[-1] if len(keys) > limit else None


def get_rule(caller: Caller, rule_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    if rule_id in catalogue.MODULE_RULES:
        return catalogue.MODULE_RULES[rule_id].view()
    return rule_view(_own(rule_id))


def revision_rows(caller: Caller, rule_id: uuid.UUID) -> models.QuerySet[RuleRevision]:
    """Newest first; the view pages through it."""
    authorize(caller, READ)
    if rule_id in catalogue.MODULE_RULES:
        return RuleRevision.objects.none()  # kept and shown in the owning module
    return RuleRevision.objects.filter(rule=_own(rule_id)).order_by("-revision_no")


def list_revisions(caller: Caller, rule_id: uuid.UUID) -> list[dict[str, Any]]:
    return revision_views(list(revision_rows(caller, rule_id)))


def get_revision(caller: Caller, rule_id: uuid.UUID, revision_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    return revision_view(lifecycle.load(RULES, rule_id, revision_id))


def golden_case_rows(
    caller: Caller, rule_id: uuid.UUID, revision_id: uuid.UUID
) -> tuple[models.QuerySet[RuleGoldenCase], golden.Verdict]:
    """The cases a revision was tested with, and what computes ``passed`` for one of them. A restored
    revision shows the cases of the revision it repeats, because those are the ones that count for it."""
    authorize(caller, READ)
    rev = lifecycle.load(RULES, rule_id, revision_id)
    return golden.cases_of(rev), golden.verdict(E.compiled(rev))


def golden_case_view(c: RuleGoldenCase, passes: golden.Verdict) -> dict[str, Any]:
    return {
        "case_no": c.case_no,
        "inputs": c.inputs,
        "expected": c.expected,
        "source_ref": c.source_ref,
        "passed": passes(c),
    }


def effective_rule(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    at: datetime | None = None,
    scope_entity_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """``revision = None``: nothing is in force, the consumer refuses. History keeps its own revision."""
    authorize(caller, READ)
    rule = _own(rule_id)
    when = at or db_now()
    rev = E.find(rule.pk, E.place_of(scope_entity_id), when)
    return {
        "rule_id": str(rule.pk),
        "at": iso(when),
        "revision": None if rev is None else revision_view(rev),
        "matched_scope": None if rev is None else scope_view(rev),
    }


def diff(
    caller: Caller, rule_id: uuid.UUID, revision_id: uuid.UUID, *, base_revision_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Against ``base_revision_id``; without it against the revision in force for the same scope."""
    authorize(caller, READ)
    rev = lifecycle.load(RULES, rule_id, revision_id)
    if base_revision_id is not None:
        base = lifecycle.load(RULES, rule_id, base_revision_id)
    else:
        others = lifecycle.same_scope(RULES, rev).exclude(pk=rev.pk)
        base = lifecycle.in_force(RULES, others, db_now())
    return {
        "base_revision_id": None if base is None else str(base.pk),
        "revision_id": str(rev.pk),
        "changes": diffs.changes({} if base is None else content_view(base), content_view(rev)),
    }


# ---------------------------------------------------------------------------------------------- writes: draft
def create_rule(
    caller: Caller,
    *,
    rule_key: str,
    group: str,
    label_fa: str,
    owner_module: str,
    decision_id: str,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleDefinition:
    authorize(caller, DRAFT)
    gates.require_operation("createRule")
    if not isinstance(rule_key, str) or not X.KEY_RE.fullmatch(rule_key):
        refuse(R11.INVALID, field="rule_key", detail="a system key of 3 to 64 characters")
    if rule_key in catalogue.MODULE_KEYS:
        refuse(R11.RULE_OWNED_BY_MODULE, field="rule_key", detail="this key belongs to a module rule")
    if group not in RuleGroup.values:
        refuse(R11.INVALID, field="group")
    for name, value, pattern in (
        ("owner_module", owner_module, MODULE_PATTERN),
        ("decision_id", decision_id, DECISION_ID_PATTERN),
    ):
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or value.endswith("\n"):
            refuse(R11.INVALID, field=name)
    label = clean(label_fa, field="label_fa", max_len=200)
    why = reason_of(reason, min_len=1)
    with unit_of_work(caller.context(request_id)) as uow:
        if RuleDefinition.objects.filter(rule_key=rule_key).exists():
            refuse(R11.ALREADY_EXISTS, field="rule_key")
        if E.used_as_input(rule_key):
            # an input with this name would silently become the result of the new rule
            refuse(R11.RULE_KEY_USED_AS_INPUT, field="rule_key", detail="a rule already has such an input")
        with db_guard(field="rule_key"):
            r = RuleDefinition.objects.create(
                rule_key=rule_key,
                group=group,
                label_fa=label,
                owner_module=owner_module,
                decision_id=decision_id,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        r.refresh_from_db()
        body = {"id": str(r.pk), "rule_key": r.rule_key, "group": str(r.group)}
        after = {**body, "owner_module": owner_module, "decision_id": decision_id}
        record11(uow, RULE, "create", "created", r, body, after=after, reason=why)
    return r


def _lock_pair(
    rule_id: uuid.UUID, revision_id: uuid.UUID, expected_version: int
) -> tuple[RuleDefinition, RuleRevision]:
    return lifecycle.lock_pair(RULES, rule_id, revision_id, expected_version)


def _scope_columns(scope: object) -> dict[str, Any]:
    if not isinstance(scope, Mapping) or set(scope) != {"level", "entity_id"}:
        refuse(R11.RULE_SCOPE_INVALID, field="scope", detail="a scope is {level, entity_id}")
    level, raw = scope["level"], scope["entity_id"]
    if level not in RuleScopeLevel.values or (level == "FACTORY") != (raw is None):
        refuse(R11.RULE_SCOPE_INVALID, field="scope", detail="entity_id is null for FACTORY only")
    out: dict[str, Any] = {"scope_level": level, **dict.fromkeys(E.SCOPE_ID_COLUMNS)}
    if raw is not None:
        entity = uuid_of(raw, field="scope.entity_id", reason=R11.RULE_SCOPE_INVALID)
        column = SCOPE_COLUMNS[RuleScopeLevel(level)]
        model: Any = RuleRevision._meta.get_field(column).related_model
        if not model._default_manager.filter(pk=entity).exists():
            refuse(R11.RULE_SCOPE_INVALID, field="scope.entity_id", detail="no such record")
        out[f"{column}_id"] = entity
    return out


def _content(
    inputs: object, expression: object, result_type: object, result_uom: object
) -> tuple[dict[str, Any], X.Compiled]:
    specs = X.parse_inputs(inputs)
    tree = X.compile_expression(expression, specs, X.result_type(result_type, result_uom))
    return {
        "inputs": [s.as_json() for s in specs],
        "expression": expression,
        "result_type": tree.result.kind,
        "result_uom": tree.result.uom,
    }, tree


def draft_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    scope: Mapping[str, Any],
    inputs: Sequence[Mapping[str, Any]],
    expression: Mapping[str, Any],
    result_type: str,
    result_uom: str | None,
    effective_from: datetime,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    """A new DRAFT. The whole expression is checked here already, not only at the submission."""
    authorize(caller, DRAFT)
    _own(rule_id)
    why = reason_of(reason, min_len=1)
    content, _tree = _content(inputs, expression, result_type, result_uom)
    columns = _scope_columns(scope)
    start = future_start(effective_from, R11.RULE_EFFECTIVE_IN_PAST)
    with unit_of_work(caller.context(request_id)) as uow:
        rule = lock(RuleDefinition, rule_id)
        with db_guard():
            rev = RuleRevision.objects.create(
                rule=rule,
                revision_no=lifecycle.next_no(RULES, rule),
                **columns,
                **content,
                effective_from=start,
                reason=why,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        rev.refresh_from_db()
        body = lifecycle.payload(RULES, rev)
        after = {**body, **content_view(rev)}
        record11(uow, RULES.resource, "draft", "drafted", rev, body, after=after, reason=why)
    return rev


def update_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    scope: Any = UNSET,
    inputs: Any = UNSET,
    expression: Any = UNSET,
    result_type: Any = UNSET,
    result_uom: Any = UNSET,
    effective_from: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    """Changes a DRAFT; what is not given stays. The editor becomes an author."""
    authorize(caller, DRAFT)
    _own(rule_id)
    why = reason_of(reason, min_len=1)
    with unit_of_work(caller.context(request_id)) as uow:
        _rule, rev = _lock_pair(rule_id, revision_id, expected_version)
        _require_draft(rev)
        old = content_view(rev)
        content, _tree = _content(
            rev.inputs if inputs is UNSET else inputs,
            rev.expression if expression is UNSET else expression,
            rev.result_type if result_type is UNSET else result_type,
            rev.result_uom if result_uom is UNSET else result_uom,
        )
        values: dict[str, Any] = {**content, "reason": why, "updated_by_id": caller.user_id}
        if scope is not UNSET:
            values |= _scope_columns(scope)
        if effective_from is not UNSET:
            values["effective_from"] = future_start(effective_from, R11.RULE_EFFECTIVE_IN_PAST)
        with db_guard():
            RuleRevision.objects.filter(pk=rev.pk).update(**values)
        rev.refresh_from_db()
        body = lifecycle.payload(RULES, rev)
        after = {**body, **content_view(rev)}
        record11(uow, RULES.resource, "update", "updated", rev, body, before=old, after=after, reason=why)
    return rev


def _require_draft(rev: RuleRevision) -> None:
    if rev.status != S.DRAFT:
        refuse(R11.STATE_NOT_ALLOWED, field="status", detail="only a DRAFT can be changed")


def add_golden_cases(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    cases: Sequence[Mapping[str, Any]],
    replace: bool = False,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    """Adds cases to a DRAFT. ``replace``: a given number that exists is overwritten instead of refused;
    needed when the inputs of the draft change, because a case is never deleted. The writer becomes an
    author."""
    authorize(caller, DRAFT)
    _own(rule_id)
    if not isinstance(cases, Sequence) or isinstance(cases, str) or not 1 <= len(cases) <= 100:
        refuse(R11.INVALID, field="cases", detail="1 to 100 cases")
    with unit_of_work(caller.context(request_id)) as uow:
        _rule, rev = _lock_pair(rule_id, revision_id, expected_version)
        _require_draft(rev)
        tree = E.compiled(rev)
        taken = dict(RuleGoldenCase.objects.filter(revision=rev).values_list("case_no", "pk"))
        for i, c in enumerate(cases):
            _save_case(caller, rev, tree, taken, c, f"cases[{i}]", replace)
        if len(taken) > MAX_CASES:
            refuse(R11.INVALID, field="cases", detail=f"more than {MAX_CASES} cases")
        RuleRevision.objects.filter(pk=rev.pk).update(updated_by_id=caller.user_id)  # moves the version
        rev.refresh_from_db()
        body = {**lifecycle.payload(RULES, rev), "case_count": len(taken)}
        after = {**body, "case_numbers": sorted(int(c["case_no"]) for c in cases)}
        record11(uow, RULES.resource, "golden", "golden_changed", rev, body, after=after)
    return rev


def _save_case(
    caller: Caller,
    rev: RuleRevision,
    tree: X.Compiled,
    taken: dict[int, uuid.UUID],
    case: Mapping[str, Any],
    where: str,
    replace: bool,
) -> None:
    if not isinstance(case, Mapping) or set(case) != {"case_no", "inputs", "expected", "source_ref"}:
        refuse(R11.INVALID, field=where, detail="a case is {case_no, inputs, expected, source_ref}")
    no = case["case_no"]
    if isinstance(no, bool) or not isinstance(no, int) or not 1 <= no <= 2**31 - 1:
        refuse(R11.INVALID, field=f"{where}.case_no")
    golden.check_case(tree, case["inputs"], case["expected"], where=where)
    values = {
        "inputs": dict(case["inputs"]),
        "expected": case["expected"],
        "source_ref": clean(case["source_ref"], field=f"{where}.source_ref", max_len=200),
        "updated_by_id": caller.user_id,
    }
    with db_guard(field=f"{where}.case_no"):
        if no not in taken:
            row = RuleGoldenCase.objects.create(
                revision=rev, case_no=no, created_by_id=caller.user_id, **values
            )
            taken[no] = row.pk
        elif replace:
            RuleGoldenCase.objects.filter(pk=taken[no]).update(**values)
        else:
            refuse(R11.ALREADY_EXISTS, field=f"{where}.case_no", detail="this case number exists")


# -------------------------------------------------------------------------------- writes: review, publication
def _check_content(rule: RuleDefinition, rev: RuleRevision) -> None:
    tree = E.compiled(rev)
    E.check_dependencies(rule, rev)
    golden.require_passed(rev, tree)


def submit_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    authorize(caller, DRAFT)
    _own(rule_id)
    text = clean(note, field="note", max_len=500, min_len=0)
    with unit_of_work(caller.context(request_id)) as uow:
        rule, rev = _lock_pair(rule_id, revision_id, expected_version)
        lifecycle.edge(rev.status, S.IN_REVIEW)
        future_start(rev.effective_from, R11.RULE_EFFECTIVE_IN_PAST)
        _check_content(rule, rev)
        lifecycle.submit(RULES, uow, caller, rev, text, golden_checked_at=db_now())
    return rev


def _decide(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    expected_version: int,
    reason: str,
    approve: bool,
    request_id: uuid.UUID | None,
) -> RuleRevision:
    authorize(caller, APPROVE)
    _own(rule_id)
    gates.require_operation("approveRuleRevision" if approve else "rejectRuleRevision")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        _rule, rev = _lock_pair(rule_id, revision_id, expected_version)
        lifecycle.decide(RULES, uow, caller, rev, approve=approve, reason=why)
    return rev


def approve_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    return _decide(caller, rule_id, revision_id, expected_version, reason, True, request_id)


def reject_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    return _decide(caller, rule_id, revision_id, expected_version, reason, False, request_id)


def _require_decision(rule: RuleDefinition) -> None:
    if not is_rule_approved(rule.decision_id):
        refuse(
            R11.RULE_DECISION_NOT_APPROVED,
            field="decision_id",
            detail="the decision of the rule is not in the reviewed registry",
            decision_id=rule.decision_id,
        )


def publish_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    """APPROVED -> PUBLISHED from its ``effective_from`` on. The revision before it stays in effect until
    then."""
    authorize(caller, PUBLISH)
    _own(rule_id)
    gates.require_operation("publishRuleRevision")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        rule, rev = _lock_pair(rule_id, revision_id, expected_version)
        lifecycle.check_publishable(RULES, caller, rev)
        _require_decision(rule)
        _check_content(rule, rev)
        lifecycle.publish(RULES, uow, caller, rule, rev, why)
    return rev


def rollback_rule(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    target_revision_id: uuid.UUID,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> RuleRevision:
    """Puts the content of an earlier released revision back, as a new revision that waits for a second person
    (DEC-135, APPROVED). It is in force from its publication on.
    ``expected_version`` is the version of the **rule**: whoever decided on an older view starts again
    (412)."""
    authorize(caller, PUBLISH)
    _own(rule_id)
    gates.require_operation("rollbackRule")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        rule = lock(RuleDefinition, rule_id)
        check_version(rule, expected_version)
        target = lifecycle.load(RULES, rule_id, target_revision_id)
        lifecycle.check_restorable(target)
        _require_decision(rule)
        _check_content(rule, target)
        rev: RuleRevision = lifecycle.restore(
            RULES, uow, caller, rule, target, why, needs_review=gates.ROLLBACK_NEEDS_REVIEW
        )
    return rev

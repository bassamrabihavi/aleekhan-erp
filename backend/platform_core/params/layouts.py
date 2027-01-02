"""Form layouts (PHASE_11 / 11.3 part A, page 42, D8): the operations tagged ``form-layout`` of
``docs/api/planned/phase-11.yaml`` plus preview. Life of a revision: ``rules/lifecycle.py``.

* **A layout only narrows.** It names fields that exist: those of the owning module (``form_fields.py``) or
  published dynamic fields of the form. What a person may read or change is decided by the module and by the
  security class of the field; the layout can hide a field or make it read-only, nothing more (P11-INV-12).
* **Old records stay valid** (DEC-136). A field is demanded from a record only if every layout in force since
  the record was made demanded it too (:func:`demanded`), so a new layout never makes an old record invalid.
* **Conditions** (``required_if``) are BOOLEAN expressions over other fields of the same layout. An unknown
  value makes the condition unknown, and an unknown condition demands nothing.

Structure is checked when the draft is written; the content (:func:`problems`) at submission and publication,
so an unfinished draft can be saved. DEC-136 (N11-4, employer 2026-12-23 11:30 UTC) opens approval,
publication and rollback: five forms, a second person approves, never an author; the owner is no exception.
"""

from __future__ import annotations

import functools
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from django.db import models

from platform_core.authz import policy
from platform_core.authz.policy import Caller, RecordScope
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError, FieldError
from platform_core.engine.uow import unit_of_work
from platform_core.rules import diffs, gates, lifecycle
from platform_core.rules import expression as X
from platform_core.rules.common import RELEASED
from platform_core.rules.common import ConfigRevisionStatus as S
from platform_core.rules.p11common import (
    authorize,
    check_version,
    clean,
    db_guard,
    future_start,
    iso,
    lock,
    reason_of,
    record11,
)
from platform_core.rules.refusals import R11, error, refuse

from .form_fields import Form, form, sees_own_field, type_of
from .layout_models import FormLayout, FormLayoutRevision
from .models import DynamicFieldDefinition

READ: Final = "platform.config.layout.read"
DRAFT: Final = "platform.config.layout.draft"
APPROVE: Final = "platform.config.layout.approve"
PUBLISH: Final = "platform.config.layout.publish"
USE: Final = "platform.config.layout.use"
VALUE_READ: Final = "platform.config.field_value.read"
VALUE_UPDATE: Final = "platform.config.field_value.update"
UNSET: Final[Any] = object()
MAX_FIELDS: Final = 200
MAX_PROBLEMS: Final = 100
ENTRY_KEYS: Final = frozenset({"field_key", "zone_key", "display_order", "required", "required_if", "access"})
ACCESS: Final = ("HIDDEN", "READ_ONLY", "EDITABLE")
KIND: Final = lifecycle.Kind(
    model=FormLayoutRevision,
    owner_model=FormLayout,
    owner="layout",
    resource="platform.form_layout_revision",
    content=("fields",),
    scope=(),
    past_start=R11.LAYOUT_EFFECTIVE_IN_PAST,
)
Entry = dict[str, Any]


# ------------------------------------------------------------------------------------------------ views
def layout_view(lay: FormLayout) -> dict[str, Any]:
    pk = KIND.rows.filter(layout=lay, status=S.PUBLISHED).values_list("pk", flat=True).first()
    return {
        "layout_id": str(lay.pk),
        "entity_scope": lay.entity_scope,
        "label_fa": lay.label_fa,
        "published_revision_id": None if pk is None else str(pk),
        "row_version": lay.row_version,
    }


def revision_view(rev: FormLayoutRevision) -> dict[str, Any]:
    approved = None if rev.status == S.REJECTED else rev.decided_by_id
    return {
        "revision_id": str(rev.pk),
        "layout_id": str(rev.layout_id),
        "revision_no": rev.revision_no,
        "fields": rev.fields,
        "effective_from": iso(rev.effective_from),
        "status": rev.status,
        "restored_from_revision_id": str(rev.restored_from_id) if rev.restored_from_id else None,
        "created_by": str(rev.created_by_id),
        "author_ids": sorted(rev.author_ids),
        "approved_by": str(approved) if approved else None,
        "published_by": str(rev.published_by_id) if rev.published_by_id else None,
        "reason": rev.reason,
        "row_version": rev.row_version,
    }


def _content(rev: FormLayoutRevision) -> dict[str, Any]:
    """For the difference: by field, so a field inserted at the top is one change."""
    return {"fields": {e["field_key"]: e for e in rev.fields}, "effective_from": iso(rev.effective_from)}


# ------------------------------------------------------------------------------------------------ reads
def layout_rows(caller: Caller) -> models.QuerySet[FormLayout]:
    """In the order of the forms; the view pages through it."""
    authorize(caller, READ)
    return FormLayout.objects.order_by("entity_scope")


def list_layouts(caller: Caller, *, entity_scope: str | None = None) -> list[dict[str, Any]]:
    rows = layout_rows(caller)
    return [
        layout_view(r) for r in (rows if entity_scope is None else rows.filter(entity_scope=entity_scope))
    ]


def get_layout(caller: Caller, layout_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    return layout_view(_layout(layout_id))


def _layout(layout_id: uuid.UUID) -> FormLayout:
    from platform_core.engine.errors import NotFound

    lay = FormLayout.objects.filter(pk=layout_id).first()
    if lay is None:
        raise NotFound()
    return lay


def field_page(
    caller: Caller, layout_id: uuid.UUID, *, after: tuple[str, str] | None = None, limit: int = 25
) -> tuple[list[dict[str, Any]], tuple[str, str] | None]:
    """What a designer may put on this form: the fields of the module in their order, then the published
    dynamic fields. Definitions only, no value of any record."""
    authorize(caller, READ)
    own = form(_layout(layout_id).entity_scope)
    dynamic = _dynamic(own.scope)
    keys = [("0", f"{i:03d}") for i in range(len(own.fields))]  # the module fields keep their order
    names = list(own.fields)
    keys += [("1", k) for k in sorted(dynamic) if k not in own.fields]
    keys = [k for k in keys if after is None or k > after]
    rows = []
    for source, k in keys[:limit]:
        key = names[int(k)] if source == "0" else k
        field = own.fields.get(key)
        rows.append(
            {
                "field_key": key,
                "source": "MODULE" if field else "DYNAMIC",
                **_described(own, dynamic, key),
                "editable": field.editable if field else True,
                "mandatory": field.mandatory if field else False,
            }
        )
    return rows, keys[limit - 1] if len(keys) > limit else None


def revision_rows(caller: Caller, layout_id: uuid.UUID) -> models.QuerySet[FormLayoutRevision]:
    """Newest first; the view pages through it."""
    authorize(caller, READ)
    return FormLayoutRevision.objects.filter(layout=_layout(layout_id)).order_by("-revision_no")


def list_revisions(caller: Caller, layout_id: uuid.UUID) -> list[dict[str, Any]]:
    return [revision_view(r) for r in revision_rows(caller, layout_id)]


def get_revision(caller: Caller, layout_id: uuid.UUID, revision_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    return revision_view(lifecycle.load(KIND, layout_id, revision_id))


def diff(
    caller: Caller, layout_id: uuid.UUID, revision_id: uuid.UUID, *, base_revision_id: uuid.UUID | None = None
) -> dict[str, Any]:
    authorize(caller, READ)
    rev = lifecycle.load(KIND, layout_id, revision_id)
    if base_revision_id is not None:
        base = lifecycle.load(KIND, layout_id, base_revision_id)
    else:
        base = lifecycle.in_force(KIND, lifecycle.same_scope(KIND, rev).exclude(pk=rev.pk), db_now())
    return {
        "base_revision_id": None if base is None else str(base.pk),
        "revision_id": str(rev.pk),
        "changes": diffs.changes({} if base is None else _content(base), _content(rev)),
    }


def validation(caller: Caller, layout_id: uuid.UUID, revision_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, READ)
    rev = lifecycle.load(KIND, layout_id, revision_id)
    found = problems(form(rev.layout.entity_scope), rev.fields)
    return {
        "revision_id": str(rev.pk),
        "valid": not found,
        "problems": [{"field_key": k, "code": r.value} for k, r in found[:MAX_PROBLEMS]],
        "history_affected_count": 0,  # by construction: see demanded()
    }


# ------------------------------------------------------------------------------------------------ content
def _shape(raw: object) -> list[Entry]:
    if not isinstance(raw, list | tuple) or len(raw) > MAX_FIELDS:
        refuse(R11.INVALID, field="fields", detail=f"a list of at most {MAX_FIELDS} fields")
    for i, e in enumerate(raw):
        ok = (
            isinstance(e, Mapping)
            and set(e) == ENTRY_KEYS
            and all(isinstance(e[k], str) and X.KEY_RE.fullmatch(e[k]) for k in ("field_key", "zone_key"))
            and type(e["display_order"]) is int
            and 1 <= e["display_order"] <= 500
            and type(e["required"]) is bool
            and e["access"] in ACCESS
        )
        if not ok:
            refuse(R11.INVALID, field=f"fields[{i}]", detail="the entry is not well-formed")
    if len({e["field_key"] for e in raw}) != len(raw):
        refuse(R11.INVALID, field="fields", detail="a field appears twice")
    return [dict(e) for e in raw]


Published = Mapping[str, DynamicFieldDefinition]


def _dynamic(scope: str, *, status: str = "PUBLISHED") -> dict[str, DynamicFieldDefinition]:
    rows = DynamicFieldDefinition.objects.filter(entity_scope=scope, status=status)
    return {d.field_key: d for d in rows}


def problems(
    own: Form, entries: Sequence[Entry], dynamic: Published | None = None
) -> list[tuple[str | None, R11]]:
    """Everything that keeps the layout from being submitted or published, in a stable order."""
    dynamic = _dynamic(own.scope) if dynamic is None else dynamic
    out: list[tuple[str | None, R11]] = []
    types = _types(own, dynamic, entries)
    for e in entries:
        key = e["field_key"]
        conditional = e["required_if"] is not None
        if key in own.fields:
            if e["access"] == "EDITABLE" and not own.fields[key].editable:
                out.append((key, R11.LAYOUT_ACCESS_WIDENED))
        elif key not in dynamic:
            out.append((key, R11.LAYOUT_FIELD_NOT_PUBLISHED))
        by_system = e["access"] == "READ_ONLY" and key in own.fields and not own.fields[key].editable
        if e["access"] != "EDITABLE" and not by_system and (e["required"] or conditional):
            out.append((key, R11.LAYOUT_REQUIRED_HIDDEN))  # nobody could fill it
        if conditional and _condition(e, types) is None:
            out.append((key, R11.LAYOUT_CONDITION_INVALID))
    shown = {e["field_key"] for e in entries if e["access"] == "EDITABLE"}
    out += [
        (k, R11.LAYOUT_MANDATORY_MISSING) for k, f in own.fields.items() if f.mandatory and k not in shown
    ]
    return out


def _types(
    own: Form, dynamic: Mapping[str, DynamicFieldDefinition], entries: Sequence[Entry]
) -> dict[str, X.Ty]:
    out: dict[str, X.Ty] = {}
    for key in (e["field_key"] for e in entries):
        if key in own.fields:
            out[key] = X.Ty(own.fields[key].kind)
        elif key in dynamic:
            out[key] = type_of(dynamic[key].datatype)
    return out


def _condition(e: Entry, types: Mapping[str, X.Ty]) -> X.Compiled | None:
    """The checked condition, or ``None`` when it is not a BOOLEAN over other fields of the layout."""
    specs = [X.InputSpec(k, t) for k, t in types.items() if k != e["field_key"]]
    try:
        return X.compile_expression(e["required_if"], specs, X.Ty("BOOLEAN"), where="required_if")
    except AleekhanError:
        return None


def _require_valid(own: Form, entries: Sequence[Entry]) -> None:
    found = problems(own, entries)
    if found:
        key, first = found[0]
        extra = tuple(FieldError(k or "", r.value) for k, r in found[1:MAX_PROBLEMS])
        raise error(first, field=key or "fields", detail=f"{len(found)} problems in the layout", extra=extra)


# ------------------------------------------------------------------------------------------------ writes
def create_layout(
    caller: Caller, *, entity_scope: str, label_fa: str, reason: str, request_id: uuid.UUID | None = None
) -> FormLayout:
    """The empty layout of a form, once per form."""
    authorize(caller, DRAFT)
    own = form(entity_scope)
    label = clean(label_fa, field="label_fa", max_len=200)
    why = reason_of(reason, min_len=1)
    with unit_of_work(caller.context(request_id)) as uow:
        if FormLayout.objects.filter(entity_scope=own.scope).exists():
            refuse(R11.ALREADY_EXISTS, field="entity_scope")
        who = {"created_by_id": caller.user_id, "updated_by_id": caller.user_id}
        with db_guard(field="entity_scope"):
            lay = FormLayout.objects.create(entity_scope=own.scope, label_fa=label, **who)
        lay.refresh_from_db()
        body = {"id": str(lay.pk), "entity_scope": lay.entity_scope}
        record11(uow, "platform.form_layout", "create", "created", lay, body, reason=why)
    return lay


def draft_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    *,
    fields: Sequence[Mapping[str, Any]],
    effective_from: datetime,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    authorize(caller, DRAFT)
    _layout(layout_id)
    why = reason_of(reason, min_len=1)
    entries = _shape(fields)
    start = future_start(effective_from, R11.LAYOUT_EFFECTIVE_IN_PAST)
    with unit_of_work(caller.context(request_id)) as uow:
        lay = lock(FormLayout, layout_id)
        with db_guard(field="fields"):
            rev = FormLayoutRevision.objects.create(
                layout=lay,
                revision_no=lifecycle.next_no(KIND, lay),
                fields=entries,
                effective_from=start,
                reason=why,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        rev.refresh_from_db()
        body = lifecycle.payload(KIND, rev)
        record11(
            uow, KIND.resource, "draft", "drafted", rev, body, after={**body, **_content(rev)}, reason=why
        )
    return rev


def _pair(
    layout_id: uuid.UUID, revision_id: uuid.UUID, expected_version: int
) -> tuple[FormLayout, FormLayoutRevision]:
    return lifecycle.lock_pair(KIND, layout_id, revision_id, expected_version)


def update_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    fields: Any = UNSET,
    effective_from: Any = UNSET,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    authorize(caller, DRAFT)
    why = reason_of(reason, min_len=1)
    values: dict[str, Any] = {"reason": why, "updated_by_id": caller.user_id}
    if fields is not UNSET:
        values["fields"] = _shape(fields)
    if effective_from is not UNSET:
        values["effective_from"] = future_start(effective_from, R11.LAYOUT_EFFECTIVE_IN_PAST)
    with unit_of_work(caller.context(request_id)) as uow:
        _lay, rev = _pair(layout_id, revision_id, expected_version)
        if rev.status != S.DRAFT:
            refuse(R11.STATE_NOT_ALLOWED, field="status", detail="only a DRAFT can be changed")
        old = _content(rev)
        with db_guard(field="fields"):
            KIND.rows.filter(pk=rev.pk).update(**values)
        rev.refresh_from_db()
        body = lifecycle.payload(KIND, rev)
        after = {**body, **_content(rev)}
        record11(uow, KIND.resource, "update", "updated", rev, body, before=old, after=after, reason=why)
    return rev


def submit_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    authorize(caller, DRAFT)
    text = clean(note, field="note", max_len=500, min_len=0)
    with unit_of_work(caller.context(request_id)) as uow:
        lay, rev = _pair(layout_id, revision_id, expected_version)
        lifecycle.edge(rev.status, S.IN_REVIEW)
        future_start(rev.effective_from, R11.LAYOUT_EFFECTIVE_IN_PAST)
        _require_valid(form(lay.entity_scope), rev.fields)
        lifecycle.submit(KIND, uow, caller, rev, text)
    return rev


def approve_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    return _decide(caller, layout_id, revision_id, expected_version, reason, True, request_id)


def reject_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    return _decide(caller, layout_id, revision_id, expected_version, reason, False, request_id)


def _decide(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    expected_version: int,
    reason: str,
    approve: bool,
    request_id: uuid.UUID | None,
) -> FormLayoutRevision:
    authorize(caller, APPROVE)
    gates.require_operation("approveFormLayoutRevision" if approve else "rejectFormLayoutRevision")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        _lay, rev = _pair(layout_id, revision_id, expected_version)
        lifecycle.decide(KIND, uow, caller, rev, approve=approve, reason=why)
    return rev


def publish_revision(
    caller: Caller,
    layout_id: uuid.UUID,
    revision_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    authorize(caller, PUBLISH)
    gates.require_operation("publishFormLayoutRevision")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        lay, rev = _pair(layout_id, revision_id, expected_version)
        lifecycle.check_publishable(KIND, caller, rev)
        _require_valid(form(lay.entity_scope), rev.fields)
        lifecycle.publish(KIND, uow, caller, lay, rev, why)
    return rev


def rollback_layout(
    caller: Caller,
    layout_id: uuid.UUID,
    *,
    target_revision_id: uuid.UUID,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> FormLayoutRevision:
    """The restored revision waits for a second person (DEC-135, APPROVED).

    ``expected_version`` = version of the **layout**. Refused when the old layout names a field that has
    been retired since."""
    authorize(caller, PUBLISH)
    gates.require_operation("rollbackFormLayout")
    why = reason_of(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        lay = lock(FormLayout, layout_id)
        check_version(lay, expected_version)
        target = lifecycle.load(KIND, layout_id, target_revision_id)
        lifecycle.check_restorable(target)
        _require_valid(form(lay.entity_scope), target.fields)
        rev: FormLayoutRevision = lifecycle.restore(
            KIND, uow, caller, lay, target, why, needs_review=gates.ROLLBACK_NEEDS_REVIEW
        )
    return rev


# ------------------------------------------------------------------------------------- what a person gets
def may_use_class(caller: Caller, action: str, security_class: str) -> bool:
    """A field of class S2 or higher needs a grant whose cap names that class. A grant without a cap was given
    without thinking of such a field, so it opens S0 and S1 only (fail closed)."""
    rank = policy.SENSITIVITY_RANK[security_class]
    facts = policy.ScopeFacts(caller.user_id)
    return any(
        policy.grant_allows(g, RecordScope(sensitivity=security_class), facts)
        and (rank <= policy.SENSITIVITY_RANK["S1"] or bool(g.max_sensitivity))
        for g in policy.effective_grants(caller.user_id, action)
    )


def class_rights(caller: Caller) -> Callable[[str, str], bool]:
    """:func:`may_use_class` for one answer about many fields: each action and class is looked up once
    (11.7: a form of 60 fields took 886 statements)."""
    return functools.cache(functools.partial(may_use_class, caller))


def at_time(scope: str, at: datetime) -> FormLayoutRevision | None:
    return lifecycle.in_force(KIND, KIND.rows.filter(layout__entity_scope=scope), at)


@dataclass(frozen=True)
class Shown:
    """The fields of a layout as one person gets them. ``required`` keeps every condition of the layout."""

    revision: FormLayoutRevision | None
    entries: tuple[Entry, ...]

    def access(self) -> dict[str, str]:
        return {e["field_key"]: e["access"] for e in self.entries}


def shown_to(
    caller: Caller, own: Form, entries: Sequence[Entry], dynamic: Published | None = None
) -> tuple[Entry, ...]:
    """``dynamic``: the published fields, when the caller has read them. Whoever also describes the fields
    passes them: a field published between two reads would be shown and not known (REV-1293)."""
    dynamic = _dynamic(own.scope) if dynamic is None else dynamic
    writes = own.update is not None and policy.can(caller, own.update, RecordScope())
    may = class_rights(caller)
    out: list[Entry] = []
    for e in entries:
        key = e["field_key"]
        if e["access"] == "HIDDEN":
            continue
        if key in own.fields:
            if not sees_own_field(caller, own.scope, key):
                continue
            edits = writes and own.fields[key].editable
        elif key in dynamic:  # a retired field disappears from the form
            cls = dynamic[key].security_class
            if not may(VALUE_READ, cls):
                continue
            edits = writes and may(VALUE_UPDATE, cls)
        else:
            continue
        out.append({**e, "access": e["access"] if edits else "READ_ONLY"})
    seen = {e["field_key"] for e in out}
    return tuple(_told(e, seen) for e in sorted(out, key=lambda e: (e["zone_key"], e["display_order"])))


def _told(e: Entry, seen: set[str]) -> Entry:
    """A condition that names a field the person does not see is not told: it would reveal the field. The
    server still checks it."""
    if e["access"] == "READ_ONLY":
        return {**e, "required": False, "required_if": None}
    if e["required_if"] is not None and names_of(e["required_if"]) - seen:
        return {**e, "required_if": None}
    return e


def names_of(tree: Any) -> set[str]:
    """The fields a stored condition reads."""
    own = {tree["variable"]} if tree.get("variable") else set()
    return own.union(*(names_of(a) for a in tree.get("args") or ()))


def effective_layout(caller: Caller, entity_scope: str) -> dict[str, Any]:
    """The form as this person gets it now; ``revision_id = None``: no layout is in force, the form of the
    module stays as it is."""
    authorize(caller, USE)
    own = form(entity_scope)
    authorize(caller, own.read)
    rev = at_time(own.scope, db_now())
    dynamic = _dynamic(own.scope)
    shown = () if rev is None else shown_to(caller, own, rev.fields, dynamic)
    return {
        "entity_scope": own.scope,
        "revision_id": None if rev is None else str(rev.pk),
        "fields": [{**e, **_drawn(own, dynamic, e["field_key"])} for e in shown],
    }


def _described(own: Form, dynamic: Mapping[str, DynamicFieldDefinition], key: str) -> dict[str, Any]:
    """Name and type of the field."""
    if key in own.fields:
        kind = str(own.fields[key].kind)
        datatype = "STRING" if kind == "TEXT" else kind
        return {
            "label_fa": own.fields[key].label_fa,
            "datatype": datatype,
            "allowed_values": None,
            "reference_scope": None,
        }
    d = dynamic[key]
    return {
        "label_fa": d.label_fa,
        "datatype": d.datatype,
        "allowed_values": None if d.allowed_values is None else list(d.allowed_values),
        "reference_scope": d.reference_scope or None,
    }


def _drawn(own: Form, dynamic: Mapping[str, DynamicFieldDefinition], key: str) -> dict[str, Any]:
    """What a page needs to draw the field: name, type and, for a closed list, each code with its label. A
    list that the module reads from its own table (a customer, a class) stays with the module: ``None``."""
    out = _described(own, dynamic, key)
    named = own.fields[key].options if key in own.fields else {v: v for v in out["allowed_values"] or ()}
    return {**out, "options": [{"value": k, "label_fa": v} for k, v in named.items()] if named else None}


def preview(
    caller: Caller, layout_id: uuid.UUID, revision_id: uuid.UUID, *, values: Mapping[str, str | None]
) -> dict[str, Any]:
    """How the form of any revision would look for the caller with trial values: what is shown and what is
    demanded. Saves nothing."""
    authorize(caller, READ)
    rev = lifecycle.load(KIND, layout_id, revision_id)
    own = form(rev.layout.entity_scope)
    authorize(caller, own.read)
    dynamic = _dynamic(own.scope)
    entries = shown_to(caller, own, rev.fields, dynamic)
    types = _types(own, dynamic, entries)
    known: dict[str, X.Value | None] = {}
    for key, text in values.items():
        if key not in types:
            refuse(R11.FIELD_NOT_EDITABLE, field=key, detail="not a field of this form")
        if text is not None:
            known[key] = X.parse_value(text, types[key].kind, where=key, reason=R11.FIELD_VALUE_INVALID)
    need = demanded_by(own, rev, known, dynamic)
    return {
        "revision_id": str(rev.pk),
        "fields": [
            {
                **e,
                **_drawn(own, dynamic, e["field_key"]),
                "required_now": e["access"] == "EDITABLE" and e["field_key"] in need,
            }
            for e in entries
        ],
        "problems": [
            {"field_key": k, "code": r.value} for k, r in problems(own, rev.fields, dynamic)[:MAX_PROBLEMS]
        ],
    }


# ------------------------------------------------------------------------------------- mandatory fields
def demanded_by(
    own: Form,
    rev: FormLayoutRevision | None,
    values: Mapping[str, X.Value | None],
    dynamic: Published | None = None,
) -> set[str]:
    """The fields one layout demands for these values. A condition that cannot be decided demands nothing; so
    does one that names a field retired since."""
    if rev is None:
        return set()
    types = _types(own, _dynamic(own.scope) if dynamic is None else dynamic, rev.fields)
    out: set[str] = set()
    for e in rev.fields:
        if e["access"] != "EDITABLE" or e["field_key"] not in types:
            continue
        if e["required"]:
            out.add(e["field_key"])
        elif e["required_if"] is not None:
            condition = _condition(e, types)
            try:
                if condition is not None and X.evaluate(condition, values) is True:
                    out.add(e["field_key"])
            except AleekhanError:
                continue  # division by zero or out of range: not decidable
    return out


def demanded(own: Form, record: Any, values: Mapping[str, X.Value | None]) -> set[str]:
    """Demanded from this record: by the layout in force now **and** by every layout in force since the record
    was made. So a field is mandatory only for records made after the start of its duty (DEC-136): a duty that
    was dropped and came back later starts again."""
    now, made = db_now(), own.created_at(record)
    need = demanded_by(own, at_time(own.scope, now), values)
    if not need:
        return need
    released = KIND.rows.filter(layout__entity_scope=own.scope, status__in=RELEASED)
    starts = released.filter(effective_from__gt=made, effective_from__lte=now)
    for at in (made, *starts.values_list("effective_from", flat=True)):
        need &= demanded_by(own, at_time(own.scope, at), values)
    return need

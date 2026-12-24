"""Values of the dynamic fields of one record (PHASE_11 / 11.3 part A): ``getDynamicFieldValues`` and
``updateDynamicFieldValues`` of ``docs/api/planned/phase-11.yaml``.

* **Read** needs the value permission and the read permission of the record's module. A field is left out when
  the layout hides it or its security class is above the grant. Values of a retired field, or of one no layout
  names, stay readable.
* **Write** needs besides the update permission of the module and the field EDITABLE for this person. An
  unknown, hidden or read-only field gets one and the same answer, so the answer tells nothing.
* A value is canonical text of its type and never deleted; ``None`` clears it.
* The version is the one of the whole set; a record without values has version 1.
* The audit row holds the value of an S0 / S1 field and only the fact of the change for a higher class.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from typing import Any, Final

from platform_core.authz.policy import Caller, RecordScope, can, require_permission
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound, VersionConflict
from platform_core.engine.uow import unit_of_work
from platform_core.rules import expression as X
from platform_core.rules import gates
from platform_core.rules.p11common import authorize, clean, db_guard, lock, record11
from platform_core.rules.refusals import R11, refuse

from . import layouts
from .form_fields import FORMS, Form, form, record_of, type_of
from .layout_models import DynamicFieldValue, DynamicFieldValueSet
from .models import DynamicFieldDefinition

RESOURCE: Final = "platform.dynamic_field_values"
FIRST_VERSION: Final = 1
MAX_VALUE: Final = 2000
REDACTED: Final = "[REDACTED]"
OPEN_CLASSES: Final = ("S0", "S1")


def _set_of(own: Form, entity_id: uuid.UUID) -> DynamicFieldValueSet | None:
    return DynamicFieldValueSet.objects.filter(entity_scope=own.scope, entity_id=entity_id).first()


def _stored(vset: DynamicFieldValueSet | None) -> dict[str, DynamicFieldValue]:
    if vset is None:
        return {}
    rows = (
        DynamicFieldValue.objects.filter(value_set=vset).select_related("field").order_by("field__field_key")
    )
    return {v.field.field_key: v for v in rows}


def _visible_record(caller: Caller, own: Form, entity_id: uuid.UUID) -> Any:
    """404 for a record that does not exist and for one the caller may not read: the same answer."""
    record = record_of(own, entity_id) if can(caller, own.read, RecordScope()) else None
    if record is None:
        raise NotFound()
    return record


def _view(caller: Caller, own: Form, entity_id: uuid.UUID) -> dict[str, Any]:
    vset = _set_of(own, entity_id)
    rev = layouts.at_time(own.scope, db_now())
    hidden = {e["field_key"] for e in ([] if rev is None else rev.fields) if e["access"] == "HIDDEN"}
    may = layouts.class_rights(caller)
    values = [
        {"field_key": key, "value": v.value}
        for key, v in _stored(vset).items()
        if key not in hidden and may(layouts.VALUE_READ, v.field.security_class)
    ]
    return {
        "entity_scope": own.scope,
        "entity_id": str(entity_id),
        "values": values,
        "row_version": FIRST_VERSION if vset is None else vset.row_version,
    }


def get_values(caller: Caller, entity_scope: str, entity_id: uuid.UUID) -> dict[str, Any]:
    authorize(caller, layouts.VALUE_READ)
    own = form(entity_scope)
    _visible_record(caller, own, entity_id)
    return _view(caller, own, entity_id)


def update_values(
    caller: Caller,
    entity_scope: str,
    entity_id: uuid.UUID,
    *,
    expected_version: int,
    values: Sequence[Mapping[str, Any]],
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Changes the given fields, leaves the others. Returns the set as the caller sees it."""
    authorize(caller, layouts.VALUE_UPDATE)
    gates.require_operation("updateDynamicFieldValues")
    own = form(entity_scope)
    _visible_record(caller, own, entity_id)
    if own.update is None:
        gates.require_condition("serial_values")
        refuse(R11.RECORD_NOT_EDITABLE, field="entity_scope", detail="no permission exists for this record")
    require_permission(caller, own.update)
    why = clean(reason, field="reason", max_len=500, min_len=0)
    wanted = _wanted(values)
    with unit_of_work(caller.context(request_id)) as uow:
        record = lock(own.model, entity_id)  # the state of the record and the first value set of it
        if own.editable_status not in (None, getattr(record, "status", None)):
            refuse(R11.RECORD_NOT_EDITABLE, detail=f"values change only in state {own.editable_status}")
        vset = _set_of(own, entity_id)
        if expected_version != (FIRST_VERSION if vset is None else vset.row_version):
            raise VersionConflict()
        stored = _stored(vset)
        defs = _editable(caller, own, wanted)
        for key, text in wanted.items():
            _check_value(caller, defs[key], text)
        old = {k: v.value for k, v in stored.items()}
        changed = [k for k, text in wanted.items() if old.get(k) != text]
        if not changed:
            refuse(R11.NO_CHANGE, field="values", detail="nothing to change")
        _check_demanded(caller, own, record, {**old, **wanted})
        if vset is None:
            who = {"created_by_id": caller.user_id, "updated_by_id": caller.user_id}
            vset = DynamicFieldValueSet.objects.create(entity_scope=own.scope, entity_id=entity_id, **who)
        for key in changed:
            _save(caller, vset, stored.get(key), defs[key], wanted[key])
        vset.refresh_from_db()
        body = {
            "id": str(vset.pk),
            "entity_scope": own.scope,
            "entity_id": str(entity_id),
            "changed_count": len(changed),
        }
        record11(
            uow,
            RESOURCE,
            "change",
            "changed",
            vset,
            body,
            before={"fields": [_audited(defs[k], old.get(k)) for k in changed]},
            after={**body, "fields": [_audited(defs[k], wanted[k]) for k in changed]},
            reason=why,
        )
    return _view(caller, own, entity_id)


def _wanted(values: object) -> dict[str, str | None]:
    if not isinstance(values, list | tuple) or not 1 <= len(values) <= layouts.MAX_FIELDS:
        refuse(R11.INVALID, field="values", detail=f"1 to {layouts.MAX_FIELDS} values")
    out: dict[str, str | None] = {}
    for i, v in enumerate(values):
        if (
            not isinstance(v, Mapping)
            or set(v) != {"field_key", "value"}
            or not isinstance(v["field_key"], str)
        ):
            refuse(R11.INVALID, field=f"values[{i}]", detail="a value is {field_key, value}")
        if v["field_key"] in out:
            refuse(R11.INVALID, field=f"values[{i}]", detail="a field appears twice")
        out[v["field_key"]] = v["value"]
    return out


def _editable(caller: Caller, own: Form, wanted: Mapping[str, Any]) -> dict[str, DynamicFieldDefinition]:
    rev = layouts.at_time(own.scope, db_now())
    shown = () if rev is None else layouts.shown_to(caller, own, rev.fields)
    access = {e["field_key"]: e["access"] for e in shown}
    rows = DynamicFieldDefinition.objects.filter(
        entity_scope=own.scope, status="PUBLISHED", field_key__in=list(wanted)
    )
    defs = {d.field_key: d for d in rows}
    for key in wanted:
        if key not in defs or access.get(key) != "EDITABLE":
            refuse(R11.FIELD_NOT_EDITABLE, field=key, detail="not a field you can change here")
    return defs


def _check_value(caller: Caller, d: DynamicFieldDefinition, text: Any) -> None:
    if text is None:
        return
    ok = X.is_clean_text(text, MAX_VALUE) and bool(text.strip())
    if ok and d.datatype == "ENUM":
        ok = text in (d.allowed_values or ())
    elif ok and d.datatype == "REFERENCE":
        ok = _refers(caller, str(d.reference_scope), text)
    elif ok and d.datatype != "STRING":
        X.parse_value(text, d.datatype, where=d.field_key, reason=R11.FIELD_VALUE_INVALID)
    if not ok:
        refuse(R11.FIELD_VALUE_INVALID, field=d.field_key, detail=f"not a valid {d.datatype} value")


def _refers(caller: Caller, scope: str, text: str) -> bool:
    """The target exists and the writer may read it; otherwise the answer is the same."""
    try:
        target = uuid.UUID(text)
    except ValueError:
        return False
    own = FORMS[scope]
    return str(target) == text and can(caller, own.read, RecordScope()) and record_of(own, target) is not None


def _check_demanded(caller: Caller, own: Form, record: Any, texts: Mapping[str, str | None]) -> None:
    """The dynamic fields this person can fill. Fields of the module are demanded by the module itself."""
    defs = {
        d.field_key: d
        for d in DynamicFieldDefinition.objects.filter(entity_scope=own.scope, status="PUBLISHED")
    }
    known: dict[str, X.Value | None] = {k: own.value(record, k) for k in own.fields}
    for key, d in defs.items():
        text = texts.get(key)
        kind = type_of(d.datatype).kind
        known[key] = text if text is None or kind == "TEXT" else X.parse_value(text, kind, where=key)
    for key in sorted(layouts.demanded(own, record, known)):
        if key in defs and known[key] is None:
            if layouts.may_use_class(caller, layouts.VALUE_UPDATE, defs[key].security_class):
                refuse(R11.FIELD_REQUIRED, field=key, detail="this field is mandatory for this record")


def _save(
    caller: Caller,
    vset: DynamicFieldValueSet,
    row: DynamicFieldValue | None,
    d: DynamicFieldDefinition,
    text: str | None,
) -> None:
    with db_guard(field=d.field_key):
        if row is None:
            who = {"created_by_id": caller.user_id, "updated_by_id": caller.user_id}
            DynamicFieldValue.objects.create(value_set=vset, field=d, value=text, **who)
        else:
            DynamicFieldValue.objects.filter(pk=row.pk).update(value=text, updated_by_id=caller.user_id)


def _audited(d: DynamicFieldDefinition, text: str | None) -> dict[str, str | None]:
    shown = text if text is None or d.security_class in OPEN_CLASSES else REDACTED
    return {"field_key": d.field_key, "value": shown}

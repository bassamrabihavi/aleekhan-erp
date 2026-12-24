"""Corrective and preventive actions of a case (6.7).

An action that did not work stays visible and is answered by a new one that names it; an approved action that
can no longer be done is cancelled by a second person. In both cases planning the next action takes the case
back to INVESTIGATED in the same transaction, and the new plan needs a new approval; actions that are already
approved keep running. The effect is checked by the quality manager, never by who worked on the case
(DEC-147, REV-1281); how long to wait before the check is not decided and not enforced."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller, RecordScope, can
from platform_core.identity.models import User, UserStatus

from .. import inputs, machines
from ..commands import PERMISSION, Command, Outcome, db_guard, run
from ..models import (
    CapaKind,
    EffectivenessResult,
    EvidenceStage,
    QualityCapaAction,
    QualityCapaCheck,
    QualityNcr,
)
from ..pure import may_answer, may_reopen_plan
from ..refusals import R8, refuse
from .ncr import (
    action_facts,
    add_evidence,
    locked_actions,
    record_action,
    record_case,
    refuse_who_worked,
    seen_anew,
)


def _outcome(a: QualityCapaAction, case: QualityNcr) -> Outcome:
    return Outcome.of(a, ncr_id=str(case.pk), ncr_state=case.state)


def _locked(c: Command, action_id: Any, expected: int | None) -> tuple[QualityNcr, QualityCapaAction]:
    """The case first, then the action (an action never moves to another case)."""
    pk = inputs.ident(action_id, "capa_action_id")
    case = c.lock(QualityNcr, inputs.exists(QualityCapaAction, pk).ncr_id)
    return case, c.versioned(QualityCapaAction, pk, expected)


def _owner_of(action_id: Any) -> inputs.Owner:
    action = inputs.exists(QualityCapaAction, inputs.ident(action_id, "capa_action_id"))
    return inputs.CASE, action.ncr_id


def _owner(value: Any) -> uuid.UUID:
    """An active user who can record the completion of his own action. Otherwise the plan would be approved
    and nobody could carry it out (REV-1282). Who that is, the matrix says; whether people outside quality
    may own an action is open (discovery 10, cell 9)."""
    pk = inputs.ident(value, "owner_user_id")
    if inputs.exists(User, pk).status != UserStatus.ACTIVE:
        refuse(R8.INVALID, field="owner_user_id", detail="the owner is an active user")
    if not can(Caller(pk), PERMISSION["completeCapaAction"], RecordScope(owners=frozenset({pk}))):
        refuse(
            R8.ACTION_OWNER_CANNOT_COMPLETE,
            field="owner_user_id",
            detail="this person has no right to record an action as done; name an inspector as the owner",
        )
    return pk


_FIELDS: Final[Mapping[str, tuple[str, Callable[[Any], Any]]]] = {
    "kind": ("kind", lambda v: inputs.choice(v, "kind", CapaKind.values)),
    "description_fa": ("description_fa", lambda v: inputs.text(v, "description_fa", 2000, low=3)),
    "owner_user_id": ("owner_id", _owner),
    "due_at": ("due_at", lambda v: inputs.optional_moment(v, "due_at")),
}


def create_action(
    caller: Caller,
    ncr_id: Any,
    *,
    kind: Any,
    description_fa: Any,
    owner_user_id: Any,
    due_at: Any = None,
    supersedes_action_id: Any = None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        values = {column: check(arguments[k]) for k, (column, check) in _FIELDS.items()}
        failed = inputs.optional_ident(supersedes_action_id, "supersedes_action_id")
        case = c.lock(QualityNcr, inputs.ident(ncr_id, "ncr_id"))
        actions = locked_actions(case)
        facts = action_facts(actions)
        if failed is not None:
            reason = may_answer(facts, failed)
            if reason is not None:
                refuse(
                    reason,
                    field="supersedes_action_id",
                    detail="an answer names a NOT_EFFECTIVE action of the same case that has no live answer",
                )
        if case.state == "ACTION_APPROVED" and may_reopen_plan(facts):
            c.step(
                machines.NCR,
                case,
                "INVESTIGATED",
                action_plan_approved_by=None,
                action_plan_approved_at=None,
            )
            record_case(c, case, "reopen_plan", "plan_reopened")
        if case.state != "INVESTIGATED":
            refuse(R8.STATE_NOT_ALLOWED, field="ncr_id", detail="an action is planned after the analysis")
        a = c.create(
            QualityCapaAction,
            ncr=case,
            action_no=max((x.action_no for x in actions), default=0) + 1,
            supersedes_id=failed,
            **values,
        )
        record_action(c, a, "create", "planned")
        seen_anew(c, case)
        return _outcome(a, case)

    return run("createCapaAction", arguments, work)


def update_action(
    caller: Caller,
    capa_action_id: Any,
    *,
    changes: Mapping[str, Any],
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Only while PLANNED."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        new = inputs.changes(changes, _FIELDS)
        case, a = _locked(c, capa_action_id, expected_version)
        if a.state != "PLANNED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="an approved action does not change")
        c.update(a, **{_FIELDS[k][0]: _FIELDS[k][1](v) for k, v in new.items()})
        record_action(c, a, "update", "changed", changed=sorted(new))
        seen_anew(c, case)
        return _outcome(a, case)

    return run("updateCapaAction", arguments, work)


def _cancel(c: Command, case: QualityNcr, a: QualityCapaAction, why: str) -> Outcome:
    c.step(machines.CAPA, a, "CANCELLED", cancelled_by_id=c.by, cancelled_at=Now(), cancel_reason=why)
    record_action(c, a, "cancel", "cancelled", why)
    seen_anew(c, case)
    return _outcome(a, case)


def cancel_action(
    caller: Caller,
    capa_action_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """A PLANNED action. An approved one needs :func:`cancel_approved_action`."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        case, a = _locked(c, capa_action_id, expected_version)
        if a.state != "PLANNED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="only a planned action is cancelled here")
        return _cancel(c, case, a, why)

    return run("cancelCapaAction", arguments, work)


def cancel_approved_action(
    caller: Caller,
    capa_action_id: Any,
    *,
    reason: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """By neither the owner nor somebody who planned or edited the action."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        why = inputs.reason(reason)
        case, a = _locked(c, capa_action_id, expected_version)
        if c.by == a.owner_id:
            refuse(R8.CANCELLER_IS_ACTION_OWNER, field="capa_action_id")
        c.not_author(a, field="capa_action_id")
        if a.state != "APPROVED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="only an approved action is cancelled here")
        return _cancel(c, case, a, why)

    return run("cancelApprovedCapaAction", arguments, work)


def complete_action(
    caller: Caller,
    capa_action_id: Any,
    *,
    note: Any,
    evidence_document_revision_ids: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Done, with a file as evidence. A role with the grant mode OWN completes only the actions it owns; an
    action of somebody else answers 404."""
    arguments = dict(locals())

    def owner_scope() -> RecordScope:
        a = inputs.exists(QualityCapaAction, inputs.ident(capa_action_id, "capa_action_id"))
        return RecordScope(owners=frozenset({a.owner_id}))

    def work(c: Command) -> Outcome:
        memo = inputs.note(note, 1000)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=True, owner=_owner_of(capa_action_id)
        )
        case, a = _locked(c, capa_action_id, expected_version)
        if a.state != "APPROVED":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="an approved action is completed")
        add_evidence(c, case, EvidenceStage.ACTION_COMPLETION, files, capa_action=a)
        c.step(machines.CAPA, a, "DONE", completed_by_id=c.by, completed_at=Now(), completion_note=memo)
        record_action(c, a, "complete", "done")
        seen_anew(c, case)
        return _outcome(a, case)

    return run("completeCapaAction", arguments, work, record_scope=owner_scope)


def check_effectiveness(
    caller: Caller,
    capa_action_id: Any,
    *,
    result: Any,
    note: Any,
    evidence_document_revision_ids: Any,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """One check per action, by a person who did not work on the case (``refuse_who_worked``); the action
    takes the result in the same transaction."""
    arguments = dict(locals())

    def work(c: Command) -> Outcome:
        verdict = inputs.choice(result, "result", EffectivenessResult.values)
        memo = inputs.note(note, 1000)
        files = inputs.files_of(
            caller, evidence_document_revision_ids, required=True, owner=_owner_of(capa_action_id)
        )
        case, a = _locked(c, capa_action_id, expected_version)
        refuse_who_worked(c, case, locked_actions(case), field="capa_action_id")
        if a.state != "DONE":
            refuse(R8.STATE_NOT_ALLOWED, field="state", detail="a done action is checked")
        with db_guard(field="capa_action_id"):
            check = QualityCapaCheck.objects.create(
                capa_action=a, result=verdict, note=memo, checked_by_id=c.by
            )
        add_evidence(c, case, EvidenceStage.EFFECTIVENESS, files, capa_check=check)
        c.step(machines.CAPA, a, verdict)
        record_action(c, a, "check_effectiveness", verdict.lower())
        seen_anew(c, case)
        return _outcome(a, case)

    return run("recordCapaEffectiveness", arguments, work)

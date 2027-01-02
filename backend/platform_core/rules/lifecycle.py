"""One life for every configuration revision (rules and form layouts):

    DRAFT -> IN_REVIEW -> APPROVED | REJECTED,  APPROVED -> PUBLISHED -> SUPERSEDED

Shared by ``rules/registry.py`` and ``params/layouts.py``. The caller has checked permission and gate and has
opened the unit of work. Lock order: audit chain (unit of work), owner row (rule / layout), revision row.
Publication and rollback change the owner's ``row_version``, so a rollback that was decided on an older view
of the rule loses against a publication (412).

* The authors are the list the database keeps (creator, editors, submitter; for a rule also everybody who
  wrote a golden case). None of them decides. For a rule none of them publishes either (DEC-111), the owner
  included: persons are compared, not roles.
* A revision is published only when no **later** revision of the same scope was released: publishing an older
  draft afterwards would be an unmarked rollback.
* A rollback is a new revision with the same content that names the restored one. Results keep the revision
  they were made with; nothing is recomputed.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from django.db import models
from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import NotFound
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import UnitOfWork

from .common import RELEASED
from .common import ConfigRevisionStatus as S
from .p11common import check_version, db_guard, iso, lock, record11
from .refusals import R11, refuse

REVISION_MACHINE: Final = StateMachine(
    name="config_revision",
    states=frozenset(S.values),
    transitions={
        S.DRAFT: frozenset({S.IN_REVIEW}),
        S.IN_REVIEW: frozenset({S.APPROVED, S.REJECTED}),
        S.APPROVED: frozenset({S.PUBLISHED}),
        S.PUBLISHED: frozenset({S.SUPERSEDED}),
        S.SUPERSEDED: frozenset(),
        S.REJECTED: frozenset(),
    },
)


@dataclass(frozen=True)
class Kind:
    model: type[models.Model]
    owner_model: type[models.Model]
    owner: str  # FK name on the revision
    resource: str
    content: tuple[str, ...]  # columns a rollback repeats
    scope: tuple[str, ...]  # columns that, with the owner, allow one published revision
    past_start: R11

    @property
    def rows(self) -> models.QuerySet[Any]:
        return self.model._default_manager.all()


def load(kind: Kind, owner_id: uuid.UUID, revision_id: uuid.UUID) -> Any:
    rev = kind.rows.filter(pk=revision_id, **{f"{kind.owner}_id": owner_id}).first()
    if rev is None:
        raise NotFound()
    return rev


def lock_pair(
    kind: Kind, owner_id: uuid.UUID, revision_id: uuid.UUID, expected_version: int | None
) -> tuple[Any, Any]:
    owner = lock(kind.owner_model, owner_id)
    load(kind, owner_id, revision_id)
    rev = lock(kind.model, revision_id)
    check_version(rev, expected_version)
    return owner, rev


def same_scope(kind: Kind, rev: Any) -> models.QuerySet[Any]:
    where = {f"{kind.owner}_id": getattr(rev, f"{kind.owner}_id")}
    for col in kind.scope:
        value = getattr(rev, col)
        where[col if value is not None else f"{col}__isnull"] = True if value is None else value
    return kind.rows.filter(**where)


LATEST_FIRST = ("-published_at", "-revision_no")


def _started(revisions: models.QuerySet[Any], at: datetime) -> models.QuerySet[Any]:
    return revisions.filter(status__in=RELEASED, effective_from__lte=at)


def in_force(kind: Kind, revisions: models.QuerySet[Any], at: datetime) -> Any | None:
    """Of the released revisions of ONE scope that have started at ``at``, the one published last."""
    return _started(revisions, at).order_by(*LATEST_FIRST).first()


def in_force_each(kind: Kind, revisions: models.QuerySet[Any], at: datetime) -> list[Any]:
    """The same for revisions of several scopes of one owner: one revision per scope, in one query."""
    return list(_started(revisions, at).order_by(*kind.scope, *LATEST_FIRST).distinct(*kind.scope))


def payload(kind: Kind, rev: Any) -> dict[str, Any]:
    return {
        "id": str(rev.pk),
        f"{kind.owner}_id": str(getattr(rev, f"{kind.owner}_id")),
        "revision_no": rev.revision_no,
        "status": str(rev.status),
    }


def edge(src: str, dst: str) -> None:
    if not REVISION_MACHINE.can(src, dst):
        refuse(R11.STATE_NOT_ALLOWED, field="status", detail=f"{src} -> {dst} is not allowed")


def next_no(kind: Kind, owner: Any) -> int:
    top = kind.rows.filter(**{kind.owner: owner}).aggregate(n=Max("revision_no"))["n"]
    return int(top or 0) + 1


def write(
    kind: Kind,
    uow: UnitOfWork,
    rev: Any,
    verb: str,
    past: str,
    *,
    values: Mapping[str, Any],
    reason: str = "",
) -> None:
    """Change one revision and record it. ``rev`` is refreshed."""
    before = {"status": str(rev.status), "row_version": rev.row_version}
    with db_guard():
        kind.rows.filter(pk=rev.pk).update(**values)
    rev.refresh_from_db()
    after = {**payload(kind, rev), "effective_from": iso(rev.effective_from)}
    record11(
        uow, kind.resource, verb, past, rev, payload(kind, rev), before=before, after=after, reason=reason
    )


def submit(kind: Kind, uow: UnitOfWork, caller: Caller, rev: Any, note: str, **extra: Any) -> None:
    edge(rev.status, S.IN_REVIEW)
    values = {
        "status": S.IN_REVIEW,
        "submitted_by_id": caller.user_id,
        "submitted_at": Now(),
        "updated_by_id": caller.user_id,
        **extra,
    }
    write(kind, uow, rev, "submit", "submitted", values=values, reason=note)


def decide(kind: Kind, uow: UnitOfWork, caller: Caller, rev: Any, *, approve: bool, reason: str) -> None:
    dst = S.APPROVED if approve else S.REJECTED
    edge(rev.status, dst)
    if str(caller.user_id) in rev.author_ids:
        refuse(R11.APPROVER_IS_AUTHOR, detail="an author, editor or submitter never decides (DEC-032)")
    values = {
        "status": dst,
        "decided_by_id": caller.user_id,
        "decided_at": Now(),
        "updated_by_id": caller.user_id,
    }
    verb, past = ("approve", "approved") if approve else ("reject", "rejected")
    write(kind, uow, rev, verb, past, values=values, reason=reason)


def check_publisher(caller: Caller, author_ids: Sequence[str]) -> None:
    if str(caller.user_id) in author_ids:
        refuse(
            R11.PUBLISHER_IS_AUTHOR, detail="an author never publishes it (rules: DEC-111, layouts: DEC-136)"
        )


def check_publishable(kind: Kind, caller: Caller, rev: Any) -> None:
    edge(rev.status, S.PUBLISHED)
    check_publisher(caller, rev.author_ids)
    # a rollback that waited for a second person starts at its publication (1102)
    if rev.restored_from_id is None and rev.effective_from < db_now():
        refuse(kind.past_start, field="effective_from", detail="the start time has passed; draft it again")
    if same_scope(kind, rev).filter(status__in=RELEASED, revision_no__gt=rev.revision_no).exists():
        refuse(R11.REVISION_OUTDATED, detail="a later revision of this scope was already released")


def _supersede(kind: Kind, uow: UnitOfWork, caller: Caller, rev: Any, reason: str) -> None:
    for old in same_scope(kind, rev).filter(status=S.PUBLISHED).select_for_update():
        values = {"status": S.SUPERSEDED, "superseded_at": Now(), "updated_by_id": caller.user_id}
        write(kind, uow, old, "supersede", "superseded", values=values, reason=reason)


def _touch_owner(kind: Kind, caller: Caller, owner: Any) -> None:
    kind.owner_model._default_manager.filter(pk=owner.pk).update(updated_by_id=caller.user_id)


def publish(kind: Kind, uow: UnitOfWork, caller: Caller, owner: Any, rev: Any, reason: str) -> None:
    """After :func:`check_publishable` and the content checks of the module. The old revision stays in effect
    until the new one starts (:func:`in_force`)."""
    _supersede(kind, uow, caller, rev, reason)
    values = {
        "status": S.PUBLISHED,
        "published_by_id": caller.user_id,
        "published_at": Now(),
        "updated_by_id": caller.user_id,
    }
    write(kind, uow, rev, "publish", "published", values=values, reason=reason)
    _touch_owner(kind, caller, owner)


def check_restorable(target: Any) -> None:
    if target.status not in RELEASED:
        refuse(R11.NOTHING_TO_RESTORE, field="target_revision_id", detail="only a released revision")
    if target.status == S.PUBLISHED:
        refuse(R11.NOTHING_TO_RESTORE, field="target_revision_id", detail="it is the published revision")


def restore(
    kind: Kind,
    uow: UnitOfWork,
    caller: Caller,
    owner: Any,
    target: Any,
    reason: str,
    *,
    needs_review: bool,
) -> Any:
    """After :func:`check_restorable`. A new revision with the content of ``target``: sent to a second person
    (``needs_review``; DEC-135, APPROVED), or published at once by one. Its authors are those of
    ``target`` and, in review, the person who puts it back (1102): none of them approves or publishes it.
    Until then the published revision stays in force."""
    if not needs_review:
        check_publisher(caller, target.author_ids)
        _supersede(kind, uow, caller, target, reason)
    who = caller.user_id
    state: dict[str, Any] = (
        {"status": S.IN_REVIEW, "submitted_by_id": who, "submitted_at": Now()}
        if needs_review
        else {"status": S.PUBLISHED, "published_by_id": who, "published_at": Now()}
    )
    with db_guard():
        rev = kind.rows.create(
            **{kind.owner: owner},
            **{c: getattr(target, c) for c in kind.content},
            revision_no=next_no(kind, owner),
            effective_from=Now(),
            reason=reason,
            restored_from=target,
            created_by_id=who,
            **state,
        )
    rev.refresh_from_db()
    body = payload(kind, rev)
    record11(
        uow,
        kind.resource,
        "restore",
        "restored",
        rev,
        body,
        after={**body, "restored_from_revision_id": str(target.pk), "restored_no": target.revision_no},
        reason=reason,
    )
    _touch_owner(kind, caller, owner)
    return rev

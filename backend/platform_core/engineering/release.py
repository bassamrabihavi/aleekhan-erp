"""Technical-package release under the N-2 rule set (PHASE_04 / 04.3; Gate item a; INV-04-14; C-124).

Decision applied: DEC-075 (a) APPROVED (employer 2026-12-17): a package is released only
with
* an APPROVED BOM revision of its style revision - every line resolved, every quantity known, every waste
  value from an approved source (RULE = the value of an approved rule revision, LINE = approved with the BOM;
  UNKNOWN never) - and
* an APPROVED OPC revision without a cycle;
* time: an operation may have **no** standard (shown as ``NO_APPROVED_STANDARD``), but a value is shown only
  from a PUBLISHED standard of the exact scope or - DEC-011 item 6, the same resolution as the PHASE_05
  snapshot (``time_standards.find_for_operation``) - of another style of an APPROVED style time group
  (marked ``reuse`` with the group and the source scope) - a DRAFT / UNDER_REVIEW / APPROVED (unpublished)
  standard is never a value of a release (``TIME_VALUE_NOT_PUBLISHED``; Gate a "no proposed
  time/consumption in a Release");
* the PHASE_03 package checks still pass (pattern DXF current, tool revisions approved, cliche not disputed).
The BOM / DXF reconciliation (DEC-077, N-4) joins the rule set once its golden comparison exists
(reconciliation.py).

``engineering.package.release`` (engineering_approver only, fresh MFA, BA, DEC-062); the releaser is not the
package maker. Releasing supersedes the previous RELEASED package of the style revision. The DB guard (0043)
holds the BOM / OPC part independently.

REV-0431 (migration 0044): the release locks the checked BOM / OPC revision rows and pins their ids on the
package (``released_bom_revision`` / ``released_opc_revision``, write-once in the DB). A BOM / OPC revision
approved after the release does not change the released package; production sheets keep using the pinned
revisions until a new package revision is released (the employer's recommended option, DEC-068 default).
The PHASE_03 use case ``packages.release_package`` (behind the 03.4 endpoint) is unchanged until 04.4 routes
this one.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import FieldError, NotFound
from platform_core.engine.uow import unit_of_work

from . import machines
from .bom import bom_problems
from .bom_models import BomRevision
from .common import authorize, check_version, lock, via_role
from .models import PackageStatus, RevisionStatus, TechnicalPackage
from .opc import opc_problems
from .opc_models import OpcOperation, OpcRevision
from .packages import package_problems
from .phase04_common import edge4, not_same, record4
from .phase04_refusals import R4, refuse
from .time_groups import Reuse
from .time_models import StandardStatus
from .time_standards import find_for_operation

RELEASE: Final = "engineering.package.release"
READ: Final = "engineering.package.read"
PKG: Final = "engineering.package"
P_NO_APPROVED_BOM: Final = "NO_APPROVED_BOM"
P_NO_APPROVED_OPC: Final = "NO_APPROVED_OPC"
P_TIME_VALUE_NOT_PUBLISHED: Final = "TIME_VALUE_NOT_PUBLISHED"
NOT_STUDIED: Final = "NO_APPROVED_STANDARD"


@dataclass(frozen=True)
class TimeEntry:
    """What a release shows for one operation: a standard (id + status) with a value, or nothing. ``reuse``
    is set when the standard is one of another style of an APPROVED style time group (DEC-011 item 6)."""

    operation_id: str
    standard_id: str | None
    standard_status: str | None
    shows_value: bool
    reuse: Reuse | None = None

    def as_dict(self) -> dict[str, Any]:
        r = self.reuse
        return {
            "operation_id": self.operation_id,
            "standard_id": self.standard_id,
            "status": self.standard_status if self.shows_value else NOT_STUDIED,
            "reuse": None
            if r is None
            else {
                "style_time_group_id": str(r.style_time_group_id),
                "group_code": r.group_code,
                "source_style_revision_id": str(r.source_style_revision_id),
                "source_opc_operation_id": str(r.source_opc_operation_id),
            },
        }


def time_entry_problems(entries: Iterable[TimeEntry]) -> list[tuple[str, str]]:
    """Gate a: a value is part of a release only from a PUBLISHED standard; absence is allowed."""
    return [
        (e.operation_id, P_TIME_VALUE_NOT_PUBLISHED)
        for e in entries
        if e.shows_value and e.standard_status != StandardStatus.PUBLISHED
    ]


def release_time_view(opc: OpcRevision) -> list[TimeEntry]:
    """Per operation: the PUBLISHED standard of the exact scope, else the reusable one of an APPROVED style
    time group (DEC-011 item 6, the PHASE_05 snapshot's resolution), else no value (never draft/approved)."""
    out: list[TimeEntry] = []
    for op in OpcOperation.objects.filter(opc_revision=opc).order_by("seq_label"):
        found = find_for_operation(style_revision_id=opc.style_revision_id, opc_operation_id=op.pk)
        if found is None:
            out.append(TimeEntry(str(op.pk), None, None, False))
        else:
            s, reuse = found
            out.append(TimeEntry(str(op.pk), str(s.pk), s.status, True, reuse))
    return out


@dataclass(frozen=True)
class ReleaseCheck:
    problems: list[tuple[str, str]]
    bom: BomRevision | None
    opc: OpcRevision | None
    time_view: list[TimeEntry]


def release_check(package: TechnicalPackage, *, lock_rows: bool = False) -> ReleaseCheck:
    """The N-2 rule set on the APPROVED BOM / OPC of the package's style revision. ``lock_rows`` (the release
    itself) locks both revision rows FOR UPDATE until commit, so a concurrent approval / supersede cannot slip
    between the check and the pin (REV-0431)."""
    problems: list[tuple[str, str]] = [
        (p.get("ref_id") or p.get("item_kind", ""), p["code"]) for p in package_problems(package)
    ]
    boms = BomRevision.objects.filter(
        style_revision_id=package.style_revision_id, status=RevisionStatus.APPROVED
    )
    bom = (boms.select_for_update() if lock_rows else boms).first()
    if bom is None:
        problems.append(("", P_NO_APPROVED_BOM))
    else:
        problems.extend((ref, code.value) for ref, code in bom_problems(bom))
    opcs = OpcRevision.objects.filter(
        style_revision_id=package.style_revision_id, status=RevisionStatus.APPROVED
    )
    opc = (opcs.select_for_update() if lock_rows else opcs).first()
    view: list[TimeEntry] = []
    if opc is None:
        problems.append(("", P_NO_APPROVED_OPC))
    else:
        problems.extend((ref, code.value) for ref, code in opc_problems(opc))
        view = release_time_view(opc)
        problems.extend(time_entry_problems(view))
    return ReleaseCheck(problems, bom, opc, view)


def released_revisions(package: TechnicalPackage) -> dict[str, str | None]:
    """Read model: the BOM / OPC revision a release pinned (``None`` before the release; REV-0431)."""
    return {
        "released_bom_revision_id": _sid(package.released_bom_revision_id),
        "released_opc_revision_id": _sid(package.released_opc_revision_id),
    }


def _sid(value: uuid.UUID | None) -> str | None:
    return None if value is None else str(value)


def check_release(caller: Caller, package_id: uuid.UUID) -> dict[str, Any]:
    """Side-effect free: problem codes, the BOM / OPC that would be released now, the time view and the
    revisions an earlier release of this package pinned."""
    authorize(caller, READ)
    p = TechnicalPackage.objects.filter(pk=package_id).first()
    if p is None:
        raise NotFound()
    rc = release_check(p)
    return {
        "problems": [{"ref_id": ref, "code": code} for ref, code in rc.problems],
        "bom_revision_id": str(rc.bom.pk) if rc.bom else None,
        "opc_revision_id": str(rc.opc.pk) if rc.opc else None,
        "time_view": [e.as_dict() for e in rc.time_view],
        **released_revisions(p),
    }


def release_technical_package(
    caller: Caller,
    package_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> TechnicalPackage:
    decision = authorize(caller, RELEASE)
    with unit_of_work(caller.context(request_id)) as uow:
        p = lock(TechnicalPackage, package_id)
        check_version(p, expected_version)
        not_same(caller, p.created_by_id, R4.APPROVER_IS_MAKER, field="package")
        edge4(machines.PACKAGE, p.status, PackageStatus.RELEASED)
        rc = release_check(p, lock_rows=True)
        if rc.problems:
            refuse(
                R4.RELEASE_HAS_PROBLEMS,
                field="package",
                detail=f"{len(rc.problems)} problem(s)",
                extra=tuple(FieldError(ref, code) for ref, code in rc.problems),
            )
        assert rc.bom is not None and rc.opc is not None
        for old in TechnicalPackage.objects.select_for_update().filter(
            style_revision_id=p.style_revision_id, status=PackageStatus.RELEASED
        ):
            TechnicalPackage.objects.filter(pk=old.pk).update(
                status=PackageStatus.SUPERSEDED, updated_by_id=caller.user_id
            )
            old.refresh_from_db()
            record4(
                uow,
                resource=PKG,
                verb="supersede",
                event="superseded",
                obj=old,
                payload={"id": str(old.pk), "package_no": old.package_no, "status": old.status},
                before={"status": PackageStatus.RELEASED},
                scope={"by": str(p.pk)},
            )
        TechnicalPackage.objects.filter(pk=p.pk).update(
            status=PackageStatus.RELEASED,
            released_by_id=caller.user_id,
            released_at=Now(),
            released_bom_revision_id=rc.bom.pk,
            released_opc_revision_id=rc.opc.pk,
            updated_by_id=caller.user_id,
        )
        p.refresh_from_db()
        published = sum(1 for e in rc.time_view if e.shows_value)
        record4(
            uow,
            resource=PKG,
            verb="release",
            event="released",
            obj=p,
            payload={
                "id": str(p.pk),
                "package_no": p.package_no,
                "status": p.status,
                "bom_revision_id": str(rc.bom.pk),
                "opc_revision_id": str(rc.opc.pk),
            },
            before={"status": PackageStatus.APPROVED},
            after={"status": p.status},
            scope={
                **via_role(decision),
                "decision": "DEC-075",
                "operations": len(rc.time_view),
                "published_standards": published,
                "group_standards": sum(1 for e in rc.time_view if e.reuse is not None),
                "without_standard": len(rc.time_view) - published,
            },
        )
    return p

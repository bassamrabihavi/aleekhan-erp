"""OPC revisions: operations, finish-to-start dependencies, resource requirements (PHASE_04 / 04.3; page 16;
OPC-01, INV-04-07, Gate item c; STATE_TRANSITIONS 7.2; C-111, C-123, C-138, C-139).

Decision applied: DEC-010 (a) APPROVED (employer 2026-12-17) - each style's route is
approved on its own: engineering builds it, the engine checks there is no loop, the engineering approver (not
the builder) approves it; for a shoe style (output unit PAIR, DEC-058) the approver also confirms «مسیر کفش
این مدل تأیید شد» (``shoe_route_confirmed``; ``SHOE_ROUTE_NOT_CONFIRMED`` otherwise). Reference routes
(operation templates) are never approved generically under (a): :func:`approve_operation_template` answers
``RULE_NOT_APPROVED`` (``TEMPLATE_APPROVAL_CLOSED``, DEC-010 option (b) not chosen).

* Parallel operations = no edge; a wait is a WAIT operation that needs no person (``WAIT_HAS_PERSONS``); an
  operation may need several resource classes at once (13_20 QA l.16); an OPC never names a line, a machine
  instance or a person (C-111, C-123) - resource **classes** and APPROVED PHASE_03 tool revisions only.
* The DAG is checked before every edge insert (``OPC_DEPENDENCY_CYCLE``), by the DB trigger 0040 under a
  per-revision advisory lock (two concurrent edges cannot close a cycle), and again on submit and approve.
* No time is stored on an operation: standard times are separate revisions (time_standards.py, TIME-01/02).
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Final

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import UnitOfWork, unit_of_work
from platform_core.material.models import MaterialUom
from platform_core.product_identity.models import StyleRevision

from .bom import product_output_uom
from .bom_models import BomNode
from .common import authorize, check_version, lock, via_role
from .models import ClicheRevision, DieRevision, JigRevision, RevisionStatus
from .opc_graph import find_cycle, topological_levels, would_close_cycle
from .opc_models import (
    CLASS_CODE_PATTERN,
    CatalogueStatus,
    OpcDependency,
    OpcOperation,
    OpcResourceRequirement,
    OpcRevision,
    OperationKind,
    OperationTemplate,
    ResourceClass,
    ResourceKind,
)
from .phase04_common import bump, edge4, next_number4, not_same, reason4, record4, text
from .phase04_machines import OPC_REVISION
from .phase04_refusals import R4, refuse

READ: Final = "engineering.opc.read"
MANAGE: Final = "engineering.opc.manage"
REFERENCE: Final = "engineering.opc_reference.manage"
APPROVE: Final = "engineering.opc.approve"
RESOURCE: Final = "engineering.opc_revision"
OPEN: Final = (RevisionStatus.DRAFT, RevisionStatus.SUBMITTED)
DECIDED_SOURCES: Final = (RevisionStatus.APPROVED, RevisionStatus.SUPERSEDED)
SHOE_UNIT: Final = "PAIR"  # DEC-058: shoe = pair


def _payload(r: OpcRevision, **extra: Any) -> dict[str, Any]:
    return {"id": str(r.pk), "opc_no": r.opc_no, "revision_no": r.revision_no, "status": r.status, **extra}


def _write(uow: UnitOfWork, verb: str, event: str, r: OpcRevision, **kw: Any) -> None:
    record4(
        uow,
        resource=RESOURCE,
        verb=verb,
        event=event,
        obj=r,
        payload=_payload(r),
        after={"status": r.status},
        **kw,
    )


def _changed(uow: UnitOfWork, r: OpcRevision, change: str, ref: uuid.UUID) -> None:
    r.refresh_from_db()
    record4(
        uow,
        resource=RESOURCE,
        verb="change",
        event="content_changed",
        obj=r,
        payload=_payload(r, change=change, ref_id=str(ref)),
        scope={"change": change, "ref_id": str(ref)},
    )


def _draft(revision_id: uuid.UUID, expected_version: int) -> OpcRevision:
    r = lock(OpcRevision, revision_id)
    check_version(r, expected_version)
    if r.status != RevisionStatus.DRAFT:
        refuse(R4.REVISION_IMMUTABLE, field="opc_revision", detail="only a DRAFT revision is edited")
    return r


# ------------------------------------------------------------------------------------------- reference
def create_resource_class(
    caller: Caller, *, kind: str, code: str, label_fa: str, request_id: uuid.UUID | None = None
) -> ResourceClass:
    authorize(caller, REFERENCE)
    if kind not in ResourceKind.values:
        refuse(R4.INVALID, field="kind")
    code_t = text(code, field="code", max_len=32, required=True)
    if not re.fullmatch(CLASS_CODE_PATTERN, code_t):
        refuse(R4.INVALID, field="code", detail="an upper-case system code")
    label = text(label_fa, field="label_fa", max_len=100, required=True)
    existing = ResourceClass.objects.filter(kind=kind, code=code_t).first()
    if existing is not None:
        return existing
    with unit_of_work(caller.context(request_id)) as uow:
        rc = ResourceClass.objects.create(
            kind=kind, code=code_t, label_fa=label, created_by_id=caller.user_id, updated_by_id=caller.user_id
        )
        rc.refresh_from_db()
        record4(
            uow,
            resource="engineering.resource_class",
            verb="create",
            event="created",
            obj=rc,
            payload={"id": str(rc.pk), "kind": rc.kind, "status": rc.status},
        )
    return rc


def approve_operation_template(caller: Caller, template_id: uuid.UUID, **_kw: Any) -> None:
    """DEC-010 (a) APPROVED approves routes style by style; no reference route (template) is approved
    generically (option (b) not chosen). Permission first, then always ``RULE_NOT_APPROVED``."""
    authorize(caller, APPROVE)
    if not OperationTemplate.objects.filter(pk=template_id).exists():
        raise NotFound()
    refuse(
        R4.TEMPLATE_APPROVAL_CLOSED,
        field="template_id",
        detail="routes are approved style by style; no generic template approval (DEC-010 (a))",
    )


# ------------------------------------------------------------------------------------------- revision
def create_opc_revision(
    caller: Caller,
    *,
    style_revision_id: uuid.UUID,
    copy_from_opc_revision_id: uuid.UUID | None = None,
    change_reason: str = "",
    note: str = "",
    request_id: uuid.UUID | None = None,
) -> OpcRevision:
    """A new DRAFT revision: empty or a copy (operations, edges, requirements) of a decided revision. One open
    revision per style revision (``OPEN_REVISION_EXISTS``: a replayed create is refused)."""
    authorize(caller, MANAGE)
    if not StyleRevision.objects.filter(pk=style_revision_id).exists():
        raise NotFound()
    note_text = text(note, field="note", max_len=2000)
    with unit_of_work(caller.context(request_id)) as uow:
        sr = lock(StyleRevision, style_revision_id)
        if OpcRevision.objects.filter(style_revision=sr, status__in=OPEN).exists():
            refuse(R4.OPEN_REVISION_EXISTS, field="style_revision_id")
        last = OpcRevision.objects.filter(style_revision=sr).aggregate(m=Max("revision_no"))["m"] or 0
        why = (
            reason4(change_reason, field="change_reason")
            if last
            else text(change_reason, field="change_reason", max_len=1000)
        )
        parent = OpcRevision.objects.filter(style_revision=sr, status=RevisionStatus.APPROVED).first()
        output_uom = product_output_uom(sr.pk)
        src: OpcRevision | None = None
        if copy_from_opc_revision_id is not None:
            src = OpcRevision.objects.filter(pk=copy_from_opc_revision_id).first()
            if src is None:
                raise NotFound()
            if src.status not in DECIDED_SOURCES:
                refuse(
                    R4.STATE_NOT_ALLOWED, field="copy_from_opc_revision_id", detail="copy a decided revision"
                )
            if src.output_uom_id != output_uom:
                refuse(R4.OUTPUT_UNIT_MISMATCH, field="copy_from_opc_revision_id")
        r = OpcRevision.objects.create(
            opc_no=next_number4("opc_revision"),
            style_revision=sr,
            revision_no=last + 1,
            parent_revision=parent,
            change_reason=why,
            output_uom_id=output_uom,
            copied_from_opc_revision=src,
            note=note_text,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        counts = _copy(src, r, caller) if src else {"operations": 0, "dependencies": 0}
        r.refresh_from_db()
        _write(
            uow,
            "create",
            "created",
            r,
            scope={"copied_from": str(src.pk) if src else "", **counts},
        )
    return r


def _copy(src: OpcRevision, r: OpcRevision, caller: Caller) -> dict[str, int]:
    mapping: dict[uuid.UUID, uuid.UUID] = {}
    same_style = src.style_revision_id == r.style_revision_id
    for op in OpcOperation.objects.filter(opc_revision=src).order_by("seq_label"):
        new = OpcOperation.objects.create(
            opc_revision=r,
            seq_label=op.seq_label,
            template_id=op.template_id,
            title_fa=op.title_fa,
            op_kind=op.op_kind,
            output_uom_id=op.output_uom_id,
            optional=op.optional,
            alternative_group=op.alternative_group,
            min_persons=op.min_persons,
            max_persons=op.max_persons,
            bom_node_id=op.bom_node_id if same_style else None,
            quality_gate=op.quality_gate,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        mapping[op.pk] = new.pk
    deps = 0
    for d in OpcDependency.objects.filter(opc_revision=src).order_by("predecessor_id", "successor_id"):
        OpcDependency.objects.create(
            opc_revision=r,
            predecessor_id=mapping[d.predecessor_id],
            successor_id=mapping[d.successor_id],
            kind=d.kind,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        deps += 1
    approved = {
        "die_revision_id": set(
            DieRevision.objects.filter(status=RevisionStatus.APPROVED).values_list("id", flat=True)
        ),
        "jig_revision_id": set(
            JigRevision.objects.filter(status=RevisionStatus.APPROVED).values_list("id", flat=True)
        ),
        "cliche_revision_id": set(
            ClicheRevision.objects.filter(status=RevisionStatus.APPROVED).values_list("id", flat=True)
        ),
    }
    for q in OpcResourceRequirement.objects.filter(opc_revision=src):
        tools = {k: getattr(q, k) for k in approved}
        tools = {
            k: (v if v in approved[k] else None) for k, v in tools.items()
        }  # a superseded tool is dropped
        OpcResourceRequirement.objects.create(
            opc_revision=r,
            operation_id=mapping[q.operation_id],
            resource_class_id=q.resource_class_id,
            quantity=q.quantity,
            concurrent=q.concurrent,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **tools,
        )
    return {"operations": len(mapping), "dependencies": deps}


# ------------------------------------------------------------------------------------------- operations
def add_operation(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    expected_version: int,
    seq_label: str,
    title_fa: str,
    op_kind: str,
    output_uom: str | None = None,
    optional: bool = False,
    alternative_group: str = "",
    min_persons: int = 0,
    max_persons: int = 0,
    bom_node_id: uuid.UUID | None = None,
    quality_gate: bool = False,
    template_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> OpcOperation:
    authorize(caller, MANAGE)
    seq = text(seq_label, field="seq_label", max_len=16, required=True)
    title = text(title_fa, field="title_fa", max_len=200, required=True)
    if op_kind not in OperationKind.values:
        refuse(R4.INVALID, field="op_kind")
    for name, v in (("min_persons", min_persons), ("max_persons", max_persons)):
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 99:
            refuse(R4.INVALID, field=name)
    if max_persons < min_persons:
        refuse(R4.INVALID, field="max_persons")
    if op_kind == OperationKind.WAIT and (min_persons or max_persons):
        refuse(R4.WAIT_HAS_PERSONS, field="max_persons", detail="a wait / cure needs no person-minutes")
    if output_uom and not MaterialUom.objects.filter(code=output_uom).exists():
        refuse(R4.INVALID, field="output_uom")
    group = text(alternative_group, field="alternative_group", max_len=32)
    if template_id is not None and not OperationTemplate.objects.filter(pk=template_id).exists():
        refuse(R4.INVALID, field="template_id")
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(opc_revision_id, expected_version)
        if OpcOperation.objects.filter(opc_revision=r, seq_label=seq).exists():
            refuse(R4.INVALID, field="seq_label", detail="the sequence label is used in this revision")
        if (
            bom_node_id is not None
            and not BomNode.objects.filter(
                pk=bom_node_id, bom_revision__style_revision_id=r.style_revision_id
            ).exists()
        ):
            refuse(
                R4.INVALID, field="bom_node_id", detail="the node belongs to a BOM of the same style revision"
            )
        op = OpcOperation.objects.create(
            opc_revision=r,
            seq_label=seq,
            template_id=template_id,
            title_fa=title,
            op_kind=op_kind,
            output_uom_id=output_uom or None,
            optional=bool(optional),
            alternative_group=group,
            min_persons=min_persons,
            max_persons=max_persons,
            bom_node_id=bom_node_id,
            quality_gate=bool(quality_gate),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        bump(OpcRevision, r.pk, caller)
        _changed(uow, r, "OPERATION_ADDED", op.pk)
    return op


def remove_operation(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    operation_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> OpcRevision:
    """Removes the operation with its edges and resource requirements (DRAFT only, audited)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(opc_revision_id, expected_version)
        op = OpcOperation.objects.filter(pk=operation_id, opc_revision=r).first()
        if op is None:
            raise NotFound()
        OpcDependency.objects.filter(opc_revision=r, predecessor=op).delete()
        OpcDependency.objects.filter(opc_revision=r, successor=op).delete()
        OpcResourceRequirement.objects.filter(operation=op).delete()
        op.delete()
        bump(OpcRevision, r.pk, caller)
        _changed(uow, r, "OPERATION_REMOVED", operation_id)
    return r


def _graph(r: OpcRevision) -> tuple[list[uuid.UUID], list[tuple[uuid.UUID, uuid.UUID]]]:
    nodes = list(OpcOperation.objects.filter(opc_revision=r).values_list("id", flat=True))
    edges = list(OpcDependency.objects.filter(opc_revision=r).values_list("predecessor_id", "successor_id"))
    return nodes, edges


def add_dependency(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    predecessor_id: uuid.UUID,
    successor_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> OpcDependency:
    """Finish-to-start edge. Refused if it closes a cycle (engine check; the DB trigger refuses a race)."""
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(opc_revision_id, expected_version)
        nodes, edges = _graph(r)
        if predecessor_id not in nodes or successor_id not in nodes:
            refuse(R4.OPC_EDGE_OUTSIDE_REVISION, field="successor_id")
        if (predecessor_id, successor_id) in edges:
            refuse(R4.INVALID, field="successor_id", detail="the edge exists")
        if would_close_cycle(nodes, edges, (predecessor_id, successor_id)):
            refuse(R4.OPC_DEPENDENCY_CYCLE, field="successor_id")
        try:
            with transaction.atomic():
                d = OpcDependency.objects.create(
                    opc_revision=r,
                    predecessor_id=predecessor_id,
                    successor_id=successor_id,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
        except IntegrityError as exc:  # a concurrent edge committed first (0040 trigger)
            if "ck_engineering_opc_dependency_acyclic" in str(exc):
                refuse(R4.OPC_DEPENDENCY_CYCLE, field="successor_id")
            raise
        bump(OpcRevision, r.pk, caller)
        _changed(uow, r, "DEPENDENCY_ADDED", d.pk)
    return d


def remove_dependency(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    dependency_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> OpcRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(opc_revision_id, expected_version)
        deleted, _ = OpcDependency.objects.filter(pk=dependency_id, opc_revision=r).delete()
        if not deleted:
            raise NotFound()
        bump(OpcRevision, r.pk, caller)
        _changed(uow, r, "DEPENDENCY_REMOVED", dependency_id)
    return r


def add_resource_requirement(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    expected_version: int,
    operation_id: uuid.UUID,
    resource_class_id: uuid.UUID,
    quantity: int = 1,
    concurrent: bool = False,
    die_revision_id: uuid.UUID | None = None,
    jig_revision_id: uuid.UUID | None = None,
    cliche_revision_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
) -> OpcResourceRequirement:
    """A resource class the operation needs (several per operation allowed); optionally one APPROVED tool."""
    authorize(caller, MANAGE)
    if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 999:
        refuse(R4.INVALID, field="quantity")
    tools = {
        "die_revision_id": die_revision_id,
        "jig_revision_id": jig_revision_id,
        "cliche_revision_id": cliche_revision_id,
    }
    if sum(v is not None for v in tools.values()) > 1:
        refuse(R4.INVALID, field="die_revision_id", detail="one tool revision per requirement")
    for name, model in (
        ("die_revision_id", DieRevision),
        ("jig_revision_id", JigRevision),
        ("cliche_revision_id", ClicheRevision),
    ):
        tool_id = tools[name]
        if (
            tool_id is not None
            and not model.objects.filter(pk=tool_id, status=RevisionStatus.APPROVED).exists()
        ):
            refuse(R4.INVALID, field=name, detail="a tool requirement names an APPROVED revision")
    if not ResourceClass.objects.filter(pk=resource_class_id, status=CatalogueStatus.ACTIVE).exists():
        refuse(R4.INVALID, field="resource_class_id")
    with unit_of_work(caller.context(request_id)) as uow:
        r = _draft(opc_revision_id, expected_version)
        if not OpcOperation.objects.filter(pk=operation_id, opc_revision=r).exists():
            refuse(R4.OPC_EDGE_OUTSIDE_REVISION, field="operation_id")
        if OpcResourceRequirement.objects.filter(
            operation_id=operation_id, resource_class_id=resource_class_id, **tools
        ).exists():
            refuse(R4.INVALID, field="resource_class_id", detail="the requirement exists")
        q = OpcResourceRequirement.objects.create(
            opc_revision=r,
            operation_id=operation_id,
            resource_class_id=resource_class_id,
            quantity=quantity,
            concurrent=bool(concurrent),
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
            **tools,
        )
        bump(OpcRevision, r.pk, caller)
        _changed(uow, r, "RESOURCE_ADDED", q.pk)
    return q


# ------------------------------------------------------------------------------------------- validation
def opc_problems(r: OpcRevision) -> list[tuple[str, R4]]:
    problems: list[tuple[str, R4]] = []
    nodes, edges = _graph(r)
    if not nodes:
        problems.append(("", R4.OPC_EMPTY))
    cycle = find_cycle(nodes, edges)
    if cycle is not None:
        problems.append((str(cycle[0]), R4.OPC_DEPENDENCY_CYCLE))
    for op in OpcOperation.objects.filter(opc_revision=r, op_kind=OperationKind.WAIT):
        if op.min_persons or op.max_persons:
            problems.append((str(op.pk), R4.WAIT_HAS_PERSONS))
    return problems


def validate_opc_graph(caller: Caller, opc_revision_id: uuid.UUID) -> dict[str, Any]:
    """Side-effect free: the problem list, the cycle (if any) and the parallel levels (if acyclic)."""
    authorize(caller, READ)
    r = OpcRevision.objects.filter(pk=opc_revision_id).first()
    if r is None:
        raise NotFound()
    nodes, edges = _graph(r)
    cycle = find_cycle(nodes, edges)
    return {
        "problems": [{"ref_id": ref, "code": code.value} for ref, code in opc_problems(r)],
        "cycle": [str(n) for n in cycle] if cycle else [],
        "levels": [] if cycle else [[str(n) for n in lvl] for lvl in topological_levels(nodes, edges)],
    }


def _refuse_problems(problems: list[tuple[str, R4]]) -> None:
    from .bom import problem_errors

    if problems:
        ref, first = problems[0]
        refuse(first, field=ref, detail=f"{len(problems)} problem(s)", extra=problem_errors(problems[1:]))


def submit_opc_revision(
    caller: Caller, opc_revision_id: uuid.UUID, *, expected_version: int, request_id: uuid.UUID | None = None
) -> OpcRevision:
    authorize(caller, MANAGE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(OpcRevision, opc_revision_id)
        check_version(r, expected_version)
        edge4(OPC_REVISION, r.status, RevisionStatus.SUBMITTED)
        _refuse_problems(opc_problems(r))
        OpcRevision.objects.filter(pk=r.pk).update(
            status=RevisionStatus.SUBMITTED,
            submitted_by_id=caller.user_id,
            submitted_at=Now(),
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        _write(uow, "submit", "submitted", r, before={"status": RevisionStatus.DRAFT})
    return r


def decide_opc_revision(
    caller: Caller,
    opc_revision_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    shoe_route_confirmed: bool = False,
    request_id: uuid.UUID | None = None,
) -> OpcRevision:
    """DEC-010 (a) APPROVED: approve (graph valid again; a shoe route needs the explicit confirmation;
    supersedes the previous approved revision) or reject (reason). Approver != maker."""
    decision = authorize(caller, APPROVE)
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = RevisionStatus.APPROVED if approve else RevisionStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(OpcRevision, opc_revision_id)
        check_version(r, expected_version)
        not_same(caller, r.created_by_id, R4.APPROVER_IS_MAKER, field="opc_revision")
        edge4(OPC_REVISION, r.status, target)
        shoe = r.output_uom_id == SHOE_UNIT
        if approve:
            _refuse_problems(opc_problems(r))
            if shoe and shoe_route_confirmed is not True:
                refuse(
                    R4.SHOE_ROUTE_NOT_CONFIRMED,
                    field="shoe_route_confirmed",
                    detail="DEC-010 (a): shoe route",
                )
            for old in OpcRevision.objects.select_for_update().filter(
                style_revision_id=r.style_revision_id, status=RevisionStatus.APPROVED
            ):
                OpcRevision.objects.filter(pk=old.pk).update(
                    status=RevisionStatus.SUPERSEDED, updated_by_id=caller.user_id
                )
                old.refresh_from_db()
                _write(
                    uow,
                    "supersede",
                    "superseded",
                    old,
                    before={"status": RevisionStatus.APPROVED},
                    scope={"by": str(r.pk)},
                )
        OpcRevision.objects.filter(pk=r.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            decision_reason=note,
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        scope = {**via_role(decision), "decision": "DEC-010"}
        if approve and shoe:
            scope["shoe_route_confirmed"] = "true"
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            r,
            before={"status": RevisionStatus.SUBMITTED},
            reason=note,
            scope=scope,
        )
    return r

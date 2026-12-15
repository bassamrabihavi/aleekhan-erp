"""Die-code rule revisions and die-code issue (PHASE_03 / 03.3; DEC-007 C, DEC-008 B, ID-01, DIE-01..03).

Rule revision (``engineering_die_code_rule_revision``)::

    create         -> DRAFT     engineering.die_code.issue; prefix + seq scope + product type -> T table
    (server
                                data, never in Git)
    golden         DRAFT        03.6 (REV-0334): the engine replays the code register of an APPLIED
                                ``legacy_die_tracker_xlsx`` import batch (server-side reader, source row
                                order, formula flag) under the revision and stores the batch, its hash and the
                                counts (formula rows / formula-built codes / reproduced / skipped); the batch
                                hash must equal ``source_workbook_sha256``. No caller ever passes rows.
    activate       DRAFT -> ACTIVE   activator != creator; golden from the server reader of the rule's
                                workbook hash and complete (every formula-built code reproduced, none
                                skipped; DB CHECK too); the previous ACTIVE revision is RETIRED in the same
                                transaction
    retire         DRAFT|ACTIVE -> RETIRED

Die code (``engineering_die_code``)::

    issue    -> RESERVED     engineering.die_code.issue (ENGA only; fresh MFA, BA): only by this explicit
    action
                             (the parser / triage never issue, ENG-02); idempotent on ``idempotency_key``;
                             the same
                             (product, material, die name) gives exactly one code (reuse key, unique in the
                             DB);
                             serialised per product (transaction advisory lock) + the global chain lock
    confirm  RESERVED -> CONFIRMED   after the item exists in Rahkaran; confirmer != issuer (SoD on the
    permission)
    cancel   RESERVED -> CANCELLED   reason; the code is never re-used (it stays in the registry)

Without an ACTIVE revision every issue is ``RULE_NOT_APPROVED`` (DEC-008 activation pending the golden run).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any, Final

from django.db import connection
from django.db.models import Case, Q, When
from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.dbrules import db_rules
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.product_identity.models import Product, ProductClass

from . import diecode, machines
from .common import authorize, check_version, edge, lock, not_maker, reason_text, record, uuid_of, via_role
from .dxf_parse import normalise_name
from .mirror import advance_candidates
from .models import (
    DIE_CODE_NAMESPACE,
    CandidateStatus,
    Die,
    DieCode,
    DieCodeRuleRevision,
    DieCodeRuleStatus,
    DieCodeStatus,
    DieCodeTypeSegment,
    DieStatus,
)
from .refusals import Reason, refuse

ISSUE: Final = "engineering.die_code.issue"
READ: Final = "engineering.die.read"
RULE: Final = "engineering.die_code_rule"
CODE: Final = "engineering.die_code"
_SHA_LEN: Final = 64


def _rule_payload(r: DieCodeRuleRevision) -> dict[str, Any]:
    return {"id": str(r.pk), "revision_no": r.revision_no, "status": r.status}


def _rule_write(uow: UnitOfWork, verb: str, event: str, r: DieCodeRuleRevision, **kw: Any) -> None:
    record(
        uow,
        action=f"{RULE}.{verb}",
        resource_type=RULE,
        obj=r,
        event=f"{RULE}.{event}",
        payload=_rule_payload(r),
        after={
            "status": r.status,
            "golden_total": r.golden_total,
            "golden_matched": r.golden_matched,
        },
        **kw,
    )


def _code_payload(c: DieCode) -> dict[str, Any]:
    return {
        "id": str(c.pk),
        "code": c.code,
        "die_id": str(c.die_id) if c.die_id else None,
        "status": c.status,
    }


def _code_write(uow: UnitOfWork, verb: str, event: str, c: DieCode, **kw: Any) -> None:
    record(
        uow,
        action=f"{CODE}.{verb}",
        resource_type=CODE,
        obj=c,
        event=f"{CODE}.{event}",
        payload=_code_payload(c),
        after={"status": c.status, "code": c.code},
        **kw,
    )


# --------------------------------------------------------------------------------------------- rule
def create_rule_revision(
    caller: Caller,
    *,
    prefix_segment: str,
    seq_scope: str,
    type_segments: Mapping[Any, str],
    source_workbook_sha256: str,
    request_id: uuid.UUID | None = None,
) -> DieCodeRuleRevision:
    """A DRAFT rule revision with its product type -> T table. Values are server data (never in Git)."""
    authorize(caller, ISSUE)
    spec = diecode.rule_spec(seq_scope)
    if not isinstance(prefix_segment, str) or not diecode._D4.fullmatch(prefix_segment):
        refuse(Reason.SEGMENT_FORMAT, field="prefix_segment")
    sha = (source_workbook_sha256 or "").strip().lower()
    if len(sha) != _SHA_LEN or any(ch not in "0123456789abcdef" for ch in sha):
        refuse(Reason.INVALID, field="source_workbook_sha256")
    if not type_segments:
        refuse(Reason.REQUIRED, field="type_segments")
    mapping: dict[uuid.UUID, str] = {}
    for raw_type, seg in type_segments.items():
        type_id = uuid_of(raw_type, field="type_segments")
        if not isinstance(seg, str) or not diecode._D2.fullmatch(seg):
            refuse(Reason.SEGMENT_FORMAT, field="type_segments")
        mapping[type_id] = seg
    known = set(
        ProductClass.objects.filter(pk__in=list(mapping), level_key="product_type").values_list(
            "pk", flat=True
        )
    )
    if known != set(mapping):
        raise NotFound()
    with unit_of_work(caller.context(request_id)) as uow:
        last = (
            DieCodeRuleRevision.objects.select_for_update()
            .filter(code_namespace=DIE_CODE_NAMESPACE)
            .order_by("-revision_no")
            .first()
        )
        with db_rules():
            r = DieCodeRuleRevision.objects.create(
                revision_no=(last.revision_no + 1) if last else 1,
                prefix_segment=prefix_segment,
                rule_spec=spec,
                source_workbook_sha256=sha,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
            for type_id, seg in sorted(mapping.items(), key=lambda kv: str(kv[0])):
                DieCodeTypeSegment.objects.create(
                    rule_revision=r,
                    product_type_id=type_id,
                    type_segment=seg,
                    created_by_id=caller.user_id,
                    updated_by_id=caller.user_id,
                )
        r.refresh_from_db()
        _rule_write(uow, "create", "created", r, scope={"type_segments": len(mapping)})
    return r


def record_golden_run(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    batch_id: uuid.UUID,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> tuple[DieCodeRuleRevision, diecode.GoldenReplay]:
    """Replay the code register of an APPLIED tracker import batch under the DRAFT revision (counts only).

    03.6 (REV-0334): the rows come ONLY from the server-side tracker reader (``tracker_import``): the
    entries of the given ``legacy_die_tracker_xlsx`` batch in source row order with their formula flag. No
    caller passes rows. The batch hash must equal the revision's ``source_workbook_sha256``
    (``GOLDEN_SOURCE_MISMATCH``); the batch and its hash are stored with the formula-row counts. T comes
    from this revision's type table."""
    from . import tracker_import

    authorize(caller, ISSUE)
    bid = uuid_of(batch_id, field="import_batch_id")
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(DieCodeRuleRevision, rule_id)
        check_version(r, expected_version)
        if r.status != DieCodeRuleStatus.DRAFT:
            refuse(
                Reason.STATE_NOT_ALLOWED, field="status", detail="the golden run is recorded on a DRAFT rule"
            )
        batch = tracker_import.applied_tracker_batch(bid)
        if batch is None:
            refuse(Reason.GOLDEN_BATCH_NOT_APPLIED, field="import_batch_id")
        if batch.file_sha256 != r.source_workbook_sha256:
            refuse(
                Reason.GOLDEN_SOURCE_MISMATCH,
                field="import_batch_id",
                detail="the tracker batch is not the workbook this rule revision names",
            )
        scope = diecode.spec_scope(r.rule_spec)
        rows, mapping = tracker_import.register_rows(batch, r)
        result = diecode.replay(rows, scope)
        DieCodeRuleRevision.objects.filter(pk=r.pk).update(
            golden_total=result.formula_codes,
            golden_matched=result.formula_matched,  # a skipped (uncheckable) code is never counted as matched
            golden_skipped=len(result.skipped_indexes),
            golden_formula_rows=result.formula_rows,
            golden_invalid_code_rows=len(result.invalid_code_indexes),
            golden_batch=batch,
            golden_source_sha256=batch.file_sha256,
            golden_checked_at=Now(),
            updated_by_id=caller.user_id,
        )
        r.refresh_from_db()
        _rule_write(
            uow,
            "golden",
            "golden_recorded",
            r,
            scope={**result.summary(), **dict(mapping), "batch_id": str(batch.id), "reader": "server"},
        )
    return r, result


def activate_rule_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> DieCodeRuleRevision:
    decision = authorize(caller, ISSUE)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(DieCodeRuleRevision, rule_id)
        check_version(r, expected_version)
        not_maker(caller, r.created_by_id, Reason.ACTIVATOR_IS_MAKER, field="rule_revision")
        edge(machines.DIE_RULE, r.status, DieCodeRuleStatus.ACTIVE)
        diecode.spec_scope(r.rule_spec)
        if r.golden_batch_id is None or r.golden_source_sha256 != r.source_workbook_sha256:
            refuse(
                Reason.GOLDEN_SOURCE_MISMATCH,
                field="rule_revision",
                detail="no server-side golden run of this rule's tracker workbook",
            )
        if (
            r.golden_checked_at is None
            or r.golden_total <= 0
            or r.golden_matched != r.golden_total
            or r.golden_skipped != 0
        ):
            refuse(Reason.GOLDEN_RUN_INCOMPLETE, field="rule_revision")
        if not DieCodeTypeSegment.objects.filter(rule_revision=r).exists():
            refuse(Reason.RULE_HAS_NO_TYPE_SEGMENT, field="rule_revision")
        for old in DieCodeRuleRevision.objects.select_for_update().filter(
            code_namespace=r.code_namespace, status=DieCodeRuleStatus.ACTIVE
        ):
            DieCodeRuleRevision.objects.filter(pk=old.pk).update(
                status=DieCodeRuleStatus.RETIRED, retired_at=Now(), updated_by_id=caller.user_id
            )
            old.refresh_from_db()
            _rule_write(uow, "retire", "retired", old, before={"status": DieCodeRuleStatus.ACTIVE})
        with db_rules():
            DieCodeRuleRevision.objects.filter(pk=r.pk).update(
                status=DieCodeRuleStatus.ACTIVE,
                activated_by_id=caller.user_id,
                activated_at=Now(),
                updated_by_id=caller.user_id,
            )
        r.refresh_from_db()
        _rule_write(uow, "activate", "activated", r, before={"status": "DRAFT"}, scope=via_role(decision))
    return r


def retire_rule_revision(
    caller: Caller,
    rule_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DieCodeRuleRevision:
    authorize(caller, ISSUE)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        r = lock(DieCodeRuleRevision, rule_id)
        check_version(r, expected_version)
        before = r.status
        edge(machines.DIE_RULE, r.status, DieCodeRuleStatus.RETIRED)
        DieCodeRuleRevision.objects.filter(pk=r.pk).update(
            status=DieCodeRuleStatus.RETIRED, retired_at=Now(), updated_by_id=caller.user_id
        )
        r.refresh_from_db()
        _rule_write(uow, "retire", "retired", r, before={"status": before}, reason=text)
    return r


# ---------------------------------------------------------------------------------------------- issue
def _product_lock(product_no: str) -> None:
    """Serialise every issue for one product NUMBER - the sequence scope of the live rule spans every product
    type with that number (transaction-scoped advisory lock; released at commit)."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"die_code:{product_no}"])


def _used(product_no: str, rule: DieCodeRuleRevision) -> list[tuple[str, str, str, int | None, bool]]:
    """(product number, material, name key, seq, legacy) of the register rows of this product NUMBER (any
    prefix, any T), in register order (REV-0332, REV-0336):

    1. the code register of the tracker batch the ACTIVE rule was golden-tested on, in SOURCE ROW ORDER, each
       row formula-built (first occurrence per (product, material, name)) or static (per (product, name)) as
       the importer stored it - exactly the rows the golden run replayed;
    2. other legacy / imported registry codes (not from the tracker source) as static rows, in insert order;
    3. engine-issued codes (SYS, formula rows), in issue order. Cancelled codes stay in the register.

    A legacy code without a name key counts as its own name."""
    from .tracker_import import SOURCE_CODE as TRACKER_SOURCE
    from .tracker_import import register_used

    out: list[tuple[str, str, str, int | None, bool]] = []
    if rule.golden_batch_id is not None:
        out.extend(register_used(rule.golden_batch_id, product_no))
    rows = (
        DieCode.objects.filter(code_namespace=DIE_CODE_NAMESPACE)
        .filter(
            Q(product_segment=product_no)
            | Q(product_segment__isnull=True, code__regex=rf"^.{{6}}{product_no}")
        )
        .exclude(import_batch__source__code=TRACKER_SOURCE)
        .annotate(sys_last=Case(When(provenance_kind="SYS", then=1), default=0))
        .order_by("sys_last", "created_at", "id")
        .values_list("code", "name_key", "material", "provenance_kind")
    )
    for code, key, mat, provenance in rows:
        seg = code[10:12]
        row_material = mat or diecode.SEGMENT_MATERIAL.get(seg, f"SEG{seg}")
        seq = int(code[12:14]) if diecode.is_valid_die_code(code) else None
        out.append((product_no, row_material, key or f"#legacy:{code}", seq, provenance != "SYS"))
    return out


def _active_rule_and_segment(product: Product) -> tuple[DieCodeRuleRevision, str]:
    """The ACTIVE die-code rule revision and the product type's T segment in it (else RULE_NOT_APPROVED)."""
    rule = (
        DieCodeRuleRevision.objects.filter(code_namespace=DIE_CODE_NAMESPACE, status=DieCodeRuleStatus.ACTIVE)
        .order_by("-revision_no")
        .first()
    )
    if rule is None:
        refuse(Reason.NO_ACTIVE_DIE_CODE_RULE, field="die_id", detail="no ACTIVE die-code rule (DEC-008)")
    seg = (
        DieCodeTypeSegment.objects.filter(rule_revision=rule, product_type_id=product.product_type_id)
        .values_list("type_segment", flat=True)
        .first()
    )
    if seg is None:
        refuse(Reason.TYPE_SEGMENT_NOT_MAPPED, field="die_id")
    return rule, seg


def issue_die_code(
    caller: Caller,
    die_id: uuid.UUID,
    *,
    idempotency_key: uuid.UUID,
    request_id: uuid.UUID | None = None,
) -> tuple[DieCode, bool]:
    """Reserve the DEC-008 code of a die. Returns ``(code, replayed)``: the same idempotency key returns the
    same
    code (``replayed=True``) and writes nothing."""
    decision = authorize(caller, ISSUE)
    key = uuid_of(idempotency_key, field="idempotency_key")
    existing = DieCode.objects.filter(issue_idempotency_key=key).first()
    if existing is not None:
        if existing.die_id != die_id:
            refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return existing, True
    out: list[tuple[DieCode, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        d = Die.objects.filter(pk=die_id).only("product_id").first()
        if d is None:
            raise NotFound()
        if d.product_id is not None:
            _product_lock(Product.objects.values_list("product_no", flat=True).get(pk=d.product_id))
        again = DieCode.objects.filter(issue_idempotency_key=key).first()
        if again is not None:  # a parallel request with the same key committed meanwhile
            if again.die_id != die_id:
                refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            out.append((again, True))
            raise NothingToDo()
        die = lock(Die, die_id)
        if die.status in (DieStatus.RETIRED, DieStatus.DISPUTED):
            refuse(Reason.DIE_NOT_USABLE, field="die_id")
        if die.product_id is None:
            refuse(Reason.DIE_PRODUCT_REQUIRED, field="die_id")
        if not die.material:
            refuse(Reason.DIE_MATERIAL_REQUIRED, field="die_id")
        if DieCode.objects.filter(
            die=die, status__in=[DieCodeStatus.RESERVED, DieCodeStatus.CONFIRMED]
        ).exists():
            refuse(Reason.DIE_CODE_ALREADY_ISSUED, field="die_id")
        product = Product.objects.get(pk=die.product_id)
        rule, seg = _active_rule_and_segment(product)
        scope = diecode.spec_scope(rule.rule_spec)
        name = diecode.name_key(die.die_name)
        reuse = DieCode.objects.filter(
            product=product,
            material=die.material,
            name_key=name,
            status__in=[DieCodeStatus.RESERVED, DieCodeStatus.CONFIRMED],
        ).first()
        if reuse is not None:
            # the reuse key already has its code: it belongs to another die (one code per key, DEC-008)
            refuse(
                Reason.DIE_CODE_OF_OTHER_DIE,
                field="die_id",
                detail=f"the reuse key already has code {reuse.code}",
            )
        state = diecode.state_from(scope, _used(product.product_no, rule))
        seq, reused = state.propose(product.product_no, die.material, name)
        if reused or seq is None:
            # the (product number, material, name) key is already in the register (cancelled, or under another
            # product type): the live formula would repeat that code - never a duplicate, never automatic
            refuse(
                Reason.DIE_CODE_IN_REGISTRY,
                field="die_id",
                detail="the (product number, material, die name) key already has a code in the register",
            )
        parts = diecode.build_parts(rule.prefix_segment, seg, product.product_no, die.material, seq)
        if DieCode.objects.filter(code_namespace=DIE_CODE_NAMESPACE, code=parts.code).exists():
            refuse(
                Reason.DIE_CODE_IN_REGISTRY,
                field="die_id",
                detail=f"the proposed code {parts.code} is already in the registry (never a duplicate)",
            )
        with db_rules():
            c = DieCode.objects.create(
                code=parts.code,
                die=die,
                rule_revision=rule,
                product=product,
                material=die.material,
                name_key=name,
                prefix_segment=parts.prefix,
                type_segment=parts.type_segment,
                product_segment=parts.product_segment,
                material_segment=parts.material_segment,
                seq_segment=parts.seq_segment,
                status=DieCodeStatus.RESERVED,
                issue_idempotency_key=key,
                issued_by_id=caller.user_id,
                issued_at=Now(),
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        c.refresh_from_db()
        _code_write(
            uow,
            "issue",
            "reserved",
            c,
            scope={**via_role(decision), "rule_revision_no": rule.revision_no, "seq_scope": scope},
        )
        advance_candidates(uow, die.pk, CandidateStatus.CODE_PENDING, user_id=caller.user_id)
        out.append((c, False))
    return out[0]


def reissue_die_code(
    caller: Caller,
    cancelled_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    idempotency_key: uuid.UUID,
    request_id: uuid.UUID | None = None,
) -> tuple[DieCode, bool]:
    """DEC-008 amendment 2026-12-08 (REV-0335): give a die whose RESERVED code was cancelled its code again.

    Only this explicit action does it (never :func:`issue_die_code`, never automatic), by a holder of
    ``engineering.die_code.issue`` (engineering_approver, MFA + BA) with a mandatory reason. The cancelled
    row stays terminal; the re-issue is a new RESERVED row with the SAME code, which the live formula must
    still give for the die's (product number, material, die name) key (same sequence), linked by
    ``reissue_of``. The confirmer of the new row must differ from its issuer (SoD, :func:`confirm_die_code`).
    Returns ``(code, replayed)`` like :func:`issue_die_code` (the idempotency key is the issue key)."""
    decision = authorize(caller, ISSUE)
    text = reason_text(reason)
    key = uuid_of(idempotency_key, field="idempotency_key")
    existing = DieCode.objects.filter(issue_idempotency_key=key).first()
    if existing is not None:
        if existing.reissue_of_id != cancelled_id:
            refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
        return existing, True
    out: list[tuple[DieCode, bool]] = []
    with unit_of_work_or_nothing(caller.context(request_id)) as uow:
        head = DieCode.objects.filter(pk=cancelled_id).only("product_id").first()
        if head is None:
            raise NotFound()
        if head.product_id is not None:
            _product_lock(Product.objects.values_list("product_no", flat=True).get(pk=head.product_id))
        again = DieCode.objects.filter(issue_idempotency_key=key).first()
        if again is not None:  # a parallel request with the same key committed meanwhile
            if again.reissue_of_id != cancelled_id:
                refuse(Reason.IDEMPOTENCY_PAYLOAD_MISMATCH, field="idempotency_key")
            out.append((again, True))
            raise NothingToDo()
        old = lock(DieCode, cancelled_id)
        check_version(old, expected_version)
        if old.status != DieCodeStatus.CANCELLED or old.provenance_kind != "SYS" or old.die_id is None:
            refuse(Reason.DIE_CODE_NOT_CANCELLED, field="die_code_id")
        if DieCode.objects.filter(reissue_of=old).exists():
            refuse(Reason.DIE_CODE_ALREADY_REISSUED, field="die_code_id")
        die = lock(Die, old.die_id)
        if die.status in (DieStatus.RETIRED, DieStatus.DISPUTED):
            refuse(Reason.DIE_NOT_USABLE, field="die_id")
        if DieCode.objects.filter(
            die=die, status__in=[DieCodeStatus.RESERVED, DieCodeStatus.CONFIRMED]
        ).exists():
            refuse(Reason.DIE_CODE_ALREADY_ISSUED, field="die_id")
        name = diecode.name_key(die.die_name)
        if die.product_id != old.product_id or die.material != old.material or name != old.name_key:
            refuse(
                Reason.REISSUE_CODE_CHANGED,
                field="die_id",
                detail="the die's (product, material, die name) changed since the cancellation",
            )
        material = old.material
        if old.product_id is None or material is None:  # a SYS code always has both (CHECK)
            refuse(Reason.DIE_CODE_NOT_CANCELLED, field="die_code_id")
        product = Product.objects.get(pk=old.product_id)
        if DieCode.objects.filter(
            product=product,
            material=material,
            name_key=name,
            status__in=[DieCodeStatus.RESERVED, DieCodeStatus.CONFIRMED],
        ).exists():
            refuse(Reason.DIE_CODE_OF_OTHER_DIE, field="die_id")
        rule, seg = _active_rule_and_segment(product)
        scope = diecode.spec_scope(rule.rule_spec)
        state = diecode.state_from(scope, _used(product.product_no, rule))
        seq, reused = state.propose(product.product_no, material, name)
        if not reused or seq is None:
            refuse(Reason.REISSUE_CODE_CHANGED, field="die_code_id")
        parts = diecode.build_parts(rule.prefix_segment, seg, product.product_no, material, seq)
        if parts.code != old.code:
            refuse(
                Reason.REISSUE_CODE_CHANGED,
                field="die_code_id",
                detail=f"the live formula now gives {parts.code}, not the cancelled code {old.code}",
            )
        if (
            DieCode.objects.filter(code_namespace=DIE_CODE_NAMESPACE, code=parts.code)
            .exclude(status=DieCodeStatus.CANCELLED)
            .exists()
        ):
            refuse(Reason.DIE_CODE_IN_REGISTRY, field="die_code_id")
        with db_rules():
            c = DieCode.objects.create(
                code=parts.code,
                die=die,
                rule_revision=rule,
                product=product,
                material=material,
                name_key=name,
                prefix_segment=parts.prefix,
                type_segment=parts.type_segment,
                product_segment=parts.product_segment,
                material_segment=parts.material_segment,
                seq_segment=parts.seq_segment,
                status=DieCodeStatus.RESERVED,
                issue_idempotency_key=key,
                issued_by_id=caller.user_id,
                issued_at=Now(),
                reissue_of=old,
                reissue_reason=text,
                created_by_id=caller.user_id,
                updated_by_id=caller.user_id,
            )
        c.refresh_from_db()
        _code_write(
            uow,
            "reissue",
            "reissued",
            c,
            before={"status": DieCodeStatus.CANCELLED, "die_code_id": str(old.pk), "code": old.code},
            reason=text,
            scope={
                **via_role(decision),
                "rule_revision_no": rule.revision_no,
                "seq_scope": scope,
                "reissue_of": str(old.pk),
                "decided_by": "DEC-008 amendment 2026-12-08 (REV-0335)",
            },
        )
        advance_candidates(uow, die.pk, CandidateStatus.CODE_PENDING, user_id=caller.user_id)
        out.append((c, False))
    return out[0]


def confirm_die_code(
    caller: Caller,
    code_id: uuid.UUID,
    *,
    expected_version: int,
    request_id: uuid.UUID | None = None,
) -> DieCode:
    """RESERVED -> CONFIRMED once the item exists in Rahkaran (read-only; checked by a person). Confirmer !=
    issuer (SoD flag of ``engineering.die_code.issue``)."""
    decision = authorize(caller, ISSUE)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCode, code_id)
        check_version(c, expected_version)
        not_maker(caller, c.issued_by_id, Reason.CONFIRMER_IS_ISSUER, field="code")
        edge(machines.DIE_CODE, c.status, DieCodeStatus.CONFIRMED)
        DieCode.objects.filter(pk=c.pk).update(
            status=DieCodeStatus.CONFIRMED,
            confirmed_by_id=caller.user_id,
            confirmed_at=Now(),
            updated_by_id=caller.user_id,
        )
        c.refresh_from_db()
        _code_write(uow, "confirm", "confirmed", c, before={"status": "RESERVED"}, scope=via_role(decision))
        if c.die_id is not None:
            advance_candidates(uow, c.die_id, CandidateStatus.ERP_MATCHED, user_id=caller.user_id)
    return c


def cancel_die_code(
    caller: Caller,
    code_id: uuid.UUID,
    *,
    expected_version: int,
    reason: str,
    request_id: uuid.UUID | None = None,
) -> DieCode:
    authorize(caller, ISSUE)
    text = reason_text(reason)
    with unit_of_work(caller.context(request_id)) as uow:
        c = lock(DieCode, code_id)
        check_version(c, expected_version)
        edge(machines.DIE_CODE, c.status, DieCodeStatus.CANCELLED)
        DieCode.objects.filter(pk=c.pk).update(
            status=DieCodeStatus.CANCELLED, cancel_reason=text, updated_by_id=caller.user_id
        )
        c.refresh_from_db()
        _code_write(uow, "cancel", "cancelled", c, before={"status": "RESERVED"}, reason=text)
    return c


# ------------------------------------------------------------------------------- REV-0339 near duplicates
NEAR_DUPLICATE_DIE_NAME: Final = "NEAR_DUPLICATE_DIE_NAME"


def near_duplicate_codes(die_id: uuid.UUID) -> list[DieCode]:
    """REV-0339: register codes of the same product NUMBER (sequence scope of the live rule) whose name key
    differs from this die's Excel key (:func:`diecode.excel_name_key`) but is equal after the display folding
    of :func:`normalise_name` (Arabic / Persian ي ی and ك ک, ZWNJ, repeated / outer spaces, case).

    A non-blocking hint for the person reserving a code: a typing slip in a die name gives a second code for
    the same physical die (the live formula treats it as a new name). It is read AFTER the reservation and
    never changes the proposed sequence or refuses anything (DEC-008: the formula decides). Codes of the die
    itself are not listed, nor CANCELLED codes (REV-0343: the warning asks to cancel a live duplicate)."""
    d = Die.objects.filter(pk=die_id).only("die_name", "product_id").first()
    if d is None or d.product_id is None:
        return []
    product_no = Product.objects.values_list("product_no", flat=True).get(pk=d.product_id)
    key = diecode.excel_name_key(d.die_name)
    folded = normalise_name(d.die_name)
    rows = (
        DieCode.objects.filter(code_namespace=DIE_CODE_NAMESPACE, name_key__isnull=False)
        .exclude(status=DieCodeStatus.CANCELLED)  # REV-0343: a cancelled code is no near-duplicate to cancel
        .filter(Q(product_segment=product_no) | Q(product__product_no=product_no))
        .exclude(die_id=die_id)
        .order_by("created_at", "id")
    )
    return [c for c in rows if c.name_key and c.name_key != key and normalise_name(c.name_key) == folded]

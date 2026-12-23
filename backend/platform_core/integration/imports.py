"""Import batches + staging (PHASE_00 / 00.6). Platform mechanics only: nothing is applied to business data.

Batch state machine (``IMPORT_BATCH_MACHINE``, docs/integration/README.md section 2)::

    RECEIVED -> STAGED -> VALIDATED -> APPLIED -> COMPENSATED
    RECEIVED | STAGED | VALIDATED -> REJECTED
    VALIDATED -> SUPERSEDED

``VALIDATED -> APPLIED``, ``VALIDATED -> SUPERSEDED`` and ``APPLIED -> COMPENSATED`` are business decisions
per source: the service always calls ``require_approved_rule(source.policy_decision_id)`` first, so in
PHASE_00 they raise 409 ``RULE_NOT_APPROVED`` (e.g. DEC-016 for Rahkaran snapshot validity / re-import
policy). PHASE_02 / 02.6: a source listed in :data:`SOURCE_APPLY_POLICIES` (in code, reviewed commits only;
today only ``planning_catalogue_xlsm``, DEC-005) may be applied by its owning module's applier in one
transaction (:func:`apply_batch`, :func:`apply_batch_with_retry`); supersede / compensate stay gated.

* :func:`receive_file` - provenance only (source, SHA-256, size, basename, actor, request). The bytes are
  hashed while streaming and then discarded: raw content is never stored in the DB or the repository (object
  storage wiring is a later phase). Same source + same SHA-256 => the SAME batch (idempotent, race safe via
  ``uq_import_batch_source_sha256``): ``created=False`` and an audit row ``...batch.receive_duplicate``; no
  second batch, no second event, freshness not refreshed (framework for WH-01 "single accounted snapshot").
* :func:`stage_rows` - RECEIVED -> STAGED: stores rows (sheet, row number, JSON payload, payload SHA-256).
  Rows with sensitive keys (password/salary/...) are refused before anything is stored (DEC-028).
* :func:`validate_batch` - STAGED -> VALIDATED: structural checks (``EMPTY_ROW``, ``DUPLICATE_PAYLOAD``) plus
  optional per-source validators (none is approved in PHASE_00). Updates source freshness monotonically:
  never backwards (REV-0601, :func:`supersedes_freshness`); age is measured from import time, a TECHNICAL
  DEFAULT until DEC-016 decides whether the snapshot date (``source_as_of``) is the basis.
* :func:`reject_batch` - by an identified user with a reason.

Every transition = one unit of work (state + audit + outbox event).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Any, BinaryIO, Final, NoReturn

from django.db import IntegrityError, OperationalError, transaction
from django.db.models.functions import Now

from platform_core.engine.context import RequestContext, db_now
from platform_core.engine.errors import (
    EngineContractError,
    FieldError,
    NotFound,
    PayloadTooLarge,
    StateTransitionNotAllowed,
    ValidationFailed,
    VersionConflict,
)
from platform_core.engine.outbox import backoff_delay
from platform_core.engine.redaction import sensitive_paths
from platform_core.engine.rules import require_approved_rule
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work, unit_of_work_or_nothing
from platform_core.models import ActorType, AuditOutcome

from .models import BatchStatus, ImportBatch, IntegrationSource, RowStatus, StagingRow
from .sources import get_source, require_enabled

B = BatchStatus
IMPORT_BATCH_MACHINE: Final = StateMachine(
    name="platform.integration.import_batch",
    states=frozenset(B.values),
    transitions={
        B.RECEIVED: frozenset({B.STAGED, B.REJECTED}),
        B.STAGED: frozenset({B.VALIDATED, B.REJECTED}),
        B.VALIDATED: frozenset({B.APPLIED, B.REJECTED, B.SUPERSEDED}),
        B.APPLIED: frozenset({B.COMPENSATED}),
        B.REJECTED: frozenset(),
        B.SUPERSEDED: frozenset(),
        B.COMPENSATED: frozenset(),
    },
)
# Edges that need the source's owner decision (checked per source by the service, see module docstring).
SOURCE_POLICY_GATED: Final = frozenset(
    {(B.VALIDATED, B.APPLIED), (B.VALIDATED, B.SUPERSEDED), (B.APPLIED, B.COMPENSATED)}
)

# TECHNICAL DEFAULT limits (not business rules; ops to confirm in 00.7).
MAX_FILE_BYTES: Final = 50 * 1024 * 1024
MAX_ROWS_PER_BATCH: Final = 200_000
MAX_ROW_PAYLOAD_BYTES: Final = 16 * 1024
MAX_SHEET_NAME_LEN: Final = 100
MAX_REASON_LEN: Final = 500
BULK_CHUNK: Final = 1000
HASH_CHUNK: Final = 1024 * 1024
UNIQUE_BATCH: Final = "uq_import_batch_source_sha256"

ROW_ERROR_CODE_RE: Final = re.compile(r"[A-Z][A-Z0-9_]{2,63}")
ROW_EMPTY: Final = "EMPTY_ROW"
ROW_DUPLICATE_PAYLOAD: Final = "DUPLICATE_PAYLOAD"

# Bidi controls are removed from names (they can disguise an extension, e.g. "x‮gpj.exe"); ZWNJ (U+200C),
# which Persian file names use legitimately, is kept.
_BIDI_CONTROLS: Final = frozenset(
    chr(c) for c in [*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200E, 0x200F]
)

RowValidator = Callable[[Mapping[str, Any]], Sequence[str]]


# ---------------------------------------------------------------------------------------------- helpers
def safe_basename(name: str) -> str:
    """Basename only (no client directory), NFC, without control/bidi characters, at most 255 characters."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = unicodedata.normalize("NFC", base)
    base = "".join(ch for ch in base if unicodedata.category(ch) != "Cc" and ch not in _BIDI_CONTROLS)
    base = base.strip().strip(".").strip()
    return base[:255] or "unnamed"


def canonical_payload(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


@dataclass(frozen=True)
class FileDigest:
    sha256: str
    byte_size: int


def digest_content(content: bytes | BinaryIO, *, max_bytes: int = MAX_FILE_BYTES) -> FileDigest:
    """SHA-256 + size while streaming; refuses empty files and files above ``max_bytes`` (nothing is kept)."""
    h = hashlib.sha256()
    size = 0
    if isinstance(content, bytes | bytearray | memoryview):
        data = bytes(content)
        size = len(data)
        if size > max_bytes:
            raise PayloadTooLarge("file exceeds the import size limit")
        h.update(data)
    else:
        while True:
            chunk = content.read(HASH_CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise PayloadTooLarge("file exceeds the import size limit")
            h.update(chunk)
    if size == 0:
        raise ValidationFailed("empty file", errors=[FieldError(field="file", code="EMPTY_FILE")])
    return FileDigest(h.hexdigest(), size)


def _is_unique_violation(exc: IntegrityError, name: str) -> bool:
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None) == name


def _lock_batch(batch_id: Any, using: str, expected_version: int | None = None) -> ImportBatch:
    batch = (
        ImportBatch.objects.using(using)
        .select_for_update()
        .select_related("source")
        .filter(pk=batch_id)
        .first()
    )
    if batch is None:
        raise NotFound()
    if expected_version is not None and batch.row_version != expected_version:
        raise VersionConflict("row_version does not match the current version")
    return batch


def _event_payload(batch: ImportBatch, **extra: Any) -> dict[str, Any]:
    return {"batch_id": str(batch.id), "source_code": batch.source.code, **extra}


# ---------------------------------------------------------------------------------------------- receive
@dataclass(frozen=True)
class ReceiveResult:
    batch: ImportBatch
    created: bool


def receive_file(
    ctx: RequestContext,
    *,
    source_code: str,
    content: bytes | BinaryIO,
    original_name: str,
    source_as_of: datetime | None = None,
    max_bytes: int = MAX_FILE_BYTES,
    using: str = "default",
) -> ReceiveResult:
    if source_as_of is not None and source_as_of.tzinfo is None:
        raise ValidationFailed(errors=[FieldError(field="source_as_of", code="TIMEZONE_REQUIRED")])
    source = get_source(source_code, using=using)
    require_enabled(source)
    digest = digest_content(content, max_bytes=max_bytes)
    name = safe_basename(original_name)
    try:
        with unit_of_work(ctx, using=using) as uow:
            batch = ImportBatch(
                source=source,
                file_sha256=digest.sha256,
                byte_size=digest.byte_size,
                original_name=name,
                actor_type=ctx.actor.actor_type,
                actor_id=ctx.actor.actor_id,
                request_id=ctx.request_id,
                correlation_id=ctx.effective_correlation_id,
                source_as_of=source_as_of,
            )
            batch.save(using=using, force_insert=True)
            batch.refresh_from_db(using=using)
            uow.audit(
                action="platform.integration.batch.receive",
                resource_type="platform.import_batch",
                resource_id=str(batch.id),
                resource_version=batch.row_version,
                after={"status": batch.status, "sha256": digest.sha256, "byte_size": digest.byte_size},
                scope={"source_code": source.code},
            )
            uow.emit(
                event_type="platform.integration.batch_received",
                aggregate_type="platform.import_batch",
                aggregate_id=str(batch.id),
                aggregate_version=batch.row_version,
                payload=_event_payload(batch, sha256=digest.sha256, byte_size=digest.byte_size),
            )
        return ReceiveResult(batch, created=True)
    except IntegrityError as exc:
        if not _is_unique_violation(exc, UNIQUE_BATCH):
            raise
    existing = (
        ImportBatch.objects.using(using)
        .select_related("source")
        .get(source=source, file_sha256=digest.sha256)
    )
    with unit_of_work(ctx, require_event=False, using=using) as uow:
        uow.audit(
            action="platform.integration.batch.receive_duplicate",
            resource_type="platform.import_batch",
            resource_id=str(existing.id),
            resource_version=existing.row_version,
            scope={"source_code": source.code},
        )
    return ReceiveResult(existing, created=False)


# ---------------------------------------------------------------------------------------------- stage
@dataclass(frozen=True)
class StagingInput:
    row_number: int
    payload: Mapping[str, Any]
    sheet_name: str = ""


def _check_rows(rows: Iterable[StagingInput]) -> list[tuple[StagingInput, bytes]]:
    out: list[tuple[StagingInput, bytes]] = []
    errors: list[FieldError] = []
    seen: set[tuple[str, int]] = set()
    for i, row in enumerate(rows):
        if len(out) + 1 > MAX_ROWS_PER_BATCH:
            raise PayloadTooLarge("too many rows for one batch")
        where = f"rows[{i}]"
        if not isinstance(row.payload, Mapping):
            errors.append(FieldError(field=f"{where}.payload", code="NOT_AN_OBJECT"))
            continue
        if not isinstance(row.row_number, int) or isinstance(row.row_number, bool) or row.row_number < 1:
            errors.append(FieldError(field=f"{where}.row_number", code="OUT_OF_RANGE"))
            continue
        if not isinstance(row.sheet_name, str) or len(row.sheet_name) > MAX_SHEET_NAME_LEN:
            errors.append(FieldError(field=f"{where}.sheet_name", code="INVALID"))
            continue
        position = (row.sheet_name, row.row_number)
        if position in seen:
            errors.append(FieldError(field=f"{where}.row_number", code="DUPLICATE_POSITION"))
            continue
        seen.add(position)
        leaked = list(sensitive_paths(dict(row.payload)))
        if leaked:  # paths only, never values
            errors.append(FieldError(field=f"{where}.payload.{leaked[0]}", code="SENSITIVE_FIELD"))
            continue
        try:
            raw = canonical_payload(row.payload)
        except (TypeError, ValueError):
            errors.append(FieldError(field=f"{where}.payload", code="NOT_JSON"))
            continue
        if len(raw) > MAX_ROW_PAYLOAD_BYTES:
            errors.append(FieldError(field=f"{where}.payload", code="TOO_LARGE"))
            continue
        out.append((row, raw))
    if errors:
        raise ValidationFailed("rows refused; nothing was staged", errors=errors)
    return out


def stage_rows(
    ctx: RequestContext,
    batch_id: Any,
    rows: Iterable[StagingInput],
    *,
    expected_version: int | None = None,
    using: str = "default",
) -> ImportBatch:
    checked = _check_rows(rows)
    with unit_of_work(ctx, using=using) as uow:
        batch = _lock_batch(batch_id, using, expected_version)
        IMPORT_BATCH_MACHINE.assert_transition(batch.status, B.STAGED)
        objs = [
            StagingRow(
                batch=batch,
                sheet_name=row.sheet_name,
                row_number=row.row_number,
                payload=json.loads(raw),
                payload_sha256=hashlib.sha256(raw).hexdigest(),
            )
            for row, raw in checked
        ]
        for start in range(0, len(objs), BULK_CHUNK):
            StagingRow.objects.using(using).bulk_create(objs[start : start + BULK_CHUNK])
        ImportBatch.objects.using(using).filter(pk=batch.pk).update(
            status=B.STAGED, staged_at=Now(), row_count=len(objs)
        )
        batch.refresh_from_db(using=using)
        uow.audit(
            action="platform.integration.batch.stage",
            resource_type="platform.import_batch",
            resource_id=str(batch.id),
            resource_version=batch.row_version,
            before={"status": B.RECEIVED},
            after={"status": B.STAGED, "row_count": len(objs)},
            scope={"source_code": batch.source.code},
        )
        uow.emit(
            event_type="platform.integration.batch_staged",
            aggregate_type="platform.import_batch",
            aggregate_id=str(batch.id),
            aggregate_version=batch.row_version,
            payload=_event_payload(batch, row_count=len(objs)),
        )
    return batch


# ---------------------------------------------------------------------------------------------- validate
def _is_empty(payload: Mapping[str, Any]) -> bool:
    return all(v is None or (isinstance(v, str) and not v.strip()) for v in payload.values())


def _row_errors(row: StagingRow, seen_hashes: set[str], validators: Sequence[RowValidator]) -> list[str]:
    codes: list[str] = []
    if _is_empty(row.payload):
        codes.append(ROW_EMPTY)
    if row.payload_sha256 in seen_hashes:
        codes.append(ROW_DUPLICATE_PAYLOAD)
    seen_hashes.add(row.payload_sha256)
    for validator in validators:
        for code in validator(row.payload):
            if not isinstance(code, str) or not ROW_ERROR_CODE_RE.fullmatch(code):
                raise EngineContractError("row validators must return UPPER_SNAKE error codes")
            if code not in codes:
                codes.append(code)
    return codes


def validate_batch(
    ctx: RequestContext,
    batch_id: Any,
    *,
    validators: Sequence[RowValidator] = (),
    expected_version: int | None = None,
    using: str = "default",
) -> ImportBatch:
    with unit_of_work(ctx, using=using) as uow:
        batch = _lock_batch(batch_id, using, expected_version)
        IMPORT_BATCH_MACHINE.assert_transition(batch.status, B.VALIDATED)
        seen: set[str] = set()
        error_rows = 0
        pending: list[StagingRow] = []
        qs = StagingRow.objects.using(using).filter(batch=batch).order_by("sheet_name", "row_number", "id")
        for row in qs.iterator(chunk_size=BULK_CHUNK):
            codes = _row_errors(row, seen, validators)
            row.error_codes = codes
            row.validation_status = RowStatus.ERROR if codes else RowStatus.PENDING_REVIEW
            error_rows += bool(codes)
            pending.append(row)
            if len(pending) >= BULK_CHUNK:
                StagingRow.objects.using(using).bulk_update(pending, ["validation_status", "error_codes"])
                pending = []
        if pending:
            StagingRow.objects.using(using).bulk_update(pending, ["validation_status", "error_codes"])
        now = db_now(using)
        ImportBatch.objects.using(using).filter(pk=batch.pk).update(
            status=B.VALIDATED, validated_at=now, error_row_count=error_rows
        )
        batch.refresh_from_db(using=using)
        valid_rows = batch.row_count - error_rows
        # 02.7 (REV-0265): a source whose batches are APPLIED by an owning module counts as fresh only once
        # the apply succeeded (no official row exists after a mere validation, nor after a failed apply)
        deferred = batch.source.code in SOURCE_APPLY_POLICIES
        freshness_advanced = valid_rows > 0 and not deferred and _advance_freshness(batch, now, using)
        uow.audit(
            action="platform.integration.batch.validate",
            resource_type="platform.import_batch",
            resource_id=str(batch.id),
            resource_version=batch.row_version,
            before={"status": B.STAGED},
            after={
                "status": B.VALIDATED,
                "row_count": batch.row_count,
                "error_row_count": error_rows,
                "freshness_advanced": freshness_advanced,
                "freshness_deferred_to_apply": deferred,
            },
            scope={"source_code": batch.source.code},
        )
        uow.emit(
            event_type="platform.integration.batch_validated",
            aggregate_type="platform.import_batch",
            aggregate_id=str(batch.id),
            aggregate_version=batch.row_version,
            payload=_event_payload(batch, row_count=batch.row_count, error_row_count=error_rows),
        )
    return batch


def supersedes_freshness(
    current_as_of: datetime | None, has_current: bool, candidate_as_of: datetime | None
) -> bool:
    """REV-0601: may a newly validated batch replace the source's freshness provenance?

    Freshness provenance never moves backwards (TECHNICAL DEFAULT until DEC-016 decides snapshot validity):

    * no previous success -> yes;
    * dated candidate -> yes if the current provenance is undated or not newer (``>=``: same snapshot date,
      later import);
    * undated candidate -> only if the current provenance is undated too (then import order decides).
    """
    if not has_current:
        return True
    if candidate_as_of is None:
        return current_as_of is None
    return current_as_of is None or candidate_as_of >= current_as_of


def _advance_freshness(batch: ImportBatch, now: datetime, using: str) -> bool:
    """Monotonic freshness update under a row lock on the source (concurrent validations serialise here).

    ``last_success_at`` / ``last_success_batch`` / ``last_as_of`` change together (DB check
    ``ck_integration_source_last_success_pair``) and only when :func:`supersedes_freshness` allows it. An
    older or undated snapshot validated after a newer one leaves them untouched (the batch itself is still
    VALIDATED and audited with ``freshness_advanced=false``). ``last_success_at`` never decreases.
    """
    source = IntegrationSource.objects.using(using).select_for_update().get(pk=batch.source_id)
    has_current = source.last_success_batch_id is not None
    if not supersedes_freshness(source.last_as_of, has_current, batch.source_as_of):
        return False
    previous = source.last_success_at
    success_at = now if previous is None or now >= previous else previous
    IntegrationSource.objects.using(using).filter(pk=source.pk).update(
        last_success_at=success_at, last_success_batch=batch, last_as_of=batch.source_as_of
    )
    return True


# ---------------------------------------------------------------------------------------- reject / gated
def reject_batch(
    ctx: RequestContext,
    batch_id: Any,
    *,
    reason: str,
    expected_version: int | None = None,
    using: str = "default",
) -> ImportBatch:
    if ctx.actor.actor_type != ActorType.USER:
        raise EngineContractError("rejecting a batch must be performed by an identified user")
    note = (reason or "").strip()
    if not note or len(note) > MAX_REASON_LEN:
        raise ValidationFailed(
            errors=[FieldError(field="reason", code="REQUIRED" if not note else "TOO_LONG")]
        )
    with unit_of_work(ctx, using=using) as uow:
        batch = _lock_batch(batch_id, using, expected_version)
        before = batch.status
        IMPORT_BATCH_MACHINE.assert_transition(before, B.REJECTED)
        ImportBatch.objects.using(using).filter(pk=batch.pk).update(
            status=B.REJECTED, closed_at=Now(), close_reason=note
        )
        batch.refresh_from_db(using=using)
        uow.audit(
            action="platform.integration.batch.reject",
            resource_type="platform.import_batch",
            resource_id=str(batch.id),
            resource_version=batch.row_version,
            before={"status": before},
            after={"status": B.REJECTED},
            reason=note,
            scope={"source_code": batch.source.code},
        )
        uow.emit(
            event_type="platform.integration.batch_rejected",
            aggregate_type="platform.import_batch",
            aggregate_id=str(batch.id),
            aggregate_version=batch.row_version,
            payload=_event_payload(batch),
        )
    return batch


def _gated(batch_id: Any, target: str, using: str) -> NoReturn:
    with transaction.atomic(using=using):
        batch = _lock_batch(batch_id, using)
        IMPORT_BATCH_MACHINE.assert_transition(batch.status, target)
        require_approved_rule(
            batch.source.policy_decision_id, rule=f"platform.integration.{target.lower()}:{batch.source.code}"
        )
        _refuse_if_owned_elsewhere(batch, target)
    # Unreachable in PHASE_00 (no rule is approved). A later phase implements the owning module's apply step.
    raise EngineContractError(f"no {target} implementation exists for source {batch.source.code}")


# Sources whose decision is APPROVED but whose batches are taken over by an owning module's own use case,
# never by the generic apply / supersede / compensate of this framework (reviewed commits only, like
# ``engine.rules``). A generic call on such a batch is a business refusal (409 STATE_TRANSITION_NOT_ALLOWED,
# nothing written), not a programming-contract error: the rule is approved, the path is just not this one.
_OWNED_ELSEWHERE: Final[Mapping[str, str]] = MappingProxyType(
    {
        # 06.8 (DEC-016 (c) APPROVED 2026-12-23): the Rahkaran stock export becomes official stock only when
        # the warehouse manager accounts its snapshot (warehouse.snapshots.account_snapshot)
        "rahkaran_excel": "accountSourceSnapshot (warehouse.snapshots.account_snapshot)",
    }
)


def _refuse_if_owned_elsewhere(batch: ImportBatch, target: str) -> None:
    owner = _OWNED_ELSEWHERE.get(batch.source.code)
    if owner is not None:
        raise StateTransitionNotAllowed(
            f"{batch.source.code} batches are not moved to {target} by the generic import framework; "
            f"they are handled by {owner}"
        )


# ---------------------------------------------------------------------------------------------- apply
@dataclass(frozen=True)
class SourceApplyPolicy:
    """A source whose batches an owning module may apply (VALIDATED -> APPLIED), and why.

    ``decisions``: the APPROVED owner decisions the apply implements; the source's ``policy_decision_id`` must
    be one of them. ``owner``: the module whose use case writes the official rows (the integration framework
    never writes business tables itself, ARCHITECTURE_OVERVIEW).
    """

    decisions: frozenset[str]
    owner: str
    note: str


# In-code registry, edited only in reviewed commits (like ``engine.rules``): no setting, environment variable
# or DB row can unlock the apply of another source. Every other source stays RULE_NOT_APPROVED (legacy
# order/serial migration: DEC-025 / DEC-035, PHASE_12). Rahkaran stock (``rahkaran_excel``, DEC-016 (c)
# APPROVED in 06.8) is applied by the warehouse snapshot (``warehouse.snapshots.account_snapshot``), never by
# this generic apply: its apply / supersede / compensate are refused 409 STATE_TRANSITION_NOT_ALLOWED
# (``_OWNED_ELSEWHERE``; nothing written; no API route calls them). Supersede and compensate stay gated for
# every source.
_SOURCE_APPLY_POLICIES: Final[dict[str, SourceApplyPolicy]] = {
    "planning_catalogue_xlsm": SourceApplyPolicy(
        decisions=frozenset({"DEC-005"}),
        owner="platform_core.product_identity",
        note=(
            "PHASE_02 / 02.6: product types and categories (Sorce) and the legacy 14-digit code registry "
            "(NOrder!FZ, Codding) of the DEC-037 baseline; units per DEC-058. No order, serial, customer or "
            "person value is applied."
        ),
    ),
    # PHASE_03 / 03.6 (DEC-007 C APPROVED 2026-12-07): the legacy die tracker as read-only evidence
    "legacy_die_tracker_xlsx": SourceApplyPolicy(
        decisions=frozenset({"DEC-007"}),
        owner="platform_core.engineering",
        note=(
            "Sheet3 code register, Sheet1 supply log and the pasted Rahkaran export as LEG tracker "
            "entries (raw values, row order, formula flag) + LEGACY / DISPUTED die-code registry rows "
            "(DEC-008: never corrected). No person column is read; nothing is written back to the workbook."
        ),
    ),
    # PHASE_03 / 03.6 (DEC-009 A APPROVED 2026-12-07): every cliche row; same code with different data ->
    # DISPUTED variants + one conflict (ENG-04)
    "legacy_cliche_xlsx": SourceApplyPolicy(
        decisions=frozenset({"DEC-009"}),
        owner="platform_core.engineering",
        note=(
            "Cliche workbook rows as IMPORTED_UNVERIFIED cliches (LEG; cm kept next to mm); a code on "
            "several rows with different dimensions / labels -> DISPUTED variants + one "
            "engineering_cliche_conflict. A re-import never overwrites: an identical source row is "
            "unchanged, a changed row is a new variant."
        ),
    ),
    # PHASE_04 / 04.6 (DEC-076 (a) APPROVED 2026-12-17): the minimal material master from the Rahkaran item
    # list, imported read-only by the system operator. ``legacy_bom_xlsx`` (DEC-031) is NOT registered: its
    # batches are dry runs only (staged + validated), applying stays RULE_NOT_APPROVED.
    "rahkaran_item_list_xlsx": SourceApplyPolicy(
        decisions=frozenset({"DEC-076"}),
        owner="platform_core.material",
        note=(
            "Item code (text, never a number or Code14), canonical name and unit of every row as "
            "IMPORTED_UNVERIFIED material items (the steward verifies); same code + another name -> both "
            "DISPUTED, never merged (C-127); unknown unit / numeric code / duplicates -> conflict queue. "
            "No stock, price or supplier value is read; nothing is written back to Rahkaran (ADR-001)."
        ),
    ),
}
SOURCE_APPLY_POLICIES: Final[Mapping[str, SourceApplyPolicy]] = MappingProxyType(_SOURCE_APPLY_POLICIES)


@dataclass(frozen=True)
class ApplyOutcome:
    """What an owning module's applier reports (counts only: they go into the audit row and the event)."""

    applied_count: int
    conflict_count: int
    counts: Mapping[str, int]


BatchApplier = Callable[[UnitOfWork, ImportBatch], ApplyOutcome]


def _require_apply_policy(batch: ImportBatch) -> SourceApplyPolicy:
    policy = SOURCE_APPLY_POLICIES.get(batch.source.code)
    if policy is None or batch.source.policy_decision_id not in policy.decisions:
        require_approved_rule(
            batch.source.policy_decision_id, rule=f"platform.integration.applied:{batch.source.code}"
        )
        # reachable only once the rule registry approves the decision: a source owned by another module's
        # use case is a 409 business refusal; any other source still has no apply implementation
        _refuse_if_owned_elsewhere(batch, B.APPLIED)
        raise EngineContractError(f"no apply implementation is registered for source {batch.source.code}")
    return policy


def apply_batch(
    ctx: RequestContext,
    batch_id: Any,
    *,
    applier: BatchApplier | None = None,
    using: str = "default",
) -> ImportBatch:
    """VALIDATED -> APPLIED in ONE transaction: the owning module's ``applier`` writes the official rows (its
    own use case), then the batch is marked APPLIED with audit + ``platform.integration.batch_applied``.

    Only sources of :data:`SOURCE_APPLY_POLICIES` may be applied; every other source raises 409
    ``RULE_NOT_APPROVED`` with its policy decision (unchanged PHASE_00 behaviour). Compensation by design: if
    the applier (or anything after it) raises, the whole transaction rolls back - no partial official row, the
    batch stays VALIDATED and its staging rows are kept, so the same batch can be applied again.
    """
    return _apply(ctx, batch_id, applier, using)[0]


def _apply(
    ctx: RequestContext, batch_id: Any, applier: BatchApplier | None, using: str
) -> tuple[ImportBatch, ApplyOutcome]:
    with unit_of_work(ctx, using=using) as uow:
        batch = _lock_batch(batch_id, using)
        IMPORT_BATCH_MACHINE.assert_transition(batch.status, B.APPLIED)
        policy = _require_apply_policy(batch)
        if applier is None:
            raise EngineContractError("apply_batch needs the owning module's applier")
        outcome = applier(uow, batch)
        ImportBatch.objects.using(using).filter(pk=batch.pk).update(status=B.APPLIED, closed_at=Now())
        batch.refresh_from_db(using=using)
        # 02.7 (REV-0265): freshness of an applied source advances here, in the same transaction (monotonic,
        # REV-0601); a failed apply rolls it back with everything else
        freshness_advanced = batch.row_count - batch.error_row_count > 0 and _advance_freshness(
            batch, db_now(using), using
        )
        uow.audit(
            action="platform.integration.batch.apply",
            resource_type="platform.import_batch",
            resource_id=str(batch.id),
            resource_version=batch.row_version,
            before={"status": B.VALIDATED},
            after={
                "status": B.APPLIED,
                "applied_count": outcome.applied_count,
                "conflict_count": outcome.conflict_count,
                "counts": dict(outcome.counts),
                "freshness_advanced": freshness_advanced,
            },
            scope={"source_code": batch.source.code, "owner": policy.owner},
        )
        uow.emit(
            event_type="platform.integration.batch_applied",
            aggregate_type="platform.import_batch",
            aggregate_id=str(batch.id),
            aggregate_version=batch.row_version,
            payload=_event_payload(
                batch, applied_count=outcome.applied_count, conflict_count=outcome.conflict_count
            ),
        )
    return batch, outcome


# Transient database failures worth another attempt (SQLSTATE): serialization failure, deadlock, lock not
# available. Everything else is a permanent failure of this run (a bug or bad data): no retry.
TRANSIENT_SQLSTATES: Final = frozenset({"40001", "40P01", "55P03"})


@dataclass(frozen=True)
class ApplyRetryPolicy:
    """TECHNICAL DEFAULT (not a business rule): attempts and exponential backoff of an operator apply."""

    max_attempts: int = 4
    base: timedelta = timedelta(milliseconds=500)
    factor: int = 2
    cap: timedelta = timedelta(seconds=8)
    jitter_permille: int = 250


APPLY_RETRY_POLICY: Final = ApplyRetryPolicy()


def sqlstate_of(exc: BaseException) -> str | None:
    for candidate in (exc, exc.__cause__):
        state = getattr(candidate, "sqlstate", None) or getattr(candidate, "pgcode", None)
        if isinstance(state, str):
            return state
    return None


def is_transient(exc: BaseException) -> bool:
    return isinstance(exc, OperationalError) and sqlstate_of(exc) in TRANSIENT_SQLSTATES


@dataclass(frozen=True)
class ApplyRun:
    batch: ImportBatch
    attempts: int
    outcome: ApplyOutcome


def apply_batch_with_retry(
    ctx: RequestContext,
    batch_id: Any,
    *,
    applier: BatchApplier,
    policy: ApplyRetryPolicy = APPLY_RETRY_POLICY,
    sleep: Callable[[float], None] = time.sleep,
    using: str = "default",
) -> ApplyRun:
    """:func:`apply_batch` with retries + exponential backoff (``engine.outbox.backoff_delay``) on transient
    DB failures.

    Every attempt is a fresh transaction (a failed attempt left nothing behind). When the run gives up (a
    permanent error, or the last transient one), a separate unit of work records the failure (audit +
    ``platform.integration.batch_apply_failed``: error code and attempt count only, never a value) and the
    error is re-raised. The batch stays VALIDATED with its staging rows (compensation = rollback).
    """
    if policy.max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    attempt = 0
    while True:
        attempt += 1
        try:
            batch, outcome = _apply(ctx, batch_id, applier, using)
            return ApplyRun(batch, attempt, outcome)
        except Exception as exc:
            if is_transient(exc) and attempt < policy.max_attempts:
                delay = backoff_delay(
                    attempt,
                    base=policy.base,
                    factor=policy.factor,
                    cap=policy.cap,
                    jitter_permille=policy.jitter_permille,
                    jitter_key=str(batch_id),
                )
                sleep(delay.total_seconds())
                continue
            _record_apply_failure(ctx, batch_id, attempts=attempt, exc=exc, using=using)
            raise


def failure_code(exc: BaseException) -> str:
    """A safe, value-free code for a failure: the platform error code, else the SQLSTATE, else the class."""
    code = getattr(getattr(exc, "code", None), "value", None)
    if isinstance(code, str) and ROW_ERROR_CODE_RE.fullmatch(code):
        return code
    state = sqlstate_of(exc)
    if state is not None and re.fullmatch(r"[0-9A-Z]{5}", state):
        return f"SQLSTATE_{state}"
    name = re.sub(r"(?<!^)(?=[A-Z])", "_", type(exc).__name__).upper()[:40]
    return name if ROW_ERROR_CODE_RE.fullmatch(name) else "APPLY_FAILED"


def _record_apply_failure(
    ctx: RequestContext, batch_id: Any, *, attempts: int, exc: BaseException, using: str
) -> None:
    code = failure_code(exc)
    with unit_of_work_or_nothing(ctx, using=using) as uow:
        batch = ImportBatch.objects.using(using).select_related("source").filter(pk=batch_id).first()
        if batch is None:  # unknown batch: nothing to record against; the caller sees the original error
            raise NothingToDo()
        uow.audit(
            action="platform.integration.batch.apply_failed",
            resource_type="platform.import_batch",
            resource_id=str(batch.id),
            resource_version=batch.row_version,
            outcome=AuditOutcome.FAILED,
            after={"status": batch.status, "attempts": attempts, "error_code": code},
            scope={"source_code": batch.source.code},
        )
        uow.emit(
            event_type="platform.integration.batch_apply_failed",
            aggregate_type="platform.import_batch",
            aggregate_id=str(batch.id),
            aggregate_version=batch.row_version,
            payload=_event_payload(batch, attempts=attempts, error_code=code),
        )


def supersede_batch(ctx: RequestContext, batch_id: Any, *, using: str = "default") -> ImportBatch:
    """VALIDATED -> SUPERSEDED (re-import policy): blocked (RULE_NOT_APPROVED; 409
    STATE_TRANSITION_NOT_ALLOWED for a source owned by another module, ``_OWNED_ELSEWHERE``)."""
    _gated(batch_id, B.SUPERSEDED, using)


def compensate_batch(ctx: RequestContext, batch_id: Any, *, using: str = "default") -> ImportBatch:
    """APPLIED -> COMPENSATED (rollback-with-compensation): blocked (RULE_NOT_APPROVED; 409
    STATE_TRANSITION_NOT_ALLOWED for a source owned by another module, ``_OWNED_ELSEWHERE``)."""
    _gated(batch_id, B.COMPENSATED, using)

"""``/engineering/...`` endpoints of pages 7, 8, 9, 11, 12, 13, 14 (PHASE_03 / 03.4) over the 03.3 engine:
DXF artifacts and extraction runs, die candidates, the die tracker (evidence) and its links, dies, die
revisions and compatibility, die codes (DEC-008), cliches and conflicts (DEC-009), jigs and skiving plans.

* Permission per operation = matrix v3.0 (DEC-062; ``x-aleekhan-permission``); MFA step-up for the flagged
  permissions; maker != checker, SoD and the open decisions are enforced by the engine and come back as
  problem+json with a stable ``errors[0].code`` (``engineering.refusals``).
* Die codes: reserve (``engineering.die_code.issue``) uses the HTTP ``Idempotency-Key`` as the engine's issue
  key; confirm needs another holder (``CONFIRMER_IS_ISSUER``); a cancelled reservation is never re-issued
  automatically (``reserveDieCode`` answers ``DIE_CODE_IN_REGISTRY``): only the explicit ``reissueDieCode``
  of an engineering_approver (DEC-008 amendment 2026-12-08, REV-0335; MFA, If-Match of the CANCELLED row,
  mandatory reason, one re-issue per cancelled row) gives the die its code again. The reserve response carries
  the non-blocking ``NEAR_DUPLICATE_DIE_NAME`` warning (REV-0339; live codes only, REV-0343).
* Die-code RULE revisions (DEC-071 (b) PROVISIONAL, 03.6): create / golden-run / activate are MFA-protected
  ``engineering.die_code.issue`` operations of engineering_approver (two-person: the creator never activates).
  The golden run names an APPLIED tracker import batch only (server-side reader bound to the workbook hash,
  REV-0334); a caller-supplied golden row list is never accepted. No page (rule-admin page later).
* Extraction runs are queued here (202); the job runner that executes them is wired in 03.6. A FAILED run
  may be re-queued as a new attempt by engineering_approver (DEC-073 (a) PROVISIONAL, max 3 attempts).
"""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Any, Final

from django.db.models import Count
from django.db.models.functions import Lower
from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import FieldError, ValidationFailed
from platform_core.engine.idempotency import StoredResponse
from platform_core.engine.uow import UnitOfWork
from platform_core.engineering import candidates, cliches, die_codes, diecode, dxf, tools
from platform_core.engineering.cliche_import import SOURCE_CODE as CLICHE_SOURCE
from platform_core.engineering.dxf_parse import normalise_name
from platform_core.engineering.models import (
    CandidateStatus,
    Cliche,
    ClicheConflict,
    ClicheConflictStatus,
    ClicheRevision,
    ClicheStatus,
    CodeValidation,
    Die,
    DieCandidate,
    DieCode,
    DieCodeRuleRevision,
    DieCodeRuleStatus,
    DieCodeStatus,
    DieCompatibility,
    DieMaterial,
    DieRevision,
    DieStatus,
    DieTrackerEntry,
    DieTrackerLink,
    DxfArtifact,
    DxfArtifactStatus,
    DxfExtractionRun,
    DxfPurpose,
    Jig,
    JigRevision,
    RunState,
    SkivingPlan,
    SkivingRevision,
    ToolLocationProjection,
    ToolStatus,
    TrackerSourceKind,
)
from platform_core.engineering.tracker_import import SOURCE_CODE as TRACKER_SOURCE
from platform_core.integration.models import BatchStatus, ImportBatch
from platform_core.toolroom.models import ToolCondition, ToolInstance

from ..phase01.common import body_of, etag_response, if_match, query_choice, query_uuid, sid, utc, utc_req
from ..phase02.common import apply_search, object_or_404, scoped
from . import serializers as S
from .common import Phase03View, audit_noop, http_key, paginate_batch, query_bool, stored, write

DXF_READ: Final = "engineering.dxf.read"
DXF_IMPORT: Final = "engineering.dxf.import"
DXF_APPROVE: Final = "engineering.dxf.approve"
RUN_RETRY: Final = "engineering.extraction_run.retry"  # DEC-073 (a) PROVISIONAL, matrix v3.2
CAND_READ: Final = "engineering.die_candidate.read"
CAND_REVIEW: Final = "engineering.die_candidate.review"
TRACKER_READ: Final = "engineering.die_tracker.read"
TRACKER_MANAGE: Final = "engineering.die_tracker.manage"
DIE_READ: Final = "engineering.die.read"
DIE_MANAGE: Final = "engineering.die.manage"
DIE_APPROVE: Final = "engineering.die.approve"
CODE_ISSUE: Final = "engineering.die_code.issue"
CLICHE_READ: Final = "engineering.cliche.read"
CLICHE_MANAGE: Final = "engineering.cliche.manage"
CLICHE_APPROVE: Final = "engineering.cliche.approve"
ARTWORK: Final = "commercial.cliche_artwork.approve"
JIG_READ: Final = "engineering.jig.read"
JIG_MANAGE: Final = "engineering.jig.manage"
JIG_APPROVE: Final = "engineering.jig.approve"
SKIVING_READ: Final = "engineering.skiving.read"
SKIVING_MANAGE: Final = "engineering.skiving.manage"
SKIVING_APPROVE: Final = "engineering.skiving.approve"
NEWEST: Final = ("-created_at", "-id")
SIMILAR_MAX: Final = 20
NEAR_DUPLICATE_FA: Final = (
    "نام این تیغه با نام ثبت‌شدهٔ دیگری از همین شماره محصول فقط در «ي/ی»، «ك/ک»، نیم‌فاصله، فاصله یا حروف "
    "بزرگ و کوچک فرق دارد؛ اگر همان تیغه است، رزرو را لغو کنید."
)


def _rows(fn: Any) -> Any:
    return lambda rows: [fn(x) for x in rows]


def _counts(qs: Any, field: str, values: list[str]) -> dict[str, int]:
    got = dict(qs.values_list(field).annotate(n=Count("pk")).values_list(field, "n"))
    return {v: int(got.get(v, 0)) for v in values}


# ================================================================================================ DXF
class DxfArtifactsView(Phase03View):
    required_action = DXF_READ
    write_action = DXF_IMPORT

    def get(self, request: Request) -> Response:
        qs = scoped(self, DxfArtifact.objects.all())
        style_rev = query_uuid(request, "style_revision_id")
        if style_rev is not None:
            qs = qs.filter(style_revision_id=style_rev)
        purpose = query_choice(request, "purpose", DxfPurpose.values)
        if purpose:
            qs = qs.filter(purpose=purpose)
        status = query_choice(request, "status", DxfArtifactStatus.values)
        if status:
            qs = qs.filter(status=status)
        qs = apply_search(request, qs, "original_name")
        return paginate_batch(request, self, qs, _rows(S.dxf_artifact), ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "DxfArtifactCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            art, created = dxf.register_dxf_artifact(
                caller,
                document_revision_id=data["document_revision_id"],
                purpose=data.get("purpose") or DxfPurpose.OTHER,
                style_revision_id=data.get("style_revision_id"),
                request_id=rid,
            )
            audit_noop(
                uow,
                action="engineering.dxf_artifact.register_same",
                resource_type=dxf.ART,
                resource_id=art.pk,
            )
            art.refresh_from_db()
            return stored(201 if created else 200, S.dxf_artifact(art), art.row_version)

        return write(self, run)


class DxfCountsView(Phase03View):
    """Page 7 KPI cards: counts of stored rows only (C-84: never the mockup values)."""

    required_action = DXF_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        arts = DxfArtifact.objects.all()
        runs = DxfExtractionRun.objects.all()
        cands = DieCandidate.objects.all()
        art_id = query_uuid(request, "dxf_artifact_id")
        if art_id is not None:
            arts, runs = arts.filter(pk=art_id), runs.filter(dxf_artifact_id=art_id)
            cands = cands.filter(extraction_run__dxf_artifact_id=art_id)
        run_id = query_uuid(request, "extraction_run_id")
        if run_id is not None:
            runs, cands = runs.filter(pk=run_id), cands.filter(extraction_run_id=run_id)
        active = DieCodeRuleRevision.objects.filter(status=DieCodeRuleStatus.ACTIVE).exists()
        linked = cands.exclude(linked_die_id=None).values("linked_die_id")
        reserved = DieCode.objects.filter(die_id__in=linked, status__in=S.LIVE_CODE).count()
        body = {
            "artifacts": {
                "total": arts.count(),
                "by_status": _counts(arts, "status", DxfArtifactStatus.values),
            },
            "runs": {"total": runs.count(), "by_state": _counts(runs, "state", RunState.values)},
            "candidates": {
                "total": cands.count(),
                "by_status": _counts(cands, "status", CandidateStatus.values),
            },
            "die_codes_reserved": {
                "available": active,
                "count": reserved if active else None,
                "decision_id": None if active else "DEC-008",
            },
            "as_of": utc_req(db_now()),
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class DxfArtifactView(Phase03View):
    required_action = DXF_READ

    def get(self, request: Request, dxf_artifact_id: uuid.UUID) -> Response:
        a = object_or_404(self, DxfArtifact.objects.all(), dxf_artifact_id)
        return etag_response(S.dxf_artifact(a), a.row_version)


class ApproveDxfArtifactView(Phase03View):
    required_action = DXF_APPROVE

    def post(self, request: Request, dxf_artifact_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "DxfApproveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = dxf.approve_dxf_artifact(
                caller,
                dxf_artifact_id,
                expected_version=expected,
                purpose=data.get("purpose"),
                style_revision_id=data.get("style_revision_id"),
                request_id=rid,
            )
            a.refresh_from_db()
            return stored(200, S.dxf_artifact(a), a.row_version)

        return write(self, run)


class RejectDxfArtifactView(Phase03View):
    required_action = DXF_APPROVE

    def post(self, request: Request, dxf_artifact_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            a = dxf.reject_dxf_artifact(
                caller, dxf_artifact_id, expected_version=expected, reason=data["reason"], request_id=rid
            )
            a.refresh_from_db()
            return stored(200, S.dxf_artifact(a), a.row_version)

        return write(self, run)


class ExtractionRunsView(Phase03View):
    required_action = DXF_READ
    write_action = DXF_IMPORT

    def get(self, request: Request, dxf_artifact_id: uuid.UUID) -> Response:
        object_or_404(self, DxfArtifact.objects.all(), dxf_artifact_id)
        qs = DxfExtractionRun.objects.filter(dxf_artifact_id=dxf_artifact_id)
        return paginate_batch(request, self, qs, _rows(S.extraction_run), ordering=NEWEST)

    def post(self, request: Request, dxf_artifact_id: uuid.UUID) -> Response:
        data = body_of(request, "ExtractionRunCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            kw = {"rule_version": data["rule_version"]} if "rule_version" in data else {}
            r, _existed = dxf.start_extraction(caller, dxf_artifact_id, request_id=rid, **kw)
            audit_noop(
                uow, action="engineering.extraction_run.queue_same", resource_type=dxf.RUN, resource_id=r.pk
            )
            return stored(202, S.extraction_run(r), r.row_version)

        return write(self, run)


class ExtractionRunView(Phase03View):
    required_action = DXF_READ

    def get(self, request: Request, extraction_run_id: uuid.UUID) -> Response:
        r = object_or_404(self, DxfExtractionRun.objects.all(), extraction_run_id)
        return etag_response(S.extraction_run(r), r.row_version)


class RetryExtractionRunView(Phase03View):
    """DEC-073 (a) PROVISIONAL: re-queue a FAILED run as a new attempt (max 3). If-Match = the FAILED run's
    version; answers 202 with the new QUEUED run (its own ETag). A replayed Idempotency-Key returns the same
    run; a second re-queue of the same failed run is ``RUN_ALREADY_RETRIED``."""

    required_action = RUN_RETRY

    def post(self, request: Request, extraction_run_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = dxf.retry_extraction(caller, extraction_run_id, expected_version=expected, request_id=rid)
            return stored(202, S.extraction_run(r), r.row_version)

        return write(self, run)


# ========================================================================================= candidates
class DieCandidatesView(Phase03View):
    required_action = CAND_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, DieCandidate.objects.all())
        run = query_uuid(request, "extraction_run_id")
        if run is not None:
            qs = qs.filter(extraction_run_id=run)
        art = query_uuid(request, "dxf_artifact_id")
        if art is not None:
            qs = qs.filter(extraction_run__dxf_artifact_id=art)
        status = query_choice(request, "status", CandidateStatus.values)
        if status:
            qs = qs.filter(status=status)
        return paginate_batch(
            request, self, qs, S.candidates_many, ordering=("extraction_run_id", "group_index")
        )


class DieCandidateView(Phase03View):
    required_action = CAND_READ

    def get(self, request: Request, die_candidate_id: uuid.UUID) -> Response:
        c = object_or_404(self, DieCandidate.objects.all(), die_candidate_id)
        return etag_response(S.candidate(c), c.row_version)


class SimilarDiesView(Phase03View):
    """Dies whose name equals the candidate's normalised name (display folding of ``normalise_name``): a hint
    for the triage only - never a link, a merge or a code (ENG-02)."""

    required_action = CAND_READ

    def get(self, request: Request, die_candidate_id: uuid.UUID) -> Response:
        c = object_or_404(self, DieCandidate.objects.all(), die_candidate_id)
        key = c.candidate_name_normalized
        found: list[Die] = []
        if key:
            for d in (
                Die.objects.exclude(status=DieStatus.RETIRED)
                .only("id", "die_name", "status", "product_id", "material")
                .order_by("id")
            ):
                if normalise_name(d.die_name) == key:
                    found.append(d)
        codes = S.live_codes(d.pk for d in found[:SIMILAR_MAX])
        body = {
            "die_candidate_id": str(c.pk),
            "basis": "NORMALISED_NAME",
            "items": [
                {
                    "die_id": str(d.pk),
                    "die_name": d.die_name,
                    "status": d.status,
                    "material": d.material,
                    "product_id": sid(d.product_id),
                    "die_code": codes[d.pk].code if d.pk in codes else None,
                }
                for d in found[:SIMILAR_MAX]
            ],
            "truncated": len(found) > SIMILAR_MAX,
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class TriageDieCandidateView(Phase03View):
    required_action = CAND_REVIEW

    def post(self, request: Request, die_candidate_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "DieCandidateTriageRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            new = data.get("new_die")
            if new is not None:
                new = {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in new.items()}
            c = candidates.triage_candidate(
                caller,
                die_candidate_id,
                decision=data["decision"],
                expected_version=expected,
                die_id=data.get("die_id"),
                new_die=new,
                reason=data.get("reason", ""),
                request_id=rid,
            )
            c.refresh_from_db()
            return stored(200, S.candidate(c), c.row_version)

        return write(self, run)


class RegisterDieCandidateView(Phase03View):
    required_action = CAND_REVIEW

    def post(self, request: Request, die_candidate_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = candidates.register_candidate(
                caller, die_candidate_id, expected_version=expected, request_id=rid
            )
            c.refresh_from_db()
            return stored(200, S.candidate(c), c.row_version)

        return write(self, run)


# ============================================================================================ tracker
class DieTrackerEntriesView(Phase03View):
    required_action = TRACKER_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, DieTrackerEntry.objects.all())
        kind = query_choice(request, "source_kind", TrackerSourceKind.values)
        if kind:
            qs = qs.filter(source_kind=kind)
        validation = query_choice(request, "code_validation", CodeValidation.values)
        if validation:
            qs = qs.filter(code_validation=validation)
        qs = apply_search(request, qs, "die_name_raw", "die_code_raw", "product_ref_raw")
        return paginate_batch(request, self, qs, S.tracker_entries_many, ordering=NEWEST)


class DieTrackerEntryView(Phase03View):
    required_action = TRACKER_READ

    def get(self, request: Request, tracker_entry_id: uuid.UUID) -> Response:
        e = object_or_404(self, DieTrackerEntry.objects.all(), tracker_entry_id)
        return etag_response(S.tracker_entries_many([e])[0], e.row_version)


class DieTrackerLinksView(Phase03View):
    required_action = TRACKER_READ
    write_action = TRACKER_MANAGE

    def get(self, request: Request, tracker_entry_id: uuid.UUID) -> Response:
        object_or_404(self, DieTrackerEntry.objects.all(), tracker_entry_id)
        qs = DieTrackerLink.objects.filter(tracker_entry_id=tracker_entry_id)
        return paginate_batch(request, self, qs, _rows(S.tracker_link), ordering=NEWEST)

    def post(self, request: Request, tracker_entry_id: uuid.UUID) -> Response:
        data = body_of(request, "TrackerLinkCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            link = candidates.suggest_tracker_link(
                caller, tracker_entry_id, die_id=data["die_id"], request_id=rid
            )
            link.refresh_from_db()
            return stored(201, S.tracker_link(link), link.row_version)

        return write(self, run)


class DieTrackerLinkSuggestionsView(Phase03View):
    """The deterministic suggestions of ``tracker_rules`` (code / name + product / file name) as SUGGESTED
    links; a person confirms one (DEC-007 C)."""

    required_action = TRACKER_MANAGE

    def post(self, request: Request, tracker_entry_id: uuid.UUID) -> Response:
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            links = candidates.suggest_tracker_links(caller, tracker_entry_id, request_id=rid)
            audit_noop(
                uow,
                action="engineering.die_tracker_link.suggest_none",
                resource_type="engineering.die_tracker_entry",
                resource_id=tracker_entry_id,
            )
            body = {"tracker_entry_id": str(tracker_entry_id), "items": [S.tracker_link(x) for x in links]}
            return stored(200, body)

        return write(self, run)


class DecideDieTrackerLinkView(Phase03View):
    required_action = TRACKER_MANAGE

    def post(self, request: Request, tracker_link_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "TrackerLinkDecisionRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            link = candidates.decide_tracker_link(
                caller,
                tracker_link_id,
                to=data["decision"],
                expected_version=expected,
                reason=data.get("reason", ""),
                request_id=rid,
            )
            link.refresh_from_db()
            return stored(200, S.tracker_link(link), link.row_version)

        return write(self, run)


# =============================================================================================== dies
class DiesView(Phase03View):
    required_action = DIE_READ
    write_action = DIE_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, Die.objects.all())
        status = query_choice(request, "status", DieStatus.values)
        if status:
            qs = qs.filter(status=status)
        material = query_choice(request, "material", DieMaterial.values)
        if material:
            qs = qs.filter(material=material)
        product = query_uuid(request, "product_id")
        if product is not None:
            qs = qs.filter(product_id=product)
        has_code = query_bool(request, "has_code")
        if has_code is not None:
            live = DieCode.objects.filter(status__in=S.LIVE_CODE).values("die_id")
            qs = qs.filter(pk__in=live) if has_code else qs.exclude(pk__in=live)
        qs = apply_search(request, qs, "die_name", "description_fa")
        return paginate_batch(request, self, qs, S.dies_many, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "DieCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            d = tools.create_die(
                caller,
                die_name=data["die_name"],
                material=data["material"],
                product_id=data.get("product_id"),
                description_fa=data.get("description_fa", ""),
                request_id=rid,
            )
            d.refresh_from_db()
            return stored(201, S.die(d), d.row_version)

        return write(self, run)


def _last_import(source_code: str) -> dict[str, Any] | None:
    """03.6: the newest APPLIED import batch of a legacy source (server-side console import) - when the
    figures were read and how old the file was; ``None`` before the first import."""
    b = (
        ImportBatch.objects.filter(source__code=source_code, status=BatchStatus.APPLIED)
        .order_by("-closed_at", "-id")
        .first()
    )
    if b is None:
        return None
    return {"batch_id": str(b.pk), "applied_at": utc(b.closed_at), "source_as_of": utc(b.source_as_of)}


class DieCountsView(Phase03View):
    """Page 8 KPI cards (stored rows only). 03.6: the tracker figures count the rows of the newest APPLIED
    tracker import (``last_import``); empty before the first import."""

    required_action = DIE_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        dies = Die.objects.all()
        live = DieCode.objects.filter(status__in=S.LIVE_CODE).values("die_id")
        last = _last_import(TRACKER_SOURCE)
        entries = (
            list(
                DieTrackerEntry.objects.filter(import_batch_id=last["batch_id"]).only(
                    "aleekhan_description", "rahkaran_description"
                )
            )
            if last is not None
            else []
        )
        statuses = Counter(S.match_status(e) for e in entries)
        with_copies = ToolLocationProjection.objects.filter(tool_kind="DIE", copies_total__gt=0)
        latest = with_copies.order_by("-as_of").values_list("as_of", flat=True).first()
        body = {
            "dies": {"total": dies.count(), "by_status": _counts(dies, "status", DieStatus.values)},
            "with_live_code": dies.filter(pk__in=live).count(),
            "without_code": dies.exclude(pk__in=live).count(),
            "tracker": {
                "entries": len(entries),
                "with_both_descriptions": statuses["SAME"] + statuses["DIFFERENT"],
                "descriptions_differ": statuses["DIFFERENT"],
                "last_import": last,
            },
            "physical": {"dies_with_copies": with_copies.count(), "as_of": utc(latest)},
            "die_code_rule": {
                "active": DieCodeRuleRevision.objects.filter(status=DieCodeRuleStatus.ACTIVE).exists(),
                "decision_id": "DEC-008",
            },
            "as_of": utc_req(db_now()),
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class DieView(Phase03View):
    required_action = DIE_READ

    def get(self, request: Request, die_id: uuid.UUID) -> Response:
        d = object_or_404(self, Die.objects.all(), die_id)
        return etag_response(S.die(d), d.row_version)


# ------------------------------------------------------------------------------- generic tool revisions
REV_SERIALIZER: Final[dict[str, Any]] = {
    "die": S.die_revision,
    "cliche": S.cliche_revision,
    "jig": S.jig_revision,
    "skiving": S.skiving_revision,
}
REV_ACTIONS: Final = {
    "die": (DIE_MANAGE, DIE_APPROVE),
    "cliche": (CLICHE_MANAGE, CLICHE_APPROVE),
    "jig": (JIG_MANAGE, JIG_APPROVE),
    "skiving": (SKIVING_MANAGE, SKIVING_APPROVE),
}
REV_MODEL: Final[dict[str, Any]] = {
    "die": DieRevision,
    "cliche": ClicheRevision,
    "jig": JigRevision,
    "skiving": SkivingRevision,
}


def _rev_out(kind: str, r: Any) -> StoredResponse:
    fresh = REV_MODEL[kind].objects.get(pk=r.pk)
    return stored(200, REV_SERIALIZER[kind](fresh), fresh.row_version)


def revision_action(kind: str, verb: str, param: str) -> type[Phase03View]:
    manage, approve = REV_ACTIONS[kind]
    schema = {"submit": "EmptyRequest", "approve": "OptionalDecisionNoteRequest", "reject": "ReasonRequest"}[
        verb
    ]

    class _View(Phase03View):
        required_action = manage if verb == "submit" else approve

        def post(self, request: Request, **kwargs: uuid.UUID) -> Response:
            pk = kwargs[param]
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "submit":
                    r = tools.submit_revision(kind, caller, pk, expected_version=expected, request_id=rid)
                elif verb == "approve":
                    r = tools.approve_revision(
                        kind, caller, pk, expected_version=expected, note=data.get("note", ""), request_id=rid
                    )
                else:
                    r = tools.reject_revision(
                        kind, caller, pk, expected_version=expected, reason=data["reason"], request_id=rid
                    )
                return _rev_out(kind, r)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}{kind.capitalize()}RevisionView"
    _View.__qualname__ = _View.__name__
    return _View


def _create_revision(view: Phase03View, kind: str, tool_id: uuid.UUID, schema: str) -> Response:
    data = body_of(view.request, schema)

    def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
        content = {k: v for k, v in data.items() if k != "change_reason"}
        r = tools.create_revision(
            kind,
            caller,
            tool_id,
            change_reason=data.get("change_reason", ""),
            content=content,
            request_id=rid,
        )
        out = _rev_out(kind, r)
        return StoredResponse(201, out.body, out.headers)

    return write(view, run)


class DieRevisionsView(Phase03View):
    required_action = DIE_READ
    write_action = DIE_MANAGE

    def get(self, request: Request, die_id: uuid.UUID) -> Response:
        object_or_404(self, Die.objects.all(), die_id)
        qs = DieRevision.objects.filter(die_id=die_id)
        return paginate_batch(request, self, qs, _rows(S.die_revision), ordering=("-revision_no",))

    def post(self, request: Request, die_id: uuid.UUID) -> Response:
        return _create_revision(self, "die", die_id, "DieRevisionCreateRequest")


SubmitDieRevisionView = revision_action("die", "submit", "die_revision_id")
ApproveDieRevisionView = revision_action("die", "approve", "die_revision_id")
RejectDieRevisionView = revision_action("die", "reject", "die_revision_id")


class DieCompatibilitiesView(Phase03View):
    required_action = DIE_READ
    write_action = DIE_MANAGE

    def get(self, request: Request, die_id: uuid.UUID) -> Response:
        object_or_404(self, Die.objects.all(), die_id)
        qs = DieCompatibility.objects.filter(die_id=die_id)
        return paginate_batch(request, self, qs, _rows(S.compatibility), ordering=NEWEST)

    def post(self, request: Request, die_id: uuid.UUID) -> Response:
        data = body_of(request, "DieCompatibilityCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = tools.propose_compatibility(
                caller,
                die_id,
                product_id=data["product_id"],
                style_id=data.get("style_id"),
                style_revision_id=data.get("style_revision_id"),
                note=data.get("note", ""),
                request_id=rid,
            )
            c.refresh_from_db()
            return stored(201, S.compatibility(c), c.row_version)

        return write(self, run)


def compatibility_action(verb: str) -> type[Phase03View]:
    schema = "OptionalDecisionNoteRequest" if verb == "approve" else "ReasonRequest"

    class _View(Phase03View):
        required_action = DIE_MANAGE if verb == "withdraw" else DIE_APPROVE

        def post(self, request: Request, die_compatibility_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "withdraw":
                    c = tools.withdraw_compatibility(
                        caller,
                        die_compatibility_id,
                        expected_version=expected,
                        reason=data["reason"],
                        request_id=rid,
                    )
                else:
                    c = tools.decide_compatibility(
                        caller,
                        die_compatibility_id,
                        approve=verb == "approve",
                        expected_version=expected,
                        reason=data.get("note", "") if verb == "approve" else data["reason"],
                        request_id=rid,
                    )
                c.refresh_from_db()
                return stored(200, S.compatibility(c), c.row_version)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}DieCompatibilityView"
    _View.__qualname__ = _View.__name__
    return _View


ApproveDieCompatibilityView = compatibility_action("approve")
RejectDieCompatibilityView = compatibility_action("reject")
WithdrawDieCompatibilityView = compatibility_action("withdraw")


# ========================================================================================== die codes
class DieCodesView(Phase03View):
    required_action = DIE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, DieCode.objects.all())
        die = query_uuid(request, "die_id")
        if die is not None:
            qs = qs.filter(die_id=die)
        status = query_choice(request, "status", DieCodeStatus.values)
        if status:
            qs = qs.filter(status=status)
        # REV-0341: a CANCELLED row and its re-issue share the code; "id" makes the cursor order unique
        return paginate_batch(request, self, qs, _rows(S.die_code), ordering=("code", "id"))


class DieCodeView(Phase03View):
    required_action = DIE_READ

    def get(self, request: Request, die_code_id: uuid.UUID) -> Response:
        c = object_or_404(self, DieCode.objects.all(), die_code_id)
        return etag_response(S.die_code(c), c.row_version)


class ValidateDieCodeView(Phase03View):
    """Format of a 14-digit die code (text) and whether the registry or the tracker evidence holds it. Pure:
    no write, no audit (side-effect free POST keeps the code out of URLs and access logs)."""

    required_action = DIE_READ
    idempotent = False

    def post(self, request: Request) -> Response:
        self.in_scope()
        data = body_of(request, "DieCodeValidateRequest")
        code = data["code"]
        if not diecode.is_valid_die_code(code):
            body: dict[str, Any] = {
                "valid": False,
                "reasons": ["DIE_CODE_FORMAT"],
                "in_registry": None,
                "registry_status": None,
                "in_tracker": None,
            }
        else:
            rows = DieCode.objects.filter(code_namespace="die_code", code=code).only("status", "created_at")
            # REV-0335: a re-issued code has a CANCELLED row and its live re-issue row - report the live one
            row = (
                rows.exclude(status=DieCodeStatus.CANCELLED).first()
                or rows.order_by("-created_at", "-id").first()
            )
            body = {
                "valid": True,
                "reasons": [],
                "in_registry": row is not None,
                "registry_status": row.status if row is not None else None,
                "in_tracker": DieTrackerEntry.objects.filter(die_code=code).exists(),
            }
        return Response(body, headers={"Cache-Control": "no-store"})


class ReserveDieCodeView(Phase03View):
    """DEC-008: the system proposes and reserves the next code of the live formula (``RULE_NOT_APPROVED`` if
    no rule revision is ACTIVE). The HTTP Idempotency-Key is the engine's issue key."""

    required_action = CODE_ISSUE

    def post(self, request: Request, die_id: uuid.UUID) -> Response:
        body_of(request, "EmptyRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            code, _replayed = die_codes.issue_die_code(caller, die_id, idempotency_key=key, request_id=rid)
            audit_noop(
                uow,
                action="engineering.die_code.issue_same",
                resource_type=die_codes.CODE,
                resource_id=code.pk,
            )
            code.refresh_from_db()
            return stored(
                201, {"die_code": S.die_code(code), "warnings": _near_warnings(die_id)}, code.row_version
            )

        return write(self, run)


def _near_warnings(die_id: uuid.UUID) -> list[dict[str, Any]]:
    """REV-0339: the non-blocking near-duplicate die-name warning (never changes the sequence)."""
    near = die_codes.near_duplicate_codes(die_id)
    if not near:
        return []
    return [
        {
            "code": die_codes.NEAR_DUPLICATE_DIE_NAME,
            "message_fa": NEAR_DUPLICATE_FA,
            "die_code_ids": [str(c.pk) for c in near[:20]],
            "codes": [c.code for c in near[:20]],
        }
    ]


def die_code_action(verb: str) -> type[Phase03View]:
    schema = "EmptyRequest" if verb == "confirm" else "ReasonRequest"

    class _View(Phase03View):
        required_action = CODE_ISSUE

        def post(self, request: Request, die_code_id: uuid.UUID) -> Response:
            expected = if_match(self)
            data = body_of(request, schema)

            def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
                if verb == "confirm":
                    c = die_codes.confirm_die_code(
                        caller, die_code_id, expected_version=expected, request_id=rid
                    )
                else:
                    c = die_codes.cancel_die_code(
                        caller, die_code_id, expected_version=expected, reason=data["reason"], request_id=rid
                    )
                c.refresh_from_db()
                return stored(200, S.die_code(c), c.row_version)

            return write(self, run)

    _View.__name__ = f"{verb.capitalize()}DieCodeView"
    _View.__qualname__ = _View.__name__
    return _View


ConfirmDieCodeView = die_code_action("confirm")
CancelDieCodeView = die_code_action("cancel")


class ReissueDieCodeView(Phase03View):
    """DEC-008 amendment 2026-12-08 (REV-0335): the explicit re-issue of a CANCELLED reservation (same code,
    new RESERVED row) by ``engineering.die_code.issue`` with a mandatory reason; If-Match = the cancelled
    row's version; the HTTP Idempotency-Key is the engine's issue key. A plain reserve never does this."""

    required_action = CODE_ISSUE

    def post(self, request: Request, die_code_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ReasonRequest")
        key = http_key(self)

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            code, _replayed = die_codes.reissue_die_code(
                caller,
                die_code_id,
                expected_version=expected,
                reason=data["reason"],
                idempotency_key=key,
                request_id=rid,
            )
            audit_noop(
                uow,
                action="engineering.die_code.reissue_same",
                resource_type=die_codes.CODE,
                resource_id=code.pk,
            )
            code.refresh_from_db()
            warnings = _near_warnings(code.die_id) if code.die_id is not None else []
            return stored(201, {"die_code": S.die_code(code), "warnings": warnings}, code.row_version)

        return write(self, run)


class DieCodeRulesView(Phase03View):
    """List: status + golden counts (``engineering.die.read``). Create (DEC-071 (b) PROVISIONAL): a DRAFT rule
    revision by ``engineering.die_code.issue`` (engineering_approver, fresh MFA step-up); the prefix and the
    type table are server data and are never returned. No golden rows are ever accepted (REV-0334)."""

    required_action = DIE_READ
    write_action = CODE_ISSUE

    def get(self, request: Request) -> Response:
        qs = scoped(self, DieCodeRuleRevision.objects.filter(code_namespace="die_code"))
        return paginate_batch(request, self, qs, _rows(S.die_code_rule), ordering=("-revision_no",))

    def post(self, request: Request) -> Response:
        data = body_of(request, "DieCodeRuleCreateRequest")
        segments: dict[str, str] = {}
        for item in data["type_segments"]:
            key = str(item["product_type_id"])
            if key in segments:
                raise ValidationFailed(errors=[FieldError("type_segments", "DUPLICATE_ITEM")])
            segments[key] = item["type_segment"]

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = die_codes.create_rule_revision(
                caller,
                prefix_segment=data["prefix_segment"],
                seq_scope=data["seq_scope"],
                type_segments=segments,
                source_workbook_sha256=data["source_workbook_sha256"],
                request_id=rid,
            )
            return stored(201, S.die_code_rule(r), r.row_version)

        return write(self, run)


class DieCodeRuleView(Phase03View):
    required_action = DIE_READ

    def get(self, request: Request, die_code_rule_id: uuid.UUID) -> Response:
        qs = DieCodeRuleRevision.objects.filter(code_namespace="die_code")
        r = object_or_404(self, qs, die_code_rule_id)
        return etag_response(S.die_code_rule(r), r.row_version)


class RecordDieCodeRuleGoldenRunView(Phase03View):
    """DEC-071 (b) PROVISIONAL: the golden run of a DRAFT revision from an APPLIED ``legacy_die_tracker_xlsx``
    import batch (server-side reader, REV-0334; the batch hash must be the rule's workbook hash). The caller
    names the batch only - never rows. If-Match = the rule's version."""

    required_action = CODE_ISSUE

    def post(self, request: Request, die_code_rule_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "DieCodeRuleGoldenRunRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r, _result = die_codes.record_golden_run(
                caller,
                die_code_rule_id,
                batch_id=data["import_batch_id"],
                expected_version=expected,
                request_id=rid,
            )
            return stored(200, S.die_code_rule(r), r.row_version)

        return write(self, run)


class ActivateDieCodeRuleView(Phase03View):
    """DEC-071 (b) PROVISIONAL: DRAFT -> ACTIVE by a second engineering_approver (the creator of the revision
    never activates it: ``ACTIVATOR_IS_MAKER``, DB CHECK too); complete server-side golden run required; the
    previous ACTIVE revision is RETIRED in the same transaction. If-Match = the rule's version."""

    required_action = CODE_ISSUE

    def post(self, request: Request, die_code_rule_id: uuid.UUID) -> Response:
        expected = if_match(self)
        body_of(request, "EmptyRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            r = die_codes.activate_rule_revision(
                caller, die_code_rule_id, expected_version=expected, request_id=rid
            )
            return stored(200, S.die_code_rule(r), r.row_version)

        return write(self, run)


# ============================================================================================ cliches
class ClichesView(Phase03View):
    required_action = CLICHE_READ
    write_action = CLICHE_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, Cliche.objects.all())
        status = query_choice(request, "status", ClicheStatus.values)
        if status:
            qs = qs.filter(status=status)
        brand = query_uuid(request, "brand_id")
        if brand is not None:
            qs = qs.filter(brand_id=brand)
        disputed = query_bool(request, "disputed")
        if disputed is not None:
            qs = (
                qs.filter(status=ClicheStatus.DISPUTED)
                if disputed
                else qs.exclude(status=ClicheStatus.DISPUTED)
            )
        qs = apply_search(request, qs, "cliche_code", "brand_label", "model_label")
        return paginate_batch(request, self, qs, S.cliches_many, ordering=("cliche_code", "id"))

    def post(self, request: Request) -> Response:
        data = body_of(request, "ClicheCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            c = tools.create_cliche(
                caller,
                cliche_code=data["cliche_code"],
                brand_label=data["brand_label"],
                brand_id=data.get("brand_id"),
                abbreviation=data.get("abbreviation", ""),
                model_label=data.get("model_label", ""),
                size_label=data.get("size_label", ""),
                length_cm=data.get("length_cm"),
                width_cm=data.get("width_cm"),
                request_id=rid,
            )
            c.refresh_from_db()
            return stored(201, S.cliche(c), c.row_version)

        return write(self, run)


class ClicheCountsView(Phase03View):
    """Page 11 KPI cards (C-97: generic counts, never per brand)."""

    required_action = CLICHE_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        rows = Cliche.objects.all()
        live = rows.exclude(status=ClicheStatus.RETIRED)
        dup_codes = (
            live.annotate(k=Lower("cliche_code")).values("k").annotate(n=Count("pk")).filter(n__gt=1).count()
        )
        counted = ToolLocationProjection.objects.filter(tool_kind="CLICHE", copies_total__gt=0).values(
            "tool_id"
        )
        body = {
            "cliches": {"total": rows.count(), "by_status": _counts(rows, "status", ClicheStatus.values)},
            "duplicate_codes": dup_codes,
            "open_conflicts": ClicheConflict.objects.filter(status=ClicheConflictStatus.OPEN).count(),
            "without_physical_count": live.exclude(pk__in=counted).count(),
            "last_import": _last_import(CLICHE_SOURCE),
            "as_of": utc_req(db_now()),
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class ClicheView(Phase03View):
    required_action = CLICHE_READ

    def get(self, request: Request, cliche_id: uuid.UUID) -> Response:
        c = object_or_404(self, Cliche.objects.all(), cliche_id)
        return etag_response(S.cliche(c), c.row_version)


class ClicheRevisionsView(Phase03View):
    required_action = CLICHE_READ
    write_action = CLICHE_MANAGE

    def get(self, request: Request, cliche_id: uuid.UUID) -> Response:
        object_or_404(self, Cliche.objects.all(), cliche_id)
        qs = ClicheRevision.objects.filter(cliche_id=cliche_id)
        return paginate_batch(request, self, qs, _rows(S.cliche_revision), ordering=("-revision_no",))

    def post(self, request: Request, cliche_id: uuid.UUID) -> Response:
        return _create_revision(self, "cliche", cliche_id, "ClicheRevisionCreateRequest")


SubmitClicheRevisionView = revision_action("cliche", "submit", "cliche_revision_id")
ApproveClicheRevisionView = revision_action("cliche", "approve", "cliche_revision_id")
RejectClicheRevisionView = revision_action("cliche", "reject", "cliche_revision_id")


class ClicheArtworkDecisionView(Phase03View):
    """C-88: Commercial (commercial_manager only, DEC-062) records the customer's artwork decision on an
    engineering-APPROVED revision; the engineering approver of that revision never decides it."""

    required_action = ARTWORK

    def post(self, request: Request, cliche_revision_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ClicheArtworkDecisionRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            cliches.decide_cliche_artwork(
                caller,
                cliche_revision_id,
                approve=data["decision"] == "APPROVE",
                expected_version=expected,
                note=data.get("note", ""),
                evidence_document_revision_id=data.get("evidence_document_revision_id"),
                request_id=rid,
            )
            r = ClicheRevision.objects.get(pk=cliche_revision_id)
            return stored(200, S.cliche_revision(r), r.row_version)

        return write(self, run)


class ClicheConflictsView(Phase03View):
    required_action = CLICHE_READ

    def get(self, request: Request) -> Response:
        qs = scoped(self, ClicheConflict.objects.all())
        status = query_choice(request, "status", ClicheConflictStatus.values)
        if status:
            qs = qs.filter(status=status)
        qs = apply_search(request, qs, "cliche_code")
        return paginate_batch(request, self, qs, _rows(S.conflict), ordering=NEWEST)


class ClicheConflictView(Phase03View):
    required_action = CLICHE_READ

    def get(self, request: Request, cliche_conflict_id: uuid.UUID) -> Response:
        c = object_or_404(self, ClicheConflict.objects.all(), cliche_conflict_id)
        return etag_response(S.conflict(c), c.row_version)


class ResolveClicheConflictView(Phase03View):
    """DEC-009 A: KEEP_AS_SEPARATE with a new distinct code per variant; other resolutions / dismissal are not
    decided (409 RULE_NOT_APPROVED ``CLICHE_RESOLUTION_NOT_DECIDED``)."""

    required_action = CLICHE_APPROVE

    def post(self, request: Request, cliche_conflict_id: uuid.UUID) -> Response:
        expected = if_match(self)
        data = body_of(request, "ClicheConflictResolveRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            renames = {str(x["cliche_id"]): x["cliche_code"] for x in data.get("new_codes") or []}
            c = cliches.resolve_cliche_conflict(
                caller,
                cliche_conflict_id,
                resolution=data["resolution"],
                expected_version=expected,
                new_codes=renames,
                note=data.get("note", ""),
                request_id=rid,
            )
            c.refresh_from_db()
            return stored(200, S.conflict(c), c.row_version)

        return write(self, run)


# ======================================================================================= jigs, skiving
class JigsView(Phase03View):
    required_action = JIG_READ
    write_action = JIG_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, Jig.objects.all())
        status = query_choice(request, "status", ToolStatus.values)
        if status:
            qs = qs.filter(status=status)
        style_rev = query_uuid(request, "style_revision_id")
        if style_rev is not None:
            qs = qs.filter(style_revision_id=style_rev)
        jig_type = request.query_params.get("jig_type")
        if jig_type is not None:  # exact text label (REV-0344: the type filter of page 13 runs on the server)
            if not 1 <= len(jig_type) <= 64:
                raise ValidationFailed(errors=[FieldError("jig_type", "OUT_OF_RANGE")])
            qs = qs.filter(jig_type=jig_type)
        qs = apply_search(request, qs, "name_fa", "jig_type")
        return paginate_batch(request, self, qs, S.jigs_many, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "JigCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            j = tools.create_jig(
                caller,
                style_revision_id=data["style_revision_id"],
                jig_type=data["jig_type"],
                name_fa=data["name_fa"],
                request_id=rid,
            )
            j.refresh_from_db()
            return stored(201, S.jig(j), j.row_version)

        return write(self, run)


class JigCountsView(Phase03View):
    """Page 13 KPI cards. «آمادگی برای خط» = ACTIVE jig with at least one AVAILABLE copy (UI binding 8.7)."""

    required_action = JIG_READ

    def get(self, request: Request) -> Response:
        self.in_scope()
        rows = Jig.objects.all()
        available = ToolInstance.objects.filter(tool_kind="JIG", condition=ToolCondition.AVAILABLE).values(
            "tool_id"
        )
        body = {
            "jigs": {
                "total": rows.count(),
                "by_status": _counts(rows, "status", ToolStatus.values),
                # every stored type label with its count: the options of the page-13 type filter (REV-0344)
                "by_type": {
                    t: int(n)
                    for t, n in rows.values_list("jig_type")
                    .annotate(n=Count("pk"))
                    .order_by("jig_type")
                    .values_list("jig_type", "n")
                },
            },
            "ready_for_line": rows.filter(status=ToolStatus.ACTIVE, pk__in=available).count(),
            "awaiting_approval": JigRevision.objects.filter(status="SUBMITTED").count(),
            "as_of": utc_req(db_now()),
        }
        return Response(body, headers={"Cache-Control": "no-store"})


class JigView(Phase03View):
    required_action = JIG_READ

    def get(self, request: Request, jig_id: uuid.UUID) -> Response:
        j = object_or_404(self, Jig.objects.all(), jig_id)
        return etag_response(S.jig(j), j.row_version)


class JigRevisionsView(Phase03View):
    required_action = JIG_READ
    write_action = JIG_MANAGE

    def get(self, request: Request, jig_id: uuid.UUID) -> Response:
        object_or_404(self, Jig.objects.all(), jig_id)
        qs = JigRevision.objects.filter(jig_id=jig_id)
        return paginate_batch(request, self, qs, _rows(S.jig_revision), ordering=("-revision_no",))

    def post(self, request: Request, jig_id: uuid.UUID) -> Response:
        return _create_revision(self, "jig", jig_id, "JigRevisionCreateRequest")


SubmitJigRevisionView = revision_action("jig", "submit", "jig_revision_id")
ApproveJigRevisionView = revision_action("jig", "approve", "jig_revision_id")
RejectJigRevisionView = revision_action("jig", "reject", "jig_revision_id")


class SkivingPlansView(Phase03View):
    required_action = SKIVING_READ
    write_action = SKIVING_MANAGE

    def get(self, request: Request) -> Response:
        qs = scoped(self, SkivingPlan.objects.all())
        status = query_choice(request, "status", ToolStatus.values)
        if status:
            qs = qs.filter(status=status)
        style_rev = query_uuid(request, "style_revision_id")
        if style_rev is not None:
            qs = qs.filter(style_revision_id=style_rev)
        qs = apply_search(request, qs, "piece_label")
        return paginate_batch(request, self, qs, S.skiving_plans_many, ordering=NEWEST)

    def post(self, request: Request) -> Response:
        data = body_of(request, "SkivingPlanCreateRequest")

        def run(caller: Caller, rid: uuid.UUID, uow: UnitOfWork) -> StoredResponse:
            p = tools.create_skiving_plan(
                caller,
                style_revision_id=data["style_revision_id"],
                piece_label=data["piece_label"],
                material_ref=data.get("material_ref", ""),
                request_id=rid,
            )
            p.refresh_from_db()
            return stored(201, S.skiving_plan(p), p.row_version)

        return write(self, run)


class SkivingPlanView(Phase03View):
    required_action = SKIVING_READ

    def get(self, request: Request, skiving_plan_id: uuid.UUID) -> Response:
        p = object_or_404(self, SkivingPlan.objects.all(), skiving_plan_id)
        return etag_response(S.skiving_plan(p), p.row_version)


class SkivingRevisionsView(Phase03View):
    required_action = SKIVING_READ
    write_action = SKIVING_MANAGE

    def get(self, request: Request, skiving_plan_id: uuid.UUID) -> Response:
        object_or_404(self, SkivingPlan.objects.all(), skiving_plan_id)
        qs = SkivingRevision.objects.filter(skiving_plan_id=skiving_plan_id)
        return paginate_batch(request, self, qs, S.skiving_revisions_many, ordering=("-revision_no",))

    def post(self, request: Request, skiving_plan_id: uuid.UUID) -> Response:
        return _create_revision(self, "skiving", skiving_plan_id, "SkivingRevisionCreateRequest")


SubmitSkivingRevisionView = revision_action("skiving", "submit", "skiving_revision_id")
ApproveSkivingRevisionView = revision_action("skiving", "approve", "skiving_revision_id")
RejectSkivingRevisionView = revision_action("skiving", "reject", "skiving_revision_id")

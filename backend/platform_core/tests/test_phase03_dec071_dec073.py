"""PHASE_03 / 03.6: two decisions applied PROVISIONAL (DEC-068 default, 2026-12-16). Synthetic data only.

* DEC-073 (a): ``engineering_approver`` re-queues a FAILED DXF extraction run as a new attempt (max 3):
  engine (attempt chain, refusals, audit + outbox, runner, DB guard) and ``retryExtractionRun`` over HTTP
  (role matrix v3.2, If-Match, idempotent replay, second re-queue refused, 4th attempt refused).
* DEC-071 (b): die-code rule create / golden run / activate as MFA-protected API operations of
  ``engineering.die_code.issue`` with the two-person rule (creator != activator), ETag / If-Match, idempotent
  replay, wrong role / missing MFA / same person refused; the golden run names an APPLIED tracker batch only.
"""

from __future__ import annotations

import tempfile
import uuid
from datetime import timedelta
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from platform_core.devtools import phase03_factories as f3
from platform_core.devtools.engine_fixtures import give_role, person
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase02_factories import product_type
from platform_core.engine.errors import AccessDenied, StateTransitionNotAllowed, VersionConflict
from platform_core.engineering import dxf, dxf_jobs, dxf_parse
from platform_core.engineering.models import DieCodeRuleRevision, DxfExtractionRun
from platform_core.identity.models import User
from platform_core.models import AuditEvent, OutboxEvent

from . import openapi_contract as oc
from .phase01_api import body, code, get, idem, if_match, post, session_client
from .test_phase03_engine_services import drawing, dxf_revision, loader_for

E = "/engineering"
FAST = dxf_jobs.RunnerPolicy(base=timedelta(milliseconds=1), cap=timedelta(milliseconds=2))
RETRY = f"{E}/extraction-runs/{{extraction_run_id}}/retry"
RULES = f"{E}/die-code-rules"
RULE = f"{E}/die-code-rules/{{die_code_rule_id}}"
GOLDEN = f"{E}/die-code-rules/{{die_code_rule_id}}/golden-run"
ACTIVATE = f"{E}/die-code-rules/{{die_code_rule_id}}/activate"


# ---------------------------------------------------------------------------------------------- helpers
def _queued(who: Who, data: bytes) -> DxfExtractionRun:
    art = dxf.register_dxf_artifact(
        who.caller,
        document_revision_id=dxf_revision(who.user, data).pk,
        purpose="DIE",
        loader=loader_for(data),
    )[0]
    return dxf.start_extraction(who.caller, art.pk)[0]


def _fail(run: DxfExtractionRun) -> DxfExtractionRun:
    """Execute the queued run with other bytes: FAILED ``SOURCE_HASH_MISMATCH`` (permanent, no candidate)."""
    out = dxf_jobs.run_one(run.pk, loader=loader_for(drawing(7)), policy=FAST, sleep=lambda _s: None)
    assert out.state == "FAILED" and out.error_code == "SOURCE_HASH_MISMATCH"
    return out


def _reason(exc: pytest.ExceptionInfo[Any]) -> str:
    return str(exc.value.errors[0].code)


# ============================================================================== DEC-073: engine (no HTTP)
@pytest.mark.django_db
class TestRetryEngine:
    @pytest.fixture(autouse=True)
    def _people(self) -> None:
        self.engo = holder("engineering_officer")
        self.enga = holder("engineering_approver")

    def test_retry_creates_attempt_two_audited_and_the_runner_executes_it(self) -> None:
        data = drawing(2)
        failed = _fail(_queued(self.engo, data))
        before = failed.row_version
        new = dxf.retry_extraction(self.enga.caller, failed.pk, expected_version=failed.row_version)
        assert (new.state, new.attempt_no, new.retry_of_id) == ("QUEUED", 2, failed.pk)
        assert (new.dxf_artifact_id, new.source_sha256, new.rule_version, new.parser_version) == (
            failed.dxf_artifact_id,
            failed.source_sha256,
            failed.rule_version,
            failed.parser_version,
        )
        failed.refresh_from_db()  # the failed run is untouched (FAILED stays terminal, error code kept)
        assert (failed.state, failed.error_code, failed.row_version) == (
            "FAILED",
            "SOURCE_HASH_MISMATCH",
            before,
        )
        audit = AuditEvent.objects.get(action="engineering.extraction_run.retry", resource_id=str(new.pk))
        assert audit.scope["retry_of_id"] == str(failed.pk)
        assert audit.scope["previous_error_code"] == "SOURCE_HASH_MISMATCH"
        assert audit.scope["via_role"] == "engineering_approver"
        ev = OutboxEvent.objects.get(
            event_type="engineering.extraction_run.requeued", aggregate_id=str(new.pk)
        )
        assert ev.payload == {
            "id": str(new.pk),
            "dxf_artifact_id": str(new.dxf_artifact_id),
            "state": "QUEUED",
            "attempt_no": 2,
            "retry_of_id": str(failed.pk),
        }
        # the runner picks the new attempt like any queued run; start_extraction returns the newest attempt
        done = dxf_jobs.run_one(new.pk, loader=loader_for(data), policy=FAST, sleep=lambda _s: None)
        assert done.state == "SUCCEEDED" and done.candidate_count == 2
        again, existed = dxf.start_extraction(self.engo.caller, new.dxf_artifact_id)
        assert existed and again.pk == new.pk

    def test_at_most_three_attempts_the_fourth_is_refused(self) -> None:
        run = _fail(_queued(self.engo, drawing(1)))
        for n in (2, 3):
            run = _fail(dxf.retry_extraction(self.enga.caller, run.pk, expected_version=run.row_version))
            assert run.attempt_no == n
        with pytest.raises(StateTransitionNotAllowed) as exc:
            dxf.retry_extraction(self.enga.caller, run.pk, expected_version=run.row_version)
        assert _reason(exc) == "EXTRACTION_ATTEMPTS_EXHAUSTED"
        artifact_runs = DxfExtractionRun.objects.filter(dxf_artifact_id=run.dxf_artifact_id)
        assert sorted(artifact_runs.values_list("attempt_no", flat=True)) == [1, 2, 3]
        # the DB refuses a 4th attempt too (CHECK), even when written around the engine
        with (
            pytest.raises(IntegrityError, match="ck_engineering_dxf_run_attempt_range"),
            transaction.atomic(),
        ):
            DxfExtractionRun.objects.create(
                dxf_artifact_id=run.dxf_artifact_id,
                source_sha256=run.source_sha256,
                rule_version=run.rule_version,
                parser_version=run.parser_version,
                attempt_no=4,
                retry_of=run,
                created_by_id=run.created_by_id,
                updated_by_id=run.created_by_id,
            )

    def test_refusals_not_failed_already_retried_parser_changed_role_and_version(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        queued = _queued(self.engo, drawing(1))
        with pytest.raises(StateTransitionNotAllowed) as exc:
            dxf.retry_extraction(self.enga.caller, queued.pk, expected_version=queued.row_version)
        assert _reason(exc) == "RUN_NOT_FAILED"
        failed = _fail(queued)
        # wrong role: the officer queues runs but never re-queues a failed one (matrix v3.2: ENGA only)
        with pytest.raises(AccessDenied):
            dxf.retry_extraction(self.engo.caller, failed.pk, expected_version=failed.row_version)
        with pytest.raises(VersionConflict):
            dxf.retry_extraction(self.enga.caller, failed.pk, expected_version=failed.row_version + 5)
        monkeypatch.setattr(dxf_parse, "parser_version", lambda: "syn-parser-next")
        with pytest.raises(StateTransitionNotAllowed) as exc:
            dxf.retry_extraction(self.enga.caller, failed.pk, expected_version=failed.row_version)
        assert _reason(exc) == "RETRY_PARSER_CHANGED"
        monkeypatch.undo()
        dxf.retry_extraction(self.enga.caller, failed.pk, expected_version=failed.row_version)
        with pytest.raises(StateTransitionNotAllowed) as exc:
            dxf.retry_extraction(self.enga.caller, failed.pk, expected_version=failed.row_version)
        assert _reason(exc) == "RUN_ALREADY_RETRIED"
        assert DxfExtractionRun.objects.filter(retry_of=failed).count() == 1

    def test_db_guard_chain_and_frozen_attempt(self) -> None:
        queued = _queued(self.engo, drawing(1))
        common = {
            "dxf_artifact_id": queued.dxf_artifact_id,
            "source_sha256": queued.source_sha256,
            "rule_version": queued.rule_version,
            "parser_version": queued.parser_version,
            "created_by_id": queued.created_by_id,
            "updated_by_id": queued.created_by_id,
        }
        # a re-queued run must continue a FAILED run (trigger), attempt 2+ needs a predecessor (CHECK)
        with (
            pytest.raises(IntegrityError, match="ck_engineering_dxf_run_retry_of_failed"),
            transaction.atomic(),
        ):
            DxfExtractionRun.objects.create(attempt_no=2, retry_of=queued, **common)
        with (
            pytest.raises(IntegrityError, match="ck_engineering_dxf_run_attempt_chain"),
            transaction.atomic(),
        ):
            DxfExtractionRun.objects.create(attempt_no=2, **common)
        failed = _fail(queued)
        with (
            pytest.raises(IntegrityError, match="ck_engineering_dxf_run_retry_of_failed"),
            transaction.atomic(),
        ):
            DxfExtractionRun.objects.create(attempt_no=3, retry_of=failed, **common)  # must be attempt 2
        fresh = _queued(self.engo, drawing(2))  # a live (QUEUED) row: only the attempt guard can refuse
        with (
            pytest.raises(IntegrityError, match="ck_engineering_dxf_run_attempt_frozen"),
            transaction.atomic(),
        ):
            DxfExtractionRun.objects.filter(pk=fresh.pk).update(attempt_no=2, retry_of=failed)


# =========================================================================================== HTTP (both)
def _holder(*roles: str) -> User:
    u = person()
    for r in roles:
        give_role(u, r)
    return u


def _ok(r: Any, tpl: str, status: int, method: str = "post") -> dict[str, Any]:
    assert r.status_code == status, (tpl, r.status_code, r.content[:600])
    oc.validate_response(tpl, method, r)
    out: dict[str, Any] = body(r)
    return out


def _refused(r: Any, tpl: str, status: int, top: str, reason: str | None = None) -> None:
    assert r.status_code == status and code(r) == top, (tpl, r.status_code, r.content[:600])
    if reason is not None:
        assert body(r)["errors"][0]["code"] == reason, body(r)
    oc.validate_response(tpl, "post", r)


def _p(tpl: str, **ids: Any) -> str:
    return tpl.format(**{k: str(v) for k, v in ids.items()})


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_http_retry_extraction_run_matrix_if_match_replay_and_limit() -> None:
    from platform_core.devtools.engine_fixtures import caller

    engo, enga, owner, employee = (
        _holder("engineering_officer"),
        _holder("engineering_approver"),
        _holder("owner_admin"),
        _holder("employee"),
    )
    failed = _fail(_queued(Who(engo, caller(engo, mfa=True)), drawing(1)))
    url = _p(RETRY, extraction_run_id=failed.pk)
    c = {
        k: session_client(u) for k, u in (("engo", engo), ("enga", enga), ("owner", owner), ("emp", employee))
    }
    # matrix v3.2: engineering_approver only
    for who in ("engo", "owner", "emp"):
        _refused(post(c[who], url, {}, **if_match(failed.row_version)), RETRY, 403, "ACCESS_DENIED")
    _refused(post(c["enga"], url, {}, **idem()), RETRY, 428, "PRECONDITION_REQUIRED")
    _refused(post(c["enga"], url, {}, **if_match(failed.row_version + 3)), RETRY, 412, "VERSION_CONFLICT")
    key = idem()
    r1 = post(c["enga"], url, {}, **if_match(failed.row_version, **key))
    run2 = _ok(r1, RETRY, 202)
    assert (run2["state"], run2["attempt_no"], run2["retry_of_id"]) == ("QUEUED", 2, str(failed.pk))
    assert r1["ETag"] == f'"{run2["row_version"]}"'
    replay = post(c["enga"], url, {}, **if_match(failed.row_version, **key))
    assert _ok(replay, RETRY, 202) == run2 and replay["Idempotent-Replayed"] == "true"
    assert DxfExtractionRun.objects.filter(retry_of=failed).count() == 1  # one effect
    _refused(
        post(c["enga"], url, {}, **if_match(failed.row_version)),
        RETRY,
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "RUN_ALREADY_RETRIED",
    )
    got = get(
        c["engo"],
        _p(f"{E}/extraction-runs/{{extraction_run_id}}", extraction_run_id=run2["extraction_run_id"]),
    )
    assert _ok(got, f"{E}/extraction-runs/{{extraction_run_id}}", 200, "get")["retry_of_id"] == str(failed.pk)
    # attempt 2 and 3 fail too: the 4th attempt is refused with the registered reason
    run = _fail(DxfExtractionRun.objects.get(pk=run2["extraction_run_id"]))
    r3 = _ok(
        post(c["enga"], _p(RETRY, extraction_run_id=run.pk), {}, **if_match(run.row_version)),
        RETRY,
        202,
    )
    run = _fail(DxfExtractionRun.objects.get(pk=r3["extraction_run_id"]))
    assert run.attempt_no == 3
    _refused(
        post(c["enga"], _p(RETRY, extraction_run_id=run.pk), {}, **if_match(run.row_version)),
        RETRY,
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "EXTRACTION_ATTEMPTS_EXHAUSTED",
    )
    assert AuditEvent.objects.filter(action="engineering.extraction_run.retry").count() == 2
    assert OutboxEvent.objects.filter(event_type="engineering.extraction_run.requeued").count() == 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_http_die_code_rule_create_golden_activate_mfa_two_person_and_replay() -> None:
    maker, checker = _holder("engineering_approver"), _holder("engineering_approver")
    engo, owner = _holder("engineering_officer"), _holder("owner_admin")
    cm, ck = session_client(maker), session_client(checker)
    ptype = product_type()
    with tempfile.TemporaryDirectory() as tmp:
        batch = f3.golden_tracker_batch(tmp, ptype.label_fa, "07")
    payload = {
        "prefix_segment": f3.SYN_PREFIX,
        "seq_scope": "PRODUCT",
        "type_segments": [{"product_type_id": str(ptype.pk), "type_segment": "07"}],
        "source_workbook_sha256": batch.file_sha256,
    }
    # wrong role (officer; owner holds no die_code.issue cell, DEC-062) and missing fresh MFA
    for u in (engo, owner):
        _refused(post(session_client(u), RULES, payload, **idem()), RULES, 403, "ACCESS_DENIED")
    _refused(post(session_client(maker, mfa=False), RULES, payload, **idem()), RULES, 401, "MFA_REQUIRED")
    dup = {**payload, "type_segments": payload["type_segments"] * 2}
    _refused(post(cm, RULES, dup, **idem()), RULES, 400, "VALIDATION_FAILED", "DUPLICATE_ITEM")
    bad = {**payload, "prefix_segment": "12a4"}
    _refused(post(cm, RULES, bad, **idem()), RULES, 400, "VALIDATION_FAILED")
    unknown = {**payload, "type_segments": [{"product_type_id": str(uuid.uuid4()), "type_segment": "07"}]}
    _refused(post(cm, RULES, unknown, **idem()), RULES, 404, "NOT_FOUND")
    # create (maker) + idempotent replay: one revision
    key = idem()
    r = post(cm, RULES, payload, **key)
    rule = _ok(r, RULES, 201)
    assert rule["status"] == "DRAFT" and rule["created_by"] == str(maker.pk) and rule["activated_by"] is None
    assert "prefix_segment" not in rule and "type_segments" not in rule  # server data never returned
    replay = post(cm, RULES, payload, **key)
    assert _ok(replay, RULES, 201) == rule and replay["Idempotent-Replayed"] == "true"
    other = post(cm, RULES, {**payload, "prefix_segment": "9998"}, **key)
    assert other.status_code == 422 and code(other) == "IDEMPOTENCY_KEY_REUSED"
    assert DieCodeRuleRevision.objects.filter(pk=rule["die_code_rule_id"]).count() == 1
    rid = rule["die_code_rule_id"]
    g = get(cm, _p(RULE, die_code_rule_id=rid))
    assert _ok(g, RULE, 200, "get") == rule and g["ETag"] == f'"{rule["row_version"]}"'
    gurl, aurl = _p(GOLDEN, die_code_rule_id=rid), _p(ACTIVATE, die_code_rule_id=rid)
    # activation before the golden run: refused (no server-side golden run)
    _refused(
        post(ck, aurl, {}, **if_match(rule["row_version"])),
        ACTIVATE,
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "GOLDEN_SOURCE_MISMATCH",
    )
    # golden run: only an APPLIED tracker batch; MFA; If-Match
    _refused(
        post(cm, gurl, {"import_batch_id": str(uuid.uuid4())}, **if_match(rule["row_version"])),
        GOLDEN,
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "GOLDEN_BATCH_NOT_APPLIED",
    )
    gbody = {"import_batch_id": str(batch.pk)}
    _refused(
        post(session_client(maker, mfa=False), gurl, gbody, **if_match(rule["row_version"])),
        GOLDEN,
        401,
        "MFA_REQUIRED",
    )
    _refused(post(cm, gurl, gbody, **if_match(rule["row_version"] + 9)), GOLDEN, 412, "VERSION_CONFLICT")
    gkey = idem()
    golden = _ok(post(cm, gurl, gbody, **if_match(rule["row_version"], **gkey)), GOLDEN, 200)
    assert (golden["golden_total"], golden["golden_matched"], golden["golden_skipped"]) == (2, 2, 0)
    assert golden["golden_batch_id"] == str(batch.pk) and golden["row_version"] > rule["row_version"]
    replay = post(cm, gurl, gbody, **if_match(rule["row_version"], **gkey))
    assert _ok(replay, GOLDEN, 200) == golden and replay["Idempotent-Replayed"] == "true"
    v = golden["row_version"]
    # two-person rule: the creator never activates; officer / owner never; no MFA never
    _refused(
        post(cm, aurl, {}, **if_match(v)),
        ACTIVATE,
        403,
        "SELF_APPROVAL_FORBIDDEN",
        "ACTIVATOR_IS_MAKER",
    )
    for u in (engo, owner):
        _refused(post(session_client(u), aurl, {}, **if_match(v)), ACTIVATE, 403, "ACCESS_DENIED")
    _refused(
        post(session_client(checker, mfa=False), aurl, {}, **if_match(v)),
        ACTIVATE,
        401,
        "MFA_REQUIRED",
    )
    _refused(post(ck, aurl, {}, **if_match(v - 1)), ACTIVATE, 412, "VERSION_CONFLICT")
    akey = idem()
    active = _ok(post(ck, aurl, {}, **if_match(v, **akey)), ACTIVATE, 200)
    assert active["status"] == "ACTIVE" and active["activated_by"] == str(checker.pk)
    replay = post(ck, aurl, {}, **if_match(v, **akey))
    assert _ok(replay, ACTIVATE, 200) == active and replay["Idempotent-Replayed"] == "true"
    _refused(
        post(ck, aurl, {}, **if_match(active["row_version"])),
        ACTIVATE,
        409,
        "STATE_TRANSITION_NOT_ALLOWED",
        "STATE_NOT_ALLOWED",
    )
    for action, n in (
        ("engineering.die_code_rule.create", 1),
        ("engineering.die_code_rule.golden", 1),
        ("engineering.die_code_rule.activate", 1),
    ):
        assert AuditEvent.objects.filter(action=action, resource_id=rid).count() == n, action
    for event in ("created", "golden_recorded", "activated"):
        assert (
            OutboxEvent.objects.filter(
                event_type=f"engineering.die_code_rule.{event}", aggregate_id=rid
            ).count()
            == 1
        ), event
    listed = _ok(get(cm, RULES), RULES, 200, "get")
    assert [x["die_code_rule_id"] for x in listed["items"] if x["status"] == "ACTIVE"] == [rid]

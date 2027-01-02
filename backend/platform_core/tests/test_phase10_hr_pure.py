"""PHASE_10 / 10.3 HR engine without a database: the pay vault, the labour rate calculation, machines and
reasons. SYNTHETIC values only; expected numbers are computed by hand in the comment next to them."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from importlib import import_module
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from platform_core.engine.errors import DependencyUnavailable, EngineContractError, ErrorCode
from platform_core.hr import labour, machines, pay, policy, refusals, vault
from platform_core.hr.labour import MemberInput
from platform_core.hr.models import DECISION_STAGES
from platform_core.identity import crypto

D = Decimal
DAY = dt.date(2020, 2, 1)


def uid(n: int) -> uuid.UUID:
    return uuid.UUID(int=n)


# ------------------------------------------------------------------------------------------------ vault
@given(st.decimals(min_value=0, max_value=D("999999999999999999.9999"), places=4))
def test_a_pay_value_is_always_64_bytes_and_comes_back(value: Decimal) -> None:
    ref, blob = vault.seal(value, uid(1))
    assert len(vault.plaintext(value)) == 32 and len(blob) == 64
    assert vault.unseal(memoryview(blob), key_ref=ref, request_id=uid(1)) == value


def test_the_plaintext_is_the_documented_form() -> None:
    assert vault.plaintext(D(1)) == b"000000000000000000000000001.0000"
    for bad in (D("-1"), D("-0"), D("0.00001"), D(10) ** 18, D("NaN"), D("Infinity")):
        with pytest.raises(EngineContractError) as info:
            vault.plaintext(bad)
        assert str(bad) not in str(info.value)


def test_a_ciphertext_belongs_to_its_request() -> None:
    ref, blob = vault.seal(D(5), uid(1))
    with pytest.raises(EngineContractError):
        vault.unseal(blob, key_ref=ref, request_id=uid(2))
    other_ref, other = crypto.encrypt(b"5", aad=b"hr_pay:" + str(uid(1)).encode())
    with pytest.raises(EngineContractError):  # authentic, but not of the fixed length
        vault.unseal(other, key_ref=other_ref, request_id=uid(1))


def test_no_key_or_a_key_name_the_table_refuses_stores_nothing(settings: Any) -> None:
    settings.ALEEKHAN_DATA_KEYS = {"1key": b"k" * 32}
    settings.ALEEKHAN_DATA_KEY_CURRENT = "1key"
    with pytest.raises(DependencyUnavailable):
        vault.seal(D(5), uid(1))
    settings.ALEEKHAN_DATA_KEYS = {}
    for call in (lambda: vault.seal(D(5), uid(1)), lambda: _prints({"a": 1})):
        with pytest.raises(DependencyUnavailable):
            call()


def _prints(body: dict[str, Any], actor: int = 1, key: int = 2) -> tuple[str, ...]:
    return vault.fingerprints(body, actor_id=uid(actor), key=uid(key))


def test_a_fingerprint_belongs_to_the_key_the_person_and_the_request(settings: Any) -> None:
    body = {"proposed_salary_value": "5", "reason": "x"}
    (first,) = _prints(body)
    assert _prints(dict(reversed(body.items()))) == (first,)
    others = {_prints({**body, "proposed_salary_value": "6"}), _prints(body, actor=9), _prints(body, key=9)}
    assert len(others) == 3 and (first,) not in others
    assert _prints({"reason": "\ud800"})  # refused later by its own field, not here
    old = dict(settings.ALEEKHAN_DATA_KEYS)
    settings.ALEEKHAN_DATA_KEYS = {**old, "test-key-2": b"k" * 32}
    settings.ALEEKHAN_DATA_KEY_CURRENT = "test-key-2"
    newer, older = _prints(body)
    assert older == first and newer.startswith("test-key-2:")
    with pytest.raises(DependencyUnavailable):
        crypto.keyed_digest(b"x", purpose=b"x", key_ref="gone")


# ------------------------------------------------------------------------------------------------ labour rate
def _member(n: int, salary: str, minutes: str) -> MemberInput:
    return MemberInput(uid(n), uid(100 + n), D(minutes), D(salary))


def _run(*members: MemberInput, **over: Any) -> labour.RunResult:
    data: dict[str, Any] = {"resource_class_id": uid(50), "pay_as_of": DAY, "rule_version": "syn-1", **over}
    return labour.calculate(members, **data)


def test_golden_group_rate() -> None:
    a, b = _member(1, "300", "20"), _member(2, "100", "10.5")
    got = _run(a, b)
    # (300 + 100) / (20 + 10.5) = 400 / 30.5 = 13.11475...
    assert (got.member_count, got.total_minutes, got.amount_rial) == (2, D("30.5"), D("13.1148"))
    assert _run(b, a) == got


def test_the_run_hash_covers_ids_and_minutes_but_never_pay() -> None:
    first = _run(_member(1, "300", "20")).input_hash
    assert _run(_member(1, "301", "20.000000")).input_hash == first
    others = {
        _run(_member(1, "300", "21")).input_hash,
        _run(_member(2, "300", "20")).input_hash,
        _run(_member(1, "300", "20"), rule_version="syn-2").input_hash,
        _run(_member(1, "300", "20"), pay_as_of=dt.date(2020, 2, 2)).input_hash,
        _run(_member(1, "300", "20"), resource_class_id=uid(51)).input_hash,
    }
    assert len(others | {first}) == 6


def test_a_run_refuses_a_double_member_and_minutes_the_table_cannot_hold() -> None:
    for members in ((), (_member(1, "1", "1"), _member(1, "1", "1")), (_member(1, "1", "0.0000001"),)):
        with pytest.raises(ValueError, match=r"member|minutes"):
            _run(*members)
    with pytest.raises(ValueError, match="minutes are positive"):
        _run(_member(1, "1", "0"))


def test_pay_and_rate_are_not_in_a_repr() -> None:
    one = _member(1, "987654", "20")
    assert "987654" not in repr(one) and "49382" not in repr(_run(one))  # 987654 / 20 = 49382.7


# ------------------------------------------------------------------------------------------------ contracts
def test_machines_stages_and_reasons_match_the_database_and_the_error_codes() -> None:
    m1002: Any = import_module("platform_core.migrations.1002_phase10_db_guards")
    m1012: Any = import_module("platform_core.migrations.1012_phase10_pay_cancellation")
    edges = {t: tuple(m1002.LIFECYCLES[t]) for t in machines.EDGES}
    assert edges[m1012.REQUEST] == m1012.EDGES and m1002.TERMINAL[m1012.REQUEST] == m1012.TERMINAL
    assert machines.EDGES == edges | {m1012.REQUEST: (*m1012.EDGES, m1012.NEW_EDGE)}
    assert set(pay.STAGE_PERMISSION) == set(pay._NEXT) == set(DECISION_STAGES)
    for stage, after in pay._NEXT.items():
        assert machines.PAY.can(stage, after) and machines.PAY.can(stage, "REJECTED")
    assert set(refusals.REASON_CODE) == set(refusals.H10)
    for reason, code in refusals.REASON_CODE.items():
        with pytest.raises(Exception, match=r".*") as info:
            refusals.refuse(reason, field="x")
        exc: Any = info.value
        assert exc.code == code and [e.code for e in exc.errors] == [reason.value]
        assert (exc.decision_id == "DEC-000") is (code == ErrorCode.RULE_NOT_APPROVED)


def test_no_skill_scale_is_shipped() -> None:
    assert policy.SKILL_LEVELS is None

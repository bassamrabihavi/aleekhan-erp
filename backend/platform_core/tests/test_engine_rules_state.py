"""Rule gate (RULE_NOT_APPROVED), generic state machine, outbox machine golden, redaction properties."""

from __future__ import annotations

import json
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from platform_core.engine import rules
from platform_core.engine.errors import RuleNotApproved, StateTransitionNotAllowed
from platform_core.engine.outbox import OUTBOX_DELIVERY_MACHINE
from platform_core.engine.redaction import REDACTED, is_sensitive_key, redact, sensitive_paths
from platform_core.engine.state import StateMachine

GOLDEN_DIR = Path(__file__).parent / "golden"


# ------------------------------------------------------------------------------------------- rule gate
# PHASE_06 / 06.4: decisions applied as PROVISIONAL (DEC-068 default) in control/decisions/DECISION_LOG.md
# whose implementation was reviewed; a reviewed commit adds a line here (removing it closes the gate again).
# 06.8: none left of PHASE_06 - DEC-015 (a) was confirmed by the employer (APPROVED 2026-12-23 10:32 UTC)
# 11.6: DEC-135 was confirmed by the employer (APPROVED 2026-12-24 08:23 UTC)
# 11.8: DEC-144 was confirmed by the employer (APPROVED 2026-12-27 05:09 UTC)
# 11.8: DEC-139 was confirmed by the employer (APPROVED 2026-12-30 13:17 UTC); none is left
PROVISIONAL_DEC068: set[str] = set()
# decisions APPROVED by the employer (DECISION_LOG.csv) whose implementation is in the reviewed commit, with
# the approved option: DEC-095 (c) 2026-12-22 13:33 UTC (06.4); DEC-015 (a) 10:32 UTC and DEC-016 (c)
# 11:30 UTC and DEC-097 (a) 11:46 UTC on 2026-12-23 (06.8); DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a)
# and DEC-106 (a) 04:34 .. 04:36 UTC on 2026-12-24 (06.8 final wiring)
APPROVED_BY_EMPLOYER = {
    "DEC-015": "option (a)",
    "DEC-016": "option (c)",
    "DEC-095": "option (c)",
    "DEC-097": "option (a)",
    "DEC-096": "option (a)",
    "DEC-098": "option (a)",
    "DEC-017": "option (b)",
    "DEC-101": "option (a)",
    "DEC-106": "option (a)",
    # PHASE_04 engine: DEC-011 (a) + the method sheet signed by Engineering and Production (2026-12-24 11:33
    # UTC)
    "DEC-011": "option (a)",
    # PHASE_11
    "DEC-110": "orders, serials, plan and stock without customer names",  # 11.3: 2026-12-22 16:47 UTC
    "DEC-111": "second person or owner, never the author",  # 11.3: card 2026-12-22 17:29 UTC
    "DEC-133": "option (a)",  # 11.3: card 2026-12-23 04:34 UTC
    "DEC-136": "option (a) five forms, second person approves",  # 11.4: 2026-12-23 11:30 UTC
    "DEC-137": "option (a) 90 days",  # 11.4: card 2026-12-23 06:07 UTC
    "DEC-135": "two people, never an author or who asked",  # 11.6: 2026-12-24 08:23 UTC
    "DEC-144": "option (a) the more specific scope wins",  # 11.8: card 2026-12-27 05:09 UTC
    "DEC-139": "option (a) owner and IT repeat, only the owner discards",  # 11.8: 2026-12-30 13:17 UTC
    "DEC-138": "option (a) a note with a link, nothing executes it",  # 11.8: 2026-12-30 16:14 UTC
}


def test_no_business_rule_approved_in_phase_00() -> None:
    """PHASE_00 Gate: code/die/stock and every other business rule stay locked; from 06.4 the registry opens
    only decisions APPROVED by the employer (labelled APPROVED with their option) or applied PROVISIONAL
    (DEC-068 default, labelled as such): 06.8 = DEC-015 (a), DEC-016 (c), DEC-095 (c), DEC-097 (a) and the
    final wiring DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a), all APPROVED;
    PHASE_04 engine = DEC-011 (signed method sheet), APPROVED;
    11.3 / 11.4 = DEC-110, DEC-111, DEC-133, DEC-136 and DEC-137, 11.6 = DEC-135, 11.8 = DEC-144,
    DEC-139 and DEC-138, all APPROVED."""
    assert set(rules.APPROVED_RULE_DECISIONS) == PROVISIONAL_DEC068 | set(APPROVED_BY_EMPLOYER)
    for decision in PROVISIONAL_DEC068:
        assert rules.APPROVED_RULE_DECISIONS[decision].startswith("PROVISIONAL (DEC-068 default)"), decision
    for decision, option in APPROVED_BY_EMPLOYER.items():
        note = rules.APPROVED_RULE_DECISIONS[decision]
        assert note.startswith(f"APPROVED {option}"), decision
        assert "PROVISIONAL" not in note, decision


def test_approved_rule_registry_is_immutable_at_runtime() -> None:
    """REV-0010: runtime code cannot insert an approval and unlock a rule."""
    registry: Any = rules.APPROVED_RULE_DECISIONS
    with pytest.raises(TypeError):
        registry["DEC-005"] = "sneaky"
    with pytest.raises((TypeError, AttributeError)):
        registry.update({"DEC-005": "sneaky"})
    with pytest.raises((TypeError, AttributeError)):
        registry.setdefault("DEC-005", "sneaky")
    assert not rules.is_rule_approved("DEC-005")


@pytest.mark.parametrize("decision_id", ["DEC-005", "DEC-006", "DEC-008", "DEC-099", "DEC-999"])
def test_require_approved_rule_blocks_unapproved(decision_id: str) -> None:
    with pytest.raises(RuleNotApproved) as exc:
        rules.require_approved_rule(decision_id, rule="synthetic.rule")
    assert exc.value.decision_id == decision_id
    assert exc.value.http_status == 409
    assert decision_id in exc.value.detail


@pytest.mark.parametrize("bad", ["", "DEC-5", "dec-005", "DEC-0005", "X"])
def test_malformed_decision_id_is_a_programming_error(bad: str) -> None:
    with pytest.raises(ValueError):
        rules.require_approved_rule(bad)
    with pytest.raises(ValueError):
        rules.rule_gated(bad)


def test_rule_gated_decorator_never_runs_body_until_approved(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    @rules.rule_gated("DEC-005")
    def issue_code(n: int) -> int:
        calls.append(n)
        return n

    with pytest.raises(RuleNotApproved):
        issue_code(1)
    assert calls == []
    # Simulates a future reviewed approval (test-only patch; there is no runtime toggle).
    monkeypatch.setattr(rules, "APPROVED_RULE_DECISIONS", MappingProxyType({"DEC-005": "synthetic approval"}))
    assert issue_code(2) == 2
    assert calls == [2]


# ------------------------------------------------------------------------------------------- state machine
SYNTH = StateMachine(
    name="synthetic.machine",
    states=frozenset({"A", "B", "C", "D"}),
    transitions={"A": frozenset({"B"}), "B": frozenset({"C", "D"}), "C": frozenset(), "D": frozenset({"A"})},
    rule_gates={("B", "D"): "DEC-012"},
)


@given(src=st.sampled_from(sorted(SYNTH.states)), dst=st.sampled_from(sorted(SYNTH.states)))
def test_state_machine_allows_exactly_listed_transitions(src: str, dst: str) -> None:
    listed = dst in SYNTH.transitions.get(src, frozenset())
    assert SYNTH.can(src, dst) is listed
    if not listed:
        with pytest.raises(StateTransitionNotAllowed):
            SYNTH.assert_transition(src, dst)
    elif (src, dst) in SYNTH.rule_gates:
        with pytest.raises(RuleNotApproved):
            SYNTH.assert_transition(src, dst)
    else:
        SYNTH.assert_transition(src, dst)


def test_state_machine_rejects_unknown_states_and_gates_on_undefined_edges() -> None:
    with pytest.raises(ValueError):
        StateMachine("x", frozenset({"A"}), {"A": frozenset({"Z"})})
    with pytest.raises(ValueError):
        StateMachine("x", frozenset({"A", "B"}), {"A": frozenset({"B"})}, rule_gates={("B", "A"): "DEC-001"})
    assert SYNTH.terminal_states == frozenset({"C"})


def test_outbox_machine_golden() -> None:
    golden = json.loads((GOLDEN_DIR / "outbox_delivery_machine.golden.json").read_text(encoding="utf-8"))
    actual = {
        "name": OUTBOX_DELIVERY_MACHINE.name,
        "transitions": {
            s: sorted(OUTBOX_DELIVERY_MACHINE.transitions[s]) for s in sorted(OUTBOX_DELIVERY_MACHINE.states)
        },
        "terminal_states": sorted(OUTBOX_DELIVERY_MACHINE.terminal_states),
    }
    golden.pop("_note")
    assert actual == golden


# ------------------------------------------------------------------------------------------- redaction
json_scalars = st.none() | st.booleans() | st.integers() | st.text(max_size=10)
json_keys = st.sampled_from(
    ["id", "name", "password", "Salary", "api_key", "footprint", "qty", "pin", "token_x"]
)
json_values = st.recursive(
    json_scalars,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(json_keys, inner, max_size=4),
    max_leaves=20,
)


def _leaks(value: Any) -> bool:
    return any(True for _ in sensitive_paths(value))


@given(value=json_values)
def test_redact_removes_every_sensitive_value_and_is_idempotent(value: Any) -> None:
    out = redact(value)
    assert redact(out) == out

    # every sensitive key survives but holds only the marker
    def check(v: Any) -> None:
        if isinstance(v, dict):
            for k, sub in v.items():
                if is_sensitive_key(k):
                    assert sub == REDACTED
                else:
                    check(sub)
        elif isinstance(v, list):
            for sub in v:
                check(sub)

    check(out)


def test_sensitive_key_matching() -> None:
    for key in (
        "password",
        "new_password",
        "Salary",
        "API-Key",
        "refresh_token",
        "otp",
        "PIN",
        "payroll_ref",
    ):
        assert is_sensitive_key(key), key
    for key in ("footprint", "pinned_at", "id", "quantity", "pinion", "spine"):
        assert not is_sensitive_key(key), key
    assert list(sensitive_paths({"a": [{"b": {"password": 1}}]})) == ["a[0].b.password"]
    assert not _leaks({"aggregate_id": "x", "qty": 1})

"""DEC-011: the time-study method sheet signed by Engineering and Production (1405/10/03; control/decisions/
DECISION_LOG.md 2026-12-24 11:33 UTC; signers' names and the photo are not kept in Git). Pure constants and
pure checks - the values are the signed sheet's, never a default chosen by the code.

1. a standard needs at least ``MIN_VALID_MEASUREMENTS`` valid (included) measurements from at least
   ``MIN_DISTINCT_OPERATORS`` different operators (the study-local ``operator_no``, never an identity,
   DEC-080);
2. basic time = the median of the included measurements;
3. unrated: no operator rating factor (``rating_method`` is ``UNRATED``; anything else is refused);
4. allowance on basic time: seated 5 %, standing 7 %, heavy or hot 7 %;
5. the head of engineering approves (``engineering.time_standard.approve``) and planning publishes
   (``engineering.time_standard.publish``, matrix v6.3 / migration 0062: planning_manager);
6. reuse of a time for other styles in engineering-approved groups (``time_groups.py``, migration
   0064, matrix v6.4: groups approved by the head of engineering; same operation code, no re-study cause);
7. an estimate may be stored, labelled «تخمین», never a delivery commitment;
8. re-study on a change of machine or tool, method, number of people or part shape; a material change
   alone does not need one.

The time policy (``TimePolicy``) is the sheet as data: a policy is approved only when it equals this sheet
(:func:`policy_matches_sheet`); a standard copies the allowance fraction of its class from the approved
policy.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from .time_models import AllowanceBasis, AllowanceClass, CentreMethod, RestudyCause

DEC_011: Final = "DEC-011"
UNRATED: Final = "UNRATED"
MIN_VALID_MEASUREMENTS: Final = 3
MIN_DISTINCT_OPERATORS: Final = 3
# item 4: the allowance row of each class, as a fraction of the basic time
ALLOWANCE: Final[Mapping[str, Decimal]] = {
    AllowanceClass.SEATED: Decimal("0.05"),
    AllowanceClass.STANDING: Decimal("0.07"),
    AllowanceClass.HEAVY_OR_HOT: Decimal("0.07"),
}
# item 4 applies the allowance to the basic time of the work of people; machine and wait durations are not a
# person's work and keep their basic (median) value
ALLOWANCE_DURATIONS: Final = ("person_min_per_unit", "setup_person_min_per_batch")
# item 1: the operator rule needs people - a wait has none, so it only needs the measurement count
OPERATOR_RULE_DURATIONS: Final = (
    "person_min_per_unit",
    "machine_min_per_unit",
    "setup_person_min_per_batch",
    "setup_machine_min_per_batch",
)
RESTUDY_CAUSES: Final = tuple(RestudyCause.values)
NO_RESTUDY: Final = ("MATERIAL",)  # item 8: a material change alone

SAMPLING_RULE: Final[Mapping[str, int]] = {
    "min_valid_measurements": MIN_VALID_MEASUREMENTS,
    "min_distinct_operators": MIN_DISTINCT_OPERATORS,
}
IMPACT_RULES: Final[Mapping[str, list[str]]] = {
    "restudy_on": list(RESTUDY_CAUSES),
    "no_restudy_on": list(NO_RESTUDY),
}


def sheet_policy_fields() -> dict[str, Any]:
    """The signed sheet as the fields of a ``TimePolicy`` (what Engineering types in; the UI pre-fills it)."""
    return {
        "decision_id": DEC_011,
        "sampling_rule": dict(SAMPLING_RULE),
        "centre_method": CentreMethod.MEDIAN.value,
        "rating_method": UNRATED,
        "allowance_basis": AllowanceBasis.PCT_OF_BASIC.value,
        "allowance_rows": [{"condition": str(c), "fraction": str(f)} for c, f in ALLOWANCE.items()],
        "impact_rules": {k: list(v) for k, v in IMPACT_RULES.items()},
    }


def _fraction(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def allowance_table(rows: Sequence[Any]) -> dict[str, Decimal] | None:
    """``{class: fraction}`` of policy rows ``{"condition", "fraction"}``; ``None`` if a row is malformed or a
    class repeats."""
    out: dict[str, Decimal] = {}
    for row in rows or []:
        if not isinstance(row, Mapping):
            return None
        cond, frac = row.get("condition"), _fraction(row.get("fraction"))
        if not isinstance(cond, str) or frac is None or cond in out:
            return None
        out[cond] = frac
    return out


def policy_mismatches(
    *,
    decision_id: str,
    sampling_rule: Mapping[str, Any],
    centre_method: str | None,
    rating_method: str,
    allowance_basis: str | None,
    allowance_rows: Sequence[Any],
    impact_rules: Mapping[str, Any],
) -> list[str]:
    """The fields of a policy that differ from the signed sheet (empty = it is the sheet)."""
    bad: list[str] = []
    if decision_id != DEC_011:
        bad.append("decision_id")
    if dict(sampling_rule or {}) != dict(SAMPLING_RULE):
        bad.append("sampling_rule")
    if centre_method != CentreMethod.MEDIAN:
        bad.append("centre_method")
    if rating_method != UNRATED:
        bad.append("rating_method")
    if allowance_basis != AllowanceBasis.PCT_OF_BASIC:
        bad.append("allowance_basis")
    if allowance_table(allowance_rows) != dict(ALLOWANCE):
        bad.append("allowance_rows")
    rules = dict(impact_rules or {})
    if sorted(rules.get("restudy_on") or []) != sorted(RESTUDY_CAUSES) or sorted(
        rules.get("no_restudy_on") or []
    ) != sorted(NO_RESTUDY):
        bad.append("impact_rules")
    return bad


def policy_matches_sheet(p: Any) -> bool:
    return not policy_mismatches(
        decision_id=p.decision_id,
        sampling_rule=p.sampling_rule if isinstance(p.sampling_rule, Mapping) else {},
        centre_method=p.centre_method,
        rating_method=p.rating_method,
        allowance_basis=p.allowance_basis,
        allowance_rows=p.allowance_rows if isinstance(p.allowance_rows, list) else [],
        impact_rules=p.impact_rules if isinstance(p.impact_rules, Mapping) else {},
    )


def sampling_shortfall(
    samples: Sequence[Mapping[str, Decimal | None]], operators: Sequence[int | None]
) -> dict[str, dict[str, int]]:
    """Item 1, per measured duration: ``{duration: {"measurements": n, "operators": k}}`` of every duration
    that misses the rule (empty = the sample meets it). ``operators[i]`` is the ``operator_no`` of
    ``samples[i]``; an observation without a number counts as a measurement but not as an operator."""
    short: dict[str, dict[str, int]] = {}
    keys = {k for row in samples for k, v in row.items() if v is not None}
    for d in sorted(keys):
        idx = [i for i, row in enumerate(samples) if row.get(d) is not None]
        n = len(idx)
        k = len({operators[i] for i in idx if operators[i] is not None})
        needs_ops = d in OPERATOR_RULE_DURATIONS
        if n < MIN_VALID_MEASUREMENTS or (needs_ops and k < MIN_DISTINCT_OPERATORS):
            short[d] = {"measurements": n, "operators": k}
    return short


def with_allowance(basic: Mapping[str, Decimal | None], fraction: Decimal) -> dict[str, Decimal | None]:
    """Item 4: standard = basic x (1 + allowance) for the person durations; the others keep the basic time."""
    return {
        d: (v * (Decimal(1) + fraction) if v is not None and d in ALLOWANCE_DURATIONS else v)
        for d, v in basic.items()
    }

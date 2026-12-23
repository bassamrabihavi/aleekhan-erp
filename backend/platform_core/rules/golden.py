"""Golden cases of a rule revision: synthetic or anonymised examples with the expected result (P11-INV-02).

They pass before the submission **and again** before the publication and a rollback: the interpreter may have
changed since. A restored revision has no cases of its own; the cases of the revision it repeats count. A case
gives every declared input, also the result of another rule, so it tests this rule alone. Values are compared,
not texts: ``2.50`` equals ``2.5``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from platform_core.engine.errors import AleekhanError, FieldError

from . import expression as X
from .models import RuleGoldenCase
from .refusals import R11, refuse


def check_case(tree: X.Compiled, inputs: object, expected: object, *, where: str) -> None:
    """Shape of a case: exactly the declared inputs, canonical values. Not whether it passes."""
    if not isinstance(inputs, Mapping) or set(inputs) != {s.key for s in tree.inputs}:
        refuse(R11.RULE_INPUT_INVALID, field=where, detail="a case gives exactly the declared inputs")
    _values(tree, inputs, where)
    X.parse_value(expected, tree.result.kind, where=f"{where}.expected")


def _values(tree: X.Compiled, inputs: Mapping[str, Any], where: str) -> dict[str, X.Value | None]:
    return {
        s.key: X.parse_value(inputs.get(s.key), s.ty.kind, where=f"{where}.inputs.{s.key}")
        for s in tree.inputs
    }


def source_of(rev: Any) -> Any:
    while rev.restored_from_id is not None:
        rev = rev.restored_from
    return rev


def failures(rev: Any, tree: X.Compiled) -> tuple[int, list[int]]:
    """``(number of cases, case numbers that fail)``. A case that cannot be computed fails."""
    failed: list[int] = []
    cases = list(RuleGoldenCase.objects.filter(revision=source_of(rev)).order_by("case_no"))
    for c in cases:
        where = f"cases[{c.case_no}]"
        try:
            check_case(tree, c.inputs, c.expected, where=where)
            ok = X.evaluate(tree, _values(tree, c.inputs, where)) == X.parse_value(
                c.expected, tree.result.kind, where=where
            )
        except AleekhanError:
            ok = False
        if not ok:
            failed.append(c.case_no)
    return len(cases), failed


def require_passed(rev: Any, tree: X.Compiled) -> None:
    total, failed = failures(rev, tree)
    if not total:
        refuse(R11.RULE_GOLDEN_MISSING, field="golden_cases", detail="a rule needs at least one golden case")
    if failed:
        extra = tuple(FieldError(f"golden_cases[{n}]", R11.RULE_GOLDEN_FAILED.value) for n in failed[:50])
        refuse(
            R11.RULE_GOLDEN_FAILED, field="golden_cases", detail=f"{len(failed)} of {total} fail", extra=extra
        )

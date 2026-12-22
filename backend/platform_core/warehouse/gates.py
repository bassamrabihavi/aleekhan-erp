"""Rule gates of the PHASE_06 engine (06.3) - one switch for every gated operation.

The switch is the reviewed approved-rule registry of ``engine/rules.py`` (``require_approved_rule`` /
``is_rule_approved``, the mechanism PHASE_00 .. PHASE_05 use; e.g. the parameter engine and PHASE_05's
DEC-014 FastTrack refusal). Opening a gate when the employer approves a decision = **one reviewed line** in
``engine/rules._APPROVED_RULE_DECISIONS`` (decision id -> review reference); the engine code below already
implements the recommended option (a) of the decision and needs no change. There is deliberately no
environment / DB toggle (REV-0010: a rule can only be unlocked by a reviewed commit).

Gated in 06.3 (409 ``RULE_NOT_APPROVED`` with the decision id and the reason of ``GATE_REASON``):

* DEC-015 (P0, stock meaning; asked 2026-12-22, recommendation (a) implemented behind the gate): every
  operation that changes the quantity of a lot or creates an availability figure - receipt, return, opening,
  reversal, count adjustment, QA release, reservation, issue, availability read, reconciliation, requirement
  run (``x-aleekhan-blocked-by``).
* DEC-016 (P0, snapshot validity): accounting a snapshot, reconciliation.
* DEC-017 (P0, units): receipt, reservation and requirement run as a whole, exactly as the contract's
  ``x-aleekhan-blocked-by`` (``planned_phase06.blocked_by_decisions``); the conditional gate
  ``unit_conversion_used`` stays in the code paths that convert, so a later partial opening (e.g. base-unit
  receipts only) is still one reviewed registry line plus the contract change.
* DEC-095 (N6-2) option (b) "SNAPSHOT_UNLOTTED" opening (not the recommended option; (a) PHYSICAL_COUNT runs
  behind DEC-015).
* DEC-096 (N6-3): a lot grade is recorded (QA) but grade *eligibility* beyond exact match needs the grade
  table (DEC-019); exact match (a) is implemented - the gate is only for a non-exact match request.
* DEC-106 (N6-13): the requirement run (it also needs DEC-015 / DEC-017).

PROVISIONAL engineering choices (recommended option (a) where the decision only says HOW; listed in the 06.3
report and the PHASE_06 Gate packet): :data:`PROVISIONAL`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final

from platform_core.engine import rules

from .refusals import GATE_REASON, refuse

OPERATION_GATES: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "postMaterialReceipt": ("DEC-015", "DEC-017"),
        "postMaterialReturn": ("DEC-015",),
        "postOpeningBalance": ("DEC-015",),  # + DEC-095 for SNAPSHOT_UNLOTTED
        "reverseEntry": ("DEC-015",),
        "approveCountAdjustment": ("DEC-015",),
        "releaseQualityHold": ("DEC-015",),
        "reserveSeparation": ("DEC-015", "DEC-017"),
        "issueSeparation": ("DEC-015",),
        "getWarehouseAvailability": ("DEC-015",),
        "accountSourceSnapshot": ("DEC-016",),
        "createReconciliation": ("DEC-015", "DEC-016"),
        "startRequirementRun": ("DEC-015", "DEC-017", "DEC-106"),
    }
)
CONDITIONAL_GATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "unit_conversion_used": "DEC-017",
        "opening_snapshot_unlotted": "DEC-095",
        "grade_not_exact": "DEC-096",
    }
)
# decision -> what 06.3 implements as option (a) PROVISIONAL (only HOW, no factory number)
PROVISIONAL: Final[Mapping[str, str]] = MappingProxyType(
    {
        "DEC-015": (
            "two figures never mixed; free = RELEASED on hand - reserved; negative refused; shortfall"
            " -> GAP; differences -> reconciliation (behind the DEC-015 gate)"
        ),
        "DEC-095": "opening = an APPROVED physical OPENING count (maker != checker); SNAPSHOT_UNLOTTED gated",
        "DEC-096": (
            "exact match: lot grade = required grade, an ungraded lot never serves a graded line; "
            "customer-supplied lots only for that customer; expired lots never reserved"
        ),
        "DEC-097": (
            "hard reservation of chosen lots; suggestion order = nearest expiry first, then oldest "
            "receipt; the uncovered rest is SHORTAGE (raise a GAP); release needs a reason"
        ),
        "DEC-098": (
            "a GAP falls only by receipt allocations; closed only at qty_open = 0; cancel with a "
            "reason; never re-opened; a delivery notice never closes it"
        ),
        "DEC-099": (
            "every receipt lot starts in QUARANTINE with an INCOMING_QUARANTINE hold until QA releases"
        ),
        "DEC-100": "upload against an APPROVED import profile revision (proposer != approver)",
        "DEC-101": (
            "every cell stored raw (value, type, formula text, cached value); formulas never evaluated"
        ),
        "DEC-102": (
            "count differences post only after approval by a person who counted no line; "
            "reconciliation lists differences only (no auto-adjust, nothing written to Rahkaran); "
            "sign-off by another person"
        ),
        "DEC-103": (
            "no price / value / tax anywhere; such columns are IGNORED_SENSITIVE and refused when staged"
        ),
        "DEC-105": (
            "a remnant is a new REMNANT lot of the returned quantity with its measured usable quantity"
        ),
        "DEC-106": (
            "net = max(0, gross - eligible free stock - open supply) per (material, unit, grade); "
            "gross = firm demand + the remaining forecast only (the consumed part is shown, never "
            "added twice); behind its gate"
        ),
    }
)


def require(decisions: Iterable[str], *, field: str = "") -> None:
    """409 RULE_NOT_APPROVED for the first decision of ``decisions`` not in the reviewed registry."""
    for decision_id in decisions:
        if not rules.is_rule_approved(decision_id):
            refuse(GATE_REASON[decision_id], field=field, detail=f"blocked until {decision_id} is approved")


def require_operation(operation: str, *, field: str = "") -> None:
    require(OPERATION_GATES[operation], field=field)


def require_condition(condition: str, *, field: str = "") -> None:
    require((CONDITIONAL_GATES[condition],), field=field)

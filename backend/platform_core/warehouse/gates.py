"""Rule gates of the PHASE_06 engine (06.3) - one switch for every gated operation.

The switch is the reviewed approved-rule registry of ``engine/rules.py`` (``require_approved_rule`` /
``is_rule_approved``, the mechanism PHASE_00 .. PHASE_05 use; e.g. the parameter engine and PHASE_05's
DEC-014 FastTrack refusal). Opening a gate when the employer approves a decision = **one reviewed line** in
``engine/rules._APPROVED_RULE_DECISIONS`` (decision id -> review reference); the engine code below already
implements the recommended option (a) of the decision and needs no change. There is deliberately no
environment / DB toggle (REV-0010: a rule can only be unlocked by a reviewed commit).

Gated in 06.3 (409 ``RULE_NOT_APPROVED`` with the decision id and the reason of ``GATE_REASON``). Every
operation that ``control/decisions/DEC-094_PHASE06_PACKET.md`` lists under "What is blocked while open" is
gated by **its own** decision (06.3 R1, REV-0631), so opening one registry line never opens a rule the
employer has not been asked about:

* DEC-015 (P0, stock meaning; asked 2026-12-22, pending): every operation that changes the quantity of a lot
  or creates an availability figure - receipt, return, opening, reversal, count adjustment, QA release,
  reservation, issue, availability read, reconciliation, requirement run (``x-aleekhan-blocked-by``).
* DEC-016 (P0, snapshot validity): accounting a snapshot, reconciliation.
* DEC-017 (P0, units): receipt, reservation and requirement run as a whole, exactly as the contract's
  ``x-aleekhan-blocked-by`` (``planned_phase06.blocked_by_decisions``); the conditional gate
  ``unit_conversion_used`` stays in the code paths that convert.
* DEC-095 (N6-2, P0, not yet asked): the opening balance as a whole (packet: "blocked: the opening balance").
* DEC-096 (N6-3, P0, not yet asked): recording a lot grade (``setLotGrade``) and reserving (the packet names
  "reserving for a graded order"; the whole ``reserveSeparation`` is gated because its lot eligibility - exact
  grade, owner, colour - is DEC-096 (a) for every line, as the contract's ``pending_new_decisions`` say).
* DEC-097 (N6-4, P0, not yet asked): reserving (``reserveSeparation``).
* DEC-098 (N6-5, P0, not yet asked): closing a GAP (``closeGapCase``) and cancelling one (``cancelGapCase``;
  who may cancel is question C of the packet).
* DEC-101 (N6-8, P0, not yet asked): showing raw cells incl. formula text (``listRawCells``); the storage is
  built either way (packet).
* DEC-106 (N6-13, P0, not yet asked): the requirement run (it also needs DEC-015 / DEC-017).

:data:`PROVISIONAL` is the *engineering implementation* of the recommended option of each decision, kept
**behind its closed gate** (06.3 R1, REV-0633): only DEC-094 is APPROVED; DEC-015 is asked (pending, its
DEC-068 default applies only after its own 2 h); DEC-095 .. DEC-106 are **not yet asked**, so no DEC-068
default applies to them. Nothing here is a decision.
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
        "postOpeningBalance": ("DEC-015", "DEC-095"),
        "reverseEntry": ("DEC-015",),
        "approveCountAdjustment": ("DEC-015",),
        "releaseQualityHold": ("DEC-015",),
        # DEC-096 for the whole operation: its exact-match / owner / colour eligibility applies to every
        # reservation (contract pending_new_decisions: N6-3 + N6-4); a graded line is the packet's example
        "reserveSeparation": ("DEC-015", "DEC-017", "DEC-097", "DEC-096"),
        "issueSeparation": ("DEC-015",),
        "getWarehouseAvailability": ("DEC-015",),
        "accountSourceSnapshot": ("DEC-016",),
        "createReconciliation": ("DEC-015", "DEC-016"),
        "startRequirementRun": ("DEC-015", "DEC-017", "DEC-106"),
        "setLotGrade": ("DEC-096",),
        "closeGapCase": ("DEC-098",),
        "cancelGapCase": ("DEC-098",),
        "listRawCells": ("DEC-101",),
    }
)
CONDITIONAL_GATES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "unit_conversion_used": "DEC-017",
        "opening_snapshot_unlotted": "DEC-095",
        "grade_not_exact": "DEC-096",
    }
)
# decision -> the recommended option implemented behind its closed gate (only HOW, no factory number).
# NOT a DEC-068 default and NOT approved: DEC-015 asked (pending), DEC-095 .. DEC-106 not yet asked.
PROVISIONAL_LABEL: Final = "recommended option implemented behind its closed gate; not yet asked"
DECISION_STATE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "DEC-015": "ASKED_PENDING",
        **{f"DEC-{n:03d}": "NOT_YET_ASKED" for n in range(95, 107)},
    }
)
PROVISIONAL: Final[Mapping[str, str]] = MappingProxyType(
    {
        "DEC-015": (
            "two figures never mixed; free = RELEASED on hand - reserved; negative refused; shortfall"
            " -> GAP; differences -> reconciliation (behind the DEC-015 gate)"
        ),
        "DEC-095": (
            "opening = an APPROVED physical OPENING count (maker != checker); SNAPSHOT_UNLOTTED (option b) "
            "not built; the whole opening is behind the DEC-095 gate"
        ),
        "DEC-096": (
            "exact match: lot grade = required grade, an ungraded lot never serves a graded line; "
            "customer-supplied lots only for that customer; expired lots never reserved (recording a grade "
            "and reserving for a graded line behind the DEC-096 gate)"
        ),
        "DEC-097": (
            "hard reservation of chosen lots; suggestion order = nearest expiry first, then oldest "
            "receipt; the uncovered rest is SHORTAGE (raise a GAP); release needs a reason (behind the "
            "DEC-097 gate)"
        ),
        "DEC-098": (
            "a GAP falls only by receipt allocations; closed only at qty_open = 0; cancel with a "
            "reason; never re-opened; a delivery notice never closes it (close / cancel behind the DEC-098 "
            "gate)"
        ),
        "DEC-099": (
            "every receipt lot starts in QUARANTINE with an INCOMING_QUARANTINE hold until QA releases"
        ),
        "DEC-100": "upload against an APPROVED import profile revision (proposer != approver)",
        "DEC-101": (
            "every cell stored raw (value, type, formula text, cached value); formulas never evaluated; "
            "showing them is behind the DEC-101 gate"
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

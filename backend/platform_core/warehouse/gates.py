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

* DEC-015 (P0, stock meaning): every operation that changes the quantity of a lot or creates an availability
  figure - receipt, return, opening, reversal, count adjustment, QA release, reservation, issue, availability
  read, reconciliation, requirement run. **OPEN in the registry**: opened in 06.4 as PROVISIONAL (DEC-068
  default, 2026-12-22 12:31 UTC; REV-0636), **APPROVED option (a)** by the employer in 06.8 (card 2026-12-23
  10:32 UTC, DECISION_LOG.md); the operations name it in ``x-aleekhan-decided-by`` and stay refused by every
  other closed decision of their gate.
* DEC-016 (P0, snapshot validity): accounting a snapshot, reconciliation. **06.8: APPROVED option (c)** by
  the employer (card 2026-12-23 11:30 UTC): the warehouse manager accounts each export after checking its
  totals (accounter != uploader), same-date exports are accepted and flagged ``SAME_AS_OF``, an item missing
  from a file is only counted; the allowed age stays the labelled 24 h TECHNICAL_DEFAULT until the employer
  gives a number. Its registry line is open.
* DEC-017 (P0, units): receipt, reservation and requirement run as a whole; the conditional gate
  ``unit_conversion_used`` stays in the code paths that convert. **06.8 final wiring: APPROVED option (b)**
  by the employer (card 2026-12-24 04:35 UTC): units from the Rahkaran files, a conversion only through an
  APPROVED PHASE_04 factor row (proposer != approver), per-material factors entered by hand. Its registry
  line is open. The automatic pre-filling of the exact physical factors as proposals is not built (proposal,
  WIRING.md "Final wiring").
* DEC-095 (N6-2, P0): the opening balance as a whole (packet: "blocked: the opening balance").
  **06.4: APPROVED option (c)** by the employer (card 2026-12-22 13:33 UTC, DECISION_LOG.md): the system
  stock starts from the ACCOUNTED Rahkaran snapshot totals as one UNLOTTED lot per material
  (``SNAPSHOT_UNLOTTED``; no grade, held at a WAREHOUSE-level location, never serving a graded line), and
  each material group that later gets an APPROVED physical opening count replaces its unlotted opening
  (``PHYSICAL_COUNT``; the unlotted lot is closed out by ledger entries, the group's stock equals the
  counted quantity). Its registry line is open; the
  operation is gated by DEC-015 (APPROVED (a), open) as well, and accounting the snapshot by DEC-016
  (APPROVED (c), open).
* DEC-096 (N6-3, P0): recording a lot grade (``setLotGrade``) and reserving (the whole
  ``reserveSeparation``: its lot eligibility - exact grade, owner, colour - is DEC-096 (a) for every line).
  **06.8 final wiring: APPROVED option (a)** (card 2026-12-24 04:34 UTC): exact match only; registry line
  open.
* DEC-097 (N6-4, P0): reserving (``reserveSeparation``). **06.8: APPROVED option (a)** by the employer (card
  2026-12-23 11:46 UTC): its registry line is open.
* DEC-098 (N6-5, P0): closing a GAP (``closeGapCase``), cancelling one (``cancelGapCase``) and allocating a
  warehouse receipt to it (``allocateGapReceipt``, 06.8 GAP allocation; with DEC-096 for the exact match of
  the receipt's lot). **06.8 final wiring: APPROVED option (a)** (card 2026-12-24 04:35 UTC): a GAP closes
  only on warehouse receipts (automatically at qty_open = 0), cancel with a reason; registry line open.
* DEC-101 (N6-8, P0): showing raw cells incl. formula text (``listRawCells``, permission
  ``integration.raw_cell.read`` = owner, warehouse manager, data-integration officer). **06.8 final wiring:
  APPROVED option (a)** (card 2026-12-24 04:36 UTC); registry line open.
* DEC-106 (N6-13, P0): the requirement run (it also needs DEC-015 / DEC-017). **06.8 final wiring: APPROVED
  option (a)** (card 2026-12-24 04:36 UTC); registry line open; ``startRequirementRun`` stays PLANNED in the
  contract (not routed), so nothing is served yet.

The P1 / P2 decisions DEC-099 .. DEC-105 and DEC-033 gate **no** operation here: their recommended option is
built and named by the contract's ``x-aleekhan-recommended-option`` (not yet asked; not APPROVED).

:data:`PROVISIONAL` is the *engineering implementation* of the recommended option of each decision (06.3 R1,
REV-0633): every PHASE_06 P0 decision - DEC-094, DEC-095 (c), DEC-015 (a), DEC-016 (c), DEC-097 (a), DEC-096
(a), DEC-098 (a), DEC-017 (b), DEC-101 (a), DEC-106 (a) - is APPROVED (06.8) and its gates are open; DEC-099
.. DEC-105 are **not yet asked**. Nothing here is a decision.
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
        # 06.8 GAP allocation: a GAP falls (and closes) only by receipts (DEC-098 (a)); the receipt's lot must
        # match the GAP's demand exactly (DEC-096 (a): grade / owner)
        "allocateGapReceipt": ("DEC-098", "DEC-096"),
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
# decision -> the option implemented (only HOW, no factory number). APPROVED: DEC-095 option (c) (06.4),
# DEC-015 (a), DEC-016 (c), DEC-097 (a), DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a) and DEC-106 (a)
# (06.8); NOT approved: DEC-099 .. DEC-105 not yet asked (P1 / P2, no gate).
PROVISIONAL_LABEL: Final = "recommended option implemented behind its closed gate; not yet asked"
DECISION_STATE: Final[Mapping[str, str]] = MappingProxyType(
    {
        # option (a): PROVISIONAL (DEC-068 default) 2026-12-22 12:31 UTC, APPROVED by the employer 2026-12-23
        # 10:32 UTC (06.8); registry line open since 06.4
        "DEC-015": "APPROVED",
        # option (c), employer card 2026-12-23 11:30 UTC; registry line opened (06.8); the allowed age stays
        # the
        # labelled TECHNICAL_DEFAULT until the employer gives a number
        "DEC-016": "APPROVED",
        "DEC-095": "APPROVED",  # option (c), employer card 2026-12-22 13:33 UTC; registry line opened (06.4)
        **{f"DEC-{n:03d}": "NOT_YET_ASKED" for n in range(99, 106)},
        # option (a), employer card 2026-12-23 11:46 UTC; registry line opened (06.8)
        "DEC-097": "APPROVED",
        # 06.8 final wiring, employer cards 2026-12-24 (each replaces its PROVISIONAL DEC-068 default): option
        # (a) 04:34 UTC (owns the conditional gate grade_not_exact)
        "DEC-096": "APPROVED",
        "DEC-098": "APPROVED",  # option (a), 04:35 UTC
        # option (b), 04:35 UTC (owns the conditional gate unit_conversion_used)
        "DEC-017": "APPROVED",
        "DEC-101": "APPROVED",  # option (a), 04:36 UTC
        "DEC-106": "APPROVED",  # option (a), 04:36 UTC
    }
)
PROVISIONAL: Final[Mapping[str, str]] = MappingProxyType(
    {
        "DEC-015": (
            "APPROVED option (a): two figures never mixed; free = RELEASED on hand - reserved; negative "
            "refused; shortfall -> GAP; differences -> reconciliation"
        ),
        "DEC-016": (
            "APPROVED option (c): the warehouse manager accounts each validated export after checking its "
            "totals (accounter != uploader; never older than the current ACCOUNTED one); same as_of accepted "
            "and flagged SAME_AS_OF; an item missing from a file is only counted (never retired); allowed "
            "age = the source's labelled TECHNICAL_DEFAULT (24 h) until the employer gives a number"
        ),
        "DEC-095": (
            "APPROVED option (c): SNAPSHOT_UNLOTTED = the matched, balanced closing totals of the "
            "ACCOUNTED Rahkaran snapshot as one UNLOTTED lot per material (no grade; QUARANTINE + hold "
            "as every opening lot) at a WAREHOUSE-level location, posted by a person other than the "
            "snapshot's accountant, once; it never serves a graded line; then PHYSICAL_COUNT per "
            "material group (an APPROVED OPENING count naming its materials and no single place, "
            "maker != checker) replaces the group: its unlotted lot is closed out and its stock becomes "
            "exactly the counted quantity (never unlotted + counted); refused COUNT_STALE when the group's "
            "stock moved after the count was submitted. Engineering choices PENDING the employer (not part "
            "of the approval, REV-0642 / REV-0643): the group count also corrects already-received lots and "
            "zeroes every uncounted (lot, place) of the group; waves by material group only (no place "
            "wave while unlotted stock exists); the unlotted opening runs once for the whole system (a "
            "material left out enters only by a physical count)"
        ),
        "DEC-096": (
            "APPROVED option (a): exact match only: lot grade = required grade, an ungraded lot never serves "
            "a graded line; customer-supplied lots only for that customer; colour / finish only through the "
            "material itself (no separate colour field); expired lots never reserved"
        ),
        "DEC-097": (
            "APPROVED option (a): hard reservation of the lots the warehouse chooses per serial; "
            "suggestion order = nearest expiry first, then oldest receipt; the uncovered rest is SHORTAGE "
            "(raise a GAP); serials are served in the order the warehouse confirms; release needs a reason"
        ),
        "DEC-098": (
            "APPROVED option (a): a GAP falls only by warehouse receipt allocations; closed only at "
            "qty_open = 0 (a partial delivery keeps it open for the rest); cancel with a reason; never "
            "re-opened; a supply delivery notice never closes it"
        ),
        "DEC-017": (
            "APPROVED option (b): units from the Rahkaran files; another unit converts only through an "
            "APPROVED factor row (PHASE_04, proposer != approver, never inverse / chained); per-material "
            "factors by hand; a roll is a lot with its measured size"
        ),
        "DEC-099": (
            "every receipt lot starts in QUARANTINE with an INCOMING_QUARANTINE hold until QA releases"
        ),
        "DEC-100": "upload against an APPROVED import profile revision (proposer != approver)",
        "DEC-101": (
            "APPROVED option (a): every cell stored raw (value, type, formula text, cached value); formulas "
            "never evaluated; shown only with integration.raw_cell.read (data-integration officer, warehouse "
            "manager, owner)"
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
            "APPROVED option (a): net = max(0, gross - eligible free stock - open supply) per (material, "
            "unit, grade); gross = firm demand + the remaining forecast only (the consumed part is shown, "
            "never added twice); the run itself stays PLANNED (no input assembly)"
        ),
    }
)


def is_open(decision_id: str) -> bool:
    """True when the decision's gate is open (the reviewed registry of ``engine/rules``)."""
    return rules.is_rule_approved(decision_id)


def closed_decisions(operation: str) -> list[str]:
    """The decisions of ``operation`` whose gate is still closed (contract ``x-aleekhan-blocked-by``)."""
    return [d for d in OPERATION_GATES[operation] if not rules.is_rule_approved(d)]


def require(decisions: Iterable[str], *, field: str = "") -> None:
    """409 RULE_NOT_APPROVED for the first decision of ``decisions`` not in the reviewed registry."""
    for decision_id in decisions:
        if not rules.is_rule_approved(decision_id):
            refuse(GATE_REASON[decision_id], field=field, detail=f"blocked until {decision_id} is approved")


def require_operation(operation: str, *, field: str = "") -> None:
    require(OPERATION_GATES[operation], field=field)


def require_condition(condition: str, *, field: str = "") -> None:
    require((CONDITIONAL_GATES[condition],), field=field)

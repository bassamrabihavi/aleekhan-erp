"""Server console pre-fill of the exact physical unit factors as PROPOSALS (PHASE_06 / 06.8; DEC-017 (b)).

    manage.py propose_exact_unit_factors --proposer <own username> --unit ft=<CODE> --unit m=<CODE>
        --unit ft2=<CODE> --unit m2=<CODE> [--dry-run]

* Proposes ``1 ft = 0.3048 m`` and ``1 ft2 = 0.09290304 m2`` (exact by definition;
  ``material/exact_factors.py``)
  as generic PROPOSED rows through the PHASE_04 engine (audit + outbox). **Nothing is approved**: a second
  person approves each row in the material master (``material.uom_conversion.approve``, fresh MFA, never the
  proposer).
* ``--proposer``: the operator's own ACTIVE account holding ``material.uom_conversion.propose``; it is
  recorded
  as the proposer (``created_by``), so that the second person can be told apart (four eyes). There is no
  system
  proposer: an approved row needs a human proposer other than the decider (DB CHECK
  ``ck_material_uom_conversion_decided_by_other``).
* ``--unit``: maps a physical name to a unit code that exists (units come from the Rahkaran item list; none is
  seeded). A factor whose two units are not both mapped is skipped (``not_mapped``).
* Idempotent: running it again proposes nothing new (``already_proposed`` / ``already_approved`` /
  ``previously_retired``); a different open or approved factor for the pair is reported as ``conflict`` and
  left
  alone. ``--dry-run`` writes nothing.
* Prints counts and row ids only.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.engine.errors import AleekhanError

from .import_planning_catalogue import command_error


def parse_units(pairs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for pair in pairs:
        key, sep, code = pair.partition("=")
        if not sep or not key.strip() or not code.strip():
            raise CommandError(f"--unit expects name=CODE, got {pair!r}")
        if key.strip() in out:
            raise CommandError(f"--unit {key.strip()} given twice")
        out[key.strip()] = code.strip()
    return out


class Command(BaseCommand):
    help = "Propose the exact ft->m and ft2->m2 factors for a second person's approval (DEC-017 (b))."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--proposer", required=True, help="your own username (the proposer of record)")
        parser.add_argument(
            "--unit", action="append", default=[], help="physical name=unit code, e.g. ft=<CODE> (repeat)"
        )
        parser.add_argument("--dry-run", action="store_true", help="report only; nothing is written")

    def handle(self, *args: Any, **opts: Any) -> None:
        from platform_core.authz.policy import Caller
        from platform_core.identity.models import User, UserStatus
        from platform_core.material import exact_factors as ef

        unit_map = parse_units(opts["unit"])
        user = User.objects.filter(username=opts["proposer"]).first()
        if user is None or user.status != UserStatus.ACTIVE:
            raise CommandError("the proposer must be an existing ACTIVE account")
        caller = Caller(user_id=user.pk, network_zone="INTERNAL")
        try:
            outcomes = ef.propose_exact_factors(caller, unit_map, dry_run=opts["dry_run"])
        except AleekhanError as exc:
            raise command_error(exc) from None
        report = {
            "dry_run": bool(opts["dry_run"]),
            "counts": dict(Counter(o.result for o in outcomes)),
            "factors": [
                {
                    "from": o.from_key,
                    "to": o.to_key,
                    "result": o.result,
                    "conversion_id": str(o.conversion_id) if o.conversion_id else None,
                }
                for o in outcomes
            ],
        }
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))

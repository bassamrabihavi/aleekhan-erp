#!/usr/bin/env python3
"""Checks PHASE_10 rows of ``phase10_seed.py`` before a dump and after a restore. Prints counts and names
of checks as JSON, never a value; exit code 1 when a check fails.

``right``    rules of the rows, and every pay value decrypts to the value that was entered.
``wrong``    the key has the right name but another content: no value comes out, not even a wrong one.
``missing``  the name of the key is not configured: the same.
With ``wrong`` and ``missing`` the logged read of the application is tried too. Nothing is written.

Usage: PGDATABASE=<throw-away database> phase10_verify.py right|wrong|missing <file of the seed>
"""

from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ["DJANGO_SETTINGS_MODULE"] = "aleekhan.settings_test"

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402

from platform_core.costing.models import RateRevision  # noqa: E402
from platform_core.devtools.engine_fixtures import caller  # noqa: E402
from platform_core.engine.audit_chain import check_chain  # noqa: E402
from platform_core.engine.errors import DependencyUnavailable, EngineContractError  # noqa: E402
from platform_core.hr import labour_runs, pay, vault  # noqa: E402
from platform_core.hr.models import PayAccessLog, PayRecord  # noqa: E402
from platform_core.identity.models import User  # noqa: E402

TABLES = """SELECT relname FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace
            AND relname ~ '^(costing|hr|analytics)_' ORDER BY 1"""
RULES = {
    "a pay record has the approved value and three deciders": """
        SELECT NOT EXISTS (SELECT 1 FROM hr_pay_record r
          JOIN hr_pay_change_request q ON q.id = r.source_request_id
          WHERE q.stage <> 'EFFECTIVE' OR q.proposed_salary_value_encrypted <> r.salary_value_encrypted
             OR (SELECT count(DISTINCT d.decided_by_id) FROM hr_pay_change_decision d
                  WHERE d.request_id = q.id AND d.decision = 'APPROVE') <> 3)""",
    "a cancelled pay change has its approved cancellation and no pay record": """
        SELECT NOT EXISTS (SELECT 1 FROM hr_pay_change_request q WHERE (q.stage = 'CANCELLED') <> EXISTS (
             SELECT 1 FROM hr_pay_change_cancellation c WHERE c.request_id = q.id AND c.status = 'APPROVED')
          OR (q.stage = 'CANCELLED' AND EXISTS (SELECT 1 FROM hr_pay_record r
               WHERE r.source_request_id = q.id)))""",
    "pay is stored as ciphertext of one length": """
        SELECT NOT EXISTS (SELECT 1 FROM hr_pay_record WHERE octet_length(salary_value_encrypted) <> 64)""",
    "a labour rate run has the members and minutes it declares": """
        SELECT NOT EXISTS (SELECT 1 FROM hr_labour_rate_run r WHERE r.member_count <> (SELECT count(*)
             FROM hr_labour_rate_run_input i WHERE i.run_id = r.id) OR r.total_minutes <> (SELECT sum(minutes)
             FROM hr_labour_rate_run_input i WHERE i.run_id = r.id))""",
    "the total of an estimate is the sum of its lines": """
        SELECT NOT EXISTS (SELECT 1 FROM costing_estimate e WHERE e.completeness = 'COMPLETE'
          AND e.total_amount_rial <> (SELECT sum(amount_rial) FROM costing_estimate_line l
                                       WHERE l.estimate_id = e.id))""",
    "nobody issued his own offer": """
        SELECT NOT EXISTS (SELECT 1 FROM costing_quote_revision WHERE issued_by_id = created_by_id)""",
    "all triggers of PHASE_10 are enabled": """
        SELECT count(*) > 100 AND bool_and(tgenabled = 'O') FROM pg_trigger WHERE NOT tgisinternal
          AND tgrelid IN (SELECT oid FROM pg_class WHERE relname ~ '^(costing|hr|analytics)_')""",
}


def refused(call: object, *args: object, **kw: object) -> bool:
    try:
        call(*args, **kw)  # type: ignore[operator]
    except (EngineContractError, DependencyUnavailable):
        return True
    return False


def main(mode: str, file: str) -> int:
    seed = json.loads(Path(file).read_text(encoding="utf-8"))
    ref = settings.ALEEKHAN_DATA_KEY_CURRENT
    if mode == "wrong":
        settings.ALEEKHAN_DATA_KEYS = {ref: bytes(32)}
    elif mode == "missing":
        settings.ALEEKHAN_DATA_KEYS, settings.ALEEKHAN_DATA_KEY_CURRENT = (
            {"other-key": bytes(32)},
            "other-key",
        )
    records = list(PayRecord.objects.order_by("effective_from"))
    reads = [(r, {"key_ref": r.salary_value_key_ref, "request_id": r.source_request_id}) for r in records]
    checks: dict[str, bool] = {}
    counts: dict[str, int] = {}
    reader = caller(User.objects.get(pk=seed["reader"])) if seed["reader"] else None
    if mode == "right":
        with connection.cursor() as cur:
            cur.execute(TABLES)
            for (table,) in cur.fetchall():
                cur.execute(f"SELECT count(*) FROM {table}")  # noqa: S608 - names from the catalogue
                counts[table] = cur.fetchone()[0]
            for name, sql in RULES.items():
                cur.execute(sql)
                checks[name] = cur.fetchone()[0] is True
        found = {str(r.member_id): vault.unseal(r.salary_value_encrypted, **kw) for r, kw in reads}
        checks["every pay value is the one that was entered"] = bool(seed["pay"]) and all(
            found.get(k) == Decimal(v) for k, v in seed["pay"].items()
        )
        rates = RateRevision.objects.filter(labour_rate_run__isnull=False)
        engine = [r for r in rates if r.labour_rate_run.rule_version != "syn-1"]  # not those of the factories
        checks["a labour rate is computed again from the restored pay"] = all(
            labour_runs.amount(r.labour_rate_run) == r.amount_rial for r in engine
        ) and (bool(engine) or reader is None)
        checks["the audit chain is unbroken"] = check_chain().first_broken is None
    else:
        checks["no pay value decrypts"] = bool(reads) and all(
            refused(vault.unseal, r.salary_value_encrypted, **kw) for r, kw in reads
        )
    if reader and mode != "right":
        before = PayAccessLog.objects.count()
        checks["the read of the application is refused and logs no read"] = (
            refused(pay.get_member_pay, reader, records[0].member_id, purpose="synthetic drill")
            and PayAccessLog.objects.count() == before
        )
    print(json.dumps({"mode": mode, "counts": counts, "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

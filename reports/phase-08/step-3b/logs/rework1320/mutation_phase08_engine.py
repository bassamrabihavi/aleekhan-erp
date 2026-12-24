"""Used for 10_mutation.log: mutation_phase08_engine.py <copy of the repository> <database> [part of a name].
Weakens one rule of the product engine in the COPY; the named tests must fail. The tests
name the field of a refusal since REV-1320, so a rule of the engine is told from the database rule behind it."""

# ruff: noqa: E501
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
CORE = root / "platform_core"
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
E, R, C = (f"test_phase08_product_engine{x}.py" for x in ("", "_returns", "_conservation"))
S = "quality/services/"
MUTANTS = [
    ("DEC-149 a critical defect releases", "quality/pure.py", 'if critical_found and "RELEASED" in set(outcomes)', "if False", E, "critical"),
    ("DEC-149 a critical inspection is cancelled", S + "inspections.py", "if q is None and goods.critical_found(i.pk):", "if False:", E, "critical"),
    ("DEC-149 the batch is not held", S + "holds.py", "held = goods.critical_batch(work_batch_id)", "held = False", E, "critical"),
    ("DEC-149 a draft clears the batch", S + "goods.py", 'status__in=("SUBMITTED", "DECIDED"),', 'status__in=("DRAFT", "SUBMITTED", "DECIDED"),', E, "critical"),
    ("DEC-149 a dirty inspection clears the batch", S + "goods.py", "            .exclude(Exists(live_criticals().filter(inspection_id=OuterRef(\"pk\"))))\n", "", E, "critical"),
    ("DEC-149 a replaced finding still counts", S + "goods.py", ".filter(~Exists(replaced))", "", E, "wrong_critical"),
    ("a defect that is not approved", S + "goods.py", 'if d.status != "APPROVED":', "if False:", E, "only_approved_defects"),
    ("DEC-150 held pieces stop the batch again", S + "holds.py", "held = goods.critical_batch(work_batch_id)", 'held = goods.critical_batch(work_batch_id) or bool(goods.sql("SELECT EXISTS (SELECT 1 FROM public.production_qc_submission s, public.phase08_open_quantity(s.id) o WHERE s.work_batch_id = %s AND o.held > 0)", work_batch_id)[0])', E, "stop_only"),
    ("DEC-150 a product hold stops the batch again", S + "holds.py", "held = goods.critical_batch(work_batch_id)", 'held = goods.critical_batch(work_batch_id) or QualityProductHold.objects.filter(status="ACTIVE", release_record__work_batch_id=work_batch_id).exists()', E, "a_hold_stops"),
    ("N8-5 gate removed", "quality/gates.py", '"decideQcDisposition": ("N8-5",),', "", E, "n8_5_is_a_switch"),
    ("INV-11 who inspected decides", S + "goods.py", 'if sql("SELECT public.phase08_worked_on_inspection(%s, %s)", inspection_id, c.by)[0]:', "if False:", E, "who_inspected"),
    ("who submitted decides (Production's reason lost)", S + "dispositions.py", "    R7.DECIDER_IS_SUBMITTER: R8.APPROVER_IS_MAKER,\n", "", E, "who_submitted"),
    ("INV-31 seen only at commit", "quality/commands.py", 'cur.execute(f"SET CONSTRAINTS {names} IMMEDIATE")', "pass", E, "production_does_not_book"),
    ("INV-31 other quantity to Production", S + "dispositions.py", '"qty": ln.quantity,', '"qty": ln.quantity + 1,', E, "divides"),
    ("INV-24 records stay after a reversal", S + "dispositions.py", "        records.take_back_all(c, held.values(), why)\n", "", E, "taken_back_whole"),
    ("INV-06 more than undecided", S + "dispositions.py", 'if wanted["UNDECIDED"] > undecided or sum(wanted.values()) > covered:', "if False:", E, "never_takes_more"),
    ("INV-06 more than held", S + "dispositions.py", 'if wanted["HELD"] > held:', "if False:", E, "never_takes_more"),
    ("held again", S + "dispositions.py", 'if (kind, source) == ("HOLD", "HELD"):', "if False:", E, "never_takes_more"),
    ("Q1 permit named for the same grade", S + "goods.py", "if g.grade.rank <= want.rank:", "if False:", E, "named_permit"),
    ("Q1 lines of one decision do not add up", S + "goods.py", "if permit and taken[permit.pk]:", "if False:", E, "named_permit"),
    ("Q3 grade not in the standard", S + "goods.py", "if insp.spec_revision_id is None:\n        refuse", "if insp.spec_revision_id is None:\n        return\n        refuse", E, "without_a_standard"),
    (
        "Q3 grade that the standard does not name",
        S + "goods.py",
        "if g.grade.pk not in named:",
        "if False:",
        E,
        "does_not_name",
    ),
    ("a middle gate gives a grade", S + "dispositions.py", 'elif kind == "RELEASED" and grade is not None:', 'elif False:', E, "middle_gate"),
    ("a middle gate proposes", S + "inspections.py", "if i.qc_submission is not None and not i.qc_submission.is_final_gate:", "if False:", E, "middle_gate"),
    ("a higher grade by correction", S + "records.py", "p.grade.rank < r.grade.rank", "False", E, "correction_replaces"),
    ("correction of another quantity", S + "records.py", "if not partly and total != r.quantity:", "if False:", E, "correction_replaces"),
    ("correction after a reversal", S + "records.py", "if QualityDispositionReversal.objects.filter(disposition_id=r.disposition_id).exists():", "if False:", E, "correction_replaces"),
    ("a split record is withdrawn", S + "records.py", "    if r.closed_for_receipt_quantity:", "    if False:", E, "split_record"),
    ("hold on a held record", S + "holds.py", 'if r.state == "ON_HOLD":', "if False:", E, "a_hold_stops"),
    ("a quantity leaves in an event", S + "goods.py", '"serial_id": str(r.serial_id), "state": r.state},', '"serial_id": str(r.serial_id), "quantity": str(r.quantity)},', E, "leaves_in_an_event"),
    ("return: parts do not sum up", S + "returns.py", "if sum(p.quantity for p in wanted) != q.counted_quantity:", "if False:", R, "new_record"),
    ("return: record of another return", S + "returns.py", "if p.record_id not in old:", "if False:", R, "new_record"),
    ("return: scrap not confirmed", S + "returns.py", 'if self.scrap and r.get("scrap_confirmed") is not True:', "if False:", R, "new_record"),
    ("return: other content under one id", S + "returns.py", "if {k: getattr(old, k) for k in content} != content:", "if False:", R, "idempotent"),
    ("return: other notice under one id", S + "returns.py", "if (old.receipt_id, old.received_quantity, _named(old)) != (receipt, qty, ids):", "if False:", R, "idempotent"),
    ("return: not in one transaction", S + "returns.py", "if not connection.in_atomic_block:", "if False:", R, "idempotent"),
    ("return: new record of a wrong receipt without its decision", S + "returns.py", "disposition_id=old.disposition_id if wrong_receipt else None,", "disposition_id=None,", R, "wrong_receipt"),
    ("return: room of a wrong dispatch not given back", S + "returns.py", "if q.origin in WRONG_ENTRY:\n            _give_back", "if False:\n            _give_back", R, "permit"),
    ("return: whole count to Production", S + "returns.py", "            qty=p.quantity,\n            idempotency_key", "            qty=q.counted_quantity,\n            idempotency_key", R, "wait_for_the_port"),
    ("REV-1321 return: first part only", S + "returns.py", "            if p.good is None:\n                _to_production", "            if p.good is None and row.part_no <= 2:\n                _to_production", R, "rev1321"),
    ("return: wrong grade goes to rework", S + "returns.py", "if p.good is None and q.origin == ReturnOrigin.GRADE_ERROR:", "if False:", R, "wrong_grade"),
    ("blocked: all pieces sent each time", S + "blocked.py", "qty=now,", "qty=total,", R, "piece_by_piece"),
    ("blocked: told twice, sent twice", S + "blocked.py", "if total == b.issued_quantity:", "if False:", R, "piece_by_piece"),
    ("blocked: scrap not confirmed", S + "blocked.py", "if scrap and scrap_confirmed is not True:", "if False:", R, "piece_by_piece"),
    ("permit: other quantity of a shipment line", S + "permit_use.py", "elif old.quantity != qty:", "elif False:", R, "booked_once"),
    ("permit: records without one", S + "permit_use.py", "if permit is None:\n                continue", "if permit is None:\n                return (), False", R, "booked_once"),
    ("the port says always clear", "quality/production_port.py", "return Hold(state.value)", "return Hold.CLEAR", E, "critical"),
    ("INV-31 held pieces booked as undecided", S + "dispositions.py", '"source": ln.source,', '"source": "UNDECIDED",', C, "nothing"),
]  # fmt: skip
only = sys.argv[3] if len(sys.argv) > 3 else ""
survived = []
for name, file, old, new, tests, expr in MUTANTS:
    if only not in name:
        continue
    path = CORE / file
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        print(f"NOT APPLIED {name}: the text occurs {text.count(old)} times", flush=True)
        continue
    path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "--reuse-db",
            "-q",
            "--tb=no",
            "--show-capture=no",
            "-p",
            "no:cacheprovider",
        ]
        r = subprocess.run(  # noqa: S603
            [*cmd, f"platform_core/tests/{tests}", "-k", expr],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        path.write_text(text, encoding="utf-8")
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    if r.returncode not in (0, 1) or (
        "deselected" not in last and "passed" not in last and "failed" not in last
    ):
        raise SystemExit(f"{name}: no test ran: {last}")
    verdict = "KILLED" if r.returncode == 1 else "survived"
    if r.returncode == 0:
        survived.append(name)
    print(f"{verdict:9} {name}: {last}", flush=True)
print(f"survived: {len(survived)} {survived}")

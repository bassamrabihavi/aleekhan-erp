"""Used for 10_mutation.log: mutation_phase08_product.py <copy of the repository> <database> [part of a name].
Weakens one database rule of 0801 (REV-1281, -1285), one line of the engine (REV-1280 - 1282) or one rule of 0805 in
the COPY; the named tests must fail. The database is kept and only the guard migrations run again. The race tests empty
the seeded tables, so "engine: worker" runs alone on a new database."""

# ruff: noqa: E501
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
CORE = root / "platform_core"
P, G = "migrations/0805_phase08_product_quality_guards.py", "migrations/0801_phase08_quality_core_guards.py"
S, R = "test_phase08_product_schema.py", "test_phase08_product_races.py"
MX, EN, SC = "test_phase08_matrix.py", "test_phase08_engine_services.py", "test_phase08_schema.py"
X = "test_phase08_product_rework.py"
W = "public.phase08_worked_on_inspection("
# name, file, old text, new text, test file, -k expression
MUTANTS = [
    ("A 1281 DB: worker verifies", G, "IF NEW.state IN ('VERIFIED', 'CLOSED') AND public.phase08_worked_on_case(NEW.id, step_by) THEN", "IF false THEN", SC, "rev1281"),
    ("A 1281 DB: worker checks the effect", G, "IF public.phase08_worked_on_case(a.ncr_id, NEW.checked_by_id) THEN", "IF false THEN", SC, "rev1281"),
    ("A 1281 DB: editors forgotten", G, "p_person = ANY (content_editors) OR ", "", SC, "rev1281"),
    ("A 1285 DB: planned end on any revision", G, "AND OLD.status <> 'APPROVED' THEN\n        RAISE EXCEPTION 'ck_quality_spec_revision_window_not_rewritten: only an APPROVED revision gets a planned end'", "AND false THEN\n        RAISE EXCEPTION 'ck_quality_spec_revision_window_not_rewritten: only an APPROVED revision gets a planned end'", SC, "rev1285"),
    ("A 1281 engine: worker decides", "quality/services/ncr.py", "    if any(c.by in (a.owner_id, a.completed_by_id) for a in actions):", "    return\n    if False:", EN, "who_acted_never"),
    ("A 1282 engine: owner without the right", "quality/services/capa.py", "if not can(Caller(pk), PERMISSION[\"completeCapaAction\"], RecordScope(owners=frozenset({pk}))):", "if False:", MX, "rev1282"),
    ("A 1280 any file is served", "quality/services/files.py", "_attached(kind, record) | declared, ", "", MX, "rev1280"),
    ("A 1280 S3 is served", "quality/services/files.py", ", document__sensitivity__in=SENSITIVITIES", "", MX, "rev1280"),
    ("A 1280 not scanned file is served", "quality/services/files.py", 'scan_status="CLEAN", ', "", MX, "rev1280"),
    ("A 1280 download without audit", "quality/services/files.py", "    documents.record_download(caller, rev, request_id=request_id)\n", "", MX, "rev1280"),
    ("DEC-145 fewer pieces", P, "NEW.inspected_quantity < needed OR ", "", S, "dec145 or sampling_table"),
    ("DEC-145 more than there are", P, " OR NEW.inspected_quantity > open_qty", "", S, "dec145"),
    ("DEC-145 a table without a number", P, "count(*) > 0 AND count(*) = count(sample_size)", "count(*) >= 0", S, "sampling_table"),
    ("DEC-145 not inspected pieces decided", P, "own.lines + NEW.quantity > d.open_quantity", "false", S, "only_inspected"),
    ("INV-01 other required grade", P, "IS DISTINCT FROM (req.grade_text, req.order_version, req.grade_id)", "IS DISTINCT FROM (NEW.required_grade_text, NEW.required_order_version, NEW.required_grade_id)", S, "copies_the_order"),
    ("Q3 standard of another customer", P, "JOIN public.commercial_customer_order o ON o.customer_id = s.customer_id\n              JOIN public.commercial_customer_order_line l ON l.order_id = o.id AND", "JOIN public.commercial_customer_order_line l ON", S, "copies_the_order"),
    ("standard not approved", P, "s.subject = 'PRODUCT' AND r.status = 'APPROVED'\n", "s.subject = 'PRODUCT'\n", S, "copies_the_order"),
    ("plan of nobody", P, "NEW.sample_plan_revision_id IS DISTINCT FROM plan OR ", "", S, "copies_the_order"),
    ("INV-11 decides on his own inspection", P, "IF NEW.status = 'DECIDED' AND " + W + "NEW.id, NEW.decided_by_id) THEN", "IF false THEN", S, "inv11"),
    ("INV-11 proposer forgotten", P, "stage = 'PROPOSED' AND recorded_by_id = p_person", "stage = 'PROPOSED' AND false", S, "inv11"),
    ("INV-11 file of a defect forgotten", P, "OR e.inspection_defect_id IN (", "OR false AND e.inspection_defect_id IN (", S, "inv11"),
    ("INV-11 reverses his own", P, "IF " + W + "d.inspection_id, NEW.reversed_by_id) THEN", "IF false THEN", S, "inv11"),
    ("INV-11 withdraws his own", P, "IF " + W + "NEW.inspection_id, NEW.withdrawn_by_id) THEN", "IF false THEN", S, "inv11"),
    ("INV-11 corrects his own", P, "IF " + W + "NEW.inspection_id, NEW.released_by_id) THEN", "IF false THEN", S, "correction_replaces"),
    ("INV-11 blocked goods", P, "IF " + W + "r.inspection_id, NEW.decided_by_id) THEN", "IF false THEN", S, "inv11"),
    ("judgement free", P, "NEW.judgement <> judged", "false", S, "judged_by"),
    ("unit free", P, " OR NEW.uom IS DISTINCT FROM c.uom", "", S, "judged_by"),
    ("INV-14 FAILED as VALID", P, "WHEN bool_or(valid_until IS NULL) THEN 'FAILED'", "", S, "inv14"),
    ("INV-14 longest validity", P, "p_day <= min(valid_until)", "p_day <= max(valid_until)", S, "inv14"),
    ("INV-14 future record", P, " AND calibrated_on <= p_day", "", S, "inv14"),
    ("defect not approved", P, "WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH') AND severity", "WHERE id = NEW.defect_id AND applies_to IN ('PRODUCT', 'BOTH') AND severity", S, "defects_and_files"),
    ("grade without a standard", P, "WHERE c.spec_revision_id = i.spec_revision_id AND g.id = NEW.grade_id", "WHERE g.id = NEW.grade_id", S, "pinned_standard"),
    ("grade at a middle gate", P, "IF i.is_final_gate IS FALSE THEN", "IF false THEN", S, "final_gate"),
    ("INV-06 more than the source", P, "IF NEW.quantity > (CASE NEW.source WHEN 'HELD' THEN q.held - own.held_now ELSE q.undecided END) THEN", "IF false THEN", S, "inv06"),
    ("INV-06 held by the same decision", P, "q.held - own.held_now", "q.held", S, "inv06"),
    ("INV-06 reversed decisions count", P, "\n       AND NOT EXISTS (SELECT 1 FROM public.quality_disposition_reversal WHERE disposition_id = d.id)", "", S, "inv24"),
    ("released without a final grade", P, "own.graded + NEW.quantity > (", "false AND own.graded + NEW.quantity > (", S, "only_as_decided"),
    ("INV-18 no record for a line", P, "'ck_quality_disposition_released_has_record", "'x", S, "numbered"),
    ("INV-24 records stay", P, "disposition_id = NEW.disposition_id AND state <> 'WITHDRAWN'", "false", S, "inv24"),
    ("INV-24 held pieces decided later", P, "- own_hold + own_held < 0", "- own_hold + own_held < -99", S, "inv24"),
    ("reversal without evidence", P, "WHERE disposition_reversal_id = NEW.id)", "WHERE true)", S, "inv24"),
    ("INV-22 record at a middle gate", P, "IF NOT b.is_final_gate THEN", "IF false THEN", S, "final_gate"),
    ("INV-23 withdrawn although received", P, "public.phase08_net_received(NEW.id) <> 0 OR ", "", S, "inv23"),
    ("INV-23 withdrawn although noticed", P, "public.phase08_net_received(NEW.id) <> 0 OR public.phase08_return_holds(NEW.id)", "public.phase08_net_received(NEW.id) <> 0", S, "inv23"),
    ("closed more than not received", P, "used + NEW.closed_for_receipt_quantity > NEW.quantity", "false", S, "is_split"),
    ("Q1 lower grade without a permit", P, "IF NEW.deviation_permit_id IS NULL THEN", "IF false THEN", S, "qc01"),
    ("INV-12 other accepted grade", P, " AND p.accepted_grade_id = p_rec.grade_id", "", S, "qc01"),
    ("INV-12 window", P, "           AND p.valid_from <= statement_timestamp() AND p.valid_to > statement_timestamp()\n", "", S, "qc01"),
    ("INV-12 state", P, "p.kind = 'GRADE_DIFFERENCE' AND p.state = 'APPROVED'", "true", S, "qc01"),
    ("INV-20 permit quantity", P, "IF used + NEW.quantity > p.quantity THEN", "IF false THEN", S, "inv20"),
    ("INV-20 withdrawn releases count", P, "r.deviation_permit_id = p.id AND r.state <> 'WITHDRAWN'", "r.deviation_permit_id = p.id", S, "inv20"),
    ("4.2b give-back ignored", P, "WHERE u.release_record_id = r.id AND u.entry_kind = 'GIVE_BACK'", "WHERE false", S, "wrong_dispatch"),
    ("INV-17 part of a correction", P, "THEN replaced NOT IN (0, r.quantity)", "THEN false", S, "correction_replaces"),
    ("correction without evidence", P, "IF replaced > 0 AND NOT EXISTS", "IF false AND NOT EXISTS", S, "correction_replaces"),
    ("hold without state", P, "IF (r.state = 'ON_HOLD') <> EXISTS", "IF false AND EXISTS", S, "active_hold"),
    ("INV-25 hold lifted too early", P, "WHERE release_record_id = NEW.release_record_id AND state = 'OPEN'", "WHERE false", S, "inv25"),
    ("INV-08 shipped while held", P, "IF r.state <> 'ACTIVE' OR NOT", "IF NOT", S, "within_its_release"),
    ("INV-20 shipped more than released", P, "IF bal.gone - greatest(", "IF false AND bal.gone - greatest(", S, "within_its_release"),
    ("4.2b wrong receipt not subtracted", P, "NEW.quantity + bal.not_here > r.quantity", "NEW.quantity > r.quantity", S, "wrong_receipt"),
    ("4.2b a refused delivery gives back", P, "IF source NOT IN ('DISPATCH_ENTRY_ERROR', 'RECEIPT_ENTRY_ERROR', 'GRADE_ERROR') OR NEW", "IF NEW", S, "refused_delivery"),
    ("4.2b nothing given back", P, "AND EXISTS (\n        SELECT 1 FROM public.quality_return_disposition_part x JOIN", "AND false AND EXISTS (\n        SELECT 1 FROM public.quality_return_disposition_part x JOIN", S, "wrong_dispatch"),
    ("wrong receipt not taken back", P, "AND qc_release_id = named[1] AND reversal_id IS NOT NULL", "AND qc_release_id = named[1]", S, "wrong_receipt"),
    ("GRADE_ERROR without a hold", P, "WHERE id = NEW.graded_release_record_id AND state = 'ON_HOLD'", "WHERE true", S, "repeats_its_notice"),
    ("INV-21 sum of the parts", P, "<> q.counted_quantity THEN", "< 0 THEN", S, "inv21"),
    ("a piece comes back twice", P, "IF NEW.quantity > public.phase08_returnable(", "IF false AND NEW.quantity > public.phase08_returnable(", S, "inv21"),
    ("part of another record", P, "WHERE notice_id = d.notice_id AND release_record_id = NEW.original_release_record_id", "WHERE true", S, "inv21"),
    ("return marked as new production", P, "CASE q.origin WHEN 'RECEIPT_ENTRY_ERROR' THEN o.disposition_id END", "o.disposition_id", S, "released_part or is_split"),
    ("state of a return", P, "IF r.state <> (CASE", "IF false AND r.state <> (CASE", S, "follows_its_inspection"),
    ("blocked more than the record", P, "IF bal.gone + bal.not_here + NEW.quantity >", "IF false AND NEW.quantity >", S, "inv25"),
    ("blocked without its hold", P, "WHERE id = NEW.product_hold_id AND release_record_id = NEW.release_record_id AND status = 'ACTIVE'", "WHERE id = NEW.product_hold_id", S, "inv25"),
    ("lock: record before a shipment", P, "SELECT * INTO r FROM public.quality_release_record WHERE id = NEW.release_record_id FOR NO KEY UPDATE;\n    PERFORM 1 FROM public.quality_dev", "SELECT * INTO r FROM public.quality_release_record WHERE id = NEW.release_record_id;\n    PERFORM 1 FROM public.quality_dev", R, "hold_stops"),
    ("lock: batch before a withdrawal", P, "    PERFORM public.phase08_lock_batch(NEW.work_batch_id);\n    IF TG_OP", "    IF TG_OP", R, "withdrawal_and_a_receipt"),
    ("lock: permit before a release", P, "WHERE id = NEW.deviation_permit_id FOR NO KEY UPDATE", "WHERE id = NEW.deviation_permit_id", R, "revoked_permit"),
    ("lock: record before a notice", P, "state <> 'WITHDRAWN' FOR NO KEY UPDATE", "state <> 'WITHDRAWN'", R, "notice_and_a_withdrawal"),
    ("R 1290 named by a returned part", P, "SELECT EXISTS (SELECT 1 FROM public.quality_return_disposition_part WHERE original_release_record_id = p_record)", "SELECT false", X, "rev1290"),
    ("R 1290 named by a shipment", P, "public.quality_deviation_permit_use WHERE release_record_id = p_record)\n", "public.quality_deviation_permit_use WHERE false)\n", X, "rev1290"),
    ("R 1290 named by blocked goods", P, "OR EXISTS (SELECT 1 FROM public.quality_blocked_goods_disposition WHERE release_record_id = p_record)", "", X, "rev1290"),
    ("R 1290 record of a customer return", P, "IF NEW.disposition_id IS NULL THEN", "IF false THEN", X, "rev1290"),
    ("R 1290 race", P, "            IF public.phase08_record_named(NEW.id) THEN", "            IF false THEN", R, "rev1290"),
    ("R 1291 count above the notice", P, "IF NEW.counted_quantity > n.received_quantity THEN", "IF false THEN", X, "rev1291"),
    ("R 1291 count above the received pieces", P, "IF NEW.counted_quantity > (SELECT sum(", "IF false AND NEW.counted_quantity > (SELECT sum(", X, "rev1291"),
    ("R 1291 closing forgets what came back", P, "used := greatest(bal.received, bal.gone) + bal.not_here;", "used := bal.received + bal.not_here;", X, "rev1291"),
    ("R 1291 count without the record lock", P, "    PERFORM 1 FROM public.quality_release_record WHERE id = ANY (named) ORDER BY id FOR NO KEY UPDATE;\n", "", R, "blocked_goods_wait"),
    ("R 1292 shipped pieces forgotten", P, "s.blocked + s.graded + greatest(s.used, s.customer), s.receipt", "s.blocked + s.graded, s.receipt", X, "rev1292"),
    ("R 1292 blocked goods forgotten", P, "s.blocked + s.graded + greatest(", "s.graded + greatest(", X, "rev1292"),
    ("R 1292 an undecided return keeps no room", P, "AND (q.id IS NOT NULL OR n.receipt_id IS NOT NULL)", "AND false", X, "keeps_its_room"),
    ("R 1293 grade required now", P, "AND p.required_grade_id = o.grade_id", "", X, "rev1293"),
    ("R 1294 whatever is open now", P, "own.lines + NEW.quantity > d.open_quantity", "false", X, "rev1294"),
    ("R 1295 permit for another standard", P, "(p.spec_revision_id IS NULL\n", "(true\n", X, "rev1295"),
    ("R 1295 permit for another package", P, "(p.technical_package_id IS NULL OR", "(true OR", X, "rev1295"),
    ("R 1295 more back than shipped", P, "CASE WHEN r.deviation_permit_id IS NOT NULL THEN b.shipped - b.sent_back END", "NULL", X, "rev1295"),
    ("R 1295 closed without a receipt", P, "coalesce(bal.received, 0) < 1 OR ", "", X, "rev1295"),
    ("R 1295 closed during a return", P, "> NEW.quantity OR public.phase08_return_holds(NEW.id) THEN", "> NEW.quantity THEN", X, "rev1295"),
    ("R 1295 corrected after a reversal", P, "\n           OR EXISTS (SELECT 1 FROM public.quality_disposition_reversal WHERE disposition_id = NEW.disposition_id) THEN", " THEN", X, "rev1295"),
    ("R 1296 editor decides", P, " OR p_person = ANY (content_editors)", "", X, "rev1296"),
    ("R 1296 inspector lifts", P, "IF NEW.status = 'RELEASED' AND " + W + "insp, NEW.released_by_id) THEN", "IF false THEN", X, "rev1296"),
    ("R 1297 missing value", P, "IF NEW.stage = 'FINAL' AND EXISTS (\n        SELECT 1 FROM public.quality_spec_char", "IF false AND EXISTS (\n        SELECT 1 FROM public.quality_spec_char", X, "rev1297"),
    ("R 1297 value outside", P, "AND m.judgement = 'OUTSIDE'", "AND false", X, "rev1297"),
    ("R 1297 replaced value counts", P, "\n           AND NOT EXISTS (SELECT 1 FROM public.quality_measurement WHERE supersedes_id = m.id)", "", X, "rev1297"),
    ("R 1298 batches first", P, "    PERFORM 1 FROM public.production_work_order\n      WHERE id IN", "    PERFORM 1 FROM public.production_work_batch WHERE id = ANY (p_batches) ORDER BY id FOR NO KEY UPDATE;\n    PERFORM 1 FROM public.production_work_order\n      WHERE id IN", R, "rev1298"),
    ("R 1299 later correction in part", P, "ELSE ARRAY[NEW.id, (to_jsonb(NEW) ->> 'replaces_id')::uuid] END", "ELSE ARRAY[NEW.id] END", X, "rev1299"),
    ("R higher grade by correction", P, "IF (SELECT rank FROM public.quality_grade WHERE id = NEW.grade_id) < (", "IF false AND (SELECT rank FROM public.quality_grade WHERE id = NEW.grade_id) < (", X, "higher_grade"),
    ("R 1300 state not told", "quality/services/releases.py", "        state=f.state,\n", "", X, "rev1300"),
    ("R 1300 closed part receivable", P, "THEN greatest(0, r.quantity - r.closed_for_receipt_quantity - b.not_here", "THEN greatest(0, r.quantity - b.not_here", X, "rev1300"),
    ("R conservation: withdrawal", P, "            IF public.phase08_record_named(NEW.id) THEN", "            IF false THEN", X, "no_sequence"),
    ("R conservation: returned parts", P, "RETURNS bigint\nLANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$\n    SELECT greatest(0, CASE\n", "RETURNS bigint\nLANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$\n    SELECT greatest(r.quantity, CASE\n", X, "no_sequence"),
    ("R conservation: closed part", P, "used + NEW.closed_for_receipt_quantity > NEW.quantity", "false", X, "no_sequence"),
    ("R conservation: blocked goods", P, "IF bal.gone + bal.not_here + NEW.quantity >", "IF false AND NEW.quantity >", X, "no_sequence"),
    ("R conservation: shipments", P, "IF bal.gone - greatest(", "IF false AND bal.gone - greatest(", X, "no_sequence"),
    ("a line in a later transaction", P, "IF d.decided_at IS DISTINCT FROM transaction_timestamp() THEN\n        RAISE EXCEPTION 'ck_quality_disposition_line_whole", "IF false THEN\n        RAISE EXCEPTION 'ck_quality_disposition_line_whole", R, "written_whole"),
    ("S 1310 reversal without Production", P, "IF NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE", "IF false AND NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE", X, "rev1310"),
    ("S 1310 reversal under another id", P, " AND reversal_id = NEW.id)", ")", X, "rev1310"),
    ("S 1310 decision not booked", P, "WHERE a.n IS DISTINCT FROM b.n", "WHERE false", X, "rev1310"),
    ("S 1310 decision booked with other pieces", P, "WHERE a.n IS DISTINCT FROM b.n", "WHERE a.n IS NULL OR b.n IS NULL", X, "rev1310"),
    ("S conservation: reversal without Production", P, "IF NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE", "IF false AND NOT EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal WHERE", X, "no_sequence"),
    ("S 1313 receipt taken back after the count", P, "d.origin, d.notice_id, d.counted_at)", "d.origin, d.notice_id, NULL)", X, "rev1313"),
    ("S 1313 receipt taken back before the count", P, " AND reversed_at > p_counted_at) c", " AND reversed_at IS NOT NULL) c", X, "rev1313"),
    ("S 1313 shipment without need of a permit", P, "NOT (no_permit_needed OR public.phase08_permit_fits(r))", "NOT public.phase08_permit_fits(r)", X, "rev1313"),
    ("S 1313 any shipment", P, "NOT (no_permit_needed OR public.phase08_permit_fits(r))", "false", X, "rev1293 or rev1313"),
    ("S 1313 count without the batch lock", P, "    PERFORM public.phase08_lock_batches(ARRAY(\n        SELECT r.work_batch_id FROM public.quality_return_notice_record x", "    PERFORM (ARRAY(\n        SELECT r.work_batch_id FROM public.quality_return_notice_record x", R, "rev1313"),
]  # fmt: skip


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], cwd=root, env=env, capture_output=True, text=True)  # noqa: S603


def migrate(below: str) -> None:
    for target in ([below], []):
        done = run("manage.py", "migrate", "platform_core", *target, "--noinput")
        assert done.returncode == 0, (done.stdout + done.stderr)[-2500:]


def failed(test: str, expression: str) -> list[str]:
    out = run(
        "-m",
        "pytest",
        "-q",
        "-x",
        "--reuse-db",
        "--show-capture=no",
        "--tb=line",
        f"platform_core/tests/{test}",
        "-k",
        expression,
    )
    assert out.returncode in (0, 1), (out.stdout + out.stderr)[-2500:]
    lines = [x for x in out.stdout.splitlines() if x.startswith(("FAILED", "ERROR", "E   "))]
    return lines[-1:] if out.returncode else []


BELOW = {P: "0804", G: "0800"}
half = os.environ.get("HALF")  # "0" or "1": every second mutant, for two parallel runs
only = sys.argv[3:]
MUTANTS = [x for x in MUTANTS if not only or any(o in x[0] for o in only)]
if half:
    MUTANTS = MUTANTS[int(half) :: 2]
migrate("0800")
for test, expression in sorted({(t, k) for *_, t, k in MUTANTS}):
    assert not failed(test, expression), f"the unchanged copy must pass: {test} {expression}"
print("PASS | unchanged copy, every selection", flush=True)
missed = 0
for name, file, old, new, test, expression in MUTANTS:
    path = CORE / file
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{name}: text not found"
    path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        if file in BELOW:
            migrate(BELOW[file])
        found = failed(test, expression)
    finally:
        path.write_text(text, encoding="utf-8")
    missed += not found
    print(f"{'DETECTED' if found else 'MISSED  '} | {name} | {found[0][:150] if found else '-'}", flush=True)
migrate("0800")
print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} detected")
sys.exit(1 if missed else 0)

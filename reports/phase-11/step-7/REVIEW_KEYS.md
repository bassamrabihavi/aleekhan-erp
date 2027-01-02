VERDICT: REWORK
(advisory: PHASE_11 is not formally started, so this claims no formal step status)

PHASE/STEP: PHASE_11 / 11.7 follow-up, monthly keys (A), and follow-ups of REV-1201..1203, REV-1211..1214 (B).
COMMIT: `8e947cb2`, `e67ada95` (A), `485670af` (B); reviewed at HEAD `5d8d647e`. PHASE_06 content of the merges was not judged.

Reason: the core of the keys held against every attack on early destruction, reuse, races, leaks and old dumps. No P0 or P1. But HEAD has
one red test (REV-1223), and in two states of the key directory old keys are not destroyed (REV-1221) or the alarm goes silent (REV-1222).
The employer's requirement is binding, and all three fixes are small.

## Own runs (databases `test_rev_a`, `test_rev_b`, both removed; reviewer's own logs were not kept in the repository)

| Check | Result |
|---|---|
| tests of the keys, of the fields, of the drill scripts | 139 passed (78 of them keys, the number of the report) |
| other PHASE_11 tests: assistant, races, events, integration, monitoring, schema, step 7, API, contract, migrations up and down | 1375 passed, **1 failed** (REV-1223) |
| the failed test with `control/` and `docs/` of `e67ada95` | 25 of 25 pass, so the merge with `afacf803` caused it |
| restore drill with the same dump restored twice | PASS; the third state (a forgotten copy still opens) is shown too |
| least-privilege roles | 334 passed, 1 failed, the PHASE_06 seed line named in the report |
| ruff, format, mypy, `makemigrations --check` | clean |
| `tsc`, `phase11b.test.tsx` | clean, 23 passed |
| 10 faults of the reviewer (7 keys, 3 fields) | 10 of 10 caught |
| 7 probes of the reviewer on damaged, lost, empty and unmounted directories | REV-1221, 1222, 1224, 1225 |
| rollback rehearsal | **not repeated**: stopped after 9.5 minutes (6 lines, all PASS); the log of the implementer took 51 minutes. Report log only |
| Playwright, performance, secret scan | not repeated, report log only |

## What was attacked and held

- **Early destruction:** UTC month end plus at least 90 days on the database clock; a shorter entry does not count; rows are asked again under the audit chain lock.
- **Destroyed name:** marker before file; neither `read` nor `create` gives a key; an old copy is not used and goes again.
- **Server key:** no path to `ALEEKHAN_DATA_KEYS`; a row that names one does not open.
- **Leaks:** no text or key in audit, events, errors, idempotency rows (answers hold ids only, the request is a keyed hash), log or dump.
- **Races and crashes:** first writer, late writer, four passes at once, crash before the file, after the file and between title batches.
- **Guard of the title (1102):** only title and month name together, to a later month; 13 other changes refused.

## CHECKS

- R01 ok: `git show --stat` of the three commits; no other phase touched by the PHASE_11 part.
- R02 ok: DEC-137 extension is in `control/decisions/DECISION_LOG.csv:260`; the up to 31 extra days are written down for the employer.
- R03 ok: migrations up and down rerun; no new migration, 1102 changed in place (unmerged, no real data).
- R04 ok: record and event in one transaction, after the file; `late` after a crash (rerun).
- R05 n/a: no calculation rule changed.
- R06 ok: contract 0.10.0-unmerged, `FIELD_CONDITION_IN_USE` 409 with place; API tests rerun.
- R07 ok with the report log for Playwright: only two texts of a disabled button and one label changed.
- R08 ok with REV-1221, REV-1222: see above; file modes 0600/0700 and owner checked.
- R09 ok: writes only to PHASE_11 tables, audit and outbox.
- R10 n/a.
- R11 not ok: REV-1221, REV-1222, REV-1226.
- R12 not ok: REV-1223. All other numbers of the report that were repeated are right.
- R13 not ok: REV-1222, REV-1223, REV-1226.
- R14 n/a: employer, at the Gate.

## Part B

REV-1201, 1202, 1203, 1211, 1212, 1213 and 1214 are **closed**. The database and the service refuse the same uses of a field (now, later, taken over); races in both orders
rerun; the faults «condition not asked», «later layout ignored» and «hidden value shown» are caught; a dropped guard is named; the key is searched in both base64 alphabets.

## ISSUES

- REV-1221 [P2] backend/platform_core/ai/retention.py:141 (`destroy_keys`), :161 (`_reseal_titles`) — one unreadable old key file stops the destruction of **every** key from
  that month on, for good. The key is read before its destruction even when no title needs it, and `KeyStoreUnusable` ends the whole loop — repro: gateway turned on,
  keys `ai-2020-01..03`, no rows; cut the first file to 5 bytes, or set its mode to 0640; two `purge_all()` runs: `keys_destroyed` 0, `key_store_failed` 1,
  all three files remain. `AI_KEYS_OVERDUE` does appear, but docs/ops/JOB_MONITORING.md names no such cause, and `BACKUP_RESTORE.md` 12 forbids deleting
  a key by hand, so IT has no way out — expected: read the key only when a living title needs it; a bad file of one month is counted and does not stop the others; a file
  that no row needs is destroyed although it is damaged; cause and action in the runbook — regression test required: damaged and wrong-mode file, with and without a living title, later months destroyed.
- REV-1222 [P2] backend/platform_core/ai/text_keys.py:48 (`current`), backend/platform_core/ai/retention.py:107 (`check_keys`), docs/ops/BACKUP_RESTORE.md:277-280 — an unmounted
  key volume is accepted at the start of a month, and the alarm then goes silent. Step 1 makes the directory with owner and mode 0700; step 2 puts a volume there. Without the mount the
  empty directory below passes every check. `current()` asks only whether rows know the key of **this** month, so the first text makes a new key on the system disk,
  the place step 2 forbids (snapshots, backup of the whole server) — repro: a title and a question in month 1; point the setting to an empty 0700 directory; first hour of month 2: verdict
  `AI_KEY_STORE_UNUSABLE`; one new title and question: `ai-2027-01.key` is made there, verdict `OK`, no reason; after month 1 is due: `keys_destroyed` 0, no alarm, and the old key
  is still on the real volume. After a remount the texts of month 2 do not open. JOB_MONITORING.md says «not mounted» is reported; that holds only until the next question —
  expected: no new key while the key of an earlier month that kept texts need is missing (and not destroyed), the monitoring asks for every month that kept rows name, and
  the document makes the mount point unusable without the volume (root, 0000) and sets owner and mode **after** mounting — regression test required: the repro above, and a real first month still works.
- REV-1223 [P2] backend/platform_core/tests/test_api_contract_planned_phase11.py:383 — red at HEAD: `test_blocked_operations_are_refused_and_decided_ones_are_logged`.
  The merge `5d8d647e` brought DEC-135 as APPROVED (`DECISION_LOG.csv:271`, `:289`); contract, code comments and documents of the phase still say
  PROVISIONAL — repro: run that file — expected: move the markers of `docs/api/planned/phase-11.yaml` to decided, and correct the text in engine, runtime, ERD, checklist and page; then the
  whole PHASE_11 suite at the merged commit — regression test: the existing one.
- REV-1224 [P3] backend/platform_core/ai/retention.py:174 — `KeyMissing` is not caught. If the key of the **present** month is lost while an old month has a living title, `texts.current()`
  raises out of `destroy_keys`: the command ends with a trace instead of its counts, and no later key is destroyed until the month changes. The texts were deleted before that —
  repro: `_long_talk`, clock at the due time, remove the new key file, `purge_all()` — expected: count it, go on with the other months, exit code 1 — regression test required.
- REV-1225 [P3] backend/platform_core/ai/retention.py:80 (`purge_all`), backend/platform_core/ops/assistant_health.py:61 — a restored dump from before the assistant was first turned on has no period. Then
  no key is destroyed, ever, and the monitoring says `NOT_NEEDED`, while newer dumps can still be opened with these keys — repro: gateway without period, key `ai-2020-01`:
  `purge_all()` all 0, key still there, no reason — expected: use the approved 90 days when months exist in the directory, or at least an alarm and a line in the
  restore table — regression test required.
- REV-1226 [P3] docs/ops/BACKUP_RESTORE.md:289 — the check before `rsync` asks for a `*.key` file. When the assistant is off for some months, the last key is destroyed and
  only `.destroyed` files are left: the script says «NOT copied», and the copy keeps the last key for good, against «a destroyed key goes there too» — repro: a directory with one `.destroyed`
  file only; the `ls` test fails. The exit code shows it, with a wrong reason — expected: accept `ai-*.key` or `ai-*.destroyed`, and run the commands once on a machine with rsync before real data — regression test: optional.

Not from this change: the red line of the roles check (`_ensure_matrix_v62`, `devtools/phase06_factories.py`) is confirmed. It belongs to PHASE_06 and must be green before any Gate.

EMPLOYER ATTENTION:
- تصمیم تازه‌ای لازم نیست. متن‌ها طبق خواسته شما با کلید ماهانه بسته می‌شوند و پس از نابودی کلید، نسخه پشتیبان قدیمی هم آن‌ها را باز نمی‌کند.
- برای آگاهی: متنِ روزهای نخست ماه در پشتیبان تا ۳۱ روز بیشتر از ۹۰ روز بازشدنی است.
- پیش از داده واقعی، واحد IT باید درایو رمزشده جدا و یک نسخه از پوشه کلیدها را آماده کند.

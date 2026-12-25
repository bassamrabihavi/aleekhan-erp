VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status)

PHASE/STEP: PHASE_11 / 11.7 follow-up, monthly keys, second round. COMMIT: `bd570737` (code), HEAD `79acd09b`; also the PHASE_11 files of `5d8d647e..e3c3ed9d` (DEC-135).

REV-1221 to REV-1226 are closed. No P0 or P1 is open. REV-1231 (P2) is a fault of the written procedure for IT, not of the program; **it must be corrected before real
data**, because the repair it describes usually cannot work.

## Round 1 issues

| REV | State | Reviewer's own evidence |
|---|---|---|
| 1221 | closed | four due months in one directory: empty file, mode 0640, a folder in place of the key, one good: one pass, `keys_destroyed` 4, no key bytes left |
| 1222 | closed | empty directory in the next month: no key made, alarm stays; fault «absent not asked» caught. Left over: REV-1232 |
| 1223 | closed | contract tests pass at HEAD; contract, gates, ERD, engine, checklist and pages say approved; the two-people rule itself is unchanged |
| 1224 | closed | by its test and by reading: counted, the other months go on, exit code 1 |
| 1225 | closed | without a period 90 days count, never fewer: fault «no lower limit» caught |
| 1226 | closed | the check accepts `.destroyed` files; still refuses an empty or unmounted source |

## Own runs (databases `test_rev_a`, `test_rev_b`, removed)

- Keys (92), contract, monitoring, drill scripts, privacy: 167 passed. ruff, mypy, tsc clean; `phase11` and `phase11b` unit tests 45 passed.
- Six faults: five caught. The sixth (a recorded loss does not end the «absent» state) changes nothing a test sees, see REV-1233.
- Five probes on idle, unmounted, crashed, damaged and mixed directories: results in the issues.
- **Not repeated, report logs read only:** full suites (1567 and 183 passed), drill, roles check (335 passed, 0 failed), rehearsal, Playwright, performance, secret scan.

## What was attacked and held

- **`--key-lost` refuses:** a readable key, wrong owner or mode, no directory setting, a month the database does not miss, an empty reason, a wrong name.
- **Misuse on an unmounted volume** (directory below it still usable): the marker is written there; after the mount the title opens again. No text is lost.
- **Older and newer restores:** an older dump finds the names of destroyed months, so nothing is blocked; a dump newer than the copy is blocked until the loss is declared.
- **Early destruction:** none found, with or without an entered period.

## CHECKS

- R01 ok: only PHASE_11 files in `bd570737`. R02 ok: DEC-135 APPROVED is in `control/decisions/DECISION_LOG.csv:271` and `:289`; whether the message is the employer's was not checked here.
- R03 ok: no migration; 1104 changed in comments only. R04 ok: marker, then audit in one transaction. R05 n/a.
- R06 ok: contract 0.11.0-unmerged, markers only. R07 ok: texts of pages only; Playwright by log. R08 ok with REV-1234. R09 ok.
- R10 n/a. R11 ok for the program; the procedure for IT has REV-1231. R12 ok: numbers repeated here are right. R13 ok with REV-1231, REV-1232.
- R14 n/a: employer, at the Gate.

## ISSUES

- REV-1231 [P2] docs/ops/BACKUP_RESTORE.md:300, :318, :342 — the hourly copy destroys what the repair needs. If one key file vanishes from the server, the check passes because other files are
  there, and `rsync --delete` removes the good copy within the hour; a damaged file overwrites it. The table then says «bring this file back from the copy». The same while a lost directory is
  being filled again: the timer deletes the files not yet brought back. The copy helps only when the whole disk is dead — repro: directory with `ai-2027-01.key` and
  `ai-2026-12.destroyed`, `ai-2027-02.key` missing: the check passes (rsync by its documented behaviour; none on this machine) — expected: the copy step deletes a key only if its
  `.destroyed` file is in the source, does not overwrite with a file that is not 32 bytes, otherwise stops with exit code 1; the repair starts with stopping the timer — regression test required: extend `test_the_copy_procedure_of_the_runbook` with a missing and a short key.
- REV-1232 [P3] backend/platform_core/ai/text_keys.py:107, docs/ops/BACKUP_RESTORE.md:291 — after an idle time of about four months every known month has its destruction recorded, so `absent()` is empty and an unmounted directory is
  accepted again: no alarm, new key on the bare directory. The document says this is possible «only on a server that never stored a text» — repro: one title, clock past the due time, `purge_all()`,
  empty 0700 directory, new title: `ai-2027-04.key` is made there, verdict without a reason. The mount point 0000 still protects — expected: when months are recorded as destroyed,
  ask for their markers, or correct the sentence. Also docs/ops/BACKUP_RESTORE.md:284: join the three commands with `&&`; if `mount` fails, `chown` and `chmod` make the bare mount point usable — regression test required if the code changes.
- REV-1233 [P3] backend/platform_core/ai/retention.py:166, :169 — `--key-lost` can end in two dead ends. (a) Declared while the volume was only unmounted, later the file is really damaged: the command says `recorded_now: false`,
  exit code 0, and does nothing; `AI_KEY_STORE_UNUSABLE` stays until the texts expire. (b) Crash after the marker, texts of the month already deleted: the next call is refused
  («does not miss this key») and the loss is never recorded, against the text of the function — repro: both done with the command — expected: (a) act again when the marker is not there; (b) accept a marker without a record — regression tests required.
- REV-1234 [P3] backend/platform_core/ai/retention.py:157 — a final act without a person: the audit row has `SYSTEM` and no actor. `outbox_dead_letter discard` demands `--user` with a role
  (REV-0133). Who may run `--key-lost` is written nowhere except «IT» — expected: `--user` with an active `owner_admin` or `it_ops`, in the audit — regression test required.
- REV-1235 [P3] backend/platform_core/ai/texts.py:19 — one damaged key of a kept month stops the whole list: `conversations()` ends with 503 (`KeyDamaged`), also for titles of good months. A missing key is named in its row instead.
  It works again after the file is brought back or declared lost — expected: treat `KeyDamaged` in lists like a text that does not open; the alarm is there already — regression test required.

EMPLOYER ATTENTION:
- تصمیم تازه‌ای لازم نیست. ایرادهای دور اول بسته شد.
- پیش از داده واقعی، دستور نسخه‌برداری ساعتی از پوشه کلیدها باید اصلاح شود (REV-1231)؛ وگرنه گم‌شدن یک کلید در سرور، نسخه سالم آن را هم پاک می‌کند.

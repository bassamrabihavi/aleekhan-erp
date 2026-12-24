# Follow-up of 11.7: a key per month for the texts of the assistant

Preparatory work; PHASE_11 is **not formally started** and no step status is claimed. Commit: `e67ada95`.
Order: employer, 2026-12-24 04:37 UTC (extension of DEC-137): «بله، با کلید جداگانه». Synthetic data only. The gateway stays OFF; there is no provider.
No new migration: the guard of the title was changed **in place in 1102** (order of the coordinator; 1101-1104 are unmerged and hold no real data).
A database migrated with the older 1102 must be made new. No contract, `control/`, `handoff/` or CHANGELOG file was touched.
The first part is commit `8e947cb2`; this file describes the whole.

## Round 4: the third review (`../step-8/REVIEW_DRAFT.md`, PASS advisory)

Commit of this round: `PENDING_COMMIT_SHA`. No migration, no permission, not reviewed yet. Where this section differs from round 3, this one holds.

| REV | What was done | Tests |
|---|---|---|
| 1242 an unreadable good key in the copy was replaced | only an absent file, or one that was read and has a wrong length, is replaced; every other one is the fault `UNREADABLE_IN_THE_COPY` | `test_a_file_in_the_copy_that_cannot_be_read_is_not_replaced` |
| 1243 the directory of another server was not recognised | both directories carry the same `copy-id`, written once by `--first-run`; without it, or with another one, nothing changes. Two different good keys of one month stop the run before anything is removed. An idle server and a full expiry go on working | `test_a_directory_of_another_server_changes_nothing`, `test_two_different_keys_of_a_month_stop_everything`, `test_the_first_run_connects_both_once`, `test_the_first_run_takes_no_copy_of_somebody_else`, `test_an_idle_server_is_no_fault` |
| 1245 a damaged key was called lost | «متن فعلاً باز نمی‌شود: فایل کلید آن خراب است»; a waiting question shows `AI_KEY_STORE_UNUSABLE` while the file is damaged (computed, not stored) | `test_a_damaged_key_closes_its_own_texts_only`, `test_the_texts_and_the_secrets_of_the_server_have_different_keys`, `test_a_waiting_question_says_that_its_key_is_damaged` |

`--first-run` cannot know whether the right volume is mounted when both sides are still empty: a person looks at both. Real local mounts were tried
(`../step-8/logs/r3-key_copy_real_mounts.log`), a mount of another machine was not.

## Round 3: the second review (`REVIEW_KEYS_R2.md`, PASS advisory, five new issues)

Commit of this round: `c6cb96e0`. No migration, no permission. Reviewed in round 4 (PASS, advisory). Where this section differs from round 2 below, this one holds.

| REV | What was done | Tests |
|---|---|---|
| 1231 the copy destroyed what the repair needs | `ops/backup/copy_ai_keys.py` replaces `rsync --delete`: a key leaves the copy only when its `.destroyed` marker is in the key directory; only 32 whole bytes are copied; a good key is never replaced by another one; any fault ends with exit code 1 and stops no other month. Hourly timer template. Every repair starts by stopping both timers | `test_phase11_key_copy.py` (18, real directories; only the question «is this a mount» is answered by the test) |
| 1232 idle for months, then unmounted | the program also misses months whose destruction or loss is in the audit but whose name is not in the directory; mount commands joined with `&&` | `test_an_unmounted_volume_is_seen_when_every_month_is_destroyed`, `test_a_month_that_only_the_audit_knows_is_missed_too`, `test_a_marker_that_is_lost_can_be_declared_too` |
| 1233 two dead ends of `--key-lost` | the marker decides, not the record: no marker = act again; marker without a record = record it. The refusal names the months that are missed | `test_a_loss_declared_on_the_wrong_directory_can_be_declared_again`, `test_a_loss_is_recorded_after_a_crash_also_when_the_texts_are_gone`; the end of the absent state in `test_a_key_that_is_lost_for_good_is_declared_and_the_work_goes_on` |
| 1234 no person | `--user` with an active `owner_admin` or `it_ops` role, the same check as `outbox_dead_letter`; the audit names him | `test_a_loss_is_declared_by_a_named_person` |
| 1235 a damaged key stopped the list | its rows are named as closed, like those of a missing key; the alarm stays | `test_a_damaged_key_closes_its_own_texts_only` |

A key file or directory that is **open to others** still stops the list with 503: that is a fault of the store, not of one text.
Deliberate faults, runs and logs: `../step-8/logs/r2-*`, table in `../step-8/PHASE_REPORT_DRAFT.md` section 5. The script was not run on a mount of another machine.

## Round 2: the review (`REVIEW_KEYS.md`, REWORK)

Commit of this round: `bd570737`, on the merge `e3c3ed9d`. No migration, no contract change.

| REV | What was done | Tests (`test_phase11_text_keys.py`) |
|---|---|---|
| 1221 one bad old file stopped every destruction | each month alone: trouble is counted (`key_store_failed`) and the others go on. A key is read only when a living title needs it, so a bad file that nobody needs is destroyed when due. Runbook table «A key that is damaged or lost» | `test_a_bad_file_stops_no_other_month_...`, `test_a_bad_file_that_a_living_title_needs_...` (short file, wrong mode) |
| 1222 unmounted volume | no new key while a month that the database knows is not in the directory; monitoring asks for the same months, also after their texts expired, and tries the keys of all kept texts. Mount point root 0000, owner and mode after mounting | `test_an_unmounted_volume_gets_no_new_key_and_the_alarm_stays` (with a real first month) |
| 1223 red test | closed by `acb446fb` (DEC-135 APPROVED) | `test_api_contract_planned_phase11.py` |
| 1224 lost key of the present month ended the pass | caught and counted, exit code 1, other months destroyed | `test_a_lost_key_of_today_ends_no_pass_and_stops_no_other_month` |
| 1225 dump from before the first use | without an entered period the approved 90 days count; monitoring looks at the keys as soon as a directory is named. A server without assistant and directory stays quiet | `test_a_database_from_before_the_first_use_...` |
| 1226 copy of a directory with only `.destroyed` files | accepted; empty, foreign or unmounted source still refused | `test_the_copy_procedure_of_the_runbook` runs the commands of the document with stand-ins for `mountpoint` and `rsync` |

**The way on when a key is lost for good.** «Known» = a row names the month and neither a destruction nor a loss is recorded in the audit. So a fresh
installation is not blocked, and a wrong directory is. IT ends the block by
`manage.py run_ai_retention --key-lost ai-YYYY-MM --reason "..."`: marker first, then the audit record (`platform.ai_retention.declare_key_lost`), final. It is
refused for a key that can be read, for a wrong owner or mode, for a month the database does not miss, and without a reason. A store-identity file was
not chosen: it would be a second thing to copy and restore, and the names of the months already say whose directory it is.

**Limits.** The program cannot see an unmounted volume on a server that never stored a text; there only the mount point (root, 0000) protects. `--key-lost`
cannot know that a volume is only not mounted; the runbook says to check first. After a restore of an older dump the state of the directory is no longer called unusable
while texts of a destroyed key wait for their deletion; `AI_TEXTS_OVERDUE` says it.

| Check of round 2 | Result | Log |
|---|---|---|
| PHASE_11 engine, assistant, keys (92), races, schema; `test_schema`, settings, identity, events, documents, planned contracts | 1567 passed, 1 skipped (no clamd) | `keys-r2-pytest_engine.log` |
| PHASE_11 API, monitoring, integration, step 7, events, migrations up and down | 183 passed | `keys-r2-pytest_api.log` |
| performance | 4 passed | `keys-r2-perf.log` |
| deliberate faults of this round | 23 of 23 caught in the first run | `keys-r2-deliberate_faults.log` |
| restore drill | PASS, 55 checks | `keys-r2-drill.log` |
| least-privilege roles | 335 passed, 0 failed | `keys-r2-roles_check.log` |
| rollback rehearsal | PASS, 105 checks | `keys-r2-rollback_rehearsal.log` |
| Playwright `phase11`, `phase11b` (Chromium 1243, this Playwright version expects 1248) | 11 passed; server stopped: 1 passed | `keys-r2-playwright.log` |
| ruff, format, mypy, `makemigrations --check`, tsc | clean | `keys-r2-*.log` |
| frontend unit tests | 270 passed | `keys-r2-frontend_unit.log` |
| secret scan | 0 findings (history not scanned) | `keys-r2-secret_scan.log` |

Everything below describes the first two parts; its numbers are of commit `e67ada95`.

## A title that is still in use

A title lives as long as a question of its conversation, so it can outlive the key of its month. When the key is due, `destroy_keys` first seals every
living title of that month again with the key of today, then destroys the old key. The old copy of the title in a backup stays closed.

- Batches of 500, each one transaction with the lock that every writer takes and with locked rows. A crash loses the open batch only.
- A title that does not open (damaged, key missing) stops no other title. It is counted (`titles_closed`); while the key file is there, the key stays
  and is reported (`keys_in_use`, `AI_KEYS_OVERDUE`). If the key itself is gone, the page names the title as closed; monitoring has no reason of its own for it.
- **Audit: yes.** One row per batch, `platform.ai_retention.reseal_titles`: old and new key name and the number of titles, never which title or its
  text. No outbox event, because nothing that anybody reads has changed.
- The database (`phase11_ai_title_guard`) allows this one change only: `platform_ai_conversation`, title and `key_ref` together, both names a month,
  the new one later, title living before and after, no other column except `updated_at` and `row_version`. Notes keep the old rule: they are deleted
  with their question.
- Proof that the old copy is closed: `test_a_living_title_gets_the_new_key_and_the_old_copy_stays_closed` opens the old ciphertext before, fails to
  open it after, and puts it back into the row as a restore would.

## What was built

| Part | File |
|---|---|
| files: make, read, destroy, refuse an unsafe directory | `backend/platform_core/identity/key_store.py` (new) |
| month (UTC, `ai-YYYY-MM`), first use, «which rows need it» | `backend/platform_core/ai/text_keys.py` (new) |
| sealing with the month key only; look again under the lock before storing | `ai/texts.py`, `conversations.py`, `proposals.py`, `runner.py`, `gateway.py`; `identity/crypto.py` (same format, key given by the caller) |
| living titles sealed again | `ai/retention.py`, guard in `migrations/1102_phase11_db_guards.py` |
| destruction, record, resume | `ai/retention.py`, `run_ai_retention`, event `platform.ai_retention.key_destroyed` in `engine/events.py` |
| monitoring | `ops/assistant_health.py`, `ops/health.py`; labels in `frontend/src/lib/labels11.ts` |
| setting | `ALEEKHAN_AI_KEY_DIR` (`settings.py`, `.env.example`, `e2e.sh`); tests have a temporary directory per worker |
| drill | the same dump restored twice, before and after the destruction; roles check and rehearsal got the setting |
| documents | `BACKUP_RESTORE.md` 12, `JOB_MONITORING.md`, `DB_ROLES.md`, `PHASE_11_ENGINE.md`, `PHASE_11_RUNTIME.md`, security checklist, decision inputs and packet |

Choices the brief left open:

- The key files are handled in `identity/`, not in `ai/`: a test forbids `os` in the assistant package.
- The longer of the entered days and the approved 90 counts, so an older entry in a restored database shortens nothing.
- A lost key gets no replacement of the same name. If directory **and** copy are lost, the assistant stores nothing until the next month.
- A text whose key is gone is named in lists (title, note) or shown like a deleted one (question, answer). Its sources are hidden, because the rights they need were sealed with the answer.
- A row that names a data key of the server does not open and is deleted after its period.

## Evidence (`logs/`)

| Check | Result | Log |
|---|---|---|
| tests of the keys (77 before the last case was added, 78 with it) | 78 passed | `keys-pytest_text_keys.log` |
| PHASE_11: API, monitoring, integration, step 7 | 171 passed | `keys-pytest_phase11.log` |
| all other PHASE_11 tests (with the tests of the keys), schema, settings, events, identity, MFA, documents, contract | 1633 passed, 1 skipped (no clamd) | `keys-pytest_related.log` |
| PHASE_11 migrations up and down, list of the guards | 16 passed | `keys-pytest_migrations.log` |
| performance (`-m perf`) | 4 passed | `keys-perf_phase11.log` |
| deliberate faults, first part (run on `8e947cb2`, not repeated) | 32 of 32 caught | `keys-deliberate_faults.log` |
| deliberate faults, titles and guard | 23 of 23 caught | `keys-deliberate_faults_titles.log` |
| restore drill | PASS, 55 checks | `keys-drill.log`, `keys-drill_report.json` |
| least-privilege roles | 334 passed, **1 failed (PHASE_06, below)** | `keys-roles_check.log` |
| Playwright, `phase11.spec.ts` and `phase11b.spec.ts` | 11 passed; server stopped: 1 passed | `keys-playwright_phase11.log` |
| rollback rehearsal | PASS, 105 checks | `keys-rollback_rehearsal.log`, `keys-rehearsal_report.json` |
| ruff, format, mypy, `makemigrations --check` | clean | `keys-ruff_check.log`, `keys-ruff_format.log`, `keys-mypy.log`, `keys-makemigrations_check.log` |
| frontend types, eslint (two files), unit tests | clean | `keys-frontend_*.log` |
| secret scan | 0 findings (history not scanned) | `keys-secret_scan.log` |

**The failed roles check is not from this change.** The merged PHASE_06 commit `6161e15e` made `_ensure_matrix_v62` (`devtools/phase06_factories.py`) run
`Permission.objects.filter(...).update(description_fa=...)` every time, and the role of the program may not write `platform_permission`. So `seed_phase06`
stops there. Only seed code is affected. All PHASE_11 lines of the check pass. Not changed here; before the merge the check had 0 failures.

**Corrected:** `test_no_password_or_secret_columns_in_clear` failed since migration 1101. It now names the five token counters exactly and demands that each is
an integer column; every other column name with «token», «password» or «secret» still fails it.

**Playwright** ran on the Chromium of this machine (revision 1243; this Playwright version expects 1248), through a temporary folder with links.

**Skipped:** the virus scanner (no clamd).

## Faults that the tests catch

Key file: a second creator replaces it; written under its final name; read again after an old copy; a destroyed name gets a new key; rest of a crashed
creation survives; file removed before the marker; owner and mode of the directory, or mode of the key file, not checked; half usable directory; link followed;
directory inside the stored files; path in the error. Month: lost key replaced; month in local time. Destruction: a note, or other texts than
the question, do not count; rows not asked; rows asked only outside the lock; time not asked; 90 days from the start of the month; shorter entry accepted;
destroyed although a text could not be deleted; missing record never written; record written twice. Use: writer does not look
again; one closed text stops the list; sources of a closed answer shown; question without key started; answer without key breaks the run; switch
turned on without a key. Monitoring: overdue key, or wrong directory, not reported.
Titles: guard absent; also for notes; same title; deletion time, old key, new key, end of the pattern, month 13, order, same month or other columns not
checked; status may change. Re-seal left out; rows not locked; first batch only; one closed title stops all, is not counted, or becomes an empty title;
old key used again; key name not changed; no audit row; its audit row taken for the record of the destruction; key destroyed although a title did not open.
Here the first run missed 1 of 23 (the audit row taken for the destruction): the crash after the removal of the file was not tested together with a title. The
case was added.

In the first part the first run missed 2 (of 29): a destroyed name whose new file was made but never used, and a directory inside the stored files. Both tests were too weak and
were corrected; three faults were added.

## Open points

1. (closed) PHASE_06 corrected its seed code; the roles check has 0 failures.
2. For the employer to know: one key serves a whole month and goes 90 days after the month has ended. So in an old backup a text of the first day of a month can
   be opened up to 31 days longer than its own 90 days; a text of the last day, no longer.
3. IT, before real data: encrypted volume without snapshots, the one copy on another machine that follows every destruction, trimming and disposal of disks. The program does not
   make or watch the copy. The commands in `BACKUP_RESTORE.md` 12 run in a test with a stand-in; with a real `rsync` and a real mount they were **not run** (none on this machine).
4. Removing a file does not overwrite its blocks. This is written down as it is.
5. A damaged title keeps the key of its month until the last question of its conversation has expired. It is reported.
6. Owner and mode of the directory are checked on Linux only. Windows was not tried.

# Follow-up of 11.7: a key per month for the texts of the assistant

Preparatory work; PHASE_11 is **not formally started** and no step status is claimed. Commit: `PENDING_COMMIT_SHA`.
Order: employer, 2026-12-24 04:37 UTC (extension of DEC-137): «بله، با کلید جداگانه». Synthetic data only. The gateway stays OFF; there is no provider.
No new migration: the guard of the title was changed **in place in 1102** (order of the coordinator; 1101-1104 are unmerged and hold no real data).
A database migrated with the older 1102 must be made new. No contract, `control/`, `handoff/` or CHANGELOG file was touched.
The first part is commit `8e947cb2`; this file describes the whole.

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

1. PHASE_06: the seed code above, so that the roles check passes again.
2. For the employer to know: one key serves a whole month and goes 90 days after the month has ended. So in an old backup a text of the first day of a month can
   be opened up to 31 days longer than its own 90 days; a text of the last day, no longer.
3. IT, before real data: encrypted volume without snapshots, the one copy on another machine that follows every destruction, trimming and disposal of disks. The program does not
   make or watch the copy. The `rsync` commands in `BACKUP_RESTORE.md` 12 were **not run** here (no rsync on this machine).
4. Removing a file does not overwrite its blocks. This is written down as it is.
5. A damaged title keeps the key of its month until the last question of its conversation has expired. It is reported.
6. Owner and mode of the directory are checked on Linux only. Windows was not tried.

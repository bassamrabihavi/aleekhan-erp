# Follow-up of 11.7: a key per month for the texts of the assistant

Preparatory work; PHASE_11 is **not formally started** and no step status is claimed. Commit: `PENDING_COMMIT_SHA`.
Order: employer, 2026-12-24 04:37 UTC (extension of DEC-137): «بله، با کلید جداگانه». Synthetic data only. The gateway stays OFF; there is no provider.
No migration was written. No contract, `control/`, `handoff/` or CHANGELOG file was touched.

## Not finished: a living title is not sealed again

The brief asks to seal the title of a long conversation again with the present key. The database refuses it: `phase11_ai_title_guard` (migration 1102)
lets a stored title only be deleted, and `key_ref` stays with its text. Changing that needs a migration, which the brief forbids without a question.
**Effect today:** while a conversation is in use, the key of the month in which it began stays, and with it all texts of that month in old
backups. It is safe (nothing is lost) and visible (`keys_in_use`, `AI_KEYS_OVERDUE`), but for these months the promise of the employer's answer is not kept.
Pinned by `test_a_living_title_keeps_its_old_key_because_the_database_refuses_a_new_one`.

Proposed migration (not written, not tried): in the guard, for `platform_ai_conversation` only, also allow an update that changes title **and** `key_ref`
together, where `text_deleted_at` stays null and the new `key_ref` is a later month (`^ai-[0-9]{4}-(0[1-9]|1[0-2])$`). Then `destroy_keys` seals the titles
of a due key again in the transaction that destroys it. Alternative without a migration: delete a title after its own 90 days, also in a
conversation that goes on. That changes the rule for titles, so it was not done.

Notes need nothing: a note is deleted with its question and has the key of its own, later day.

## What was built

| Part | File |
|---|---|
| files: make, read, destroy, refuse an unsafe directory | `backend/platform_core/identity/key_store.py` (new) |
| month (UTC, `ai-YYYY-MM`), first use, «which rows need it» | `backend/platform_core/ai/text_keys.py` (new) |
| sealing with the month key only; look again under the lock before storing | `ai/texts.py`, `conversations.py`, `proposals.py`, `runner.py`, `gateway.py`; `identity/crypto.py` (same format, key given by the caller) |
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
| PHASE_11: API, monitoring, integration, step 7 | 171 passed | `keys-pytest_phase11.log` |
| all other PHASE_11 tests (with `test_phase11_text_keys.py`), schema, settings, events, identity, MFA, documents, contract | 1609 passed, 1 skipped, **1 failed (older, below)** | `keys-pytest_related.log` |
| PHASE_11 migrations | 9 passed | `keys-pytest_migrations.log` |
| performance (`-m perf`) | 4 passed | `keys-perf_phase11.log` |
| deliberate faults | 32 of 32 caught | `keys-deliberate_faults.log` |
| restore drill | PASS, 55 checks | `keys-drill.log`, `keys-drill_report.json` |
| least-privilege roles | 333 passed, 0 failed | `keys-roles_check.log` |
| rollback rehearsal | PASS, 105 checks | `keys-rollback_rehearsal.log`, `keys-rehearsal_report.json` |
| ruff, format, mypy, `makemigrations --check` | clean | `keys-ruff_check.log`, `keys-ruff_format.log`, `keys-mypy.log`, `keys-makemigrations_check.log` |
| frontend types, eslint (two files), unit tests | clean | `keys-frontend_*.log` |
| secret scan | 0 findings (history not scanned) | `keys-secret_scan.log` |

**The failed test is older than this change:** `test_phase01_identity.py::test_no_password_or_secret_columns_in_clear` lists every column whose name
contains «token». Migration 1101 added `input_tokens`, `output_tokens` and `tariff_unit_tokens` (counts for the cost), and the list was not extended. Not changed here.

**Skipped:** the virus scanner (no clamd).

## Faults that the tests catch

Key file: a second creator replaces it; written under its final name; read again after an old copy; a destroyed name gets a new key; rest of a crashed
creation survives; file removed before the marker; owner and mode of the directory, or mode of the key file, not checked; half usable directory; link followed;
directory inside the stored files; path in the error. Month: lost key replaced; month in local time. Destruction: a note, or other texts than
the question, do not count; rows not asked; rows asked only outside the lock; time not asked; 90 days from the start of the month; shorter entry accepted;
destroyed although a text could not be deleted; missing record never written; record written twice. Use: writer does not look
again; one closed text stops the list; sources of a closed answer shown; question without key started; answer without key breaks the run; switch
turned on without a key. Monitoring: overdue key, or wrong directory, not reported.
The first run missed 2 (of 29): a destroyed name whose new file was made but never used, and a directory inside the stored files. Both tests were too weak and
were corrected; three faults were added.

## Open points

1. The migration for the title guard (above).
2. For the employer to know: in an old backup a text can be opened up to 31 days longer than its 90 days, because a key serves a whole month.
3. IT, before real data: encrypted volume without snapshots, the one copy on another machine that follows every destruction, trimming and disposal of disks. The program does not
   make or watch the copy. The `rsync` commands in `BACKUP_RESTORE.md` 12 were **not run** here (no rsync on this machine).
4. Removing a file does not overwrite its blocks. This is written down as it is.
5. Playwright was not run: no page changed, only labels. `e2e.sh` got the new setting and was only checked for syntax.
6. Owner and mode of the directory are checked on Linux only. Windows was not tried.

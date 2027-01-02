VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)

PHASE/STEP: PHASE_11 / 11.8 draft, last round of 11.7 keys and 11.5 pages 42/47   COMMIT: `baf98513` (diff `2ea06ab1..baf98513`)

No P0/P1. REV-1231..1235 are fixed. One P2 (a reviewer's file was altered) should be undone before anything else is built on these reports.

## Own runs (worktree at `baf98513`, clean)

| Run | Result |
|---|---|
| pytest: text keys, key copy, API flows, step 7 privacy, monitoring, contracts | 255 passed (one test database) |
| own attack tests on the keys (temporary file, removed) | 2 passed, output read by hand |
| `ruff check`, `ruff format --check`, `mypy .` (613 files), `tsc` | clean |
| vitest `phase11.test.tsx`, `phase11b.test.tsx` | 60 passed |
| `copy_ai_keys.py` on real tmpfs mounts, 50 runs stopped by `kill -9` | then one normal run: 15 keys, 16 markers, no temporary file, contents equal |
| fidelity from the clean committed tree, page 42 (1440/1180/768/390) | 96.6 / 97.2 / 98.1 / 96.1 % |
| fidelity from the clean committed tree, page 47 (1440/1180/768/390) | 98.2 / 96.1 / 96.4 / 96.5 % |

Not rerun by me in this round: the full backend suite, the restore drill, the full Playwright set, a mount of another machine. For the first three I compared the draft with its logs only.

CHECKS:
- R01 ok — only PHASE_11 files, its ops files and small shared moves (`console_user` in `authz/policy.py`, same rule); no migration, no permission.
- R02 ok — open decisions stay open (DEC-024, 134, 138, 139, 140, 141, 142, 144); one priority is contradictory (REV-1244).
- R03 ok — destroyed marker decides in `declare_lost`; a readable key is refused ("this key can be read: it is not lost").
- R04 ok — repeating `--key-lost` is harmless; interrupted copies heal with the next run.
- R05 ok — `listRuleSimulations`: order `-created_at,-id`, paging tested, contract tests green.
- R06 ok — simulations: 403 for reader and stranger, 404 for a rule of another kind; `--key-lost` refused without name and without `owner_admin`/`it_ops`.
- R07 ok — fidelity above, all 8 values >= 95 %; the 768 px screenshot of page 42 shows readable cards.
- R08 ok — `declare_key_lost` is audited as `USER` with the right person.
- R09 ok — imports and ownership tests green in the run above.
- R10 ok — copy: rc 1 on every fault I produced except REV-1242 and REV-1243.
- R11 ok — more than 25 numbers of the draft compared with logs and code, all right; the omissions are REV-1244.
- R12 ok — no key material, text or personal data found in the outputs, logs and reports of this round.
- R13 ok — REV-1231..1235 each have a test or a runbook line; all `file::test` names in `TRACE_MAP.md` exist.
- R14 n/a — employer, at Gate time.

What was attacked and held: swapped source and copy, a destroyed key that comes back, same directory, link, one side not mounted, wrong mode, empty source, full or read-only copy, FIFO/directory/link instead of a key, vanished and damaged server key (the good copy stays).

The draft claims no phase or step status, PASS or Gate for PHASE_11. `PHASE_REPORT_DRAFT.json` carries `review_request: "PASS"` only because the schema allows no other neutral value; its `status` is `PARTIAL`.

ISSUES:
- REV-1241 [P2] `reports/phase-11/step-4/REVIEW_R2.md:61` — Commit `baf98513` ("Report sha") changed a reviewer's file: in REV-1167 the quoted `PENDING_COMMIT_SHA` became `c6cb96e0`, so the finding now says something false. — Repro: `git show baf98513 -- reports/phase-11/step-4/REVIEW_R2.md`. — Fix: restore the line; replace the sha only in named report files, never in `REVIEW*.md`. I found no other review altered by a sha commit in phase-11. — Regression test: not required.
- REV-1242 [P3] `ops/backup/copy_ai_keys.py:51-56` — `key_of()` returns `None` for every open error, so a good key in the copy that cannot be opened counts as absent and is replaced by a different server key, rc 0, no fault. BACKUP_RESTORE says a good key is never replaced by another one. — Repro: different keys of one month, the one in the copy mode 000, run as a non-root user. As root the mode does not matter, but by reading the code a mount that refuses root or an I/O error takes the same path (not reproduced). — Fix: replace only an absent file or one that was read and has a wrong length; anything else is a fault. — Regression test: required.
- REV-1243 [P3] `ops/backup/copy_ai_keys.py:100` (`copy`) — A mounted directory of another server or of staging as source is not recognised: its `ai-2027-01.destroyed` deleted the good key of that month in the copy, rc 0, no fault, and its own keys were mixed in. — Repro: two mounted directories with different keys, a marker in the source. — Fix: before any removal stop when a month present on both sides has different keys, and record which server a copy belongs to; at least a warning in section 12. — Regression test: required.
- REV-1244 [P3] `reports/phase-11/step-8/PHASE_REPORT_DRAFT.md:44-53`, `OPEN_ITEMS.md` — (a) The commit table omits `e64ed83d` (11.2), `bb17f71b` (11.4), `05f47751` and `32d3df29` (11.5), `bd570737` (keys, rework 1). (b) DEC-140 is P0 in the draft and the decision packet, but P1 in `control/decisions/DECISIONS_ADDENDUM.csv:106`. (c) The note that every number comes from an uncommitted tree can now be updated for pages 42 and 47. — Fix: complete and correct. — Regression test: not required.
- REV-1245 [P3] `backend/platform_core/ai/conversations.py:46`, `proposals.py:28`, `runner.py` (`_start`) — With a damaged key the user reads «کلید آن دیگر وجود ندارد», although the file can be brought back and the text then opens again (I did both). A question asked meanwhile stays `QUEUED` without a reason until the queue timeout, and `OPEN_ITEMS.md` does not mention it. Monitoring does report `AI_KEY_STORE_UNUSABLE`. — Repro: write 5 bytes into the month's key file, list the conversations, run the runner. — Fix: a separate text for a damaged key ("cannot be opened at the moment"), and either a clear error code for the question or a line in OPEN_ITEMS. — Regression test: required for the text.

EMPLOYER ATTENTION:
- این بررسی مشورتی است؛ فاز ۱۱ هنوز رسماً شروع نشده و هیچ Gate یا گامی با آن تأیید نمی‌شود.
- هشت تصمیم هنوز باز است: DEC-024، 134، 138، 139، 140، 141، 142 و 144.
- پیش از ورود دادهٔ واقعی، کپی کلیدها باید یک بار با دستگاه دوم واقعی آزمایش شود.

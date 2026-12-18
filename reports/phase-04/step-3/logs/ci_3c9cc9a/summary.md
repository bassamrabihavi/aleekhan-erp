# CI summary

Commit `3c9cc9a83d66a38ac636db0f8eb86d2479fd1576` | machine cloud-vm | 2026-12-17T18:52:28Z

Worktree at the end of the run: 0 modified tracked file(s), 2 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` 1436a44d91724c4b8482553f8ca13a69e5e2915b
- `frontend` a8a25f7a863b535551ebcf76c0fa667384795bf3
- `tools` 3679e4680bf2a14b53b27227e74e8bb0d1163c61
- `ops` 6cb4ab60d4dcc67dfd753303846ef00c002b14b5
- `docs` b334f826a07ea3aa27b4051ead192aa00a1df2f4
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 1 | 01_lint.log |  |
| type | PASS | 0 | 27 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | FAIL | 1 | 1810 | 04_unit.log |  |
| migration | PASS | 0 | 1360 | 05_migration.log |  |
| contract | PASS | 0 | 146 | 06_contract.log |  |
| authz | PASS | 0 | 152 | 07_authz.log |  |
| frontend | PASS | 0 | 80 | 08_frontend.log |  |
| e2e | PASS | 0 | 424 | 09_e2e.log |  |
| perf | PASS | 0 | 781 | 10_perf.log |  |
| security | PASS | 0 | 97 | 11_security.log |  |
| ops | PASS | 0 | 2627 | 12_ops.log |  |
| artifacts | PASS | 0 | 3 | 13_artifacts.log |  |

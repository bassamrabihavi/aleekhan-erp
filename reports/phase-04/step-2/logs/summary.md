# CI summary

Commit `538826fb0d5fdcd5da5ae9d5d053af379c110718` | machine cloud-vm | 2026-12-17T11:29:21Z

Worktree at the end of the run: 24 modified tracked file(s), 55 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` bdac7125eadb73baf13ce02901c757c6b4d754b2
- `frontend` f27b475adeaced9321e05a09d69377b222621db5
- `tools` 3679e4680bf2a14b53b27227e74e8bb0d1163c61
- `ops` 6cb4ab60d4dcc67dfd753303846ef00c002b14b5
- `docs` e2ed8d096799860acfd768638a60c7b4b4737789
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 0 | 01_lint.log |  |
| type | PASS | 0 | 2 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | FAIL | 1 | 1665 | 04_unit.log |  |
| migration | PASS | 0 | 1197 | 05_migration.log |  |
| contract | FAIL | 1 | 133 | 06_contract.log |  |
| authz | PASS | 0 | 127 | 07_authz.log |  |
| frontend | PASS | 0 | 70 | 08_frontend.log |  |
| e2e | FAIL | 1 | 359 | 09_e2e.log |  |
| perf | PASS | 0 | 719 | 10_perf.log |  |
| security | PASS | 0 | 79 | 11_security.log |  |
| ops | PASS | 0 | 2698 | 12_ops.log |  |
| artifacts | PASS | 0 | 3 | 13_artifacts.log |  |

# CI summary

Commit `7a6348b11862e76a49f441e9a524e33b8d2449a5` | machine cloud-vm | 2026-12-21T23:06:12Z

Worktree at the end of the run: 0 modified tracked file(s), 1 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` c211905e578dd12b5921d7503c5db9c54693b326
- `frontend` 1426ee3505d4f3081621fcccb56767fb77c3b0d0
- `tools` a23eb1dfda3f5577c3427be04dc7f0313013bfbe
- `ops` 9847b1995c5bd987495e2d50dcd7b1020ada63f7
- `docs` 33017970708dbece2276ece52ba6589bddfc807b
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 1 | 01_lint.log |  |
| type | PASS | 0 | 36 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | PASS | 0 | 3092 | 04_unit.log |  |
| migration | PASS | 0 | 543 | 05_migration.log |  |
| contract | PASS | 0 | 58 | 06_contract.log |  |
| authz | PASS | 0 | 67 | 07_authz.log |  |
| frontend | PASS | 0 | 112 | 08_frontend.log |  |
| e2e | PASS | 0 | 499 | 09_e2e.log |  |
| perf | PASS | 0 | 590 | 10_perf.log |  |
| security | PASS | 0 | 128 | 11_security.log |  |
| ops | PASS | 0 | 1512 | 12_ops.log |  |
| artifacts | PASS | 0 | 3 | 13_artifacts.log |  |

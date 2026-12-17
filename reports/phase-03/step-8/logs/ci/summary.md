# CI summary

Commit `5cf5daa9fbb148879fdb8a17cc162a5ae4722a6d` | machine cloud-vm | 2026-12-17T01:36:48Z

Worktree at the end of the run: 0 modified tracked file(s), 2 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` 1507b483263b69969937bac0409503b184ad1434
- `frontend` 45a8b644a1adc047d5c1dfe17b0136e8091adc06
- `tools` 3679e4680bf2a14b53b27227e74e8bb0d1163c61
- `ops` 2ba82c6bcc3c17e30aa7608835d043efe9cfabc1
- `docs` 04fb7430356f1e2526c5edc96296873819a3f88d
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 0 | 01_lint.log |  |
| type | PASS | 0 | 3 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | PASS | 0 | 1294 | 04_unit.log |  |
| migration | PASS | 0 | 1228 | 05_migration.log |  |
| contract | PASS | 0 | 125 | 06_contract.log |  |
| authz | PASS | 0 | 134 | 07_authz.log |  |
| frontend | PASS | 0 | 87 | 08_frontend.log |  |
| e2e | PASS | 0 | 370 | 09_e2e.log |  |
| perf | PASS | 0 | 682 | 10_perf.log |  |
| security | PASS | 0 | 72 | 11_security.log |  |
| ops | PASS | 0 | 2259 | 12_ops.log |  |
| artifacts | PASS | 0 | 4 | 13_artifacts.log |  |

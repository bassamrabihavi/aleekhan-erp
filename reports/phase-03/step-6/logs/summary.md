# CI summary

Commit `86bce2e381be226b1fce30cda1d4e0d07f6077cb` | machine cloud-vm | 2026-12-16T19:34:44Z

Worktree at the end of the run: 0 modified tracked file(s), 1 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` 94da10eeef4cbbb78a8612a019fc5090dcfd4cf5
- `frontend` 45a8b644a1adc047d5c1dfe17b0136e8091adc06
- `tools` 08bc3f04c9af60cd94167287d72e59d2a04ae3f1
- `ops` 9204b840d02342b7e0d5e76d186da8822c60b9f6
- `docs` 1265a79661574d0f89d14382810e3f2c35cb8140
- `.github` d4e26641e302d546e3d1f6ea6dd6c1ea37f10cb7

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 0 | 01_lint.log |  |
| type | PASS | 0 | 1 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | PASS | 0 | 1185 | 04_unit.log |  |
| migration | PASS | 0 | 1158 | 05_migration.log |  |
| contract | PASS | 0 | 122 | 06_contract.log |  |
| authz | PASS | 0 | 131 | 07_authz.log |  |
| frontend | PASS | 0 | 82 | 08_frontend.log |  |
| e2e | PASS | 0 | 383 | 09_e2e.log |  |
| perf | PASS | 0 | 455 | 10_perf.log |  |
| security | PASS | 0 | 53 | 11_security.log |  |
| ops | PASS | 0 | 2005 | 12_ops.log |  |
| artifacts | PASS | 0 | 3 | 13_artifacts.log |  |

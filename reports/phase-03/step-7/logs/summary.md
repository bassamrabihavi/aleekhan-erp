# CI summary

Commit `e0db294b7ad93cf584180e6e3da4cc7586f8f5ab` | machine cloud-vm | 2026-12-16T23:27:24Z

Worktree at the end of the run: 1 modified tracked file(s), 1 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` 3823b95d06bf4bd3d8a58d1e94f0b0452a87f080
- `frontend` 45a8b644a1adc047d5c1dfe17b0136e8091adc06
- `tools` 8344d00dea757b68ee0c143f9358213f4a91823c
- `ops` 89d301e4d446cc9e3fcd7c8c44689d3a9b291c67
- `docs` 78977c522e762b2f2a56166abe96f37a5505e5cc
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 0 | 01_lint.log |  |
| type | PASS | 0 | 3 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | PASS | 0 | 1146 | 04_unit.log |  |
| migration | PASS | 0 | 998 | 05_migration.log |  |
| contract | PASS | 0 | 109 | 06_contract.log |  |
| authz | PASS | 0 | 113 | 07_authz.log |  |
| frontend | PASS | 0 | 66 | 08_frontend.log |  |
| e2e | PASS | 0 | 320 | 09_e2e.log |  |
| perf | PASS | 0 | 548 | 10_perf.log |  |
| security | PASS | 0 | 58 | 11_security.log |  |
| ops | PASS | 0 | 2102 | 12_ops.log |  |
| artifacts | PASS | 0 | 2 | 13_artifacts.log |  |

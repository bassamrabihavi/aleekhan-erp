# CI summary

Commit `7df109b27ebd58890552e53fbd02f0577e75e31b` | machine cloud-vm | 2026-12-18T01:06:59Z

Worktree at the end of the run: 0 modified tracked file(s), 1 untracked path(s) (0/0 = exactly the commit above).

Tested code (git tree id of the worktree per directory; compare with `git rev-parse <commit>:<dir>`):

- `backend` 25bc6646ed0db807d8f8a76e620eee0c272cc204
- `frontend` 0ca30c3180d17442007e1037dd1a4323d6663fb7
- `tools` d704611e899d5a18f4ffcf200db3f41286579fcc
- `ops` 305a77434c43847e9fe46962df62b66e38b8abe3
- `docs` c6a61d8822537ec9c8e3693fae1e18d8d8365c27
- `.github` 66948593a60e2ce706fadcdd39d3927cfa53696a

| Stage | Result | Exit code | Seconds | Log | Skip reason |
|---|---|---|---|---|---|
| lint | PASS | 0 | 1 | 01_lint.log |  |
| type | PASS | 0 | 3 | 02_type.log |  |
| tools | PASS | 0 | 1 | 03_tools.log |  |
| unit | PASS | 0 | 879 | 04_unit.log |  |
| migration | PASS | 0 | 187 | 05_migration.log |  |
| contract | PASS | 0 | 30 | 06_contract.log |  |
| authz | PASS | 0 | 33 | 07_authz.log |  |
| frontend | PASS | 0 | 64 | 08_frontend.log |  |
| e2e | PASS | 0 | 296 | 09_e2e.log |  |
| perf | PASS | 0 | 244 | 10_perf.log |  |
| security | PASS | 0 | 91 | 11_security.log |  |
| ops | PASS | 0 | 597 | 12_ops.log |  |
| artifacts | PASS | 0 | 2 | 13_artifacts.log |  |

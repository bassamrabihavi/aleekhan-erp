#!/usr/bin/env bash
# Run one verification command and write a self-describing log (06.7, REV-0663: every test log starts with the
# exact command line and its environment, so the evidence is reproducible from the log alone).
#
# The log begins with "# command:" (shell-quoted argv), "# cwd:", the test-relevant environment variables
# (names + values of PGHOST / PGPORT / PGUSER / PGDATABASE / ALEEKHAN_ENV / ALEEKHAN_TEST_DB_NAME /
# ALEEKHAN_PERF_OUT / ALEEKHAN_MACHINE / PLAYWRIGHT_BROWSERS_PATH; whether PGPASSWORD is set - never its
# value), the start time, then the output, and ends with "# exit code: N" and the end time. Everything passes
# tools/redact_paths.py (no home path or account name). Exit status = the command's.
#
# Usage: tools/run_logged.sh <log-file> <command> [args ...]
set -uo pipefail

LOG="${1:?usage: run_logged.sh <log-file> <command> [args ...]}"
shift
[ "$#" -gt 0 ] || { echo "usage: run_logged.sh <log-file> <command> [args ...]" >&2; exit 2; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -z "${PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/Scripts/python.exe" ]; then PYTHON="$ROOT/.venv/Scripts/python.exe"
  elif [ -x "$ROOT/.venv/bin/python" ]; then PYTHON="$ROOT/.venv/bin/python"
  else PYTHON="python3"; fi
fi
mkdir -p "$(dirname "$LOG")"
{
  printf '# command:'
  printf ' %q' "$@"
  printf '\n# cwd: %s\n' "$(pwd)"
  for v in PGHOST PGPORT PGUSER PGDATABASE ALEEKHAN_ENV ALEEKHAN_TEST_DB_NAME ALEEKHAN_PERF_OUT ALEEKHAN_MACHINE \
           PLAYWRIGHT_BROWSERS_PATH; do
    if [ -n "${!v+x}" ]; then printf '# env: %s=%s\n' "$v" "${!v}"; fi
  done
  if [ -n "${PGPASSWORD+x}" ]; then echo "# env: PGPASSWORD set: yes (value never printed)"; else echo "# env: PGPASSWORD set: no"; fi
  echo "# started (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# ---- output"
  "$@"
  rc=$?
  echo "# exit code: $rc"
  echo "# finished (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  exit "$rc"
} 2>&1 | "$PYTHON" "$ROOT/tools/redact_paths.py" > "$LOG"
exit "${PIPESTATUS[0]}"

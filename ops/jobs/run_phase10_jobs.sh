#!/usr/bin/env bash
# One pass over the scheduled jobs of PHASE_10 (10.6): `manage.py run_phase10_jobs`. See docs/ops/PHASE_10_JOBS.md.
#
# For ops/systemd/aleekhan-phase10-jobs.timer (or cron every 5 minutes). One pass at a time on this host (flock: an
# overlapping start exits 0 at once); passes on two hosts are harmless. Which job runs, and the waiting time after a
# failure, is decided by the command. stdout = one JSON object of results, codes and counts; exit code 1 when a job of
# this pass failed. The database connection comes from the service environment, never from an argument.
#
# Usage: ops/jobs/run_phase10_jobs.sh [--status]
# Env:   ALEEKHAN_APP_DIR (default: the repository root of this script), PYTHON (default <app>/.venv/bin/python),
#        ALEEKHAN_LOCK_DIR (default /run/lock or /tmp)
set -euo pipefail

APP_DIR="${ALEEKHAN_APP_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
PYTHON="${PYTHON:-$APP_DIR/.venv/bin/python}"
LOCK_DIR="${ALEEKHAN_LOCK_DIR:-$( [ -w /run/lock ] && echo /run/lock || echo /tmp )}"

case "${1:-}" in
  "" | --status) ;;
  *) echo "usage: run_phase10_jobs.sh [--status]" >&2; exit 2 ;;
esac

cd "$APP_DIR/backend"
if [ "${1:-}" = "" ]; then
  exec 9>"$LOCK_DIR/aleekhan-phase10-jobs.lock"
  if ! flock -n 9; then
    echo '{"skipped": "PASS_ALREADY_RUNNING"}'
    exit 0
  fi
fi
"$PYTHON" manage.py run_phase10_jobs ${1:+"$1"}

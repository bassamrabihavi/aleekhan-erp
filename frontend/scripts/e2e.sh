#!/usr/bin/env bash
# E2E runner (PHASE_00 / 00.5): real Django + PostgreSQL + Vite, then Playwright.
#
#   1. create a throw-away PostgreSQL database ($E2E_DB) and migrate it (ALEEKHAN_ENV=dev)
#   2. run Playwright: it starts `manage.py runserver --noreload` and Vite, runs the real-backend tests
#   3. run Playwright again in E2E_MODE=backend-down (Vite only, Django stopped): real "server down" test
#   4. always drop the database again
#
# Connection: libpq env (PGHOST/PGPORT/PGUSER/PGPASSWORD or ~/.pgpass). The password is never printed.
# Env: PG_BIN (dir with psql), E2E_DB (default aleekhan_e2e), E2E_PYTHON (default ../.venv python),
#      PLAYWRIGHT_BROWSERS_PATH (browsers outside the repo), E2E_HTML_REPORT / E2E_OUTPUT_DIR (artefacts),
#      E2E_BROWSER_CHANNEL (unset = bundled Chromium; msedge/chrome = installed browser; frontend/README.md).
# REV-0603: the environment and browser versions are printed first; a missing browser fails with exit 2.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PSQL="${PG_BIN:+$PG_BIN/}psql"
DB="${E2E_DB:-aleekhan_e2e}"

case "$DB" in
  *[!a-z0-9_]*|"") echo "E2E_DB must match [a-z0-9_]+" >&2; exit 2 ;;
esac
for v in PGHOST PGPORT PGUSER; do
  if [ -z "${!v:-}" ]; then echo "missing libpq env $v (load the test DB env first)" >&2; exit 2; fi
done

if [ -z "${E2E_PYTHON:-}" ]; then
  if [ -x "$ROOT/.venv/Scripts/python.exe" ]; then E2E_PYTHON="$ROOT/.venv/Scripts/python.exe"; else E2E_PYTHON="$ROOT/.venv/bin/python"; fi
fi
export E2E_PYTHON

port_busy() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && { exec 3>&- 3<&-; return 0; }
  return 1
}
for p in 8000 5173; do
  if port_busy "$p"; then echo "port $p is already in use - stop that server first" >&2; exit 2; fi
done

# REV-0264 (02.7): evidence screenshots go to the CURRENT step's report folder only. E2E_STEP=phase-XX/step-Y
# maps to reports/phase-XX/step-Y/screenshots; a folder that already holds committed screenshots (the evidence
# of an earlier, reviewed run) is refused unless E2E_SCREENSHOT_OVERWRITE=1 (a deliberate refresh, to be noted
# in that step's report). Without either variable the screenshots stay in untracked frontend/test-results.
if [ -n "${E2E_STEP:-}" ]; then
  case "$E2E_STEP" in phase-[0-9][0-9]/step-[0-9]|phase-[0-9][0-9]/step-[0-9][0-9]) ;; *) echo "E2E_STEP must look like phase-02/step-7" >&2; exit 2 ;; esac
  if [ -n "${E2E_SCREENSHOT_DIR:-}" ]; then echo "set E2E_STEP or E2E_SCREENSHOT_DIR, not both" >&2; exit 2; fi
  E2E_SCREENSHOT_DIR="$ROOT/reports/$E2E_STEP/screenshots"
  export E2E_SCREENSHOT_DIR
fi
if [ -n "${E2E_SCREENSHOT_DIR:-}" ] && [ "${E2E_SCREENSHOT_OVERWRITE:-0}" != "1" ] && [ -d "$E2E_SCREENSHOT_DIR" ]; then
  committed="$(cd "$E2E_SCREENSHOT_DIR" && git ls-files -- '*.png' | wc -l | tr -d ' ')"
  if [ "${committed:-0}" != "0" ]; then
    echo "E2E_SCREENSHOT_DIR already holds $committed committed screenshots (evidence of another run): use the current step (E2E_STEP=phase-XX/step-Y) or E2E_SCREENSHOT_OVERWRITE=1 for a deliberate refresh" >&2
    exit 2
  fi
fi

# REV-0603: record the reproduction environment (names / yes-no only; no passwords, no home paths) and fail
# early with a clear message if the Playwright browser is not available.
echo "== e2e environment"
echo "PGHOST=${PGHOST} PGPORT=${PGPORT} PGPASSWORD set: $([ -n "${PGPASSWORD:-}" ] && echo yes || echo no) (value never printed)"
echo "PG_BIN set: $([ -n "${PG_BIN:-}" ] && echo yes || echo no) | E2E_DB=$DB | E2E_PYTHON: $(basename "$E2E_PYTHON")"
echo "E2E_BROWSER_CHANNEL=${E2E_BROWSER_CHANNEL:-(unset: bundled chromium)}"
echo "E2E_SCREENSHOT_DIR set: $([ -n "${E2E_SCREENSHOT_DIR:-}" ] && echo yes || echo no) | E2E_HTML_REPORT set: $([ -n "${E2E_HTML_REPORT:-}" ] && echo yes || echo no) | E2E_OUTPUT_DIR set: $([ -n "${E2E_OUTPUT_DIR:-}" ] && echo yes || echo no)"
(cd "$HERE" && node scripts/browser-preflight.mjs) || exit 2

cleanup() {
  [ -n "${E2E_STORAGE:-}" ] && rm -rf "$E2E_STORAGE"
  [ -n "${E2E_AI_KEYS:-}" ] && rm -rf "$E2E_AI_KEYS"
  echo "== drop throw-away database $DB"
  "$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS $DB WITH (FORCE)" >/dev/null || echo "WARN: drop failed" >&2
}
trap cleanup EXIT

echo "== server: $("$PSQL" -d postgres -Atc 'SHOW server_version')"
echo "== create throw-away database $DB"
"$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "DROP DATABASE IF EXISTS $DB WITH (FORCE)" >/dev/null || exit 1
"$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "CREATE DATABASE $DB ENCODING 'UTF8' TEMPLATE template0" >/dev/null || exit 1
# REV-1182: a random mark of this run on the database itself; TEST-ONLY servers refuse a database without it.
E2E_DB_MARKER="aleekhan-e2e-throwaway:$("$E2E_PYTHON" -c 'import secrets; print(secrets.token_hex(16))' | tr -d '\r')"
export E2E_DB_MARKER
"$PSQL" -d postgres -v ON_ERROR_STOP=1 -qc "COMMENT ON DATABASE $DB IS '$E2E_DB_MARKER'" >/dev/null || exit 1

# Backend env for runserver (dev). The build commit is the real HEAD so the UI can be tied to a commit.
export PGDATABASE="$DB"
export ALEEKHAN_ENV=dev
unset DATABASE_URL || true
ALEEKHAN_BUILD_COMMIT="$(git -C "$ROOT" rev-parse HEAD)"
export ALEEKHAN_BUILD_COMMIT
export E2E_EXPECT_COMMIT="${ALEEKHAN_BUILD_COMMIT:0:12}"
# The suite loads the page ~20 times within a minute from one IP; raise the dev limits for this run only.
export ALEEKHAN_RATE_HEALTH="${ALEEKHAN_RATE_HEALTH:-2000/min}"
export ALEEKHAN_RATE_ANON="${ALEEKHAN_RATE_ANON:-2000/min}"
export ALEEKHAN_RATE_PRINCIPAL="${ALEEKHAN_RATE_PRINCIPAL:-5000/min}"
export ALEEKHAN_RATE_LOGIN_IP="${ALEEKHAN_RATE_LOGIN_IP:-200/min}"
# 01.5: loopback counts as the factory network for this local run only (DEC-052: real CIDRs live in server
# config, never in Git). Documents are written to a throw-away directory outside the repo.
export ALEEKHAN_INTERNAL_CIDRS="${ALEEKHAN_INTERNAL_CIDRS:-127.0.0.1/32}"
# Ephemeral data key for TOTP seeds and stored files of this throw-away run (random per run, never printed).
ALEEKHAN_DATA_KEYS="e2e:$("$E2E_PYTHON" -c 'import base64, secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
export ALEEKHAN_DATA_KEYS
export ALEEKHAN_DATA_KEY_CURRENT=e2e
E2E_STORAGE="$(mktemp -d)"
# The keys of the assistant's texts (11.7): a throw-away directory of their own, outside the stored files.
E2E_AI_KEYS="$(mktemp -d)"
if command -v cygpath >/dev/null 2>&1; then
  export ALEEKHAN_DOCUMENT_STORAGE_ROOT="$(cygpath -m "$E2E_STORAGE")"  # Windows Python needs a native path
  export ALEEKHAN_AI_KEY_DIR="$(cygpath -m "$E2E_AI_KEYS")"
else
  export ALEEKHAN_DOCUMENT_STORAGE_ROOT="$E2E_STORAGE"
  export ALEEKHAN_AI_KEY_DIR="$E2E_AI_KEYS"
fi

echo "== migrate (ALEEKHAN_ENV=dev, db=$DB)"
(cd "$ROOT/backend" && "$E2E_PYTHON" manage.py migrate --noinput) || exit 1

cd "$HERE" || exit 1
if [ "${E2E_FIDELITY:-0}" = "1" ]; then
  # DEC-061 fidelity harness only (npm run fidelity; e2e/fidelity/README.md): no backend-down pass.
  echo "== playwright: fidelity harness (build commit $E2E_EXPECT_COMMIT)"
  npx playwright test e2e/fidelity
  rc=$?
  echo "== results: fidelity rc=$rc"
  exit "$rc"
fi
echo "== playwright: real backend (build commit $E2E_EXPECT_COMMIT)${E2E_SPECS:+ specs: $E2E_SPECS}"
# E2E_SPECS (optional, 06.5): a space-separated list of spec files for a step's related-only run (DEC-083)
# shellcheck disable=SC2086
npx playwright test ${E2E_SPECS:-}
rc1=$?

echo "== playwright: backend stopped (E2E_MODE=backend-down)"
for p in 8000; do
  if port_busy "$p"; then echo "port $p still in use after the first run" >&2; exit 3; fi
done
E2E_MODE=backend-down npx playwright test
rc2=$?

echo "== results: real-backend rc=$rc1, backend-down rc=$rc2"
[ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ]

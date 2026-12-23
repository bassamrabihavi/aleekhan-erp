#!/usr/bin/env bash
# Each weakening of docs/api/planned/phase-08.yaml must make the PHASE_08 contract tests fail. Restores the file.
# Run from the repository root: PYTHON=<python with requirements-dev> bash reports/phase-08/step-1/logs/mutation_check_phase08.sh
set -u
PYTHON=${PYTHON:-python3}
Y=docs/api/planned/phase-08.yaml
KEEP=$(mktemp)
cp "$Y" "$KEEP"
trap 'cp "$KEEP" "$Y"; rm -f "$KEEP"' EXIT
run() { (cd backend && "$PYTHON" -m pytest -q -p no:cacheprovider platform_core/tests/test_api_contract_planned_phase08.py | tail -1); }
mutate() { # name, python code changing the text t
  cp "$KEEP" "$Y"
  "$PYTHON" - "$Y" "$2" <<'P'
import re, sys
p, code = sys.argv[1:]
t = old = open(p, encoding="utf-8").read()
scope = {"t": t, "re": re}
exec(code, scope)
assert scope["t"] != old, "edit had no effect"
open(p, "w", encoding="utf-8", newline="\n").write(scope["t"])
P
  echo "$1: $(run)"
}
mutate "evidence may be empty" 't=t.replace("minItems: 1\n","minItems: 0\n")'
mutate "first write without idempotency key" 't=t.replace("parameters/IdempotencyKey","parameters/RequestId",1)'
mutate "first MFA flag off" 't=t.replace("x-aleekhan-mfa-step-up: true","x-aleekhan-mfa-step-up: false",1)'
mutate "first decision gate removed" 't=t.replace("x-aleekhan-blocked-by:","x-aleekhan-ignored:",1)'
mutate "accepted_grade_id removed everywhere" 't=re.sub(r"\n *- accepted_grade_id(?=\n)","",t).replace("accepted_grade_id:","other_grade_id:")'
mutate "rule: accepted grade condition removed" 't=re.sub(r"\n *- permit: accepted_grade_id\n *equals_fact: actual_grade_id","",t)'
mutate "rule: kind condition removed" 't=re.sub(r"\n *- permit: kind\n *equals: GRADE_DIFFERENCE","",t)'
mutate "rule: another kind accepted" 't=re.sub(r"(- permit: kind\n *equals: )GRADE_DIFFERENCE",r"\1APPEARANCE_CHANGE",t)'
mutate "rule: required grade condition removed" 't=re.sub(r"\n *- permit: required_grade_id\n *equals_fact: order_required_grade_id","",t)'
mutate "rule: not used at dispatch" 't=re.sub(r"(applies_to:\n *- release\n *- pick)\n *- dispatch",r"\1",t)'
mutate "approved action cannot be cancelled" 't=re.sub(r"(\n *APPROVED:\n *- DONE)\n *- CANCELLED",r"\1",t)'
mutate "failed action counts as settled" 't=re.sub(r"(settled_states:\n *- EFFECTIVE)",r"\1\n        - NOT_EFFECTIVE",t); t=t.replace("answered_state: NOT_EFFECTIVE","answered_state: NONE")'
cp "$KEEP" "$Y"
echo "restored file: $(run)"

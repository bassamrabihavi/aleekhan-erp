. <tmp>/env.sh; rm -rf <tmp>/mut; mkdir <tmp>/mut; cp -r ~/aleekhan-erp/backend <tmp>/mut/; cp -r ~/aleekhan-erp/docs ~/aleekhan-erp/handoff ~/aleekhan-erp/pyproject.toml <tmp>/mut/ 2>/dev/null
cd <tmp>/mut/backend; export ALEEKHAN_TEST_DB_NAME=test_imp_mut; L=<tmp>/xlogs/y/mut5c.log; : > $L
base() { python -m pytest --reuse-db -q -x --tb=line --show-capture=no platform_core/tests/test_api_phase08_uploads.py platform_core/tests/test_phase08_remnants_stop.py 2>&1 | tail -3; }
{ echo "unchanged rules"; python -m pytest --create-db --reuse-db -q --tb=line --show-capture=no platform_core/tests/test_api_phase08_uploads.py platform_core/tests/test_phase08_remnants_stop.py 2>&1 | tail -3; } >> $L
m() { # name file old new
 cp $2 <tmp>/mut/keep; python - "$2" "$3" "$4" <<'P' || { echo "$1: NOT APPLIED" >> $L; return; }
import sys
f,a,b=sys.argv[1:]; s=open(f).read(); assert a in s; open(f,"w").write(s.replace(a,b,1))
P
 { echo "--- $1"; base; } >> $L; cp <tmp>/mut/keep $2; }
U=platform_core/quality/services/uploads.py; H=platform_core/warehouse/holds.py
m "a file for a record of somebody else" $U "    if not his:" "    if False:"
m "a file for a decided record" $U "    if closed is not None:" "    if False:"
m "the decider of his own inspection" $U "his=worked or decides, closed=closed)

    return run(\"uploadInspectionFile\"" "his=True, closed=None)

    return run(\"uploadInspectionFile\""
m "remnants are not stopped with a hold" $H "    _stop_remnants(uow, caller, lt)
    return h" "    return h"
m "remnants are not stopped with a rejection" $H "            _stop_remnants(uow, caller, lt)
            return h" "            return h"
echo DONE >> $L

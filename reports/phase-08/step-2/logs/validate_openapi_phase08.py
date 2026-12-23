"""Check docs/api/planned/phase-08.yaml: valid, no collision with the main contract or the other drafts.

Run from the repository root, with backend/requirements-dev.txt installed and the commits below fetched:
    python reports/phase-08/step-2/logs/validate_openapi_phase08.py
The drafts of the other phases are read from git at a fixed commit, never from a working copy.
"""

import collections
import subprocess
import sys

import yaml
from openapi_spec_validator import validate

DRAFTS = {
    "phase-07.yaml": "ebb2820",
    "phase-09.yaml": "c578b08",
    "phase-11.yaml": "b2d13ab",
}


def ops(doc):
    return [
        (path, method, op)
        for path, item in doc["paths"].items()
        for method, op in item.items()
        if isinstance(op, dict) and "operationId" in op
    ]


def ids(doc):
    return {op["operationId"] for *_rest, op in ops(doc)}


with open("docs/api/planned/phase-08.yaml", encoding="utf-8") as fh:
    planned = yaml.safe_load(fh)
with open("docs/api/openapi-draft.yaml", encoding="utf-8") as fh:
    main = yaml.safe_load(fh)

validate(planned)
P = ops(planned)
order = [op["x-aleekhan-build-order"] for *_rest, op in P]
gate = {"x-aleekhan-blocked-by", "x-aleekhan-pending-proposal"}
print("phase-08.yaml: valid OpenAPI", planned["openapi"], planned["info"]["version"])
print("paths", len(planned["paths"]), "operations", len(P), "writes", sum(m != "get" for _p, m, _o in P))
print("build order", dict(sorted(collections.Counter(order).items())))
print(
    "independent without open rule gate",
    sum(o["x-aleekhan-build-order"] == "INDEPENDENT" and not gate & set(o) for *_rest, o in P),
)
print(
    "permissions",
    len({o["x-aleekhan-permission"] for *_rest, o in P}),
    "mfa",
    len({o["x-aleekhan-permission"] for *_rest, o in P if o.get("x-aleekhan-mfa-step-up")}),
)

shared = main["components"]
found = [set(planned["paths"]) & set(main["paths"]), ids(planned) & ids(main)]
print("openapi-draft.yaml", main["info"]["version"], "common paths / operation ids:", *found)
merged = {
    **main,
    "paths": {**main["paths"], **planned["paths"]},
    "components": {k: {**v, **planned["components"].get(k, {})} for k, v in shared.items()},
    "tags": main["tags"] + planned["tags"],
}
validate(merged)
print("trial merge in memory: valid,", len(ops(merged)), "operations")

for name, sha in DRAFTS.items():
    text = subprocess.run(  # noqa: S603
        ["git", "show", f"{sha}:docs/api/planned/{name}"],
        check=True,
        capture_output=True,  # noqa: S607
    ).stdout
    other = yaml.safe_load(text)
    clash = [set(planned["paths"]) & set(other["paths"]), ids(planned) & ids(other)]
    for section, items in planned["components"].items():
        clash.append(set(items) & set(other["components"].get(section, {})) - set(shared.get(section, {})))
    found += clash
    print(name, "at", sha, "common paths / operation ids / own components:", *clash)
sys.exit(1 if any(found) else 0)

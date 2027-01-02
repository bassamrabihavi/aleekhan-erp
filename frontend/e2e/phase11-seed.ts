// Synthetic PHASE_11 world for the 11.5 E2E suite and the DEC-061 fidelity run (Python run through `manage.py shell -c`).
// Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی»: invented rule names, inputs and numbers; no factory rule,
// price, threshold or provider.
//
// TEST-ONLY, throw-away E2E database only:
//   * the proposed permission keys (DEC-134 is OPEN; no migration creates or grants them) are added as rows and held by
//     invented roles, like backend tests/phase11_api.py does for the HTTP tests;
//   * rule revisions come from the 11.2 database builders (devtools/phase11_factories.py), so a PUBLISHED one exists to
//     display. The running server keeps every gate closed (the suite asserts its 409 answers); rules cite the invented
//     DEC-999.

export interface World11 {
  rule_ids: Record<string, string>;
  rule_keys: Record<string, string>;
}

/** Defines `role11(actions)` (an invented role holding exactly these permissions; returns its code). */
export const roles11Py = `
import secrets as _sec11
from platform_core.identity.models import Permission as _P11, Role as _R11, RolePermission as _RP11
from platform_core.tests.phase11_api import contract_permissions as _cp11

for _a11, _mfa11 in _cp11().items():
    _P11.objects.get_or_create(action=_a11, defaults={"module": "platform", "description_fa": "مجوز ساختگی آزمون", "mfa_step_up": _mfa11, "business_approval": False, "maker_checker": False, "matrix_version": "9.9", "decision_id": "DEC-999"})

def role11(actions):
    r = _R11.objects.create(code=f"syn_{_sec11.token_hex(5)}", name_fa="نقش ساختگی آزمون", kind="BUSINESS", status="DRAFT")
    for a in actions:
        _RP11.objects.create(role=r, permission_id=a, grant_mode="SCOPE", max_sensitivity="" if a.startswith(("platform.ops.", "platform.audit.", "platform.config.", "platform.org.", "platform.identity.", "resource.")) else "S2")
    _R11.objects.filter(pk=r.pk).update(status="ACTIVE", matrix_version="1.0")
    return r.code
`;

/** Python that builds rules, job runs and one dead letter; needs `author11` / `checker11` (users); defines `world11`. */
export function world11Py(run: string): string {
  return `
import datetime as _dt11
import time as _time11
from django.utils import timezone as _tz11
from platform_core.devtools import phase11_factories as f11
from platform_core.devtools.factories import outbox_event as _oe11
from platform_core.engine.context import Actor as _A11, RequestContext as _RC11
from platform_core.jobs import service as _jobs11

# TEST-ONLY: DEC-999 is in no registry, so such a rule never gets a version over HTTP; "live" names a decision that
# is in it, because the test puts one of its versions back. The rule and its figures stay invented.
def _rule11(slug, label, group="PLANNING", decision_id="DEC-999"):
    return f11.rule(rule_key=f"syn_{slug}_${run}", label_fa=f"{label} (ساختگی)", group=group, decision_id=decision_id, created_by=author11)

rules11 = {
    "live": _rule11("live", "قاعده نمونه یک", decision_id="DEC-136"),
    "live2": _rule11("live2", "قاعده نمونه دو"),
    "review": _rule11("review", "قاعده نمونه سه"),
    "draft": _rule11("draft", "قاعده نمونه چهار"),
    "empty": _rule11("empty", "قاعده نمونه پنج"),
}
for _k in ("live", "live2"):
    # two publications, so an older one exists to go back to (a second person decides, DEC-135)
    for _n in ("1", "2"):
        _r = f11.rule_draft(rules11[_k], author=author11, effective_from=_tz11.now() + _dt11.timedelta(seconds=2), expression={"op": "ADD", "args": [f11.var("syn_input"), f11.lit(_n)]})
        f11.RuleGoldenCase.objects.create(revision=_r, case_no=1, inputs={"syn_input": "1"}, expected=str(1 + int(_n)), source_ref="نمونه ساختگی", created_by=author11)
        f11.submit(_r)
        f11.approve(_r, checker11)
        f11.publish(_r, checker11)
_r = f11.rule_draft(rules11["review"], author=author11)
f11.golden(_r)
f11.submit(_r)
_r = f11.rule_draft(rules11["draft"], author=author11)
# a case that does not give the expected value: the page must say so
f11.RuleGoldenCase.objects.create(revision=_r, case_no=1, inputs={"syn_input": "1"}, expected="5", source_ref="نمونه ساختگی", created_by=author11)

# page 36: finished, failed, running and queued runs of harmless housekeeping jobs, and one dead letter
_sys11 = _RC11(_A11.system())
def _run11(job_type, tag):
    return _jobs11.enqueue(_sys11, job_type=job_type, task_key=f"syn-${run}-{tag}")
_a = _run11("approval_expiry_sweep", "failed")
_jobs11.start(_a.pk)
_jobs11.finish(_a.pk, ok=False, error_code="SYN_FAILED")
_b = _run11("role_assignment_expiry_sweep", "running")
_jobs11.start(_b.pk)
_jobs11.checkpoint(_b.pk, progress=40)
_c = _run11("change_request_expiry_sweep", "ok")
_jobs11.start(_c.pk)
_jobs11.finish(_c.pk, ok=True)
_oe11(delivery_status="DEAD_LETTER", attempts=3, last_error="SYN_ERROR", aggregate_id="syn-${run}")
_time11.sleep(2.5)  # the published revisions are in force from here on

world11 = {"rule_ids": {k: str(v.pk) for k, v in rules11.items()}, "rule_keys": {k: v.rule_key for k, v in rules11.items()}}
`;
}

/** Python that builds the form layout of page 42; needs `author11` / `checker11` and `world11Py` (f11). Defines `layout11`. */
export function layout11Py(run: string): string {
  return `
def _field11(slug, label, datatype, **over):
    return f11.dynamic_field(field_key=f"syn_{slug}_${run}", label_fa=f"{label} (ساختگی)", entity_scope="order", datatype=datatype, author=author11, **over)
_fields11 = [
    _field11("collection", "کالکشن نمونه", "ENUM", allowed_values=["گزینه یک", "گزینه دو"]),
    _field11("packing", "بسته‌بندی نمونه", "ENUM", allowed_values=["گزینه یک", "گزینه دو"]),
    _field11("note", "یادداشت نمونه", "STRING"),
]
_entries11 = [f11.entry(f.field_key, i + 1, zone_key="order_spec", required=i == 1) for i, f in enumerate(_fields11)]
# the fields the module of the order demands
_entries11 += [f11.entry(k, i + 1, zone_key="more_info", required=True) for i, k in enumerate(("customer_id", "order_type", "order_date"))]
_lay11 = f11.layout("order")
_first11 = f11.layout_draft(_lay11, _entries11[1:], created_by=author11)
f11.submit(_first11)
f11.approve(_first11, checker11)
f11.publish(_first11, checker11)
f11.layout_draft(_lay11, _entries11, created_by=author11)
# a DRAFT without the category the style module demands: the page must say so
f11.layout_draft(f11.layout("style"), [f11.entry("name_fa", 1, zone_key="product_spec", required=True), f11.entry("status", 2, zone_key="product_spec")], created_by=author11)
layout11 = {"layout_id": str(_lay11.pk), "fields": [f.field_key for f in _fields11]}
`;
}

// who may also see the users: the names of people on pages 42 and 47
export const USERS11 = ["platform.identity.user.read"];
export const READ11 = ["platform.rule.read", "platform.ops.health.read", "platform.ops.job.read", "platform.ops.dead_letter.read", "platform.audit.integrity.read"];
// the author also reads units, lines and products: a rule can be for one of them only
export const AUTHOR11 = ["platform.rule.read", "platform.rule.draft", "platform.rule.simulate", "platform.org.read", "resource.line.read", "identity.product.read"];
export const CHECKER11 = ["platform.rule.read", "platform.rule.approve", "platform.rule.publish", "platform.rule.simulate"];
export const OPS11 = [...READ11.slice(1), "platform.ops.job.cancel", "platform.ops.job.retry", "platform.ops.dead_letter.replay", "platform.ops.dead_letter.discard"];
// page 42: the forms also need the read permission of their module (preview and effective layout)
export const CONFIG11 = ["platform.config.parameter.read", "platform.config.field.read", "platform.config.layout.read", "commercial.order.read", "identity.customer.read"];
// the preview shows a person only what he may see and change on the real form
export const DESIGNER11 = [...CONFIG11, "platform.config.field_value.read", "platform.config.field_value.update", "commercial.order.manage", "identity.customer.manage", "identity.product.read", "platform.config.field.define", "platform.config.layout.draft"];
export const APPROVER11 = [...DESIGNER11, "platform.config.field.publish", "platform.config.layout.approve", "platform.config.layout.publish"];
// page 45
export const ASK11 = ["ai.assistant.use", "ai.proposal.create", "commercial.order.read", "identity.serial.read"];
export const AI_READ11 = ["ai.gateway.read", "ai.tool_policy.read", "ai.usage.read", "ai.audit.read"];
export const AI_ADMIN11 = [...AI_READ11, "ai.gateway.enable", "ai.gateway.disable", "ai.budget.set", "ai.tool_policy.propose", "ai.tool_policy.approve", "ai.tool_policy.revoke"];

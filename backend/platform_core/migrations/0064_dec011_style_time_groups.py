"""DEC-011 time-study method sheet item 6 (signed 1405/10/03; control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC):
"a time may be reused for other styles in groups approved by engineering". Reversible, additive. Engine:
``engineering/time_groups.py``.

Schema
* ``engineering_style_time_group``: a revision (``group_code`` + ``revision_no``, the common revision CHECKs of every
  tool: maker != decider, one APPROVED revision per code, a later revision states why) with ``name_fa``. Guards of the
  0040 generic functions: touch, no DELETE, REJECTED / SUPERSEDED immutable, lineage immutable, lifecycle
  DRAFT -> SUBMITTED -> APPROVED | REJECTED, APPROVED -> SUPERSEDED, content frozen after DRAFT.
* ``engineering_style_time_group_member``: one member style of a group revision (UNIQUE group + style). Rows are
  inserted only while the group is DRAFT (``phase04_child_of_draft``) and are append-only (no UPDATE / DELETE).
  ops/db/grants.sql revokes DELETE on the group and UPDATE / DELETE on the members from the runtime role.
* Every Django-generated FK / UNIQUE / index name of the two tables gets the ``fk_`` / ``uq_`` / ``ix_`` convention
  (the 0040 mechanism, exactly reversible).

Matrix v6.4 (same pattern and owner-only bypass as 0061 / 0062; no new role, no user assigned, DEC-003):
* new catalogue rows (``NEW_PERMISSIONS``, module ``engineering``, ``matrix_version`` 6.4, ``decision_id`` DEC-011):
  ``engineering.style_time_group.read``, ``.manage`` (no flag) and ``.approve`` (MFA + business approval +
  maker-checker, like every other approval of matrix v4.0);
* grants (``GRANTS``): engineering_officer makes (``manage`` + ``read``), engineering_approver (the head of
  engineering, sheet item 5) approves (``approve`` + ``read``), planning_manager and production_manager read;
* the four roles move to ``matrix_version`` 6.4 (``PREVIOUS_VERSIONS``: engineering_officer / engineering_approver
  4.0, planning_manager / production_manager 6.3); every other role keeps its version.

Reverse: refused while a group row exists (an approved group is evidence of an engineering decision; dropping it would
delete it - ``STYLE_TIME_GROUP_ROLLBACK_REFUSED``); otherwise removes exactly the v6.4 grants and the three catalogue
rows, restores the four versions, the generated names, drops the triggers and the two tables. Frozen data: no
application code imported (only the frozen constants of migrations 0040 / 0042 / 0049 / 0062).
"""

import uuid
from importlib import import_module
from typing import Any

import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

MATRIX_VERSION = "6.4"
DECISION = "DEC-011"

G40 = import_module("platform_core.migrations.0040_phase04_db_guards")
_v40 = import_module("platform_core.migrations.0042_dec074_matrix_v40")
_v50 = import_module("platform_core.migrations.0049_dec084_matrix_v50")
_v63 = import_module("platform_core.migrations.0062_dec011_matrix_v63")
ENG: str = _v40.ENG  # engineering_officer
ENGA: str = _v40.ENGA  # engineering_approver
PM: str = _v50.PM  # production_manager
PLM: str = _v63.PLM  # planning_manager

READ = "engineering.style_time_group.read"
MANAGE = "engineering.style_time_group.manage"
APPROVE = "engineering.style_time_group.approve"
# action -> (description_fa, mfa_step_up, business_approval, maker_checker), the shape of 0061.NEW_PERMISSIONS
NEW_PERMISSIONS: dict[str, tuple[str, bool, bool, bool]] = {
    READ: ("مشاهده گروه‌های زمان مدل", False, False, False),
    MANAGE: ("ثبت و ارسال گروه زمان مدل", False, False, False),
    APPROVE: ("تأیید یا رد گروه زمان مدل", True, True, True),
}
GRANTS: dict[str, tuple[str, ...]] = {
    READ: (ENG, ENGA, PLM, PM),
    MANAGE: (ENG,),
    APPROVE: (ENGA,),
}
# role -> matrix version before v6.4 (0042: engineering roles 4.0; 0062: planning / production manager 6.3)
PREVIOUS_VERSIONS: dict[str, str] = {ENG: "4.0", ENGA: "4.0", PLM: "6.3", PM: "6.3"}
ROLES: tuple[str, ...] = tuple(PREVIOUS_VERSIONS)

assert set(GRANTS) == set(NEW_PERMISSIONS)
assert not set(NEW_PERMISSIONS) & set(_v40.PERMISSIONS)
assert {c for codes in GRANTS.values() for c in codes} == set(ROLES)
assert set(_v63.ROLES) <= set(ROLES) and _v63.MATRIX_VERSION == "6.3"
assert _v40.PERMISSIONS["engineering.time_standard.approve"][1:] == NEW_PERMISSIONS[APPROVE][1:]

GROUP = "engineering_style_time_group"
MEMBER = "engineering_style_time_group_member"
TABLES = (GROUP, MEMBER)
_EDGES = G40._REV_EDGES
_REV_VOL = G40._REV_VOL


def _guards() -> tuple[str, str]:
    fwd: list[str] = []
    rev: list[str] = []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    def args(*values: str) -> str:
        return ", ".join(f"'{a}'" for a in values)

    add(f"trg_{GROUP}_touch", GROUP, "BEFORE UPDATE", "platform_touch_row()")
    add(f"trg_{GROUP}_no_delete", GROUP, "BEFORE DELETE", "platform_reject_mutation()")
    add(
        f"trg_{GROUP}_a_terminal",
        GROUP,
        "BEFORE UPDATE",
        f"platform_reject_terminal_update({args('status', 'REJECTED', 'SUPERSEDED')})",
    )
    add(
        f"trg_{GROUP}_b_immutable",
        GROUP,
        "BEFORE UPDATE",
        f"platform_immutable_columns({args(*G40._REV_KEY, 'group_code')})",
    )
    add(
        f"trg_{GROUP}_c_lifecycle",
        GROUP,
        "BEFORE INSERT OR UPDATE",
        f"phase03_state_guard({args('status', *_EDGES)})",
    )
    add(
        f"trg_{GROUP}_d_frozen",
        GROUP,
        "BEFORE UPDATE",
        f"phase03_frozen_content({args('status', 'DRAFT', *_REV_VOL)})",
    )
    add(f"trg_{MEMBER}_append_only", MEMBER, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    add(
        f"trg_{MEMBER}_e_draft_only",
        MEMBER,
        "BEFORE INSERT",
        f"phase04_child_of_draft({args(GROUP, 'group_id')})",
    )
    return "\n".join(fwd), "\n".join(reversed(rev))


GUARDS_FWD, GUARDS_REV = _guards()


def rename_forward(apps: Any, schema_editor: Any) -> None:
    # the FKs of the two CreateModel operations are deferred SQL of this migration: create them now, so they
    # get their conventional names here (0040 renames in a later migration than the one creating the tables)
    for sql in list(schema_editor.deferred_sql):
        schema_editor.execute(sql)
    schema_editor.deferred_sql.clear()
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [list(TABLES)])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = G40._conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(new)}"
            )
            cur.execute(
                f"COMMENT ON CONSTRAINT {G40._q(new)} ON public.{G40._q(table)} "
                f"IS {G40._lit(G40.COMMENT_PREFIX + conname)}"
            )
        cur.execute(G40.INDEXES_SQL, [list(TABLES)])
        for idxname, table, cols, _comment in cur.fetchall():
            if idxname.startswith(("ix_", "uq_", "ex_")):
                continue
            new = G40._conventional("ix", table, list(cols), "_like" if idxname.endswith("_like") else "")
            cur.execute(f"ALTER INDEX public.{G40._q(idxname)} RENAME TO {G40._q(new)}")
            cur.execute(f"COMMENT ON INDEX public.{G40._q(new)} IS {G40._lit(G40.COMMENT_PREFIX + idxname)}")


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(G40.CONSTRAINTS_SQL, [list(TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(G40.COMMENT_PREFIX):
                old = comment.removeprefix(G40.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {G40._q(conname)} ON public.{G40._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{G40._q(table)} RENAME CONSTRAINT {G40._q(conname)} TO {G40._q(old)}"
                )
        cur.execute(G40.INDEXES_SQL, [list(TABLES)])
        for idxname, _table, _cols, comment in cur.fetchall():
            if comment and comment.startswith(G40.COMMENT_PREFIX):
                old = comment.removeprefix(G40.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON INDEX public.{G40._q(idxname)} IS NULL")
                cur.execute(f"ALTER INDEX public.{G40._q(idxname)} RENAME TO {G40._q(old)}")


# ------------------------------------------------------------------------------------------- matrix v6.4
def _present(apps: Any, db: str) -> bool:
    """The four roles exist (keeps the migration total on a partial catalogue)."""
    role = apps.get_model("platform_core", "Role")
    return bool(role.objects.using(db).filter(code__in=list(ROLES)).count() == len(ROLES))


def _set_versions(apps: Any, schema_editor: Any, versions: dict[str, str]) -> None:
    role = apps.get_model("platform_core", "Role")
    db = schema_editor.connection.alias
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role DISABLE TRIGGER trg_role_kind_guard")
    for code, version in versions.items():
        role.objects.using(db).filter(code=code).update(matrix_version=version)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role ENABLE TRIGGER trg_role_kind_guard")


def seed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _present(apps, db):
        return
    role = apps.get_model("platform_core", "Role")
    permission = apps.get_model("platform_core", "Permission")
    role_permission = apps.get_model("platform_core", "RolePermission")
    for action, (desc, mfa, ba, sod) in NEW_PERMISSIONS.items():
        permission.objects.using(db).create(
            action=action,
            module=action.split(".")[0],
            description_fa=desc,
            sensitivity="",
            mfa_step_up=mfa,
            business_approval=ba,
            maker_checker=sod,
            matrix_version=MATRIX_VERSION,
            decision_id=DECISION,
        )
    # ACTIVE roles: owner-only bypass of the frozen-grant guard (this transaction only)
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in GRANTS.items():
        for code in codes:
            role_permission.objects.using(db).create(
                role=role.objects.using(db).get(code=code),
                permission_id=action,
                grant_mode="SCOPE",
                max_sensitivity="",
            )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before ALTER
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    _set_versions(apps, schema_editor, dict.fromkeys(ROLES, MATRIX_VERSION))


def unseed(apps: Any, schema_editor: Any) -> None:
    db = schema_editor.connection.alias
    if not _present(apps, db):
        return
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
    for action, codes in GRANTS.items():
        schema_editor.execute(
            "DELETE FROM platform_role_permission rp USING platform_role r "
            "WHERE r.id = rp.role_id AND rp.permission_action = %s AND r.code = ANY(%s)",
            [action, list(codes)],
        )
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    schema_editor.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    # raw DELETE (as 0061): only the v6.4 rows of DEC-011; refused by their FKs if anything else points to them
    schema_editor.execute(
        "DELETE FROM platform_permission WHERE action = ANY(%s) AND decision_id = %s AND matrix_version = %s",
        [list(NEW_PERMISSIONS), DECISION, MATRIX_VERSION],
    )
    _set_versions(apps, schema_editor, PREVIOUS_VERSIONS)


def refuse_rollback_with_groups(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM public.{GROUP}")  # noqa: S608 - constant table name
        row = cur.fetchone()
    if row and int(row[0]) > 0:
        raise RuntimeError(
            "STYLE_TIME_GROUP_ROLLBACK_REFUSED: style time groups exist (DEC-011 item 6 evidence); "
            "reversing 0064 would delete them"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0063_dec011_time_method"),
    ]

    operations = [
        migrations.CreateModel(
            name="StyleTimeGroup",
            fields=[
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("updated_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("revision_no", models.IntegerField()),
                ("change_reason", models.TextField(blank=True, db_default="")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Draft"),
                            ("SUBMITTED", "Submitted"),
                            ("APPROVED", "Approved (immutable)"),
                            ("REJECTED", "Rejected"),
                            ("SUPERSEDED", "Superseded by a newer approved revision"),
                        ],
                        db_default="DRAFT",
                        max_length=12,
                    ),
                ),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_reason", models.TextField(blank=True, db_default="")),
                ("group_code", models.CharField(max_length=32)),
                ("name_fa", models.CharField(max_length=200)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "parent_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.styletimegroup",
                    ),
                ),
                (
                    "submitted_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_style_time_group",
            },
        ),
        migrations.CreateModel(
            name="StyleTimeGroupMember",
            fields=[
                (
                    "id",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now())),
                (
                    "created_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "group",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.styletimegroup",
                    ),
                ),
                (
                    "style",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.style",
                    ),
                ),
            ],
            options={
                "db_table": "engineering_style_time_group_member",
            },
        ),
        migrations.AddIndex(
            model_name="styletimegroup",
            index=models.Index(fields=["parent_revision"], name="ix_estg_parent"),
        ),
        migrations.AddIndex(
            model_name="styletimegroup",
            index=models.Index(fields=["submitted_by"], name="ix_estg_submitted_by"),
        ),
        migrations.AddIndex(
            model_name="styletimegroup",
            index=models.Index(fields=["decided_by"], name="ix_estg_decided_by"),
        ),
        migrations.AddIndex(
            model_name="styletimegroup",
            index=models.Index(fields=["created_by"], name="ix_estg_created_by"),
        ),
        migrations.AddIndex(
            model_name="styletimegroup",
            index=models.Index(fields=["updated_by"], name="ix_estg_updated_by"),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.UniqueConstraint(
                fields=("group_code", "revision_no"), name="uq_engineering_style_time_group_no"
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "APPROVED")),
                fields=("group_code",),
                name="uq_engineering_style_time_group_one_approved",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(("revision_no__gte", 1)), name="ck_engineering_style_time_group_no_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "SUPERSEDED"])
                ),
                name="ck_engineering_style_time_group_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(("parent_revision", models.F("id")), _negated=True),
                name="ck_engineering_style_time_group_not_own_parent",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("revision_no", 1),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("change_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_style_time_group_change_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "DRAFT"),
                    models.Q(("submitted_at__isnull", False), ("submitted_by__isnull", False)),
                    _connector="OR",
                ),
                name="ck_engineering_style_time_group_submitted_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status__in", ["APPROVED", "SUPERSEDED", "REJECTED"]), _negated=True),
                    models.Q(
                        ("created_by__isnull", False),
                        ("decided_at__isnull", False),
                        ("decided_by__isnull", False),
                        models.Q(("decided_by", models.F("created_by")), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_style_time_group_decided_by_other",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "REJECTED"), _negated=True),
                    django.db.models.lookups.GreaterThanOrEqual(
                        django.db.models.functions.text.Length("decision_reason"), 3
                    ),
                    _connector="OR",
                ),
                name="ck_engineering_style_time_group_rejected_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(("row_version__gte", 1)),
                name="ck_engineering_style_time_group_row_version_pos",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(("group_code__regex", "^[A-Z][A-Z0-9_-]{1,31}$")),
                name="ck_engineering_style_time_group_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="styletimegroup",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("name_fa", ""), _negated=True),
                    ("name_fa", django.db.models.functions.text.Trim("name_fa")),
                ),
                name="ck_engineering_style_time_group_name",
            ),
        ),
        migrations.AddIndex(
            model_name="styletimegroupmember",
            index=models.Index(fields=["style"], name="ix_estgm_style"),
        ),
        migrations.AddIndex(
            model_name="styletimegroupmember",
            index=models.Index(fields=["created_by"], name="ix_estgm_created_by"),
        ),
        migrations.AddConstraint(
            model_name="styletimegroupmember",
            constraint=models.UniqueConstraint(
                fields=("group", "style"), name="uq_engineering_style_time_group_member"
            ),
        ),
        migrations.RunSQL(sql=GUARDS_FWD, reverse_sql=GUARDS_REV),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunPython(seed, unseed),
        # runs first on the way back: no row may be dropped with the tables
        migrations.RunPython(migrations.RunPython.noop, refuse_rollback_with_groups),
    ]

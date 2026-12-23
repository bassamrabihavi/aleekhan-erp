"""PHASE_11 / 11.3: what the assistant package cannot do, proven without running it (P11-INV-04, -14, -15)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.conf import settings

from platform_core.ai import policy, provider, tools
from platform_core.ai.models import APPROVED_TOOLS, AiTool
from platform_core.api.phase02 import identity_views
from platform_core.devtools.ai_fake_provider import FakeProvider
from platform_core.planning import reads as plan_reads
from platform_core.product_identity import reads as serial_reads
from platform_core.rules import gates

from .test_phase11_migrations import GUARDS

PACKAGE = Path(policy.__file__).parent
FILES = sorted(PACKAGE.glob("*.py"))
CONTRACT = Path(__file__).resolve().parents[3] / "docs" / "api" / "planned" / "phase-11.yaml"
NETWORK = {
    "aiohttp", "anthropic", "asyncio", "boto3", "ftplib", "grpc", "http", "httpcore", "httpx", "imaplib",
    "multiprocessing", "openai", "os", "paramiko", "poplib", "pycurl", "requests", "select", "selectors",
    "smtplib", "socket", "socketserver", "ssl", "subprocess", "telnetlib", "urllib", "urllib3", "websocket",
    "websockets", "xmlrpc",
}  # fmt: skip


LIBRARIES = ("requests", "httpx", "aiohttp", "urllib3", "openai", "anthropic", "grpc", "websockets")


def imported(path: Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = (
                "platform_core.ai" + (f".{node.module}" if node.module else "") if node.level else node.module
            )
            out |= {f"{base}.{a.name}" for a in node.names} | {str(base)}
    return out


def test_no_module_of_the_package_imports_a_network_client_or_a_process() -> None:
    assert len(FILES) >= 15
    for path in FILES:
        roots = {name.split(".")[0] for name in imported(path)}
        assert not roots & NETWORK, path.name
        source = path.read_text(encoding="utf-8")
        for word in ("__import__", "import_module", "eval(", "exec(", "http://", "https://"):
            assert word not in source, (path.name, word)


def test_loading_the_package_in_a_new_process_adds_no_network_library() -> None:
    """Also nothing hidden behind another module: only what Django itself already loads."""
    code = "\n".join(
        (
            "import os, sys, django",
            "os.environ['DJANGO_SETTINGS_MODULE'] = 'aleekhan.settings_test'",
            "django.setup()",
            "from platform_core.ai import gateway, proposals, retention, runner, tool_policy",
            f"print([m for m in {LIBRARIES!r} if m in sys.modules])",
        )
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=PACKAGE.parents[1], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "[]"


def test_only_the_adapter_reads_company_data_and_nothing_imports_a_writer() -> None:
    owners = (
        "commercial",
        "material",
        "planning",
        "product_identity",
        "warehouse",
        "maintenance",
        "workforce",
    )
    allowed = {  # helpers and the two name tables of the filter
        "platform_core.planning.common",  # a CHECK constraint helper, used by models.py
        "platform_core.product_identity.usecase",
        "platform_core.product_identity.models",
    }
    for path in FILES:
        prefixes = tuple(f"platform_core.{o}." for o in owners)
        found = {n for n in imported(path) if n.startswith(prefixes)}
        if path.name == "tools.py":
            assert found == {
                "platform_core.commercial.reads",
                "platform_core.material.reads",
                "platform_core.planning.reads",
                "platform_core.planning.read_models",
                "platform_core.planning.read_models.control_tower",
                "platform_core.product_identity.reads",
                "platform_core.product_identity.usecase",
                "platform_core.product_identity.usecase.authorize",
                "platform_core.warehouse.snapshots",
                "platform_core.warehouse.snapshots.stock_availability",
            }
        else:
            assert not {n for n in found if not any(n.startswith(a) for a in allowed)}, path.name


@pytest.mark.parametrize("name", ["commercial", "product_identity", "planning", "material"])
def test_the_read_modules_contain_no_write(name: str) -> None:
    source = (PACKAGE.parent / name / "reads.py").read_text(encoding="utf-8")
    for word in (
        ".create(",
        ".update(",
        ".delete(",
        ".save(",
        "bulk_",
        "unit_of_work",
        "get_or_create",
        "cursor",
    ):
        assert word not in source, (name, word)


def test_there_is_no_provider_and_none_can_be_named() -> None:
    assert dict(provider.PROVIDERS) == {}
    for key in ("syn_provider", "openai", "", None):
        assert provider.resolve(key) is None
    assert policy.RETENTION_DAYS == 90 and gates.is_open("N11-6")  # DEC-137 (a)
    assert not gates.is_open("N11-9")  # DEC-140: provider, account, ceiling: nothing can be asked or sent


@pytest.mark.parametrize("env", ["development", "staging", "production", ""])
def test_the_fake_provider_cannot_exist_outside_test(env: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeProvider()
    with provider.use_test_provider(fake):
        assert provider.resolve("syn_provider") is fake
        monkeypatch.setattr(settings, "ALEEKHAN_ENV", env)
        assert provider.resolve("syn_provider") is None  # also when it was installed before
        with pytest.raises(RuntimeError):
            FakeProvider()
    with pytest.raises(RuntimeError), provider.use_test_provider(fake):
        pass


def test_the_field_lists_of_contract_code_and_database_are_equal() -> None:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    block = _find(contract, "ai_outbound_allow_list")["tools"]
    refused = _find(contract, "ai_outbound_not_approved")
    assert set(refused) == policy.NOT_APPROVED
    assert set(policy.TOOLS) == set(AiTool.values)
    approved = {k: t for k, t in policy.TOOLS.items() if k not in policy.NOT_APPROVED}
    assert set(approved) == set(block) == set(GUARDS.OUTBOUND_FIELDS) == {str(t) for t in APPROVED_TOOLS}
    for key, tool in approved.items():
        ours = {*tool.fields, *tool.placeholders}
        assert ours == set(GUARDS.OUTBOUND_FIELDS[key]), key
        assert set(tool.fields) == set(block[key]["fields"]), key
        assert set(tool.placeholders) == set(block[key].get("placeholder_fields", [])), key
    assert set(tools._CALLS) == set(approved)
    words = (
        "price",
        "amount",
        "cost",
        "note",
        "comment",
        "name",
        "phone",
        "representative",
        "po_number",
        "person_id",
    )
    for tool in approved.values():
        for path in tool.fields:
            assert not any(w in path for w in words), path


def _find(node: object, key: str) -> dict[str, Any]:
    if isinstance(node, dict):
        if key in node:
            found: dict[str, Any] = node[key]
            return found
        for value in node.values():
            hit = _find(value, key)
            if hit:
                return hit
    return {}


def test_the_read_functions_use_the_lists_of_their_modules() -> None:
    assert serial_reads.TRACKING_KINDS == identity_views.TRACKING_KINDS
    assert set(plan_reads.STATUSES) >= {"ON_TRACK", "AT_RISK", "LATE"}

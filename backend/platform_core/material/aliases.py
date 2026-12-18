"""Material text -> material master (PHASE_04 / 04.3; C-127, C-144, INV-04-06; 05_06 QA 5, 13_20 QA l.15).

* :func:`fold` - the search / alias key: NFKC, Arabic ي / ك / ة -> Persian ی / ک / ه, tatweel and harakat
  removed, ZWNJ / ZWJ / any whitespace / ``-`` / ``_`` -> one space, Persian and Arabic-Indic digits -> ASCII,
  case-folded, trimmed. ``"nim halghe 9mil"`` and ``"Nim  Halghe ۹mil"`` fold to the same key; a Persian and a
  Finglish spelling do **not** (no transliteration is guessed) - they meet only through a steward-approved
  alias.
* :func:`resolve_material_text` - deterministic, never fuzzy (INV-04-06):
  - a code is given: the live material with that Rahkaran code; if the given name is neither its canonical
    name nor one of its APPROVED aliases -> ``CONFLICT`` (``BOM_MATERIAL_CODE_NAME_CONFLICT``), never
    auto-resolved; an unknown code -> ``UNRESOLVED``;
  - only a text: an APPROVED alias with that folded key, else exactly one live material with that folded
    canonical name -> ``RESOLVED``; otherwise ``UNRESOLVED``.
* :func:`suggest_material_match` - side-effect free ranked suggestions (similarity of folded texts against
  canonical names and approved aliases); a suggestion is never applied: accepting it is an alias proposal that
  a steward approves (05_06 QA 5).
* Aliases: ``material.alias.propose`` proposes (proposer = ``created_by``); ``material.alias.approve`` (fresh
  MFA, BA; DEC-076 (a) APPROVED) approves or rejects, decider != proposer (``DECIDER_IS_PROPOSER``). One
  APPROVED meaning per folded key (``ALIAS_TAKEN``; UNIQUE in the DB).
"""  # noqa: RUF002 - Persian letters named in the doc

from __future__ import annotations

import difflib
import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Any, Final

from django.db.models.functions import Now

from platform_core.authz.policy import Caller
from platform_core.engine.errors import NotFound
from platform_core.engine.uow import unit_of_work
from platform_core.engineering.common import authorize, check_version, lock, via_role
from platform_core.engineering.phase04_common import edge4, not_same, reason4, record4, text
from platform_core.engineering.phase04_machines import ALIAS
from platform_core.engineering.phase04_refusals import R4, refuse

from .models import AliasStatus, MaterialAlias, MaterialItem, MaterialStatus

PROPOSE: Final = "material.alias.propose"
APPROVE: Final = "material.alias.approve"
READ: Final = "material.master.read"
RESOURCE: Final = "material.alias"
LIVE: Final = (MaterialStatus.IMPORTED_UNVERIFIED, MaterialStatus.ACTIVE)

_CHAR_MAP: Final = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ة": "ه",  # noqa: RUF001 - Persian text
        "ۀ": "ه",  # noqa: RUF001 - Persian text
        "ـ": None,  # tatweel
        "\u200c": " ",  # ZWNJ
        "\u200d": " ",  # ZWJ
        "\u200b": " ",
        "-": " ",
        "_": " ",
        **{chr(0x06F0 + i): str(i) for i in range(10)},  # Persian digits
        **{chr(0x0660 + i): str(i) for i in range(10)},  # Arabic-Indic digits
    }
)
_HARAKAT: Final = re.compile(r"[\u064B-\u065F\u0670]")
_WS: Final = re.compile(r"\s+")


def fold(value: str) -> str:
    out = unicodedata.normalize("NFKC", value or "").translate(_CHAR_MAP)
    out = _HARAKAT.sub("", out)
    return _WS.sub(" ", out).strip().casefold()


class Resolution:
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class Resolved:
    resolution: str
    material_id: uuid.UUID | None
    code_snapshot: str


def _approved_alias_keys(material_id: uuid.UUID) -> set[str]:
    return set(
        MaterialAlias.objects.filter(material_id=material_id, status=AliasStatus.APPROVED).values_list(
            "alias_folded", flat=True
        )
    )


def resolve_material_text(code: str | None, text_raw: str | None) -> Resolved:
    """See the module doc. Read-only; the caller stores the result on the line."""
    c = (code or "").strip()
    key = fold(text_raw or "")
    if c:
        m = MaterialItem.objects.filter(code=c, status__in=LIVE).first()
        if m is None:
            return Resolved(Resolution.UNRESOLVED, None, c)
        if key and key != fold(m.canonical_name_fa) and key not in _approved_alias_keys(m.pk):
            return Resolved(Resolution.CONFLICT, None, c)
        return Resolved(Resolution.RESOLVED, m.pk, m.code)
    if not key:
        return Resolved(Resolution.UNRESOLVED, None, "")
    alias = MaterialAlias.objects.filter(alias_folded=key, status=AliasStatus.APPROVED).first()
    if alias is not None:
        m = MaterialItem.objects.filter(pk=alias.material_id, status__in=LIVE).first()
        if m is not None:
            return Resolved(Resolution.RESOLVED, m.pk, m.code)
        return Resolved(Resolution.UNRESOLVED, None, "")
    candidates = [m for m in MaterialItem.objects.filter(status__in=LIVE) if fold(m.canonical_name_fa) == key]
    if len(candidates) == 1:
        return Resolved(Resolution.RESOLVED, candidates[0].pk, candidates[0].code)
    return Resolved(Resolution.UNRESOLVED, None, "")


def suggest_material_match(caller: Caller, text_raw: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """Ranked suggestions (score 0..1, 3 decimals), never applied (side-effect free)."""
    authorize(caller, READ)
    key = fold(text_raw)
    if not key:
        return []
    limit = max(1, min(int(limit), 20))
    best: dict[uuid.UUID, tuple[float, str]] = {}
    materials = {m.pk: m for m in MaterialItem.objects.filter(status__in=LIVE)}

    def offer(mid: uuid.UUID, candidate: str, via: str) -> None:
        score = 1.0 if candidate == key else difflib.SequenceMatcher(None, key, candidate).ratio()
        if score > best.get(mid, (-1.0, ""))[0]:
            best[mid] = (score, via)

    for m in materials.values():
        offer(m.pk, fold(m.canonical_name_fa), "NAME")
        if fold(m.code) == key:
            best[m.pk] = (1.0, "CODE")
    for a in MaterialAlias.objects.filter(status=AliasStatus.APPROVED, material_id__in=list(materials)):
        offer(a.material_id, a.alias_folded, "ALIAS")
    ranked = sorted(best.items(), key=lambda kv: (-kv[1][0], materials[kv[0]].code))
    return [
        {
            "material_id": str(mid),
            "code": materials[mid].code,
            "canonical_name_fa": materials[mid].canonical_name_fa,
            "score": f"{score:.3f}",
            "via": via,
        }
        for mid, (score, via) in ranked[:limit]
        if score > 0
    ]


def _write(uow: Any, verb: str, event: str, a: MaterialAlias, **kw: Any) -> None:
    record4(
        uow,
        resource=RESOURCE,
        verb=verb,
        event=event,
        obj=a,
        payload={"id": str(a.pk), "material_id": str(a.material_id), "status": a.status},
        after={"status": a.status},
        **kw,
    )


def propose_alias(
    caller: Caller,
    *,
    alias_text: str,
    material_id: uuid.UUID,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> MaterialAlias:
    """Propose ``alias_text`` (kept exactly as written) as a name of ``material_id``. The same open proposal
    or the same approved meaning is returned unchanged (idempotent). ``reason`` (04.4: why the proposer thinks
    the texts mean the same material) goes to the audit trail only."""
    authorize(caller, PROPOSE)
    why = text(reason, field="reason", max_len=1000)
    if not isinstance(alias_text, str) or not alias_text.strip() or len(alias_text) > 200:
        refuse(R4.REQUIRED, field="alias_text")
    key = fold(alias_text)
    if not key:
        refuse(R4.REQUIRED, field="alias_text")
    status = MaterialItem.objects.filter(pk=material_id).values_list("status", flat=True).first()
    if status is None:
        raise NotFound()
    if status not in LIVE:
        refuse(R4.MATERIAL_NOT_LIVE, field="material_id")
    approved = MaterialAlias.objects.filter(alias_folded=key, status=AliasStatus.APPROVED).first()
    if approved is not None:
        if approved.material_id != material_id:
            refuse(R4.ALIAS_TAKEN, field="alias_text", detail="this text already names another material")
        return approved
    open_ = MaterialAlias.objects.filter(
        alias_folded=key, material_id=material_id, status=AliasStatus.PROPOSED
    ).first()
    if open_ is not None:
        return open_
    with unit_of_work(caller.context(request_id)) as uow:
        a = MaterialAlias.objects.create(
            alias_text_raw=alias_text,
            alias_folded=key,
            material_id=material_id,
            created_by_id=caller.user_id,
            updated_by_id=caller.user_id,
        )
        a.refresh_from_db()
        _write(uow, "propose", "proposed", a, reason=why)
    return a


def decide_alias(
    caller: Caller,
    alias_id: uuid.UUID,
    *,
    approve: bool,
    expected_version: int,
    reason: str = "",
    request_id: uuid.UUID | None = None,
) -> MaterialAlias:
    decision = authorize(caller, APPROVE)
    note = reason4(reason) if not approve else text(reason, field="reason", max_len=1000)
    target = AliasStatus.APPROVED if approve else AliasStatus.REJECTED
    with unit_of_work(caller.context(request_id)) as uow:
        a = lock(MaterialAlias, alias_id)
        check_version(a, expected_version)
        not_same(caller, a.created_by_id, R4.DECIDER_IS_PROPOSER, field="alias")
        edge4(ALIAS, a.status, target)
        if approve:
            if MaterialAlias.objects.filter(
                alias_folded=a.alias_folded, status=AliasStatus.APPROVED
            ).exists():
                refuse(R4.ALIAS_TAKEN, field="alias", detail="this text already names a material")
            live = MaterialItem.objects.filter(pk=a.material_id, status__in=LIVE).exists()
            if not live:
                refuse(R4.MATERIAL_NOT_LIVE, field="material_id")
        MaterialAlias.objects.filter(pk=a.pk).update(
            status=target,
            decided_by_id=caller.user_id,
            decided_at=Now(),
            reason=note,
            updated_by_id=caller.user_id,
        )
        a.refresh_from_db()
        _write(
            uow,
            "approve" if approve else "reject",
            "approved" if approve else "rejected",
            a,
            before={"status": AliasStatus.PROPOSED},
            reason=note,
            scope=via_role(decision),
        )
    return a

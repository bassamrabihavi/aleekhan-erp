"""Two people with one name (REV-1964, REV-2101): the mark by which whoever chooses a person tells them apart.

There is a mark only while somebody else goes by the same name: everybody in the list of people who can be
chosen (ACTIVE, with or without an account) and every account that is not disabled, also one that was never
used. Somebody goes by the name of his account and by his name in the list of people (PHASE_05). Arabic and
Persian letters are the same here, as in the search, and several spaces are one.

The mark is the username. A person without an account has none; for him it is his crew, which the list of
people holds already (``crew_code``), and only if no other person without an account of that name is in the
same crew. Nothing else we hold tells such people apart, and nothing is invented: then there is no mark.
"""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import (
    Case,
    CharField,
    Exists,
    F,
    Func,
    OuterRef,
    Q,
    QuerySet,
    TextField,
    UUIDField,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Lower, Trim

from platform_core.identity.models import User, UserStatus

from .models import WorkforceMember

# Arabic yeh and kaf and the half-space, as in the other searches
FROM: Final = "يك\u200c"
TO: Final = "یک "
_NOBODY: Final = uuid.UUID(int=0)


def plain(field: str) -> Func:
    letters = Func(Lower(F(field)), Value(FROM), Value(TO), function="translate", output_field=TextField())
    one_space = Func(letters, Value(r"\s+"), Value(" "), Value("g"), function="regexp_replace")
    return Trim(one_space, output_field=TextField())


def plain_text(text: str) -> str:
    """The same for a text of ours, for example what somebody searches for."""
    return " ".join(text.translate(str.maketrans(FROM, TO)).lower().split())


def marked(people: QuerySet[WorkforceMember]) -> QuerySet[WorkforceMember]:
    """Each of ``people`` with his mark as ``name_mark``."""
    return people.annotate(plain_label=plain("display_label")).annotate(name_mark=name_mark("plain_label"))


def _others(label: str) -> tuple[QuerySet[User], QuerySet[WorkforceMember]]:
    accounts = User.objects.exclude(status=UserStatus.DISABLED).annotate(plain=plain("display_name"))
    people = WorkforceMember.objects.filter(status="ACTIVE").annotate(plain=plain("display_label"))
    return accounts.filter(plain=OuterRef(label)), people.filter(plain=OuterRef(label))


def name_mark(label: str) -> Case:
    """For a query over the list of people; ``label`` is its annotation ``plain(<the name it shows>)``."""
    accounts, people = _others(label)
    people = people.exclude(pk=OuterRef("pk"))
    own: Any = Coalesce(OuterRef("user_id"), Value(_NOBODY), output_field=UUIDField())
    another = Exists(accounts.exclude(pk=own)) | Exists(people)
    same_crew = Exists(people.filter(user__isnull=True, crew_code=OuterRef("crew_code")))
    return Case(
        When(~another, then=Value(None)),
        When(user__isnull=False, then=F("user__username")),
        When(Q(crew_code__isnull=False) & ~same_crew, then=F("crew_code")),
        default=None,
        output_field=CharField(null=True),
    )


def account_mark(label: str) -> Case:
    """The same for a query over accounts."""
    accounts, people = _others(label)
    another = Exists(accounts.exclude(pk=OuterRef("pk"))) | Exists(people.exclude(user_id=OuterRef("pk")))
    return Case(When(another, then=F("username")), default=None, output_field=CharField(null=True))

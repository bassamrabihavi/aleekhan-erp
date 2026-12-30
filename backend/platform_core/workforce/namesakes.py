"""Two people with one name (REV-1964): the mark by which whoever chooses a person tells them apart.

The mark is the username, and it is said only when another active user goes by the same name; otherwise there
is none. Somebody goes by the name of his account and by his name in the list of people (PHASE_05). Arabic and
Persian letters are the same here, as in the search. A person without an account has no username, so no mark.
"""

from __future__ import annotations

from typing import Final

from django.db.models import Case, CharField, Exists, F, Func, OuterRef, QuerySet, TextField, Value, When
from django.db.models.functions import Lower

from platform_core.identity.models import User, UserStatus

from .models import WorkforceMember

# Arabic yeh and kaf and the half-space, as in the other searches
FROM: Final = "يك\u200c"
TO: Final = "یک "


def plain(field: str) -> Func:
    return Func(Lower(F(field)), Value(FROM), Value(TO), function="translate", output_field=TextField())


def marked(people: QuerySet[WorkforceMember]) -> QuerySet[WorkforceMember]:
    """Each of ``people`` with his mark as ``name_mark``."""
    return people.annotate(plain_label=plain("display_label")).annotate(
        name_mark=name_mark("plain_label", "user")
    )


def name_mark(label: str, user: str) -> Case:
    """For a query: ``label`` is its annotation ``plain(<the name it shows>)``, ``user`` the path to the
    account of the person ("" when the row is the account itself)."""
    pk, username = (f"{user}_id", f"{user}__username") if user else ("pk", "username")
    accounts = User.objects.filter(status=UserStatus.ACTIVE).annotate(plain=plain("display_name"))
    people = WorkforceMember.objects.filter(status="ACTIVE", user__status=UserStatus.ACTIVE)
    people = people.annotate(plain=plain("display_label"))
    another = Exists(accounts.filter(plain=OuterRef(label)).exclude(pk=OuterRef(pk))) | Exists(
        people.filter(plain=OuterRef(label)).exclude(user_id=OuterRef(pk))
    )
    return Case(When(another, then=F(username)), default=None, output_field=CharField(null=True))

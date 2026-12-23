"""REV-0672 (06.7 review, P3): ``phase06_import.in_outer_transaction`` relies on Django's private
``Atomic._from_testcase`` marker (the rule Django itself uses for ``durable=True``). A Django upgrade that
renames
or drops the marker would silently change the nested-transaction detection (the import give-up record would be
rolled back with the request, or the 40001 retry would run inside an aborted snapshot). These guard tests fail
loudly instead. No data is written.
"""

from __future__ import annotations

import django
import pytest
from django.db import connection, transaction

from platform_core.integration import phase06_import as imp


@pytest.mark.django_db
def test_testcase_atomics_carry_the_private_marker_and_do_not_count_as_outer() -> None:
    assert connection.in_atomic_block and connection.atomic_blocks  # the TestCase wrapper is active
    assert all(hasattr(a, "_from_testcase") for a in connection.atomic_blocks)
    assert any(getattr(a, "_from_testcase", False) for a in connection.atomic_blocks), django.get_version()
    assert imp.in_outer_transaction() is False
    with transaction.atomic():
        assert imp.in_outer_transaction() is True
    assert imp.in_outer_transaction() is False


@pytest.mark.django_db(transaction=True)
def test_without_a_testcase_wrapper_only_a_real_atomic_block_is_outer() -> None:
    assert not connection.in_atomic_block
    assert imp.in_outer_transaction() is False
    with transaction.atomic():
        assert all(getattr(a, "_from_testcase", False) is False for a in connection.atomic_blocks)
        assert imp.in_outer_transaction() is True
        with transaction.atomic():
            assert imp.in_outer_transaction() is True
    assert imp.in_outer_transaction() is False


def test_the_marker_is_the_one_django_uses_for_durable_atomics() -> None:
    """The same attribute name appears in Django's own ``Atomic.__enter__`` durable check."""
    import inspect

    from django.db.transaction import Atomic

    assert "_from_testcase" in inspect.getsource(Atomic.__enter__), django.get_version()

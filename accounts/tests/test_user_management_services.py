'''Phase 7: the rank rule (User.outranks) and the user-management services.

block_user / unblock_user switch is_active (Django's own "can log in" flag: simplejwt refuses
inactive users on every request, so blocking also stops tokens already given out).
change_role sets the role. Who may call them is the view's job (permissions), not theirs.'''
import pytest

from accounts import services
from accounts.models import User

CUSTOMER, ADMIN, SUPERADMIN = User.Role.CUSTOMER, User.Role.ADMIN, User.Role.SUPERADMIN


# ---------- User.outranks ----------

@pytest.mark.parametrize('actor_role, target_role, expected', [
    (SUPERADMIN, ADMIN, True),
    (SUPERADMIN, CUSTOMER, True),
    (ADMIN, CUSTOMER, True),
    (SUPERADMIN, SUPERADMIN, False),     # nobody manages an equal
    (ADMIN, ADMIN, False),
    (CUSTOMER, CUSTOMER, False),
    (ADMIN, SUPERADMIN, False),          # nor a higher role
    (CUSTOMER, ADMIN, False),
])
def test_outranks(actor_role, target_role, expected):
    # unsaved users: a pure rule, no database
    assert User(role=actor_role).outranks(User(role=target_role)) is expected


def test_nobody_outranks_themselves():
    boss = User(role=SUPERADMIN)
    assert boss.outranks(boss) is False


# ---------- services ----------

@pytest.mark.django_db
def test_block_user(customer_user):
    services.block_user(customer_user)

    customer_user.refresh_from_db()
    assert customer_user.is_active is False


@pytest.mark.django_db
def test_unblock_user(customer_user):
    services.block_user(customer_user)
    services.unblock_user(customer_user)

    customer_user.refresh_from_db()
    assert customer_user.is_active is True


# Blocking twice is not an error: the user is blocked either way.
@pytest.mark.django_db
def test_block_is_idempotent(customer_user):
    services.block_user(customer_user)
    services.block_user(customer_user)

    customer_user.refresh_from_db()
    assert customer_user.is_active is False


@pytest.mark.django_db
def test_change_role(customer_user):
    returned = services.change_role(customer_user, ADMIN)

    customer_user.refresh_from_db()
    assert customer_user.role == ADMIN
    assert returned.role == ADMIN


# Only the named fields are written: a stale copy can't undo another change.
@pytest.mark.django_db
def test_services_only_write_their_own_field(customer_user):
    stale = User.objects.get(pk=customer_user.pk)
    services.change_role(customer_user, ADMIN)

    services.block_user(stale)               # stale still has role=customer in memory

    customer_user.refresh_from_db()
    assert (customer_user.role, customer_user.is_active) == (ADMIN, False)

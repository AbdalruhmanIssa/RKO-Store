'''Phase 3, step 4: role permission classes, tested on their own (no URL, no view).

A permission class is a plain object with has_permission(request, view), so a unit
test can call it directly. No database either: an unsaved User(role=...) is enough,
because the check only reads request.user.

@pytest.mark.parametrize = xUnit's [Theory] + [InlineData]: one test function,
run once per row. Each row shows up as its own test in the output.'''
import pytest
from django.contrib.auth.models import AnonymousUser

from accounts.models import User
from common.permissions import IsAdminRole, IsCustomer


def request_as(rf, role):
    # rf = pytest-django's RequestFactory fixture: builds a request without sending it.
    # Authentication middleware would normally set request.user; here we set it by hand.
    request = rf.get('/')
    request.user = AnonymousUser() if role is None else User(role=role)
    return request


@pytest.mark.parametrize('role, allowed', [
    (User.Role.CUSTOMER, True),
    (User.Role.ADMIN, False),          # admins manage the shop, they don't shop
    (User.Role.SUPERADMIN, False),
    (None, False),                     # anonymous
])
def test_is_customer(rf, role, allowed):
    assert bool(IsCustomer().has_permission(request_as(rf, role), view=None)) is allowed


# IsAdminRole was written in Phase 2 and only tested through the admin endpoints.
@pytest.mark.parametrize('role, allowed', [
    (User.Role.CUSTOMER, False),
    (User.Role.ADMIN, True),
    (User.Role.SUPERADMIN, True),
    (None, False),
])
def test_is_admin_role(rf, role, allowed):
    assert bool(IsAdminRole().has_permission(request_as(rf, role), view=None)) is allowed

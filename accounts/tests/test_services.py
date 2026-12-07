'''Phase 3, step 3: accounts/services.py -> register_user(data).

Called directly, no HTTP: these prove the business rules. The API tests in
test_register_api.py prove the wiring (view -> serializer -> service).'''
import pytest

from accounts.models import User
from accounts.services import register_user

PASSWORD = 'Str0ng-pass!'


def make_data(**overrides):
    # Plain dict, like serializer.validated_data. Keywords override the defaults.
    return {'email': 'ali@example.com', 'username': 'ali', 'password': PASSWORD, **overrides}


@pytest.mark.django_db
def test_register_user_creates_a_customer_with_a_hashed_password():
    user = register_user(make_data())

    user.refresh_from_db()                      # prove it was saved, not just built
    assert user.role == User.Role.CUSTOMER
    assert user.password != PASSWORD            # never stored as plain text
    assert user.check_password(PASSWORD)        # = PasswordHasher.VerifyHashedPassword


# The rule lives in the service, so it holds even if a caller passes a role.
@pytest.mark.django_db
def test_register_user_always_creates_a_customer():
    user = register_user(make_data(role=User.Role.SUPERADMIN))

    assert user.role == User.Role.CUSTOMER


@pytest.mark.django_db
def test_register_user_lowercases_the_email():
    user = register_user(make_data(email='Ali.Salem@Example.COM'))

    user.refresh_from_db()
    assert user.email == 'ali.salem@example.com'


@pytest.mark.django_db
def test_register_user_saves_the_profile_fields():
    user = register_user(make_data(full_name='Ali Salem', city='New York', street='Omar Al-Mukhtar'))

    user.refresh_from_db()
    assert (user.full_name, user.city, user.street) == ('Ali Salem', 'New York', 'Omar Al-Mukhtar')

'''Phase 3, step 4: GET / PATCH /api/auth/me/, the logged-in user's own profile.

Any logged-in user (customer or admin) can read and edit their own profile.
Editable: full_name, city, street.  Read-only: id, email, username, role.
There is no pk in the URL: the view always works on request.user, so there is
no way to ask for someone else's profile (no IDOR to test against).'''
import pytest
from django.urls import reverse

from accounts.models import User

PROFILE_KEYS = {'id', 'email', 'username', 'full_name', 'city', 'street', 'role'}


@pytest.fixture
def me_url():
    return reverse('auth-me')


@pytest.fixture
def customer_client(api_client, customer_user):
    api_client.force_authenticate(user=customer_user)
    return api_client


# ---------- GET ----------

def test_anonymous_cannot_read_me(api_client, me_url):
    response = api_client.get(me_url)

    assert response.status_code == 401


def test_customer_reads_their_own_profile(customer_client, customer_user, me_url):
    response = customer_client.get(me_url)

    assert response.status_code == 200
    assert set(response.data) == PROFILE_KEYS
    assert response.data['id'] == customer_user.id
    assert response.data['email'] == 'customer@example.com'
    assert response.data['role'] == User.Role.CUSTOMER


# /me/ is for every logged-in user, not only customers.
def test_admin_reads_their_own_profile(admin_api_client, admin_role_user, me_url):
    response = admin_api_client.get(me_url)

    assert response.status_code == 200
    assert response.data['id'] == admin_role_user.id
    assert response.data['role'] == User.Role.ADMIN


# Same URL, different user -> different data. The URL never carries an id.
def test_me_always_returns_the_caller(api_client, customer_user, admin_role_user, me_url):
    api_client.force_authenticate(user=admin_role_user)
    as_admin = api_client.get(me_url)
    api_client.force_authenticate(user=customer_user)
    as_customer = api_client.get(me_url)

    assert as_admin.data['id'] == admin_role_user.id
    assert as_customer.data['id'] == customer_user.id


# End to end with a real JWT, not force_authenticate.
def test_me_works_with_a_bearer_token(api_client, customer_user, me_url):
    login = api_client.post(reverse('auth-login'), {'email': 'customer@example.com', 'password': 'pass12345'})
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

    response = api_client.get(me_url)

    assert response.status_code == 200
    assert response.data['id'] == customer_user.id


# ---------- PATCH ----------

def test_anonymous_cannot_update_me(api_client, me_url):
    response = api_client.patch(me_url, {'city': 'Gaza'})

    assert response.status_code == 401


def test_customer_updates_their_profile(customer_client, customer_user, me_url):
    response = customer_client.patch(me_url, {'full_name': 'Ali Salem', 'city': 'Gaza', 'street': 'Omar Al-Mukhtar'})

    assert response.status_code == 200
    assert response.data['city'] == 'Gaza'
    customer_user.refresh_from_db()
    assert (customer_user.full_name, customer_user.city, customer_user.street) == ('Ali Salem', 'Gaza', 'Omar Al-Mukhtar')


# PATCH = partial: the fields you don't send keep their values.
def test_patch_keeps_the_fields_you_did_not_send(customer_client, customer_user, me_url):
    customer_user.full_name = 'Ali Salem'
    customer_user.save()

    customer_client.patch(me_url, {'city': 'Gaza'})

    customer_user.refresh_from_db()
    assert customer_user.full_name == 'Ali Salem'
    assert customer_user.city == 'Gaza'


# Mass assignment again: a customer must not promote themselves or take over another login.
def test_patch_ignores_role_email_username_and_admin_flags(customer_client, customer_user, me_url):
    response = customer_client.patch(me_url, {
        'role': User.Role.SUPERADMIN,
        'email': 'hacker@example.com',
        'username': 'hacker',
        'is_staff': True,
        'is_superuser': True,
    })

    assert response.status_code == 200
    customer_user.refresh_from_db()
    assert customer_user.role == User.Role.CUSTOMER
    assert customer_user.email == 'customer@example.com'
    assert customer_user.username == 'customer'
    assert not customer_user.is_staff
    assert not customer_user.is_superuser


# Changing the password is a separate flow (step 6), never a profile field.
def test_patch_cannot_change_the_password(customer_client, customer_user, me_url):
    response = customer_client.patch(me_url, {'password': 'N3w-secret-pass'})

    assert response.status_code == 200
    assert 'password' not in response.data
    customer_user.refresh_from_db()
    assert customer_user.check_password('pass12345')


# Only GET and PATCH: a PUT would force the client to resend every field.
def test_put_is_not_allowed(customer_client, me_url):
    response = customer_client.put(me_url, {'full_name': 'Ali Salem', 'city': 'Gaza', 'street': 'Main'})

    assert response.status_code == 405


def test_delete_is_not_allowed(customer_client, me_url):
    response = customer_client.delete(me_url)

    assert response.status_code == 405

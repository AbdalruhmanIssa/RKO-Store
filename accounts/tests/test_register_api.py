'''Phase 3, step 3: POST /api/auth/register/

Body:     {email, username, password, full_name?, city?, street?}
Success:  201 {id, email, username, full_name, city, street, role}  (no password, no tokens)
The client then calls /api/auth/login/ to get tokens.'''
import pytest
from django.urls import reverse

from accounts.models import User

PASSWORD = 'Str0ng-pass!'


def register(client, **overrides):
    body = {'email': 'ali@example.com', 'username': 'ali', 'password': PASSWORD, **overrides}
    return client.post(reverse('auth-register'), body)


def error_codes(response, field):
    # Every ErrorDetail carries a .code: assert on codes, not on English messages.
    return [error.code for error in response.data[field]]


# ---------- Success ----------

@pytest.mark.django_db
def test_register_creates_a_customer_and_returns_201(api_client):
    response = register(api_client, full_name='Ali Salem', city='Gaza')

    assert response.status_code == 201
    assert set(response.data) == {'id', 'email', 'username', 'full_name', 'city', 'street', 'role'}
    assert response.data['role'] == User.Role.CUSTOMER
    assert User.objects.filter(email='ali@example.com').exists()


@pytest.mark.django_db
def test_register_never_returns_the_password(api_client):
    response = register(api_client)

    assert 'password' not in response.data


# Mass assignment: a client must not be able to make itself an admin.
# (= over-posting in ASP.NET, why you bind a RegisterRequest DTO, not ApplicationUser)
@pytest.mark.django_db
def test_register_ignores_role_and_admin_flags_in_the_body(api_client):
    response = register(api_client, role=User.Role.SUPERADMIN, is_staff=True, is_superuser=True)

    assert response.status_code == 201
    user = User.objects.get(email='ali@example.com')
    assert user.role == User.Role.CUSTOMER
    assert not user.is_staff
    assert not user.is_superuser


@pytest.mark.django_db
def test_registered_user_can_log_in(api_client):
    register(api_client)

    response = api_client.post(reverse('auth-login'), {'email': 'ali@example.com', 'password': PASSWORD})

    assert response.status_code == 200
    assert 'access' in response.data


@pytest.mark.django_db
def test_register_stores_the_email_in_lowercase(api_client):
    response = register(api_client, email='Ali@Example.COM')

    assert response.status_code == 201
    assert response.data['email'] == 'ali@example.com'


# An expired token left in the client (Postman, a browser) must not block registering.
# JWTAuthentication runs before permissions, even on an AllowAny view.
@pytest.mark.django_db
def test_register_ignores_a_stale_bearer_token(api_client):
    api_client.credentials(HTTP_AUTHORIZATION='Bearer expired-or-garbage')

    response = register(api_client)

    assert response.status_code == 201


# ---------- Validation ----------

@pytest.mark.django_db
def test_register_requires_email_username_and_password(api_client):
    response = api_client.post(reverse('auth-register'), {})

    assert response.status_code == 400
    for field in ('email', 'username', 'password'):
        assert error_codes(response, field) == ['required']


@pytest.mark.django_db
def test_register_rejects_an_invalid_email(api_client):
    response = register(api_client, email='not-an-email')

    assert response.status_code == 400
    assert error_codes(response, 'email') == ['invalid']


@pytest.mark.django_db
def test_register_rejects_a_duplicate_email(api_client, customer_user):
    response = register(api_client, email='customer@example.com')

    assert response.status_code == 400
    assert error_codes(response, 'email') == ['unique']


# 'Customer@Example.com' is the same mailbox as 'customer@example.com'.
@pytest.mark.django_db
def test_register_rejects_a_duplicate_email_in_another_case(api_client, customer_user):
    response = register(api_client, email='Customer@Example.COM')

    assert response.status_code == 400
    assert error_codes(response, 'email') == ['unique']
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_register_rejects_a_duplicate_username(api_client, customer_user):
    response = register(api_client, username='customer')

    assert response.status_code == 400
    assert error_codes(response, 'username') == ['unique']


# AUTH_PASSWORD_VALIDATORS in settings (= Identity's PasswordOptions).
@pytest.mark.django_db
def test_register_rejects_a_weak_password(api_client):
    response = register(api_client, password='123')

    assert response.status_code == 400
    codes = error_codes(response, 'password')
    assert 'password_too_short' in codes
    assert 'password_too_common' in codes
    assert 'password_entirely_numeric' in codes
    assert not User.objects.exists()


# UserAttributeSimilarityValidator only works if it is given the user's other fields.
@pytest.mark.django_db
def test_register_rejects_a_password_similar_to_the_username(api_client):
    response = register(api_client, username='alisalem', password='alisalem1')

    assert response.status_code == 400
    assert 'password_too_similar' in error_codes(response, 'password')

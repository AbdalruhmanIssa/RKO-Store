'''Phase 3, step 2: JWT login + refresh (simplejwt).

POST /api/auth/login/    {email, password}  -> 200 {access, refresh}
POST /api/auth/refresh/  {refresh}          -> 200 {access}

Users come from the root conftest.py: customer_user (customer@example.com) and
admin_role_user (admin@example.com), both with the password below.'''
from datetime import timedelta

import pytest
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

PASSWORD = 'pass12345'


def login(client, email, password=PASSWORD):
    return client.post(reverse('auth-login'), {'email': email, 'password': password})


def use_token(client, access):
    # = HttpClient.DefaultRequestHeaders.Authorization = new("Bearer", access)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')


# ---------- Login ----------

def test_login_returns_access_and_refresh_tokens(api_client, customer_user):
    response = login(api_client, 'customer@example.com')

    assert response.status_code == 200
    assert set(response.data) == {'access', 'refresh'}


# The token is signed, not encrypted: anyone can read its payload (like jwt.io),
# but nobody can change it without the SECRET_KEY.
def test_access_token_carries_the_user_id(api_client, customer_user):
    response = login(api_client, 'customer@example.com')

    token = AccessToken(response.data['access'])
    assert token['user_id'] == str(customer_user.id)


def test_token_lifetimes_are_15_minutes_and_7_days(api_client, customer_user):
    response = login(api_client, 'customer@example.com')

    access = AccessToken(response.data['access'])
    refresh = RefreshToken(response.data['refresh'])
    assert access['exp'] - access['iat'] == timedelta(minutes=15).total_seconds()
    assert refresh['exp'] - refresh['iat'] == timedelta(days=7).total_seconds()


def test_login_with_wrong_password_returns_401(api_client, customer_user):
    response = login(api_client, 'customer@example.com', password='wrong-pass')

    assert response.status_code == 401
    assert response.data['detail'].code == 'no_active_account'


# Same answer as a wrong password, so the endpoint can't be used to find out
# which emails have an account (AY Shop said "Invalid email or password" too).
# No user fixture here, but login still SELECTs from the users table, so it needs `db`.
@pytest.mark.django_db
def test_login_with_unknown_email_returns_the_same_401(api_client):
    response = login(api_client, 'nobody@example.com')

    assert response.status_code == 401
    assert response.data['detail'].code == 'no_active_account'


def test_blocked_user_cannot_log_in(api_client, customer_user):
    customer_user.is_active = False
    customer_user.save()

    response = login(api_client, 'customer@example.com')

    assert response.status_code == 401


# The request body's field name follows USERNAME_FIELD (step 1): 'username' is not accepted.
def test_login_requires_email_not_username(api_client, customer_user):
    response = api_client.post(reverse('auth-login'), {'username': 'customer', 'password': PASSWORD})

    assert response.status_code == 400
    assert response.data['email'][0].code == 'required'


# ---------- Using the access token ----------

def test_access_token_authenticates_requests(api_client, admin_role_user):
    access = login(api_client, 'admin@example.com').data['access']
    use_token(api_client, access)

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 200


def test_customer_token_is_still_forbidden_on_admin_endpoints(api_client, customer_user):
    access = login(api_client, 'customer@example.com').data['access']
    use_token(api_client, access)

    response = api_client.get(reverse('admin-category-list'))

    # Authenticated but not allowed -> 403 (401 means "who are you?", 403 means "not you")
    assert response.status_code == 403


def test_anonymous_request_gets_401_with_a_bearer_challenge(api_client):
    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 401
    # The WWW-Authenticate header tells the client which scheme to use.
    assert response['WWW-Authenticate'].startswith('Bearer')


def test_garbage_token_returns_401(api_client):
    use_token(api_client, 'not-a-real-token')

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 401


# A refresh token is not an access token: the 'token_type' claim is checked.
def test_refresh_token_cannot_be_used_as_access_token(api_client, admin_role_user):
    refresh = login(api_client, 'admin@example.com').data['refresh']
    use_token(api_client, refresh)

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 401


# Blocking takes effect on the next request, without waiting for the token to expire:
# JWTAuthentication loads the user from the database and checks is_active every time.
def test_blocked_users_existing_token_stops_working(api_client, admin_role_user):
    access = login(api_client, 'admin@example.com').data['access']
    admin_role_user.is_active = False
    admin_role_user.save()
    use_token(api_client, access)

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 401


# ---------- Refresh ----------

def test_refresh_returns_a_new_working_access_token(api_client, admin_role_user):
    refresh = login(api_client, 'admin@example.com').data['refresh']

    response = api_client.post(reverse('auth-refresh'), {'refresh': refresh})

    assert response.status_code == 200
    use_token(api_client, response.data['access'])
    assert api_client.get(reverse('admin-category-list')).status_code == 200


def test_refresh_with_an_access_token_is_rejected(api_client, customer_user):
    access = login(api_client, 'customer@example.com').data['access']

    response = api_client.post(reverse('auth-refresh'), {'refresh': access})

    assert response.status_code == 401


def test_blocked_user_cannot_refresh(api_client, customer_user):
    refresh = login(api_client, 'customer@example.com').data['refresh']
    customer_user.is_active = False
    customer_user.save()

    response = api_client.post(reverse('auth-refresh'), {'refresh': refresh})

    assert response.status_code == 401

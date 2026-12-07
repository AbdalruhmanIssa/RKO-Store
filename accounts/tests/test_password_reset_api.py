'''Phase 3, step 6: POST /api/auth/password/reset/

Body:     {uid, token, new_password}     (uid + token come from the link in the step-5 email)
Success:  200 {detail}; the new password works, the old one doesn't, the link is used up.
Bad link: 400 {non_field_errors: [...]} with code 'invalid_link', the same for every kind of
          bad link (garbage, wrong user, expired, already used, blocked user).
Weak password: 400 {new_password: [...]}, same validators as register.'''
import re

import pytest
from django.urls import reverse

OLD_PASSWORD = 'pass12345'              # customer_user's password (root conftest.py)
NEW_PASSWORD = 'N3w-strong-pass'


@pytest.fixture
def reset_url():
    return reverse('auth-password-reset')


def reset(client, uid, token, new_password=NEW_PASSWORD):
    return client.post(reverse('auth-password-reset'), {'uid': uid, 'token': token, 'new_password': new_password})


def can_log_in(client, password):
    response = client.post(reverse('auth-login'), {'email': 'customer@example.com', 'password': password})
    return response.status_code == 200


def error_codes(response, field):
    return [error.code for error in response.data[field]]


# ---------- Success ----------

def test_reset_changes_the_password(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)

    response = reset(api_client, uid, token)

    assert response.status_code == 200
    assert set(response.data) == {'detail'}             # no password, no tokens
    assert can_log_in(api_client, NEW_PASSWORD)
    assert not can_log_in(api_client, OLD_PASSWORD)


# The whole flow, as a user would do it: forgot -> email -> link -> reset -> login.
def test_forgot_then_reset_end_to_end(api_client, customer_user, mailoutbox):
    api_client.post(reverse('auth-password-forgot'), {'email': 'customer@example.com'})
    link = re.search(r'/reset-password/(?P<uid>[\w-]+)/(?P<token>[\w-]+)/', mailoutbox[0].body)

    response = reset(api_client, link['uid'], link['token'])

    assert response.status_code == 200
    assert can_log_in(api_client, NEW_PASSWORD)


def test_a_14_minute_old_link_still_works(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user, minutes_ago=14)

    response = reset(api_client, uid, token)

    assert response.status_code == 200


# A user who forgot their password may still have an old token in the client.
def test_reset_ignores_a_stale_bearer_token(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)
    api_client.credentials(HTTP_AUTHORIZATION='Bearer expired-or-garbage')

    response = reset(api_client, uid, token)

    assert response.status_code == 200


# ---------- Bad links: always 400 invalid_link, and the password does not change ----------

# PLAN.md: "expired reset code is rejected".
def test_an_expired_link_is_rejected(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user, minutes_ago=16)

    response = reset(api_client, uid, token)

    assert response.status_code == 400
    assert error_codes(response, 'non_field_errors') == ['invalid_link']
    assert can_log_in(api_client, OLD_PASSWORD)


def test_a_link_works_only_once(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)
    reset(api_client, uid, token)

    response = reset(api_client, uid, token, new_password='An0ther-strong-pass')

    assert response.status_code == 400
    assert error_codes(response, 'non_field_errors') == ['invalid_link']
    assert can_log_in(api_client, NEW_PASSWORD)          # the second reset changed nothing


def test_a_garbage_link_is_rejected(api_client, customer_user):
    response = reset(api_client, 'not-a-uid', 'not-a-token')

    assert response.status_code == 400
    assert error_codes(response, 'non_field_errors') == ['invalid_link']


# Changing the uid in the link to someone else's must not let you reset their password.
def test_a_token_for_another_user_is_rejected(api_client, customer_user, admin_role_user, make_reset_link):
    _, customers_token = make_reset_link(customer_user)
    admins_uid, _ = make_reset_link(admin_role_user)

    response = reset(api_client, admins_uid, customers_token)

    assert response.status_code == 400
    assert error_codes(response, 'non_field_errors') == ['invalid_link']
    admin_role_user.refresh_from_db()
    assert admin_role_user.check_password(OLD_PASSWORD)


def test_a_blocked_users_link_is_rejected(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)
    customer_user.is_active = False
    customer_user.save()

    response = reset(api_client, uid, token)

    assert response.status_code == 400
    assert error_codes(response, 'non_field_errors') == ['invalid_link']
    customer_user.refresh_from_db()
    assert customer_user.check_password(OLD_PASSWORD)


# ---------- The new password ----------

def test_a_weak_password_is_rejected_and_nothing_changes(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)

    response = reset(api_client, uid, token, new_password='123')

    assert response.status_code == 400
    codes = error_codes(response, 'new_password')
    assert 'password_too_short' in codes
    assert 'password_entirely_numeric' in codes
    assert can_log_in(api_client, OLD_PASSWORD)


# The similarity check needs the user, which only the link can tell us.
def test_a_password_similar_to_the_users_details_is_rejected(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)

    response = reset(api_client, uid, token, new_password='customer1')

    assert response.status_code == 400
    assert 'password_too_similar' in error_codes(response, 'new_password')


# A failed attempt must not use up the link: the user just tries a better password.
def test_a_rejected_password_does_not_use_up_the_link(api_client, customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)
    reset(api_client, uid, token, new_password='123')

    response = reset(api_client, uid, token)

    assert response.status_code == 200


# ---------- Input ----------

@pytest.mark.django_db
def test_uid_token_and_new_password_are_required(api_client, reset_url):
    response = api_client.post(reset_url, {})

    assert response.status_code == 400
    for field in ('uid', 'token', 'new_password'):
        assert error_codes(response, field) == ['required']


def test_get_is_not_allowed(api_client, reset_url):
    response = api_client.get(reset_url)

    assert response.status_code == 405


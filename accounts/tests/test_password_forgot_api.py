'''Phase 3, step 5: POST /api/auth/password/forgot/

Body:     {email}
Response: always 200 with the same body, whether the email has an account or not,
          so the endpoint can't be used to find out who is registered (user enumeration).
          The email is only sent when an active account exists.'''
import pytest
from django.urls import reverse


@pytest.fixture
def forgot_url():
    return reverse('auth-password-forgot')


def test_known_email_gets_200_and_one_email(api_client, customer_user, forgot_url, mailoutbox):
    response = api_client.post(forgot_url, {'email': 'customer@example.com'})

    assert response.status_code == 200
    assert set(response.data) == {'detail'}
    assert len(mailoutbox) == 1


@pytest.mark.django_db
def test_unknown_email_gets_200_and_no_email(api_client, forgot_url, mailoutbox):
    response = api_client.post(forgot_url, {'email': 'nobody@example.com'})

    assert response.status_code == 200
    assert mailoutbox == []


def test_blocked_user_gets_200_and_no_email(api_client, customer_user, forgot_url, mailoutbox):
    customer_user.is_active = False
    customer_user.save()

    response = api_client.post(forgot_url, {'email': 'customer@example.com'})

    assert response.status_code == 200
    assert mailoutbox == []


# The whole point: an attacker sees exactly the same answer for all three cases.
def test_the_response_never_reveals_whether_the_account_exists(api_client, customer_user, forgot_url):
    known = api_client.post(forgot_url, {'email': 'customer@example.com'})
    unknown = api_client.post(forgot_url, {'email': 'nobody@example.com'})
    customer_user.is_active = False
    customer_user.save()
    blocked = api_client.post(forgot_url, {'email': 'customer@example.com'})

    assert known.status_code == unknown.status_code == blocked.status_code == 200
    assert known.data == unknown.data == blocked.data


# Input validation is still allowed to fail: it says nothing about any account.
@pytest.mark.django_db
def test_email_is_required(api_client, forgot_url):
    response = api_client.post(forgot_url, {})

    assert response.status_code == 400
    assert [error.code for error in response.data['email']] == ['required']


@pytest.mark.django_db
def test_email_must_be_valid(api_client, forgot_url):
    response = api_client.post(forgot_url, {'email': 'not-an-email'})

    assert response.status_code == 400
    assert [error.code for error in response.data['email']] == ['invalid']


# Same reason as register: someone who forgot their password may still have an old token around.
def test_forgot_ignores_a_stale_bearer_token(api_client, customer_user, forgot_url):
    api_client.credentials(HTTP_AUTHORIZATION='Bearer expired-or-garbage')

    response = api_client.post(forgot_url, {'email': 'customer@example.com'})

    assert response.status_code == 200


def test_get_is_not_allowed(api_client, forgot_url):
    response = api_client.get(forgot_url)

    assert response.status_code == 405

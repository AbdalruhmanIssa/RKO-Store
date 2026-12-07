'''Phase 3, steps 5 and 6: the password-reset services in accounts/services.py.

Step 5: request_password_reset(email) emails the link.
Step 6: user_from_reset_link(uid, token) checks the link; reset_password(user, new_password) sets it.

Django's PasswordResetTokenGenerator (default_token_generator) makes a signed,
time-stamped token from the user's id, password hash, last_login and email.
Nothing is stored in the database (= Identity's GeneratePasswordResetTokenAsync).

The email carries a link: {FRONTEND_URL}/reset-password/<uidb64>/<token>/
The frontend page reads uid + token from the URL and POSTs them, with the new
password, to the reset endpoint (step 6).

mailoutbox = pytest-django fixture: in tests, Django keeps "sent" emails in a list
instead of sending them (the locmem backend), so we can read them.'''
import re

import pytest
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from accounts.services import request_password_reset, reset_password, user_from_reset_link

LINK = re.compile(r'/reset-password/(?P<uid>[\w-]+)/(?P<token>[\w-]+)/')


def reset_link(email_message):
    match = LINK.search(email_message.body)
    assert match, f'no reset link in the email body:\n{email_message.body}'
    return match['uid'], match['token']


# ---------- Settings ----------

def test_reset_links_expire_after_15_minutes():
    assert settings.PASSWORD_RESET_TIMEOUT == 15 * 60      # seconds


def test_frontend_url_is_configured():
    assert settings.FRONTEND_URL.startswith('http')


# ---------- Sending ----------

def test_request_password_reset_emails_the_user(customer_user, mailoutbox):
    request_password_reset('customer@example.com')

    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ['customer@example.com']
    assert mailoutbox[0].subject


def test_reset_email_contains_a_valid_uid_and_token(customer_user, mailoutbox):
    request_password_reset('customer@example.com')

    uid, token = reset_link(mailoutbox[0])
    assert urlsafe_base64_decode(uid).decode() == str(customer_user.pk)
    assert default_token_generator.check_token(customer_user, token)


def test_reset_link_points_at_the_frontend(customer_user, mailoutbox, settings):
    settings.FRONTEND_URL = 'https://shop.example'          # the settings fixture undoes this after the test

    request_password_reset('customer@example.com')

    assert 'https://shop.example/reset-password/' in mailoutbox[0].body


# Registration lowercases emails, but people type them any way they like.
def test_request_password_reset_matches_the_email_in_any_case(customer_user, mailoutbox):
    request_password_reset('Customer@Example.COM')

    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ['customer@example.com']     # the stored address, not what was typed


# ---------- Not sending (and not raising: the API must answer the same either way) ----------

@pytest.mark.django_db
def test_unknown_email_sends_nothing(mailoutbox):
    request_password_reset('nobody@example.com')

    assert mailoutbox == []


def test_blocked_user_gets_no_email(customer_user, mailoutbox):
    customer_user.is_active = False
    customer_user.save()

    request_password_reset('customer@example.com')

    assert mailoutbox == []


# =================== Step 6 ===================

# ---------- user_from_reset_link(uid, token): the user, or None ----------
# None (not an exception) for every kind of bad link: the endpoint answers them all the same way.

def test_user_from_reset_link_returns_the_user(customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)

    assert user_from_reset_link(uid, token) == customer_user


@pytest.mark.parametrize('uid', [
    '',                                                  # empty
    'not-base64!',                                       # garbage
    urlsafe_base64_encode(b'abc'),                       # valid base64, but not a number
    urlsafe_base64_encode(force_bytes(999999)),          # a number, but no such user
])
def test_user_from_reset_link_rejects_a_broken_uid(uid, customer_user, make_reset_link):
    _, token = make_reset_link(customer_user)

    assert user_from_reset_link(uid, token) is None


@pytest.mark.parametrize('token', ['', 'garbage', 'abc-def'])
def test_user_from_reset_link_rejects_a_broken_token(token, customer_user, make_reset_link):
    uid, _ = make_reset_link(customer_user)

    assert user_from_reset_link(uid, token) is None


# A real token, but made for someone else: the hash includes the user's pk.
def test_user_from_reset_link_rejects_another_users_token(customer_user, admin_role_user, make_reset_link):
    uid, _ = make_reset_link(customer_user)
    _, admins_token = make_reset_link(admin_role_user)

    assert user_from_reset_link(uid, admins_token) is None


def test_a_link_is_still_valid_after_14_minutes(customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user, minutes_ago=14)

    assert user_from_reset_link(uid, token) == customer_user


def test_a_link_expires_after_15_minutes(customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user, minutes_ago=16)

    assert user_from_reset_link(uid, token) is None


# Same rule as step 5: blocked users get no email, and an older link stops working too.
def test_user_from_reset_link_rejects_a_blocked_user(customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)
    customer_user.is_active = False
    customer_user.save()

    assert user_from_reset_link(uid, token) is None


# ---------- reset_password(user, new_password) ----------

def test_reset_password_sets_the_new_password(customer_user):
    reset_password(customer_user, 'N3w-strong-pass')

    customer_user.refresh_from_db()                      # prove it was saved
    assert customer_user.check_password('N3w-strong-pass')
    assert not customer_user.check_password('pass12345')


# One use only: the token hashes the password hash, which has just changed.
def test_a_link_stops_working_once_the_password_is_reset(customer_user, make_reset_link):
    uid, token = make_reset_link(customer_user)

    reset_password(customer_user, 'N3w-strong-pass')

    assert user_from_reset_link(uid, token) is None

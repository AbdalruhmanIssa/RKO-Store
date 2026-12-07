'''Phase 3, step 5: accounts/services.py -> request_password_reset(email).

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
from django.utils.http import urlsafe_base64_decode

from accounts.services import request_password_reset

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

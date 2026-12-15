'''Fixtures shared by the accounts tests only (the root conftest.py has the project-wide ones).'''
from datetime import datetime, timedelta

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from accounts.models import User


# A factory, like make_image: returns a function that builds the (uid, token) pair
# a reset email would contain, without going through the forgot endpoint.
#
# minutes_ago makes an "old" link. The token stores the time it was made, and
# check_token compares that with now. So we pretend "now" was earlier while the
# token is made: Django's tests do the same (its _now() says "Used for mocking in tests").
# monkeypatch.context() undoes the patch at the end of the with block.
@pytest.fixture
def make_reset_link(monkeypatch):
    def _make_reset_link(user, minutes_ago=0):
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        made_at = datetime.now() - timedelta(minutes=minutes_ago)
        with monkeypatch.context() as patch:
            patch.setattr(default_token_generator, '_now', lambda: made_at)
            token = default_token_generator.make_token(user)
        return uid, token

    return _make_reset_link


# Phase 7: the top role. Created with the ORM, not through an endpoint: no endpoint can make one.
@pytest.fixture
def superadmin_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username='boss', email='boss@example.com', password='pass12345', role=User.Role.SUPERADMIN
    )


# Its own APIClient, so a test can use it next to admin_api_client / customer_client
# (those two share the root api_client object).
@pytest.fixture
def superadmin_client(superadmin_user):
    client = APIClient()
    client.force_authenticate(user=superadmin_user)
    return client

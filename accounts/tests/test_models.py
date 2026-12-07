import pytest
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError

from accounts.models import User

PASSWORD = 'Str0ng-pass!'


@pytest.fixture
def ali(db):
    return User.objects.create_user(username='ali', email='ali@example.com', password=PASSWORD)


@pytest.mark.django_db
def test_new_user_role_defaults_to_customer():
    user = User.objects.create_user(username='testuser', email='testuser@example.com', password='testpassword')
    assert user.role == User.Role.CUSTOMER


# ---------- Phase 3, step 1: email is the login field ----------

# authenticate() = SignInManager.CheckPasswordSignInAsync: it returns the user, or None.
# ModelBackend reads the credential from the keyword named after USERNAME_FIELD.
def test_user_can_authenticate_with_email(ali):
    assert authenticate(email='ali@example.com', password=PASSWORD) == ali


def test_user_cannot_authenticate_with_username_anymore(ali):
    assert authenticate(username='ali', password=PASSWORD) is None


def test_wrong_password_does_not_authenticate(ali):
    assert authenticate(email='ali@example.com', password='wrong-pass') is None


# The "blocked" decision: is_active=False. Django's ModelBackend already refuses
# inactive users, so this is green before your change. It pins the behaviour we rely on.
def test_inactive_user_cannot_authenticate(ali):
    ali.is_active = False
    ali.save()
    assert authenticate(email='ali@example.com', password=PASSWORD) is None


def test_two_users_cannot_share_an_email(ali):
    with pytest.raises(IntegrityError):
        User.objects.create_user(username='ali2', email='ali@example.com', password=PASSWORD)


# full_clean() runs the model's field validation (blank, max_length, choices),
# the same checks a ModelForm or the admin runs. .save() alone never does.
@pytest.mark.django_db
def test_email_is_required():
    user = User(username='noemail', email='')
    user.set_password(PASSWORD)
    with pytest.raises(ValidationError) as error:
        user.full_clean()
    assert 'email' in error.value.message_dict


# createsuperuser builds its prompts from USERNAME_FIELD + REQUIRED_FIELDS.
# --noinput reads the password from this environment variable.
@pytest.mark.django_db
def test_createsuperuser_takes_email_and_username(monkeypatch):
    monkeypatch.setenv('DJANGO_SUPERUSER_PASSWORD', PASSWORD)
    call_command('createsuperuser', interactive=False, email='boss@example.com', username='boss', verbosity=0)
    boss = User.objects.get(email='boss@example.com')
    assert boss.username == 'boss'
    assert boss.is_superuser

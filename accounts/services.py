from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from accounts.models import User


def register_user(data):
    return User.objects.create_user(**{**data, 'email': data['email'].lower(), 'role': User.Role.CUSTOMER})


def request_password_reset(email):
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return                                   # no error: the view answers the same either way
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f'{settings.FRONTEND_URL}/reset-password/{uid}/{token}/'
    message = (
        'Open this link to choose a new password (valid for 15 minutes):\n'
        f'{link}\n\n'
        "If you didn't ask for this, you can ignore this email.\n"
    )
    send_mail('Reset your RKO Store password', message, None, [user.email])


def user_from_reset_link(uid, token):
    try:
        pk = urlsafe_base64_decode(uid).decode()
        user = User.objects.get(pk=pk, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None
    if not default_token_generator.check_token(user, token):
        return None
    return user


def reset_password(user, new_password):
    user.set_password(new_password)
    user.save(update_fields=['password'])


# ---------- Phase 7: user management (= AY Shop's UserService / UserRepository) ----------
# Who may call these is decided before they run, by the view's permissions
# (IsAdminRole, IsSuperAdmin, CanManageUser -> User.outranks). The services only write.
#
# Blocking = is_active=False, Django's own "may log in" flag (AY Shop used LockoutEnd).
# Nothing else is needed: login (ModelBackend), refresh and every request (simplejwt's
# JWTAuthentication) all refuse an inactive user, so tokens already given out stop at once.
# update_fields: write only this column, so a stale copy of the user can't undo another change.

def block_user(user):
    user.is_active = False
    user.save(update_fields=['is_active'])
    return user


def unblock_user(user):
    user.is_active = True
    user.save(update_fields=['is_active'])
    return user


# PATCH /api/admin/users/<id>/role/. The role is read from the database on each request
# (JWTAuthentication loads the user), so a demoted admin loses the admin endpoints at once.
def change_role(user, role):
    user.role = role
    user.save(update_fields=['role'])
    return user

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from accounts.models import User


def register_user(data):
   return User.objects.create_user(**{**data, 'email': data['email'].lower(), 'role' : User.Role.CUSTOMER})

def request_password_reset(email):
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return                                   # no error: the view answers the same either way
    mid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f'{settings.FRONTEND_URL}/reset-password/{mid}/{token}/'
    send_mail('Your rest pass code', f'Click to sign in:\n{link}\n', None, [user.email])
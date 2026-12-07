from accounts.models import User


def register_user(data):
   return User.objects.create_user(**{**data, 'email': data['email'].lower(), 'role' : User.Role.CUSTOMER})
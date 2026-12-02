import pytest
from rest_framework.test import APIClient

from accounts.models import User

@pytest.fixture
def api_client():
    return APIClient()
@pytest.fixture
def customer_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="customer", password="pass12345", role=User.Role.CUSTOMER
    )
@pytest.fixture
def admin_role_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="admin", password="pass12345", role=User.Role.ADMIN
    )


# An APIClient already logged in as the admin user.
# Not named "admin_client": pytest-django has its own fixture with that name.
@pytest.fixture
def admin_api_client(api_client, admin_role_user):
    api_client.force_authenticate(user=admin_role_user)
    return api_client
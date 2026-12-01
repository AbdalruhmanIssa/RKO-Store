import pytest

from accounts.models import User

@pytest.mark.django_db
def test_new_user_role_defaults_to_customer():
    user = User.objects.create_user(username='testuser', email='testuser@example.com', password='testpassword')
    assert user.role == User.Role.CUSTOMER
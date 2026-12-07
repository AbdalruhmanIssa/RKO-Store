import io
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
import pytest
from rest_framework.test import APIClient

from accounts.models import User

# Every test saves uploaded files into a fresh temp folder, never into the real media/.
# autouse=True: applied to all tests without being listed as a parameter.
@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def customer_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="customer", email="customer@example.com", password="pass12345", role=User.Role.CUSTOMER
    )


@pytest.fixture
def admin_role_user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="admin", email="admin@example.com", password="pass12345", role=User.Role.ADMIN
    )


# An APIClient already logged in as the admin user.
# Not named "admin_client": pytest-django has its own fixture with that name.
@pytest.fixture
def admin_api_client(api_client, admin_role_user):
    api_client.force_authenticate(user=admin_role_user)
    return api_client


# A factory: returns a function that builds a fresh, real 1x1 PNG upload on each call.
# Real bytes are needed because the serializer's ImageField checks the file with Pillow.
@pytest.fixture
def make_image():#filestrem
    buffer = io.BytesIO()                                   # in-memory file (= MemoryStream)
    Image.new('RGB', (1, 1)).save(buffer, format='PNG')     # save() returns None, so nothing can be chained after it
    image_bytes = buffer.getvalue()                         # immutable, safe to reuse for every file

    def _make_image(name='logo.png'):
        return SimpleUploadedFile(name, image_bytes, content_type='image/png')

    return _make_image
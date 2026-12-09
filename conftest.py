import io
from decimal import Decimal
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
import pytest
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Category, Product
from orders.models import Order, OrderItem

# Every test saves uploaded files into a fresh temp folder, never into the real media/
# and never into Garage (even when .env switches settings.STORAGES to S3).
# autouse=True: applied to all tests without being listed as a parameter.
# Only the tests marked `garage` put the real STORAGES back (common/tests/test_object_storage.py).
@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }


# Tests never talk to Redis or a worker: .delay() runs the task right away, in the test's own
# process (eager mode), and an error inside the task is raised in the test instead of being
# logged by a worker. Set on the app itself: Celery reads the CELERY_ settings only once.
# Real Celery behaviour (the queue, retries with countdowns) is checked by hand with a worker.
@pytest.fixture(autouse=True)
def celery_eager():
    from config import celery_app

    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True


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


# An APIClient logged in as the customer user (moved here from accounts/tests/test_me_api.py:
# the cart and orders tests need it too). Don't use it together with admin_api_client in
# one test: both log in the same api_client object.
@pytest.fixture
def customer_client(api_client, customer_user):
    api_client.force_authenticate(user=customer_user)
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

# Moved here from catalog/tests/conftest.py in Phase 4: the cart tests need products too.
# A conftest.py inside an app's tests/ folder is only seen by the tests in that folder;
# this root one is shared by every app.
@pytest.fixture
def category(db):
    return Category.objects.create(name='Phones')


# Factory fixture (same idea as make_image): returns a function, so one test can
# create several products and change only the fields it cares about.
#   make_product()                          -> a valid product with defaults
#   make_product(price=Decimal('0'))        -> same, but price overridden
# **overrides collects keyword arguments into a dict (like C# optional named args).
@pytest.fixture
def make_product(category, make_image):
    def _make_product(**overrides):
        fields = {
            'name': 'iPhone',
            'price': Decimal('999.99'),
            'quantity': 10,
            'category': category,
            'main_image': make_image('iphone.png'),
        }
        fields.update(overrides)
        return Product.objects.create(**fields)

    return _make_product


# Moved here from orders/tests/conftest.py in Phase 5: the reports tests need orders too.
# Factory fixture (same idea as make_product): builds an order straight in the DB, with no
# checkout, for tests that need an order to already exist (models, lists, status changes).
#   make_order()                                   -> customer_user's order, 1 line of a new product
#   make_order(user=other, status='shipped')       -> any Order field can be overridden
#   make_order(lines=[(product, 2), (other, 1)])   -> (product, count) pairs; price = final_price
@pytest.fixture
def make_order(customer_user, make_product):
    def _make_order(lines=None, **overrides):
        if lines is None:
            lines = [(make_product(), 1)]
        fields = {
            'user': customer_user,
            'total': sum((product.final_price * count for product, count in lines), Decimal('0.00')),
            'city': 'Amman',
            'street': 'Rainbow St 5',
        }
        fields.update(overrides)
        order = Order.objects.create(**fields)
        for product, count in lines:
            OrderItem.objects.create(order=order, product=product, product_name=product.name,
                                     price=product.final_price, count=count)
        return order

    return _make_order

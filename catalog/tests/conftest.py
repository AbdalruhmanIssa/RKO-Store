from decimal import Decimal

import pytest

from catalog.models import Category, Product


# A conftest.py inside catalog/tests/ is only seen by the tests in this folder.
# Root conftest.py = shared by every app (api_client, make_image...);
# this one = catalog-only fixtures (categories, products).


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

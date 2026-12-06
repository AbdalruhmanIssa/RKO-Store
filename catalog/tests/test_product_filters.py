'''Customer product list: search, filter, ordering (step 5).
Query params are like [FromQuery] in ASP.NET: GET /api/products/?search=phone&category=3&ordering=-price
Edge cases first; the 3 concept tests that drive the code are at the bottom.'''
from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Brand, Category, Product


def names(response):
    # Small helper so every assert reads like the list a customer sees
    return [p['name'] for p in response.data['results']]


# ---------- Search (?search=) ----------

@pytest.mark.django_db
def test_search_is_case_insensitive(api_client, make_product):
    make_product(name='iPhone 15')
    make_product(name='Galaxy S24')
    response = api_client.get(reverse('product-list'), {'search': 'IPHONE'})
    assert names(response) == ['iPhone 15']


@pytest.mark.django_db
def test_search_with_no_match_returns_empty_list(api_client, make_product):
    make_product(name='iPhone 15')
    response = api_client.get(reverse('product-list'), {'search': 'laptop'})
    assert response.status_code == 200
    assert response.data['results'] == []


@pytest.mark.django_db
def test_search_never_finds_hidden_products(api_client, make_product):
    # Filters narrow the view's queryset (visible()), they never widen it
    make_product(name='iPhone 15', status=Product.Status.INACTIVE)
    response = api_client.get(reverse('product-list'), {'search': 'iphone'})
    assert response.data['results'] == []


# ---------- Filter (?category= / ?brand=) ----------

@pytest.mark.django_db
def test_filter_by_category(api_client, make_product, category):
    tablets = Category.objects.create(name='Tablets')
    make_product(name='iPhone')               # in the default 'Phones' category
    make_product(name='iPad', category=tablets)
    response = api_client.get(reverse('product-list'), {'category': tablets.id})
    assert names(response) == ['iPad']


@pytest.mark.django_db
def test_filter_by_brand(api_client, make_product):
    apple = Brand.objects.create(name='Apple')
    samsung = Brand.objects.create(name='Samsung')
    make_product(name='iPhone', brand=apple)
    make_product(name='Galaxy', brand=samsung)
    response = api_client.get(reverse('product-list'), {'brand': samsung.id})
    assert names(response) == ['Galaxy']


@pytest.mark.django_db
def test_filter_by_unknown_category_returns_400(api_client, make_product):
    # django-filter validates params like a serializer: an id that doesn't exist is a 400, not []
    make_product()
    response = api_client.get(reverse('product-list'), {'category': 999999})
    assert response.status_code == 400
    assert 'category' in response.data


# ---------- Ordering (?ordering=) ----------

@pytest.mark.django_db
def test_default_order_is_by_name(api_client, make_product):
    make_product(name='B')
    make_product(name='A')
    response = api_client.get(reverse('product-list'))
    assert names(response) == ['A', 'B']


@pytest.mark.django_db
def test_ordering_by_field_not_in_whitelist_is_ignored(api_client, make_product):
    # ordering_fields is a whitelist: ?ordering=quantity is silently ignored -> default name order
    make_product(name='A', quantity=50)
    make_product(name='B', quantity=1)
    response = api_client.get(reverse('product-list'), {'ordering': 'quantity'})
    assert names(response) == ['A', 'B']


# ---------- Combined ----------

@pytest.mark.django_db
def test_search_filter_and_ordering_combine(api_client, make_product, category):
    tablets = Category.objects.create(name='Tablets')
    make_product(name='Phone Cheap', price=Decimal('100.00'))
    make_product(name='Phone Pricey', price=Decimal('900.00'))
    make_product(name='Phone Mid', price=Decimal('500.00'))
    make_product(name='Phone Tablet', price=Decimal('300.00'), category=tablets)
    response = api_client.get(reverse('product-list'),
                              {'search': 'phone', 'category': category.id, 'max_price': '600', 'ordering': '-price'})
    assert names(response) == ['Phone Mid', 'Phone Cheap']


@pytest.mark.django_db
def test_filtered_list_query_count_is_fixed(api_client, make_product, make_image, category, django_assert_num_queries):
    for i in range(3):
        product = make_product(name=f'Phone {i}')
        product.images.create(image=make_image('front.png'))
    # 1 COUNT(*) for pagination, 1 products (+ JOINs, + the WHEREs from the filters), 1 images.
    # Validating ?category= costs 1 more: django-filter checks the id exists.
    with django_assert_num_queries(4):
        api_client.get(reverse('product-list'), {'search': 'phone', 'category': category.id, 'ordering': 'price'})


# ---------- Concept tests (step 5): these drive your code ----------

@pytest.mark.django_db
def test_search_by_name(api_client, make_product):
    # Drives: SearchFilter + search_fields = ['name']  (partial match: 'phone' is inside 'iPhone 15')
    make_product(name='iPhone 15')
    make_product(name='Galaxy')
    response = api_client.get(reverse('product-list'), {'search': 'phone'})
    assert names(response) == ['iPhone 15']


@pytest.mark.django_db
def test_filter_by_price_range(api_client, make_product):
    # Drives: ProductFilter.min_price (gte) and max_price (lte). C at exactly 900 is IN: bounds are inclusive
    make_product(name='A', price=Decimal('100'))
    make_product(name='B', price=Decimal('500'))
    make_product(name='C', price=Decimal('900'))
    make_product(name='D', price=Decimal('1000'))  # above max: proves max_price really filters
    response = api_client.get(reverse('product-list'), {'min_price': '200', 'max_price': '900'})
    assert names(response) == ['B', 'C']


@pytest.mark.django_db
def test_ordering_by_price_descending(api_client, make_product):
    # Drives: OrderingFilter + 'price' in ordering_fields. The '-' means descending
    make_product(name='A', price=Decimal('100'))
    make_product(name='B', price=Decimal('500'))
    make_product(name='C', price=Decimal('900'))
    response = api_client.get(reverse('product-list'), {'ordering': '-price'})
    assert names(response) == ['C', 'B', 'A']

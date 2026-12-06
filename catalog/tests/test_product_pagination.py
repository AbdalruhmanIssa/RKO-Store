'''Pagination on the product lists (customer + admin).
Response shape: {"count": 21, "next": "...?page=2", "previous": null, "results": [...]}
C#: like returning a PagedResult<T> { TotalCount, Items } from .Skip((page-1)*size).Take(size).'''
from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Product


@pytest.fixture
def many_products(category):
    # bulk_create = one INSERT for all rows (EF: AddRange + SaveChanges), fast enough for 100+ rows.
    # main_image is just a stored path here: listing only builds its URL, no real file needed.
    def _many_products(count):
        Product.objects.bulk_create([
            Product(name=f'Product {i:03}', price=Decimal('10.00'), category=category,
                    main_image='products/x.png')
            for i in range(count)   # names 'Product 000', 'Product 001'... sort in creation order
        ])
    return _many_products


# ---------- Concept tests: these drive your code ----------

@pytest.mark.django_db
def test_product_list_is_paginated(api_client, many_products):
    # Drives: pagination_class on ProductViewSet -> the envelope with count / next / previous / results
    many_products(3)
    response = api_client.get(reverse('product-list'))
    assert set(response.data.keys()) == {'count', 'next', 'previous', 'results'}
    assert response.data['count'] == 3
    assert response.data['next'] is None       # everything fits on page 1
    assert response.data['previous'] is None


@pytest.mark.django_db
def test_default_page_size_is_20(api_client, many_products):
    # Drives: page_size = 20
    many_products(21)
    response = api_client.get(reverse('product-list'))
    assert response.data['count'] == 21        # count = ALL matching rows, not just this page
    assert len(response.data['results']) == 20
    assert response.data['next'] == 'http://testserver/api/products/?page=2'


@pytest.mark.django_db
def test_client_can_choose_page_size_up_to_100(api_client, many_products):
    # Drives: page_size_query_param = 'page_size' and max_page_size = 100
    many_products(101)
    small = api_client.get(reverse('product-list'), {'page_size': 5})
    huge = api_client.get(reverse('product-list'), {'page_size': 1000})
    assert len(small.data['results']) == 5
    assert len(huge.data['results']) == 100    # capped: a client can't ask for the whole table


# ---------- Edge cases ----------

@pytest.mark.django_db
def test_second_page_has_the_rest(api_client, many_products):
    many_products(21)
    response = api_client.get(reverse('product-list'), {'page': 2})
    assert [p['name'] for p in response.data['results']] == ['Product 020']
    assert response.data['next'] is None
    assert response.data['previous'] is not None


@pytest.mark.django_db
def test_page_and_page_size_combine(api_client, many_products):
    # ?page=3&page_size=5 -> rows 11-15 (OFFSET 10 LIMIT 5)
    many_products(21)
    response = api_client.get(reverse('product-list'), {'page': 3, 'page_size': 5})
    assert [p['name'] for p in response.data['results']] == [
        'Product 010', 'Product 011', 'Product 012', 'Product 013', 'Product 014']
    # the links keep page_size, so the client stays on 5-per-page while paging
    assert 'page=4' in response.data['next'] and 'page_size=5' in response.data['next']
    assert 'page=2' in response.data['previous'] and 'page_size=5' in response.data['previous']


@pytest.mark.django_db
def test_page_out_of_range_returns_404(api_client, many_products):
    many_products(3)
    response = api_client.get(reverse('product-list'), {'page': 99})
    assert response.status_code == 404


@pytest.mark.django_db
def test_pagination_keeps_filters_in_next_link(api_client, many_products):
    # next keeps the other query params, so page 2 is page 2 OF THE SAME search
    many_products(21)
    response = api_client.get(reverse('product-list'), {'search': 'product', 'ordering': '-name'})
    assert response.data['results'][0]['name'] == 'Product 020'
    assert 'search=product' in response.data['next']
    assert 'ordering=-name' in response.data['next']


@pytest.mark.django_db
def test_count_respects_filters(api_client, many_products, make_product):
    many_products(5)
    make_product(name='iPhone')
    response = api_client.get(reverse('product-list'), {'search': 'iphone'})
    assert response.data['count'] == 1


@pytest.mark.django_db
def test_admin_product_list_is_paginated(admin_api_client, many_products):
    many_products(21)
    response = admin_api_client.get(reverse('admin-product-list'))
    assert response.data['count'] == 21
    assert len(response.data['results']) == 20


@pytest.mark.django_db
def test_category_list_is_not_paginated(api_client, category):
    # Short lists used for dropdowns stay plain lists: pagination is per view, not global
    response = api_client.get(reverse('category-list'))
    assert isinstance(response.data, list)

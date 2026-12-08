'''Phase 4, step 3: POST /api/cart/ (url name 'cart-list') with {"product": <id>, "count": <n>}

count is optional (default 1). Customers only (anonymous 401, admin 403).
201 with the line after adding: {"id", "product", "product_name", "count", "unit_price", "line_total"}
400 under "product": missing, unknown, or hidden (inactive product / category / brand)
400 under "count": less than 1, not a number, or more than the stock (code 'out_of_stock')'''
from decimal import Decimal

import pytest
from django.urls import reverse

from cart.models import CartItem
from catalog.models import Brand, Category, Product


@pytest.fixture
def cart_url():
    return reverse('cart-list')


@pytest.fixture
def product(make_product):
    return make_product(quantity=10)


# ---------- who may call it ----------

def test_anonymous_gets_401(api_client, cart_url):
    response = api_client.post(cart_url, {'product': 1})

    assert response.status_code == 401


@pytest.mark.django_db
def test_admin_gets_403(admin_api_client, product, cart_url):
    response = admin_api_client.post(cart_url, {'product': product.id})

    assert response.status_code == 403
    assert not CartItem.objects.exists()


# ---------- adding ----------

@pytest.mark.django_db
def test_add_returns_201_with_the_line(customer_client, customer_user, make_product, cart_url):
    product = make_product(price=Decimal('200.00'), discount=Decimal('10'))

    response = customer_client.post(cart_url, {'product': product.id})

    assert response.status_code == 201
    item = CartItem.objects.get()
    assert item.user == customer_user
    assert response.data == {
        'id': item.id,
        'product': product.id,
        'product_name': 'iPhone',
        'count': 1,
        'unit_price': '180.00',
        'line_total': '180.00',
    }


@pytest.mark.django_db
def test_adding_the_same_product_twice_gives_count_2(customer_client, product, cart_url):
    customer_client.post(cart_url, {'product': product.id})
    response = customer_client.post(cart_url, {'product': product.id})

    assert response.status_code == 201
    assert response.data['count'] == 2
    assert CartItem.objects.count() == 1


@pytest.mark.django_db
def test_count_in_the_body_is_added(customer_client, product, cart_url):
    customer_client.post(cart_url, {'product': product.id, 'count': 3})
    response = customer_client.post(cart_url, {'product': product.id, 'count': 4})

    assert response.data['count'] == 7
    assert response.data['line_total'] == '6999.93'


@pytest.mark.django_db
def test_added_line_shows_up_in_get(customer_client, product, cart_url):
    customer_client.post(cart_url, {'product': product.id, 'count': 2})

    response = customer_client.get(cart_url)

    assert [line['count'] for line in response.data['items']] == [2]
    assert response.data['total'] == '1999.98'


# ---------- stock ----------

@pytest.mark.django_db
def test_over_the_stock_is_400_and_nothing_changes(customer_client, product, cart_url):
    customer_client.post(cart_url, {'product': product.id, 'count': 8})

    response = customer_client.post(cart_url, {'product': product.id, 'count': 3})

    assert response.status_code == 400
    assert response.data['count'][0].code == 'out_of_stock'
    assert CartItem.objects.get().count == 8


@pytest.mark.django_db
def test_sold_out_product_is_400(customer_client, make_product, cart_url):
    sold_out = make_product(quantity=0)

    response = customer_client.post(cart_url, {'product': sold_out.id})

    assert response.status_code == 400
    assert response.data['count'][0].code == 'out_of_stock'
    assert not CartItem.objects.exists()


# ---------- bad count ----------

@pytest.mark.django_db
@pytest.mark.parametrize('count', [0, -1, 'abc'])
def test_bad_count_is_400(customer_client, product, cart_url, count):
    response = customer_client.post(cart_url, {'product': product.id, 'count': count})

    assert response.status_code == 400
    assert 'count' in response.data
    assert not CartItem.objects.exists()


# ---------- bad product ----------

@pytest.mark.django_db
def test_missing_product_is_400(customer_client, cart_url):
    response = customer_client.post(cart_url, {'count': 1})

    assert response.status_code == 400
    assert response.data['product'][0].code == 'required'


@pytest.mark.django_db
def test_unknown_product_is_400(customer_client, cart_url):
    response = customer_client.post(cart_url, {'product': 999999})

    assert response.status_code == 400
    assert response.data['product'][0].code == 'does_not_exist'


@pytest.mark.django_db
def test_hidden_products_get_the_same_400_as_an_unknown_one(customer_client, make_product, make_image, cart_url):
    off_category = Category.objects.create(name='Old stuff', status=Category.Status.INACTIVE)
    off_brand = Brand.objects.create(name='Gone', main_image=make_image('gone.png'), status=Brand.Status.INACTIVE)
    hidden = [
        make_product(name='Inactive product', status=Product.Status.INACTIVE),
        make_product(name='Inactive category', category=off_category),
        make_product(name='Inactive brand', brand=off_brand),
    ]

    for product in hidden:
        response = customer_client.post(cart_url, {'product': product.id})
        assert response.status_code == 400, product.name
        assert response.data['product'][0].code == 'does_not_exist', product.name

    assert not CartItem.objects.exists()

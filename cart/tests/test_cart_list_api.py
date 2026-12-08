'''Phase 4, step 2: GET /api/cart/ (url name 'cart-list').

Customers only (anonymous 401, admin 403). Returns the caller's own lines and the total:
    {"items": [{"id", "product", "product_name", "count", "unit_price", "line_total"}], "total": "0.00"}
unit_price = the product's final_price (discount applied). Lines of hidden products
(inactive product, category or brand) are left out of items AND total, but stay in the DB.'''
from decimal import Decimal

import pytest
from django.urls import reverse

from cart.models import CartItem
from catalog.models import Brand, Category, Product

ITEM_KEYS = {'id', 'product', 'product_name', 'count', 'unit_price', 'line_total'}


@pytest.fixture
def cart_url():
    return reverse('cart-list')


# ---------- who may call it ----------

def test_anonymous_gets_401(api_client, cart_url):
    response = api_client.get(cart_url)

    assert response.status_code == 401


def test_admin_gets_403(admin_api_client, cart_url):
    response = admin_api_client.get(cart_url)

    assert response.status_code == 403


# ---------- the response shape ----------

@pytest.mark.django_db
def test_empty_cart(customer_client, cart_url):
    response = customer_client.get(cart_url)

    assert response.status_code == 200
    assert response.data == {'items': [], 'total': '0.00'}


@pytest.mark.django_db
def test_one_line_with_all_its_fields(customer_client, customer_user, make_product, cart_url):
    product = make_product(price=Decimal('999.99'))
    item = CartItem.objects.create(user=customer_user, product=product, count=2)

    response = customer_client.get(cart_url)

    assert response.data['items'] == [{
        'id': item.id,
        'product': product.id,
        'product_name': 'iPhone',
        'count': 2,
        'unit_price': '999.99',
        'line_total': '1999.98',
    }]
    assert response.data['total'] == '1999.98'


@pytest.mark.django_db
def test_unit_price_is_the_discounted_final_price(customer_client, customer_user, make_product, cart_url):
    product = make_product(price=Decimal('200.00'), discount=Decimal('10'))
    CartItem.objects.create(user=customer_user, product=product, count=3)

    item = customer_client.get(cart_url).data['items'][0]

    assert item['unit_price'] == '180.00'
    assert item['line_total'] == '540.00'


@pytest.mark.django_db
def test_total_adds_up_every_line(customer_client, customer_user, make_product, cart_url):
    CartItem.objects.create(user=customer_user, product=make_product(name='A', price=Decimal('10.00')), count=2)
    CartItem.objects.create(user=customer_user, product=make_product(name='B', price=Decimal('5.50')), count=1)

    response = customer_client.get(cart_url)

    assert response.data['total'] == '25.50'


@pytest.mark.django_db
def test_lines_are_listed_oldest_first(customer_client, customer_user, make_product, cart_url):
    CartItem.objects.create(user=customer_user, product=make_product(name='Zeta'))
    CartItem.objects.create(user=customer_user, product=make_product(name='Alpha'))

    names = [line['product_name'] for line in customer_client.get(cart_url).data['items']]

    assert names == ['Zeta', 'Alpha']


# ---------- per-user: the PLAN.md test ----------

@pytest.mark.django_db
def test_two_users_never_see_each_others_carts(api_client, customer_user, django_user_model, make_product,
                                               cart_url):
    other = django_user_model.objects.create_user(username='other', email='other@example.com',
                                                  password='pass12345')
    CartItem.objects.create(user=customer_user, product=make_product(name='Mine'))
    CartItem.objects.create(user=other, product=make_product(name='Theirs'), count=5)

    api_client.force_authenticate(user=customer_user)
    mine = api_client.get(cart_url).data
    api_client.force_authenticate(user=other)
    theirs = api_client.get(cart_url).data

    assert [line['product_name'] for line in mine['items']] == ['Mine']
    assert [line['product_name'] for line in theirs['items']] == ['Theirs']
    assert mine['total'] == '999.99'
    assert theirs['total'] == '4999.95'


# ---------- hidden products ----------

@pytest.mark.django_db
def test_lines_of_hidden_products_are_left_out_of_items_and_total(customer_client, customer_user, make_product,
                                                                    make_image, cart_url):
    off_category = Category.objects.create(name='Old stuff', status=Category.Status.INACTIVE)
    off_brand = Brand.objects.create(name='Gone', main_image=make_image('gone.png'),
                                     status=Brand.Status.INACTIVE)
    on_brand = Brand.objects.create(name='Acme', main_image=make_image('acme.png'))
    for product in [
        make_product(name='Inactive product', status=Product.Status.INACTIVE),
        make_product(name='Inactive category', category=off_category),
        make_product(name='Inactive brand', brand=off_brand),
        make_product(name='Shown, active brand', brand=on_brand, price=Decimal('10.00')),
        make_product(name='Shown, no brand', price=Decimal('1.00')),
    ]:
        CartItem.objects.create(user=customer_user, product=product)

    response = customer_client.get(cart_url)

    assert [line['product_name'] for line in response.data['items']] == ['Shown, active brand', 'Shown, no brand']
    assert response.data['total'] == '11.00'
    # hidden, not deleted: they come back if the admin re-activates the product
    assert CartItem.objects.filter(user=customer_user).count() == 5


# ---------- performance ----------

@pytest.mark.django_db
def test_list_takes_two_queries_whatever_the_number_of_lines(customer_client, customer_user, make_product,
                                                             django_assert_num_queries, cart_url):
    for name in ['A', 'B', 'C']:
        CartItem.objects.create(user=customer_user, product=make_product(name=name))

    # 1 = the lines (product joined in), 1 = the SUM. Without select_related: +1 per line (N+1)
    with django_assert_num_queries(2):
        response = customer_client.get(cart_url)

    assert set(response.data['items'][0]) == ITEM_KEYS

'''Phase 5: the customer's order endpoints (IsCustomer: anonymous 401, admin 403).

POST /api/orders/              checkout (no body) -> 201 with the order
GET  /api/orders/              my orders, newest first, paginated, items nested
GET  /api/orders/<id>/         one of mine; another user's -> 404
POST /api/orders/<id>/cancel/  Pending only'''
from decimal import Decimal

import pytest
from django.urls import reverse

from cart.models import CartItem
from catalog.models import Product
from orders.models import Order

LIST_URL = '/api/orders/'


def detail_url(order):
    return reverse('order-detail', args=[order.pk])


def cancel_url(order):
    return reverse('order-cancel', args=[order.pk])


def test_url_names():
    assert reverse('order-list') == LIST_URL
    assert reverse('order-detail', args=[5]) == '/api/orders/5/'
    assert reverse('order-cancel', args=[5]) == '/api/orders/5/cancel/'


# ---------- who ----------

@pytest.mark.django_db
@pytest.mark.parametrize('method, url', [
    ('get', LIST_URL), ('post', LIST_URL), ('get', '/api/orders/1/'), ('post', '/api/orders/1/cancel/'),
])
def test_anonymous_gets_401(api_client, method, url):
    assert getattr(api_client, method)(url).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize('method, url', [
    ('get', LIST_URL), ('post', LIST_URL), ('get', '/api/orders/1/'), ('post', '/api/orders/1/cancel/'),
])
def test_admin_gets_403(admin_api_client, method, url):
    assert getattr(admin_api_client, method)(url).status_code == 403


# ---------- checkout ----------

@pytest.mark.django_db
def test_checkout_returns_201_with_the_order(customer_client, shopper, make_product, mailoutbox,
                                             django_capture_on_commit_callbacks):
    product = make_product(name='iPhone', price=Decimal('999.99'), quantity=5)
    CartItem.objects.create(user=shopper, product=product, count=2)

    # execute=True: run the on_commit callbacks (the email task) as a real COMMIT would
    with django_capture_on_commit_callbacks(execute=True):
        response = customer_client.post(LIST_URL)

    assert response.status_code == 201
    body = response.json()
    assert body['status'] == 'pending'
    assert body['payment_method'] == 'cash'
    assert body['total'] == '1999.98'
    assert (body['city'], body['street']) == ('Amman', 'Rainbow St 5')
    assert body['items'] == [{'product': product.pk, 'product_name': 'iPhone', 'price': '999.99',
                              'count': 2, 'line_total': '1999.98'}]
    assert Order.objects.get().pk == body['id']
    assert not CartItem.objects.exists()
    assert len(mailoutbox) == 1


@pytest.mark.django_db
def test_checkout_with_an_empty_cart_is_400(customer_client, shopper):
    response = customer_client.post(LIST_URL)

    assert response.status_code == 400
    assert response.data['cart'][0].code == 'empty_cart'


@pytest.mark.django_db
def test_checkout_over_the_stock_is_400_and_saves_nothing(customer_client, shopper, make_product):
    product = make_product(quantity=1)
    CartItem.objects.create(user=shopper, product=product, count=2)

    response = customer_client.post(LIST_URL)

    assert response.status_code == 400
    assert response.data['cart'][0].code == 'out_of_stock'
    assert not Order.objects.exists()
    product.refresh_from_db()
    assert product.quantity == 1


@pytest.mark.django_db
def test_checkout_without_an_address_is_400(customer_client, customer_user, make_product):
    CartItem.objects.create(user=customer_user, product=make_product())

    response = customer_client.post(LIST_URL)

    assert response.status_code == 400
    assert response.data['address'][0].code == 'address_required'


# ---------- list and detail ----------

@pytest.mark.django_db
def test_list_shows_only_my_orders_newest_first(customer_client, make_order, other_user):
    first = make_order()
    second = make_order()
    make_order(user=other_user)

    response = customer_client.get(LIST_URL)

    assert response.status_code == 200
    assert response.data['count'] == 2
    assert [o['id'] for o in response.data['results']] == [second.pk, first.pk]
    assert len(response.data['results'][0]['items']) == 1


@pytest.mark.django_db
def test_list_is_3_queries_however_many_orders(customer_client, make_order, make_product,
                                                django_assert_num_queries):
    for n in range(3):
        make_order(lines=[(make_product(name=f'P{n}a'), 1), (make_product(name=f'P{n}b'), 2)])

    # COUNT for the paginator + the orders + ONE query for all their items (prefetch_related)
    with django_assert_num_queries(3):
        customer_client.get(LIST_URL)


@pytest.mark.django_db
def test_detail_of_my_order(customer_client, make_order):
    order = make_order()

    response = customer_client.get(detail_url(order))

    assert response.status_code == 200
    assert response.data['id'] == order.pk


@pytest.mark.django_db
def test_another_users_order_is_404(customer_client, make_order, other_user):
    order = make_order(user=other_user)

    assert customer_client.get(detail_url(order)).status_code == 404


@pytest.mark.django_db
def test_old_orders_keep_their_prices(customer_client, shopper, make_product):
    product = make_product(price=Decimal('100.00'))
    CartItem.objects.create(user=shopper, product=product, count=1)
    order_id = customer_client.post(LIST_URL).data['id']

    Product.objects.filter(pk=product.pk).update(price=Decimal('150.00'))

    body = customer_client.get(f'/api/orders/{order_id}/').data
    assert body['items'][0]['price'] == '100.00'
    assert body['total'] == '100.00'


@pytest.mark.django_db
@pytest.mark.parametrize('method', ['put', 'patch', 'delete'])
def test_orders_cannot_be_edited_or_deleted(customer_client, make_order, method):
    order = make_order()

    assert getattr(customer_client, method)(detail_url(order), {}).status_code == 405


# ---------- cancel ----------

@pytest.mark.django_db
def test_cancel_my_pending_order(customer_client, make_order, make_product):
    product = make_product(quantity=4)
    order = make_order(lines=[(product, 2)])

    response = customer_client.post(cancel_url(order))

    assert response.status_code == 200
    assert response.data['status'] == 'canceled'
    product.refresh_from_db()
    assert product.quantity == 6


@pytest.mark.django_db
def test_cancel_an_approved_order_is_400(customer_client, make_order):
    order = make_order(status=Order.Status.APPROVED)

    response = customer_client.post(cancel_url(order))

    assert response.status_code == 400
    assert response.data['status'][0].code == 'invalid_transition'


@pytest.mark.django_db
def test_cancel_another_users_order_is_404(customer_client, make_order, other_user):
    order = make_order(user=other_user)

    assert customer_client.post(cancel_url(order)).status_code == 404
    order.refresh_from_db()
    assert order.status == Order.Status.PENDING

'''Phase 5: the admin's order endpoints (IsAdminRole: anonymous 401, customer 403).

GET   /api/admin/orders/?status=shipped   every user's orders, paginated, filter by status
GET   /api/admin/orders/<id>/
PATCH /api/admin/orders/<id>/status/      {status, tracking_number?}'''
import pytest
from django.urls import reverse

from orders.models import Order

LIST_URL = '/api/admin/orders/'
S = Order.Status


def detail_url(order):
    return reverse('admin-order-detail', args=[order.pk])


def status_url(order):
    return reverse('admin-order-status', args=[order.pk])


def test_url_names():
    assert reverse('admin-order-list') == LIST_URL
    assert reverse('admin-order-status', args=[5]) == '/api/admin/orders/5/status/'


# ---------- who ----------

@pytest.mark.django_db
@pytest.mark.parametrize('method, url', [
    ('get', LIST_URL), ('get', '/api/admin/orders/1/'), ('patch', '/api/admin/orders/1/status/'),
])
def test_anonymous_gets_401(api_client, method, url):
    assert getattr(api_client, method)(url).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize('method, url', [
    ('get', LIST_URL), ('get', '/api/admin/orders/1/'), ('patch', '/api/admin/orders/1/status/'),
])
def test_customer_gets_403(customer_client, method, url):
    assert getattr(customer_client, method)(url).status_code == 403


# ---------- list, filter, detail ----------

@pytest.mark.django_db
def test_list_shows_every_users_orders(admin_api_client, make_order, other_user):
    mine = make_order()
    theirs = make_order(user=other_user)

    response = admin_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert [o['id'] for o in response.data['results']] == [theirs.pk, mine.pk]
    assert response.data['results'][0]['user_email'] == 'other@example.com'
    assert response.data['results'][0]['user'] == other_user.pk


@pytest.mark.django_db
def test_filter_by_status(admin_api_client, make_order):
    make_order()
    shipped = make_order(status=S.SHIPPED)

    response = admin_api_client.get(LIST_URL, {'status': 'shipped'})

    assert [o['id'] for o in response.data['results']] == [shipped.pk]


@pytest.mark.django_db
def test_an_unknown_status_filter_is_400(admin_api_client):
    assert admin_api_client.get(LIST_URL, {'status': 'lost'}).status_code == 400


@pytest.mark.django_db
def test_list_is_3_queries_however_many_orders(admin_api_client, make_order, make_product, other_user,
                                                django_assert_num_queries):
    make_order(lines=[(make_product(name='A'), 1), (make_product(name='B'), 1)])
    make_order(user=other_user, lines=[(make_product(name='C'), 1)])

    # COUNT + orders JOIN users (select_related) + all items (prefetch_related)
    with django_assert_num_queries(3):
        admin_api_client.get(LIST_URL)


@pytest.mark.django_db
def test_detail(admin_api_client, make_order):
    order = make_order()

    response = admin_api_client.get(detail_url(order))

    assert response.status_code == 200
    assert response.data['id'] == order.pk


@pytest.mark.django_db
def test_admins_cannot_create_or_delete_orders(admin_api_client, make_order):
    order = make_order()

    assert admin_api_client.post(LIST_URL, {}).status_code == 405
    assert admin_api_client.delete(detail_url(order)).status_code == 405


# ---------- change status ----------

@pytest.mark.django_db
def test_approve(admin_api_client, make_order):
    order = make_order()

    response = admin_api_client.patch(status_url(order), {'status': 'approved'})

    assert response.status_code == 200
    assert response.data['status'] == 'approved'
    order.refresh_from_db()
    assert order.status == S.APPROVED


@pytest.mark.django_db
def test_ship_with_a_tracking_number(admin_api_client, make_order):
    order = make_order(status=S.APPROVED)

    response = admin_api_client.patch(status_url(order), {'status': 'shipped', 'tracking_number': 'TRK-9'})

    assert response.status_code == 200
    assert response.data['tracking_number'] == 'TRK-9'
    assert response.data['shipped_date'] is not None


@pytest.mark.django_db
def test_admin_cancel_returns_the_stock(admin_api_client, make_order, make_product):
    product = make_product(quantity=0)
    order = make_order(lines=[(product, 2)], status=S.APPROVED)

    admin_api_client.patch(status_url(order), {'status': 'canceled'})

    product.refresh_from_db()
    assert product.quantity == 2


@pytest.mark.django_db
def test_a_refused_move_is_400(admin_api_client, make_order):
    order = make_order(status=S.DELIVERED)

    response = admin_api_client.patch(status_url(order), {'status': 'pending'})

    assert response.status_code == 400
    assert response.data['status'][0].code == 'invalid_transition'


@pytest.mark.django_db
@pytest.mark.parametrize('body', [{}, {'status': 'lost'}, {'status': ''}])
def test_a_missing_or_unknown_status_is_400(admin_api_client, make_order, body):
    order = make_order()

    response = admin_api_client.patch(status_url(order), body)

    assert response.status_code == 400
    assert 'status' in response.data


@pytest.mark.django_db
def test_unknown_order_is_404(admin_api_client):
    assert admin_api_client.patch('/api/admin/orders/999/status/', {'status': 'approved'}).status_code == 404

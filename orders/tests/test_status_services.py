'''Phase 5: change_order_status (admin) and cancel_order (customer) in orders/services.py.

Both lock the order row (select_for_update), re-read its status, check Order.can_change_to(),
and on a cancel give the stock back. Shipped sets shipped_date (+ tracking_number).
The customer may cancel only a Pending order.'''
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from orders.models import Order
from orders.services import cancel_order, change_order_status

S = Order.Status


@pytest.fixture
def product(make_product):
    return make_product(quantity=7)    # what is left in stock AFTER the order below


@pytest.fixture
def order(make_order, product):
    return make_order(lines=[(product, 3)])


def code_of(exc_info):
    return exc_info.value.detail['status'][0].code


# ---------- admin moves ----------

@pytest.mark.django_db
def test_the_full_happy_flow(order):
    for new_status in (S.APPROVED, S.SHIPPED, S.DELIVERED):
        order = change_order_status(order, new_status)

    order.refresh_from_db()
    assert order.status == S.DELIVERED


@pytest.mark.django_db
def test_shipping_sets_shipped_date_and_tracking_number(order):
    change_order_status(order, S.APPROVED)

    order = change_order_status(order, S.SHIPPED, tracking_number='TRK-123')

    order.refresh_from_db()
    assert order.shipped_date is not None
    assert order.tracking_number == 'TRK-123'


@pytest.mark.django_db
def test_other_moves_leave_shipped_date_and_tracking_alone(order):
    change_order_status(order, S.APPROVED, tracking_number='TRK-123')

    order.refresh_from_db()
    assert order.shipped_date is None
    assert order.tracking_number == ''


@pytest.mark.django_db
@pytest.mark.parametrize('new_status', [S.SHIPPED, S.DELIVERED, S.PENDING])
def test_a_refused_move_raises_and_changes_nothing(order, new_status):
    with pytest.raises(ValidationError) as exc:
        change_order_status(order, new_status)

    assert code_of(exc) == 'invalid_transition'
    order.refresh_from_db()
    assert order.status == S.PENDING


@pytest.mark.django_db
def test_the_status_is_read_from_the_database_not_from_the_stale_object(order):
    stale = Order.objects.get(pk=order.pk)
    Order.objects.filter(pk=order.pk).update(status=S.CANCELED)    # someone else canceled it

    with pytest.raises(ValidationError):
        change_order_status(stale, S.APPROVED)     # stale.status still says pending


@pytest.mark.django_db
def test_the_order_row_is_locked(order):
    with CaptureQueriesContext(connection) as queries:
        change_order_status(order, S.APPROVED)

    assert any('FOR UPDATE' in q['sql'] and '"orders_order"' in q['sql'] for q in queries)


# ---------- cancel returns the stock ----------

@pytest.mark.django_db
@pytest.mark.parametrize('before', [S.PENDING, S.APPROVED])
def test_admin_cancel_returns_the_stock(make_order, product, before):
    order = make_order(lines=[(product, 3)], status=before)

    change_order_status(order, S.CANCELED)

    product.refresh_from_db()
    assert product.quantity == 10


@pytest.mark.django_db
def test_cancel_returns_every_line(make_order, make_product):
    a = make_product(name='A', quantity=0)
    b = make_product(name='B', quantity=5)
    order = make_order(lines=[(a, 2), (b, 1)])

    change_order_status(order, S.CANCELED)

    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.quantity, b.quantity) == (2, 6)


@pytest.mark.django_db
def test_canceling_twice_does_not_return_the_stock_twice(order, product):
    change_order_status(order, S.CANCELED)

    with pytest.raises(ValidationError):
        change_order_status(order, S.CANCELED)

    product.refresh_from_db()
    assert product.quantity == 10


@pytest.mark.django_db
def test_a_shipped_order_cannot_be_canceled(make_order, product):
    order = make_order(lines=[(product, 3)], status=S.SHIPPED)

    with pytest.raises(ValidationError):
        change_order_status(order, S.CANCELED)

    product.refresh_from_db()
    assert product.quantity == 7


# ---------- the customer's cancel: Pending only ----------

@pytest.mark.django_db
def test_customer_cancels_a_pending_order(order, product):
    order = cancel_order(order)

    assert order.status == S.CANCELED
    product.refresh_from_db()
    assert product.quantity == 10


@pytest.mark.django_db
@pytest.mark.parametrize('before', [S.APPROVED, S.SHIPPED, S.DELIVERED, S.CANCELED])
def test_customer_cannot_cancel_after_pending(make_order, product, before):
    order = make_order(lines=[(product, 3)], status=before)

    with pytest.raises(ValidationError) as exc:
        cancel_order(order)

    assert code_of(exc) == 'invalid_transition'
    order.refresh_from_db()
    assert order.status == before
    product.refresh_from_db()
    assert product.quantity == 7

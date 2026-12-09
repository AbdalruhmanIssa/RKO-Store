'''Phase 5, step 1: Order + OrderItem (the tables), and the read-only Django admin.

Green as soon as the model and migration exist: only test_transitions.py is yours to turn green.'''
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.urls import reverse

from orders.models import Order, OrderItem


@pytest.fixture
def order(make_order):
    return make_order()


# ---------- Order ----------

def test_status_values_are_the_five_lowercase_names():
    # These strings are the API contract: the admin sends {"status": "shipped"}
    assert Order.Status.values == ['pending', 'canceled', 'approved', 'shipped', 'delivered']


def test_cash_is_the_only_payment_method():
    assert Order.PaymentMethod.values == ['cash']


@pytest.mark.django_db
def test_new_order_defaults(order):
    assert order.status == Order.Status.PENDING
    assert order.payment_method == Order.PaymentMethod.CASH
    assert order.shipped_date is None
    assert order.tracking_number == ''
    assert order.created_at is not None


@pytest.mark.django_db
def test_str_shows_the_order_number(order):
    assert str(order) == f'Order #{order.pk}'


@pytest.mark.django_db
def test_orders_are_newest_first(make_order):
    first = make_order()
    second = make_order()

    assert list(Order.objects.all()) == [second, first]


@pytest.mark.django_db
def test_negative_total_is_rejected_by_the_database(make_order):
    with pytest.raises(IntegrityError):
        make_order(total=Decimal('-0.01'))


@pytest.mark.django_db
def test_zero_total_is_allowed(make_order, make_product):
    # a 100% discount makes a free product, so >= 0, not > 0
    free = make_product(discount=Decimal('100'))

    assert make_order(lines=[(free, 1)]).total == Decimal('0.00')


@pytest.mark.django_db
def test_user_with_orders_cannot_be_deleted(order, customer_user):
    # PROTECT: orders are records. Block a user with is_active=False instead.
    with pytest.raises(ProtectedError):
        customer_user.delete()


@pytest.mark.django_db
def test_reverse_names_are_orders_and_items(order, customer_user):
    assert list(customer_user.orders.all()) == [order]
    assert order.items.count() == 1


# ---------- OrderItem ----------

@pytest.mark.django_db
def test_item_str_shows_count_and_the_copied_name(make_order, make_product):
    order = make_order(lines=[(make_product(name='Galaxy'), 2)])

    assert str(order.items.get()) == '2 x Galaxy'


@pytest.mark.django_db
def test_line_total_is_price_times_count(make_order, make_product):
    order = make_order(lines=[(make_product(price=Decimal('5.01')), 3)])

    assert order.items.get().line_total == Decimal('15.03')


@pytest.mark.django_db
def test_deleting_an_order_deletes_its_items(order):
    order.delete()

    assert not OrderItem.objects.exists()


@pytest.mark.django_db
def test_sold_product_cannot_be_deleted(make_order, make_product):
    # PROTECT: deactivate a sold product instead (the API turns this into a 400)
    product = make_product()
    make_order(lines=[(product, 1)])

    with pytest.raises(ProtectedError):
        product.delete()


@pytest.mark.django_db
def test_same_product_twice_in_one_order_is_rejected(order):
    item = order.items.get()

    with pytest.raises(IntegrityError):
        OrderItem.objects.create(order=order, product=item.product, product_name='x',
                                 price=Decimal('1'), count=1)


@pytest.mark.django_db
def test_two_orders_can_have_the_same_product(make_order, make_product):
    product = make_product()
    make_order(lines=[(product, 1)])
    make_order(lines=[(product, 1)])

    assert OrderItem.objects.filter(product=product).count() == 2


@pytest.mark.django_db
def test_count_0_is_rejected_by_the_database(order, make_product):
    with pytest.raises(IntegrityError):
        OrderItem.objects.create(order=order, product=make_product(name='B'), product_name='B',
                                 price=Decimal('1'), count=0)


@pytest.mark.django_db
def test_negative_price_is_rejected_by_the_database(order, make_product):
    with pytest.raises(IntegrityError):
        OrderItem.objects.create(order=order, product=make_product(name='B'), product_name='B',
                                 price=Decimal('-1'), count=1)


@pytest.mark.django_db
def test_count_0_fails_validation_on_the_count_field(order):
    item = order.items.get()
    item.count = 0

    with pytest.raises(ValidationError) as exc:
        item.full_clean()

    assert 'count' in exc.value.message_dict


@pytest.mark.django_db
def test_items_keep_checkout_order(make_order, make_product):
    order = make_order(lines=[(make_product(name='B'), 1), (make_product(name='A'), 1)])

    assert [item.product_name for item in order.items.all()] == ['B', 'A']


# ---------- the Django admin: view only ----------
# The Django admin checks is_staff / is_superuser, not our role field.
# Not pytest-django's admin_client: its superuser factory doesn't pass our required username.

@pytest.fixture
def admin_client(client, django_user_model):
    boss = django_user_model.objects.create_superuser(username='boss', email='boss@example.com',
                                                      password='pass12345')
    client.force_login(boss)    # Django's test client (session login), not DRF's APIClient
    return client


@pytest.mark.django_db
def test_admin_order_list_and_page_load(admin_client, order):
    assert admin_client.get(reverse('admin:orders_order_changelist')).status_code == 200
    # 200 even with has_change_permission False: Django shows a read-only page (view permission)
    assert admin_client.get(reverse('admin:orders_order_change', args=[order.pk])).status_code == 200


@pytest.mark.django_db
def test_admin_cannot_add_an_order(admin_client):
    assert admin_client.get(reverse('admin:orders_order_add')).status_code == 403


@pytest.mark.django_db
def test_admin_cannot_change_an_order(admin_client, order):
    url = reverse('admin:orders_order_change', args=[order.pk])

    admin_client.post(url, {'status': Order.Status.DELIVERED})

    order.refresh_from_db()
    assert order.status == Order.Status.PENDING


@pytest.mark.django_db
def test_admin_cannot_delete_an_order(admin_client, order):
    assert admin_client.get(reverse('admin:orders_order_delete', args=[order.pk])).status_code == 403

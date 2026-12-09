'''Phase 5: orders/services.py checkout(user), the cart -> order transaction.

One transaction.atomic() block: create the order + items (prices copied), lower the stock of
products locked with select_for_update(), delete the ordered cart lines. Any error inside
rolls ALL of it back. The confirmation email goes out only after COMMIT.
Only visible lines are ordered; lines of hidden products stay in the cart.'''
import threading
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from cart.models import CartItem, CartItemQuerySet
from catalog.models import Product
from orders.models import Order, OrderItem
from orders.services import checkout


def add(user, product, count=1):
    # straight into the DB, skipping add_to_cart's stock check (so tests can build carts
    # that are over the stock, as happens when stock drops after a line was added)
    return CartItem.objects.create(user=user, product=product, count=count)


def error_code(exc_info, key):
    return exc_info.value.detail[key][0].code


# ---------- the happy path ----------

@pytest.mark.django_db
def test_checkout_makes_an_order_from_the_cart_lines(shopper, make_product):
    phone = make_product(name='iPhone', price=Decimal('1000.00'))
    case = make_product(name='Case', price=Decimal('20.00'))
    add(shopper, phone, 1)
    add(shopper, case, 3)

    order = checkout(shopper)

    assert order.user == shopper
    assert order.status == Order.Status.PENDING
    assert order.payment_method == Order.PaymentMethod.CASH
    assert [(i.product_name, i.price, i.count) for i in order.items.all()] == [
        ('iPhone', Decimal('1000.00'), 1),
        ('Case', Decimal('20.00'), 3),
    ]
    assert order.total == Decimal('1060.00')


@pytest.mark.django_db
def test_the_price_copied_is_the_discounted_price(shopper, make_product):
    # 10.01 with 50% off = 5.005 -> 5.01 (half up, like the cart), x 2 = 10.02
    add(shopper, make_product(price=Decimal('10.01'), discount=Decimal('50')), 2)

    order = checkout(shopper)

    assert order.items.get().price == Decimal('5.01')
    assert order.total == Decimal('10.02')


@pytest.mark.django_db
def test_later_product_changes_do_not_touch_the_order(shopper, make_product):
    product = make_product(name='iPhone', price=Decimal('999.99'))
    add(shopper, product, 2)
    order = checkout(shopper)

    Product.objects.filter(pk=product.pk).update(name='iPhone 2', price=Decimal('1.00'), discount=Decimal('90'))

    order.refresh_from_db()
    item = order.items.get()
    assert (item.product_name, item.price, order.total) == ('iPhone', Decimal('999.99'), Decimal('1999.98'))


@pytest.mark.django_db
def test_stock_drops_by_the_ordered_count(shopper, make_product):
    product = make_product(quantity=10)
    add(shopper, product, 3)

    checkout(shopper)

    product.refresh_from_db()
    assert product.quantity == 7


@pytest.mark.django_db
def test_buying_exactly_the_stock_is_allowed(shopper, make_product):
    product = make_product(quantity=2)
    add(shopper, product, 2)

    checkout(shopper)

    product.refresh_from_db()
    assert product.quantity == 0


@pytest.mark.django_db
def test_the_cart_is_cleared(shopper, make_product):
    add(shopper, make_product(name='A'))
    add(shopper, make_product(name='B'))

    checkout(shopper)

    assert not CartItem.objects.filter(user=shopper).exists()


@pytest.mark.django_db
def test_the_address_is_copied_from_the_profile(shopper, make_product):
    add(shopper, make_product())
    order = checkout(shopper)

    shopper.city = 'Zarqa'
    shopper.save()

    order.refresh_from_db()
    assert (order.city, order.street) == ('Amman', 'Rainbow St 5')


@pytest.mark.django_db
def test_other_users_carts_and_orders_are_untouched(shopper, other_user, make_product):
    product = make_product(quantity=10)
    add(shopper, product, 1)
    add(other_user, product, 4)

    checkout(shopper)

    assert CartItem.objects.get(user=other_user).count == 4
    assert not Order.objects.filter(user=other_user).exists()


# ---------- hidden products ----------

@pytest.mark.django_db
def test_hidden_lines_are_not_ordered_and_stay_in_the_cart(shopper, make_product):
    visible = make_product(name='Visible', price=Decimal('10.00'))
    hidden = make_product(name='Hidden', price=Decimal('500.00'), status=Product.Status.INACTIVE, quantity=1)
    add(shopper, visible, 1)
    hidden_line = add(shopper, hidden, 5)   # also over its stock: must not matter, it isn't ordered

    order = checkout(shopper)

    assert [i.product_name for i in order.items.all()] == ['Visible']
    assert order.total == Decimal('10.00')
    assert list(CartItem.objects.filter(user=shopper)) == [hidden_line]
    hidden.refresh_from_db()
    assert hidden.quantity == 1


@pytest.mark.django_db
def test_a_cart_with_only_hidden_lines_counts_as_empty(shopper, make_product):
    add(shopper, make_product(status=Product.Status.INACTIVE))

    with pytest.raises(ValidationError) as exc:
        checkout(shopper)

    assert error_code(exc, 'cart') == 'empty_cart'
    assert CartItem.objects.filter(user=shopper).count() == 1


# ---------- refused: 400, nothing saved ----------

@pytest.mark.django_db
def test_empty_cart_cannot_check_out(shopper, mailoutbox):
    with pytest.raises(ValidationError) as exc:
        checkout(shopper)

    assert error_code(exc, 'cart') == 'empty_cart'
    assert not Order.objects.exists()
    assert mailoutbox == []


@pytest.mark.django_db
@pytest.mark.parametrize('blank', ['city', 'street'])
def test_a_missing_address_is_refused(shopper, make_product, blank):
    setattr(shopper, blank, '')
    shopper.save()
    add(shopper, make_product())

    with pytest.raises(ValidationError) as exc:
        checkout(shopper)

    assert error_code(exc, 'address') == 'address_required'
    assert not Order.objects.exists()
    assert CartItem.objects.filter(user=shopper).count() == 1


@pytest.mark.django_db
def test_over_the_stock_is_refused_and_nothing_is_saved(shopper, make_product, mailoutbox):
    ok = make_product(name='Case', quantity=10)
    short = make_product(name='iPhone', quantity=2)
    add(shopper, ok, 1)
    add(shopper, short, 3)

    with pytest.raises(ValidationError) as exc:
        checkout(shopper)

    assert error_code(exc, 'cart') == 'out_of_stock'
    assert 'iPhone' in str(exc.value.detail['cart'][0])
    assert not Order.objects.exists()
    assert not OrderItem.objects.exists()
    ok.refresh_from_db()
    short.refresh_from_db()
    assert (ok.quantity, short.quantity) == (10, 2)       # the in-stock product wasn't lowered either
    assert CartItem.objects.filter(user=shopper).count() == 2
    assert mailoutbox == []


@pytest.mark.django_db
def test_every_short_product_is_reported(shopper, make_product):
    add(shopper, make_product(name='A', quantity=0), 1)
    add(shopper, make_product(name='B', quantity=1), 2)

    with pytest.raises(ValidationError) as exc:
        checkout(shopper)

    assert len(exc.value.detail['cart']) == 2


@pytest.mark.django_db
def test_a_failure_midway_rolls_everything_back(shopper, make_product, monkeypatch, mailoutbox):
    product = make_product(quantity=10)
    add(shopper, product, 3)

    # Break the LAST step (deleting the cart lines): by then the order, its items and the
    # stock change were already written inside the transaction.
    def broken_delete(self):
        raise RuntimeError('the database went away')
    monkeypatch.setattr(CartItemQuerySet, 'delete', broken_delete)

    with pytest.raises(RuntimeError):
        checkout(shopper)

    # ROLLBACK undid every write made inside atomic()
    assert not Order.objects.exists()
    assert not OrderItem.objects.exists()
    product.refresh_from_db()
    assert product.quantity == 10
    assert CartItem.objects.get(user=shopper).count == 3
    assert mailoutbox == []


# ---------- the lock ----------

@pytest.mark.django_db
def test_product_rows_are_locked_with_select_for_update(shopper, make_product):
    add(shopper, make_product())

    with CaptureQueriesContext(connection) as queries:
        checkout(shopper)

    locking = [q['sql'] for q in queries if 'FOR UPDATE' in q['sql']]
    assert len(locking) == 1
    assert '"catalog_product"' in locking[0]
    assert 'ORDER BY "catalog_product"."id"' in locking[0]   # same lock order everywhere: no deadlocks


# transaction=True: real COMMITs (no wrapping test transaction), so two threads with two
# database connections really see each other's locks. Slower; the tables are emptied after.
@pytest.mark.django_db(transaction=True)
def test_two_customers_racing_for_the_last_item(customer_user, other_user, make_product):
    customer_user.city, customer_user.street = 'Amman', 'Rainbow St 5'
    customer_user.save()
    last_one = make_product(quantity=1)
    add(customer_user, last_one, 1)
    add(other_user, last_one, 1)

    start = threading.Barrier(2)
    results = []

    def buy(user):
        start.wait()                      # both threads start checkout at the same moment
        try:
            checkout(user)
            results.append('ordered')
        except ValidationError as exc:
            results.append(exc.detail['cart'][0].code)
        finally:
            connection.close()            # each thread has its own connection: close it

    threads = [threading.Thread(target=buy, args=(user,)) for user in (customer_user, other_user)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # The second checkout WAITED on the lock, then read quantity 0: a clean 400, not a
    # negative stock or a 500
    assert sorted(results) == ['ordered', 'out_of_stock']
    last_one.refresh_from_db()
    assert last_one.quantity == 0
    assert Order.objects.count() == 1


# ---------- the email ----------

# Phase 5.5: checkout no longer sends the email itself. It queues the Celery task, and only
# once the transaction has COMMITTED (transaction.on_commit), so the worker can find the order.
# A pytest-django test runs inside a transaction that is never committed, so on_commit
# callbacks never run on their own: django_capture_on_commit_callbacks collects them, and
# execute=True runs them at the end of the `with` block, like a real COMMIT would.

@pytest.mark.django_db
def test_checkout_sends_no_email_itself(shopper, make_product, mailoutbox, django_capture_on_commit_callbacks):
    add(shopper, make_product(), 1)

    with django_capture_on_commit_callbacks() as callbacks:     # collected, not run
        checkout(shopper)

    assert mailoutbox == []
    assert len(callbacks) == 1


@pytest.mark.django_db
def test_the_email_task_is_queued_with_the_order_id_after_commit(shopper, make_product, monkeypatch,
                                                                 django_capture_on_commit_callbacks):
    from orders.tasks import send_order_confirmation_email
    queued = []
    monkeypatch.setattr(send_order_confirmation_email, 'delay', lambda *args, **kwargs: queued.append((args, kwargs)))
    add(shopper, make_product(), 1)

    with django_capture_on_commit_callbacks() as callbacks:
        order = checkout(shopper)
        assert queued == []                  # nothing queued before COMMIT
    for callback in callbacks:               # "COMMIT"
        callback()

    assert queued == [((order.pk,), {})]    # the id, not the order: messages are JSON


@pytest.mark.django_db
def test_after_commit_the_customer_gets_the_email(shopper, make_product, mailoutbox,
                                                  django_capture_on_commit_callbacks):
    add(shopper, make_product(name='iPhone', price=Decimal('999.99')), 2)

    with django_capture_on_commit_callbacks(execute=True):
        order = checkout(shopper)

    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == [shopper.email]
    assert f'#{order.pk}' in mailoutbox[0].subject


@pytest.mark.django_db
@pytest.mark.parametrize('problem', ['empty cart', 'over the stock', 'failure midway'])
def test_a_refused_or_rolled_back_checkout_queues_nothing(problem, shopper, make_product, monkeypatch,
                                                         django_capture_on_commit_callbacks):
    if problem != 'empty cart':
        add(shopper, make_product(quantity=1), 2 if problem == 'over the stock' else 1)
    if problem == 'failure midway':
        def broken_delete(self):
            raise RuntimeError('the database went away')
        monkeypatch.setattr(CartItemQuerySet, 'delete', broken_delete)

    with django_capture_on_commit_callbacks() as callbacks:
        with pytest.raises((ValidationError, RuntimeError)):
            checkout(shopper)

    assert callbacks == []                   # ROLLBACK throws away the on_commit callbacks too

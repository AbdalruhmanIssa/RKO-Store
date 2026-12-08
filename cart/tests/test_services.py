'''Phase 4, step 3: cart/services.py add_to_cart(user, product, count=1) -> CartItem

- A new product makes a line with that count; a product already in the cart ADDS to its count.
- The increment happens in SQL (F('count') + count), not in Python.
- The count after adding may not exceed product.quantity: otherwise ValidationError under
  'count' with code 'out_of_stock', and nothing changes.'''
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from cart.models import CartItem
from cart.services import add_to_cart, change_count


@pytest.fixture
def product(make_product):
    return make_product(quantity=10)


# ---------- adding ----------

@pytest.mark.django_db
def test_first_add_creates_a_line_with_count_1(customer_user, product):
    item = add_to_cart(customer_user, product)

    assert isinstance(item, CartItem)
    assert (item.user, item.product, item.count) == (customer_user, product, 1)


@pytest.mark.django_db
def test_adding_the_same_product_twice_gives_count_2_on_one_line(customer_user, product):
    add_to_cart(customer_user, product)
    item = add_to_cart(customer_user, product)

    assert item.count == 2
    assert CartItem.objects.filter(user=customer_user).count() == 1


@pytest.mark.django_db
def test_count_argument_is_added_to_the_existing_count(customer_user, product):
    add_to_cart(customer_user, product, count=3)
    item = add_to_cart(customer_user, product, count=2)

    assert item.count == 5


@pytest.mark.django_db
def test_returned_line_has_the_count_from_the_database(customer_user, product):
    add_to_cart(customer_user, product, count=4)
    item = add_to_cart(customer_user, product, count=1)

    item.refresh_from_db()
    assert item.count == 5


@pytest.mark.django_db
def test_adding_only_touches_the_callers_line(customer_user, admin_role_user, product):
    CartItem.objects.create(user=admin_role_user, product=product, count=7)

    add_to_cart(customer_user, product)

    assert CartItem.objects.get(user=admin_role_user).count == 7
    assert CartItem.objects.get(user=customer_user).count == 1


@pytest.mark.django_db
def test_increment_is_done_in_sql_with_f(customer_user, product):
    add_to_cart(customer_user, product)

    with CaptureQueriesContext(connection) as queries:
        add_to_cart(customer_user, product, count=2)

    # F('count') + 2 becomes:  SET "count" = ("cart_cartitem"."count" + 2)
    # Reading the count into Python and saving count + 2 would lose an add when two
    # requests run at the same time (both read 1, both write 3).
    assert any('"count" = ("cart_cartitem"."count" +' in q['sql'] for q in queries.captured_queries)


# ---------- the stock rule ----------

@pytest.mark.django_db
def test_can_fill_the_cart_up_to_exactly_the_stock(customer_user, product):
    add_to_cart(customer_user, product, count=8)
    item = add_to_cart(customer_user, product, count=2)

    assert item.count == 10


@pytest.mark.django_db
def test_new_line_over_the_stock_is_refused_and_not_saved(customer_user, product):
    with pytest.raises(ValidationError) as exc:
        add_to_cart(customer_user, product, count=11)

    # .get_codes() = the machine-readable codes, by field: {'count': ['out_of_stock']}
    assert exc.value.get_codes() == {'count': ['out_of_stock']}
    assert not CartItem.objects.exists()


@pytest.mark.django_db
def test_existing_line_plus_new_count_over_the_stock_is_refused_and_unchanged(customer_user, product):
    add_to_cart(customer_user, product, count=8)

    with pytest.raises(ValidationError) as exc:
        add_to_cart(customer_user, product, count=3)

    assert exc.value.get_codes() == {'count': ['out_of_stock']}
    assert CartItem.objects.get(user=customer_user).count == 8


@pytest.mark.django_db
def test_product_with_no_stock_cannot_be_added(customer_user, make_product):
    sold_out = make_product(quantity=0)

    with pytest.raises(ValidationError):
        add_to_cart(customer_user, sold_out)

    assert not CartItem.objects.exists()


@pytest.mark.django_db
def test_stock_is_per_user_cart_not_shared(customer_user, admin_role_user, product):
    # Another user's cart doesn't reserve stock: nothing is reserved until checkout (Phase 5)
    CartItem.objects.create(user=admin_role_user, product=product, count=10)

    item = add_to_cart(customer_user, product, count=10)

    assert item.count == 10


@pytest.mark.django_db
def test_the_price_is_never_stored_on_the_line(customer_user, make_product):
    # The line holds no price: GET always computes it from the product's current price
    product = make_product(price=Decimal('50.00'))
    add_to_cart(customer_user, product)
    product.price = Decimal('40.00')
    product.save()

    assert CartItem.objects.with_totals().get().unit_price == Decimal('40.00')


# ---------- step 4: change_count(item, count) -> CartItem ----------
# SETS the count (PATCH), unlike add_to_cart which ADDS to it (POST).
# The new count may not exceed product.quantity (same 'out_of_stock' error); count >= 1
# is already checked by ChangeCountSerializer (and the database).

@pytest.mark.django_db
def test_change_count_sets_the_count_instead_of_adding(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=2)

    returned = change_count(item, 5)

    assert returned.count == 5
    item.refresh_from_db()
    assert item.count == 5


@pytest.mark.django_db
def test_change_count_can_lower_the_count(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=5)

    change_count(item, 1)

    item.refresh_from_db()
    assert item.count == 1


@pytest.mark.django_db
def test_change_count_up_to_exactly_the_stock(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=1)

    change_count(item, 10)

    item.refresh_from_db()
    assert item.count == 10


@pytest.mark.django_db
def test_change_count_over_the_stock_is_refused_and_unchanged(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=3)

    with pytest.raises(ValidationError) as exc:
        change_count(item, 11)

    assert exc.value.get_codes() == {'count': ['out_of_stock']}
    item.refresh_from_db()
    assert item.count == 3


@pytest.mark.django_db
def test_change_count_writes_only_the_count_column(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=3)

    with CaptureQueriesContext(connection) as queries:
        change_count(item, 4)

    # save(update_fields=['count']): UPDATE ... SET "count" = 4 WHERE ..., no user_id / product_id
    updates = [q['sql'] for q in queries.captured_queries if q['sql'].startswith('UPDATE')]
    assert len(updates) == 1
    set_part = updates[0].split('WHERE')[0]
    assert '"user_id"' not in set_part and '"product_id"' not in set_part

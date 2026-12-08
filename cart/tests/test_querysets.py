'''Phase 4, step 2: CartItemQuerySet, the reusable cart queries.

visible()     -> lines whose product customers may see (Product.objects.visible())
with_totals() -> adds unit_price (final_price, computed in the DB) and line_total
total()       -> the sum of line_total; needs with_totals() first; Decimal('0.00') if empty

Phase 5's checkout will reuse the same three methods.'''
from decimal import Decimal

import pytest

from cart.models import CartItem
from catalog.models import Product


@pytest.mark.django_db
def test_with_totals_adds_unit_price_and_line_total(customer_user, make_product):
    product = make_product(price=Decimal('200.00'), discount=Decimal('10'))
    CartItem.objects.create(user=customer_user, product=product, count=3)

    item = CartItem.objects.with_totals().get()

    assert item.unit_price == Decimal('180.00')
    assert item.line_total == Decimal('540.00')


@pytest.mark.django_db
def test_unit_price_matches_final_price_on_a_half_cent(customer_user, make_product):
    # 10.01 * 0.50 = 5.005: the DB must round it the same way as Product.final_price
    product = make_product(price=Decimal('10.01'), discount=Decimal('50'))
    CartItem.objects.create(user=customer_user, product=product, count=2)

    item = CartItem.objects.with_totals().get()

    assert item.unit_price == product.final_price == Decimal('5.01')
    # rounded per unit FIRST, then x count: 5.01 * 2 = 10.02 (not 5.005 * 2 = 10.01)
    assert item.line_total == Decimal('10.02')


@pytest.mark.django_db
def test_total_sums_the_line_totals(customer_user, make_product):
    CartItem.objects.create(user=customer_user, product=make_product(name='A', price=Decimal('10.00')), count=2)
    CartItem.objects.create(user=customer_user, product=make_product(name='B', price=Decimal('5.50')), count=1)

    assert CartItem.objects.with_totals().total() == Decimal('25.50')


@pytest.mark.django_db
def test_total_of_an_empty_cart_is_zero_not_none():
    # SQL SUM() over no rows is NULL -> None in Python
    total = CartItem.objects.with_totals().total()

    assert total == Decimal('0.00')
    assert isinstance(total, Decimal)


@pytest.mark.django_db
def test_visible_leaves_out_lines_of_hidden_products(customer_user, make_product):
    shown = CartItem.objects.create(user=customer_user, product=make_product(name='Shown'))
    CartItem.objects.create(user=customer_user, product=make_product(name='Off', status=Product.Status.INACTIVE))

    assert list(CartItem.objects.visible()) == [shown]

'''reports/services.py sales_report(date_from, date_to): the numbers, computed by the database.'''
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from catalog.models import Product
from orders.models import Order
from reports.services import sales_report

S = Order.Status


def placed_on(order, day):
    # created_at is auto_now_add (set on INSERT, ignores what we pass), so move it with .update()
    Order.objects.filter(pk=order.pk).update(created_at=datetime(2026, 12, day, 12, 0, tzinfo=timezone.utc))
    return order


@pytest.mark.django_db
def test_no_orders_gives_zeros():
    report = sales_report()

    assert report['orders'] == 0
    assert report['revenue'] == Decimal('0.00')
    assert report['units_sold'] == 0
    assert report['average_order'] == Decimal('0.00')
    assert report['products'] == []
    assert report['by_status'] == {'pending': 0, 'canceled': 0, 'approved': 0, 'shipped': 0, 'delivered': 0}


@pytest.mark.django_db
def test_totals_skip_canceled_orders(make_order, make_product):
    phone = make_product(name='iPhone', price=Decimal('100.00'))
    make_order(lines=[(phone, 2)])                                   # 200
    make_order(lines=[(phone, 1)], status=S.DELIVERED)               # 100
    make_order(lines=[(phone, 5)], status=S.CANCELED)                # not counted

    report = sales_report()

    assert report['orders'] == 2
    assert report['revenue'] == Decimal('300.00')
    assert report['units_sold'] == 3
    assert report['average_order'] == Decimal('150.00')
    assert report['by_status']['canceled'] == 1        # still shown in the status counts
    assert report['by_status']['pending'] == 1
    assert report['by_status']['delivered'] == 1


@pytest.mark.django_db
def test_products_are_grouped_across_orders(make_order, make_product):
    phone = make_product(name='iPhone', price=Decimal('100.00'))
    case = make_product(name='Case', price=Decimal('10.00'))
    make_order(lines=[(phone, 1), (case, 3)])
    make_order(lines=[(phone, 2)])

    products = sales_report()['products']

    assert products == [
        {'product': phone.pk, 'name': 'iPhone', 'orders': 2, 'units': 3, 'revenue': Decimal('300.00')},
        {'product': case.pk, 'name': 'Case', 'orders': 1, 'units': 3, 'revenue': Decimal('30.00')},
    ]


@pytest.mark.django_db
def test_revenue_uses_the_price_paid_not_todays_price(make_order, make_product):
    phone = make_product(price=Decimal('100.00'))
    make_order(lines=[(phone, 1)])

    Product.objects.filter(pk=phone.pk).update(price=Decimal('999.00'))

    report = sales_report()
    assert report['revenue'] == Decimal('100.00')
    assert report['products'][0]['revenue'] == Decimal('100.00')


@pytest.mark.django_db
def test_products_with_equal_revenue_are_sorted_by_name(make_order, make_product):
    make_order(lines=[(make_product(name='Zeta', price=Decimal('5.00')), 1),
                      (make_product(name='Alpha', price=Decimal('5.00')), 1)])

    assert [p['name'] for p in sales_report()['products']] == ['Alpha', 'Zeta']


@pytest.mark.django_db
def test_the_period_is_inclusive_on_both_ends(make_order):
    placed_on(make_order(), 1)
    inside_start = placed_on(make_order(), 10)
    inside_end = placed_on(make_order(), 20)
    placed_on(make_order(), 21)

    report = sales_report(date_from=date(2026, 12, 10), date_to=date(2026, 12, 20))

    assert report['orders'] == 2
    assert report['revenue'] == inside_start.total + inside_end.total


@pytest.mark.django_db
def test_only_date_from_or_only_date_to(make_order):
    placed_on(make_order(), 1)
    placed_on(make_order(), 15)

    assert sales_report(date_from=date(2026, 12, 2))['orders'] == 1
    assert sales_report(date_to=date(2026, 12, 2))['orders'] == 1


@pytest.mark.django_db
def test_the_period_also_filters_the_status_counts_and_products(make_order, make_product):
    placed_on(make_order(lines=[(make_product(name='Old'), 1)], status=S.CANCELED), 1)
    placed_on(make_order(lines=[(make_product(name='New'), 1)]), 15)

    report = sales_report(date_from=date(2026, 12, 2))

    assert report['by_status']['canceled'] == 0
    assert [p['name'] for p in report['products']] == ['New']


@pytest.mark.django_db
def test_three_queries_however_many_orders(make_order, make_product, django_assert_num_queries):
    for n in range(5):
        make_order(lines=[(make_product(name=f'P{n}'), n + 1)])

    # totals (aggregate) + products (GROUP BY) + status counts (GROUP BY)
    with django_assert_num_queries(3):
        sales_report()

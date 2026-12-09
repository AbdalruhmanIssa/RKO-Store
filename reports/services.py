# Read-only queries for the admin reports (some teams call these "selectors").
# Everything is computed by the database with aggregate / annotate: no Python loops over orders.
from decimal import Decimal

from django.db.models import Count, F, Sum
from django.utils import timezone

from orders.models import Order, OrderItem


# The sales report as plain Python data (a dict). The JSON endpoint, the PDF and the Word
# file are three views of this ONE dict, so they can never disagree.
#   date_from / date_to: datetime.date or None, both INCLUSIVE, on the order's created_at
#   (in UTC, the project's TIME_ZONE).
# Canceled orders are counted in by_status but not in revenue, units or the product table.
def sales_report(date_from=None, date_to=None):
    orders = Order.objects.all()
    if date_from:
        orders = orders.filter(created_at__date__gte=date_from)
    if date_to:
        orders = orders.filter(created_at__date__lte=date_to)
    sold = orders.exclude(status=Order.Status.CANCELED)

    # aggregate() = ONE row for the whole queryset -> a dict
    # (= LINQ .Count() / .Sum() run as one SQL query). SUM over zero rows is NULL -> None.
    totals = sold.aggregate(orders=Count('id'), revenue=Sum('total'))
    revenue = totals['revenue'] or Decimal('0.00')

    # values() + annotate() = GROUP BY (= LINQ .GroupBy(i => i.ProductId).Select(g => new {...})).
    # values('product') picks the GROUP BY column; each annotate() is one aggregate per group.
    # name: the product's CURRENT name (an order line keeps the old one in product_name).
    # revenue: the COPIED price x count, never today's product price.
    products = list(
        OrderItem.objects.filter(order__in=sold)
        .values('product', name=F('product__name'))
        .annotate(
            orders=Count('order', distinct=True),
            units=Sum('count'),
            revenue=Sum(F('price') * F('count')),
        )
        .order_by('-revenue', 'name')
    )

    # every status, even with 0 orders, in the model's order (pending, canceled, approved...)
    by_status = dict.fromkeys(Order.Status.values, 0)
    for row in orders.values('status').annotate(count=Count('id')):
        by_status[row['status']] = row['count']

    return {
        'date_from': date_from,
        'date_to': date_to,
        'generated_at': timezone.now(),
        'orders': totals['orders'],
        'revenue': revenue,
        'units_sold': sum(p['units'] for p in products),
        'average_order': (revenue / totals['orders']).quantize(Decimal('0.01')) if totals['orders'] else Decimal('0.00'),
        'by_status': by_status,
        'products': products,
    }

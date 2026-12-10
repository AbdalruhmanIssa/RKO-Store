# Read-only queries for the admin reports (some teams call these "selectors").
# Everything is computed by the database with aggregate / annotate: no Python loops over orders.
from datetime import timedelta
from decimal import Decimal

from django.core.mail import EmailMessage
from django.db.models import Count, F, Sum
from django.utils import timezone

from accounts.models import User
from orders.models import Order, OrderItem
from reports.documents import sales_report_docx, sales_report_pdf, summary_rows

DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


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


# Phase 5.5 step 4: Celery Beat runs this every Monday (reports/tasks.py, CELERY_BEAT_SCHEDULE).
# Emails last week's report to every admin, with the same PDF and Word files the download
# endpoints serve. Nothing is computed twice: one report dict, now four views of it.
#   today: injected so tests can pick the day (= .NET TimeProvider). NEVER write
#   today=timezone.localdate() in the signature: Python evaluates a default ONCE, at import,
#   and the worker would report the same week until it restarts.
# Returns how many admins it emailed (shows up in the worker log).
def send_weekly_sales_report(today=None):
    today = today or timezone.localdate()
    date_from = today - timedelta(days=7)      # run on Mon 14th: Mon 7th ..
    date_to = today - timedelta(days=1)        # .. Sun 13th (today isn't over yet)

    # values_list(flat=True) = LINQ .Select(u => u.Email): one query, plain strings.
    recipients = list(
        User.objects.filter(role__in=[User.Role.ADMIN, User.Role.SUPERADMIN], is_active=True)
        .exclude(email='')
        .values_list('email', flat=True)
    )
    if not recipients:
        return 0

    report = sales_report(date_from, date_to)
    # The summary table as "Orders: 3" lines; [1:] skips the ['Measure', 'Value'] header.
    body = '\n'.join(f'{label}: {value}' for label, value in summary_rows(report)[1:])
    # EmailMessage, not send_mail: send_mail can't attach files. One email, every admin in To
    # (staff only: for customers, send one each so nobody sees the other addresses).
    message = EmailMessage(f'RKO Store sales report: {date_from} to {date_to}', body, to=recipients)
    filename = f'sales-report-{date_from}-to-{date_to}'
    # attach(name, bytes, mimetype) = new Attachment(new MemoryStream(bytes), name, type): never on disk.
    message.attach(f'{filename}.pdf', sales_report_pdf(report), 'application/pdf')
    message.attach(f'{filename}.docx', sales_report_docx(report), DOCX_TYPE)
    message.send()
    return len(recipients)

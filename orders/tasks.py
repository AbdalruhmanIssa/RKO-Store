import logging
from smtplib import SMTPException

from celery import shared_task
from django.core.mail import send_mail

from orders.models import Order


logger = logging.getLogger(__name__)


@shared_task(autoretry_for=(SMTPException, ConnectionError, TimeoutError), retry_backoff=True, max_retries=5)
def send_order_confirmation_email(order_id):
    # The worker gets only the id (messages are JSON), so it reads the order fresh:
    # one query for the order + its user (JOIN), one for the items.
    order = Order.objects.select_related('user').prefetch_related('items').filter(pk=order_id).first()
    if order is None:
        # The row will never appear: retrying won't help, so log it and stop.
        logger.warning('Order %s not found: no confirmation email sent.', order_id)
        return
    lines = '\n'.join(f'{item.count} x {item.product_name}: {item.line_total}' for item in order.items.all())
    message = (
        'Thank you for your order!\n\n'
        f'{lines}\n\n'
        f'Total: {order.total}\n'
        'Payment: cash on delivery\n'
        f'Shipping to: {order.street}, {order.city}\n'
    )
    send_mail(f'Your RKO Store order #{order.pk}', message, None, [order.user.email])

@shared_task
def cancel_stale_orders():
    # Imported here, not at the top
    from orders import services
    return services.cancel_stale_orders ()
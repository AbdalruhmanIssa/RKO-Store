# Business rules for orders (= AY Shop's CheckOutService + OrderService).
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from cart.models import CartItem
from catalog.models import Product
from orders.models import Order, OrderItem


# POST /api/orders/: turn the cart into an order. Checkout is NOT payment (payment is cash on
# delivery): it's the bookkeeping that must be all-or-nothing.
#
# Everything inside `with transaction.atomic()` is ONE database transaction
# (= EF's `using var tx = await db.Database.BeginTransactionAsync(); ... await tx.CommitAsync();`).
# Any exception inside the block rolls back every write made in it: the order, its items,
# the stock and the cart all stay as they were. No exception = COMMIT at the end of the block.
def checkout(user):
    # Checked before any query: nothing to roll back yet
    if not user.city or not user.street:
        raise ValidationError(
            {'address': ['Add your city and street to your profile before checking out.']},
            code='address_required',
        )

    with transaction.atomic():
        # Only the lines the customer can SEE (same lines and total as GET /api/cart/).
        # Lines of hidden products stay in the cart and come back if re-activated.
        cart = CartItem.objects.filter(user=user).visible()
        product_ids = list(cart.values_list('product_id', flat=True))
        if not product_ids:
            raise ValidationError({'cart': ['Your cart is empty.']}, code='empty_cart')

        # SELECT ... FOR UPDATE: lock these product rows until COMMIT/ROLLBACK
        # (= SQL Server's WITH (UPDLOCK, ROWLOCK)). A second checkout of the same product
        # WAITS here until we finish, then reads the stock we left. Without the lock, two
        # customers could both read "1 in stock" and both buy it.
        # order_by('pk'): every checkout locks rows in the same order, so two checkouts can't
        # each hold one row and wait for the other's (a deadlock).
        # select_for_update() only works inside atomic(): outside it Django raises an error.
        locked = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=product_ids).order_by('pk')}

        # Read the lines AFTER locking, so the prices can't change under us.
        # product_id__in: ignore a line added by another tab between the two queries.
        lines = list(cart.filter(product_id__in=locked).select_related('product').with_totals())

        # The real stock check (the cart's check wasn't atomic, and stock may have dropped
        # since the line was added). Collect every problem, not just the first.
        problems = [
            f'Only {locked[line.product_id].quantity} of {line.product.name} in stock; your cart has {line.count}.'
            for line in lines
            if line.count > locked[line.product_id].quantity
        ]
        if problems:
            raise ValidationError({'cart': problems}, code='out_of_stock')

        order = Order.objects.create(
            user=user,
            total=cart.filter(product_id__in=locked).with_totals().total(),   # the cart's own total
            city=user.city,
            street=user.street,
        )
        # Copies, not references: later price or name changes don't touch this order.
        # bulk_create = one INSERT for all the lines (= EF's AddRange + one SaveChanges).
        OrderItem.objects.bulk_create([
            OrderItem(order=order, product_id=line.product_id, product_name=line.product.name,
                      price=line.unit_price, count=line.count)
            for line in lines
        ])
        # UPDATE ... SET quantity = quantity - n (in SQL, like add_to_cart's F()).
        # It can't go below 0: we checked above while holding the lock (and Postgres would
        # refuse it anyway: PositiveIntegerField adds a CHECK (quantity >= 0) to the column).
        for line in lines:
            Product.objects.filter(pk=line.product_id).update(quantity=F('quantity') - line.count)
        # Only the lines just ordered (hidden ones stay)
        CartItem.objects.filter(pk__in=[line.pk for line in lines]).delete()

    # After the block = after COMMIT. An email can't be rolled back, so it must never be sent
    # for an order that might still be undone. Phase 5.5 moves this into a Celery task started
    # with transaction.on_commit(), so a slow or failing mail server can't slow down or break
    # the request.
    send_order_confirmation(order)
    return order


# One small function on purpose: Phase 5.5 turns it into a @shared_task.
def send_order_confirmation(order):
    lines = '\n'.join(f'{item.count} x {item.product_name}: {item.line_total}' for item in order.items.all())
    message = (
        'Thank you for your order!\n\n'
        f'{lines}\n\n'
        f'Total: {order.total}\n'
        'Payment: cash on delivery\n'
        f'Shipping to: {order.street}, {order.city}\n'
    )
    send_mail(f'Your RKO Store order #{order.pk}', message, None, [order.user.email])


# PATCH /api/admin/orders/<id>/status/: any move Order.can_change_to() allows.
# tracking_number is saved only when moving to Shipped (ignored otherwise).
def change_order_status(order, new_status, tracking_number=''):
    return _move(order, new_status, tracking_number=tracking_number)


# POST /api/orders/<id>/cancel/: the customer may cancel only while the order is Pending.
# Phase 5.5's Beat job cancels old Pending orders with change_order_status(order, CANCELED).
def cancel_order(order):
    return _move(order, Order.Status.CANCELED, only_from=Order.Status.PENDING)


def _move(order, new_status, tracking_number='', only_from=None):
    with transaction.atomic():
        # Lock the order row and read it fresh: two admins canceling at the same moment
        # must not return the stock twice. The second one waits, then sees "canceled".
        order = Order.objects.select_for_update().get(pk=order.pk)
        if (only_from and order.status != only_from) or not order.can_change_to(new_status):
            raise ValidationError(
                {'status': [f'An order that is {order.status} can\'t become {new_status}.']},
                code='invalid_transition',
            )

        if new_status == Order.Status.CANCELED:
            # Give the stock back. order_by('product_id'): same lock order as checkout.
            for item in order.items.order_by('product_id'):
                Product.objects.filter(pk=item.product_id).update(quantity=F('quantity') + item.count)
        if new_status == Order.Status.SHIPPED:
            order.shipped_date = timezone.now()
            order.tracking_number = tracking_number

        order.status = new_status
        order.save(update_fields=['status', 'shipped_date', 'tracking_number', 'updated_at'])
    return order

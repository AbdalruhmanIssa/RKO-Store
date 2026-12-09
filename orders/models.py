from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from catalog.models import Product


# Plain models.Model, NOT BaseModel: BaseModel's `status` is active/inactive, and an order
# has its own status (pending/approved...). Two fields can't share the name `status`.
class Order(models.Model):
    # Values are stored lowercase in the DB and sent as-is in JSON ("pending").
    # Same order as AY Shop's OrderStatusEnum.
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        CANCELED = 'canceled', 'Canceled'
        APPROVED = 'approved', 'Approved'
        SHIPPED = 'shipped', 'Shipped'
        DELIVERED = 'delivered', 'Delivered'

    # Cash only for now (Stripe dropped). A second payment method = one more line here
    # + a migration; nothing else in the model changes.
    class PaymentMethod(models.TextChoices):
        CASH = 'cash', 'Cash'

    # The allowed status moves (one shared dict, read-only; never change it at runtime).
    # Inside the class body `Status` is already defined above, so no `Order.` prefix.
    #   pending ──► approved ──► shipped ──► delivered
    #      │            │
    #      └──► canceled ◄┘
    TRANSITIONS = {
        Status.PENDING: {Status.APPROVED, Status.CANCELED},
        Status.APPROVED: {Status.SHIPPED, Status.CANCELED},
        Status.SHIPPED: {Status.DELIVERED},
        Status.CANCELED: set(),       # final: an empty SET ({} would be an empty dict)
        Status.DELIVERED: set(),      # final
    }

    # PROTECT: a user with orders can't be deleted (block them with is_active=False instead).
    # Orders are financial records; CASCADE would silently erase them.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    # Copied from the cart total at checkout. Stored, not computed: it's what the customer
    # agreed to pay, and lists/reports can read it without joining the items.
    # >= 0, not > 0: a 100% discount gives a free product.
    total = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    # Copied from the profile at checkout (a snapshot: moving house later doesn't change old orders)
    city = models.CharField(max_length=100)
    street = models.CharField(max_length=255)
    # null until the order is Shipped (set by the status service, never by the client)
    shipped_date = models.DateTimeField(null=True, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # newest first; id instead of created_at because two orders can share a timestamp
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(condition=Q(total__gte=0), name='order_total_gte_0'),
        ]

    def __str__(self):
        return f'Order #{self.pk}'

    # May this order move from its current status to new_status? A pure rule: no DB, no user.
    # The services (orders/services.py) call it before doing the work (= a domain method on
    # an EF entity, called by OrderService). A method can't see class-body names, hence self.
    # .get(..., set()): an unknown status means "no moves", not a KeyError.
    def can_change_to(self, new_status):
        return new_status in self.TRANSITIONS.get(self.status, set())


class OrderItem(models.Model):
    # CASCADE: the lines are part of their order (deleting an order deletes its lines).
    # related_name='items': order.items.all()
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    # PROTECT: a product that was sold can't be deleted (deactivate it instead). The global
    # exception handler (common/exceptions.py) turns the ProtectedError into a 400.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items')
    # Copied at checkout, like price: renaming the product later doesn't rewrite old orders
    product_name = models.CharField(max_length=200)
    # The UNIT price the customer paid: Product.final_price (discount applied) at checkout time.
    # Never read from the product again.
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    count = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ['id']
        constraints = [
            # one line per product per order (the cart has the same rule per user)
            models.UniqueConstraint(fields=['order', 'product'], name='order_item_unique_order_product'),
            models.CheckConstraint(condition=Q(count__gte=1), name='order_item_count_gte_1'),
            models.CheckConstraint(condition=Q(price__gte=0), name='order_item_price_gte_0'),
        ]

    def __str__(self):
        return f'{self.count} x {self.product_name}'

    # Not stored: price and count never change after checkout, so this can't drift.
    # (The cart had to compute it in SQL because its price comes from the product.)
    @property
    def line_total(self):
        return self.price * self.count

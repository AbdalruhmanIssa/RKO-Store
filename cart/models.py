from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q, Sum
from django.db.models.functions import Round

from catalog.models import Product


# Module level, ABOVE CartItem (same rule as ProductQuerySet).
# Step 2 (yours): add visible(), with_totals() and total() here.
class CartItemQuerySet(models.QuerySet):
    def visible(self):
        
        return self.filter(product__in=Product.objects.visible())

    def with_totals(self):
        return self.annotate(
            unit_price=Round(F('product__price') * (100 - F('product__discount')) / 100, 2),
            line_total=F('unit_price') * F('count'),
        )

    def total(self):
        
        return self.aggregate(total=Sum('line_total'))['total'] or Decimal('0.00')


class CartItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart_items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_items')
    count = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    # = DbSet<CartItem> with CartItemQuerySet's methods: CartItem.objects.visible() etc.
    objects = CartItemQuerySet.as_manager()

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='cart_item_unique_user_product'),
            models.CheckConstraint(condition=Q(count__gte=1), name='cart_item_count_gte_1'),
        ]

    def __str__(self):
        return f'{self.count} x {self.product}'

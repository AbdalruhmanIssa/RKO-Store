from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from catalog.models import Product


# Plain models.Model, not BaseModel: a review has no active/inactive switch.
# (= AY Shop's Review entity: UserId, ProductId, Rate, Comment, ReviewDate.)
class Review(models.Model):
    # CASCADE on both: a review is part of its product and of its author. In practice neither
    # can be deleted while it has reviews: reviewing needs a delivered order, and orders PROTECT
    # both the user and the product.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    # SmallInteger: 1 to 5 fits in 2 bytes. The validators feed the serializer (400 for 0 or 6);
    # the CheckConstraint below stops bad values that skip the serializer.
    rate = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # newest first (id, not created_at: two reviews can share a timestamp)
        ordering = ['-id']
        constraints = [
            # one review per customer per product. The service checks this first to give a clean
            # 400; the constraint is the last line of defence (= a unique index in EF Core).
            models.UniqueConstraint(fields=['user', 'product'], name='review_unique_user_product'),
            models.CheckConstraint(condition=Q(rate__gte=1) & Q(rate__lte=5), name='review_rate_1_5'),
        ]

    def __str__(self):
        return f'{self.rate}/5 for {self.product_id} by {self.user_id}'

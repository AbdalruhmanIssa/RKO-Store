# Business rules for reviews (= AY Shop's ReviewService.AddReviewAsync).
#
# Split of the checks (the Phase 6 lesson):
#   serializer -> the SHAPE of the input: rate is a whole number 1-5, comment <= 2000 chars.
#                 Needs nothing but the request body.
#   service    -> the RULES: did this user receive this product? Already reviewed it?
#                 Need the database and the user, and must hold for any caller (API, admin, shell).
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Avg, Count
from rest_framework.exceptions import ValidationError

from catalog.models import Product
from orders.models import Order
from reviews.models import Review


# POST /api/products/<id>/reviews/
def add_review(user, product, rate, comment=''):
    with transaction.atomic():
        # Lock the product row until COMMIT. Reviews of one product then run one at a time:
        #  - a double click can't pass the "already reviewed" check twice;
        #  - each recalculation below sees every review saved before it, so two reviews at the
        #    same moment can't each write an average that misses the other one.
        product = Product.objects.select_for_update().get(pk=product.pk)

        if not has_received(user, product):
            raise ValidationError(
                {'product': ['You can review a product only after your order with it is delivered.']},
                code='not_delivered',
            )
        if Review.objects.filter(user=user, product=product).exists():
            raise ValidationError({'product': ['You have already reviewed this product.']},
                                  code='already_reviewed')

        review = Review.objects.create(user=user, product=product, rate=rate, comment=comment)
        update_product_rate(product)
    return review


# The Django admin's delete (moderation). The API has no delete endpoint.
def delete_review(review):
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=review.product_id)
        review.delete()
        update_product_rate(product)


# EXISTS (SELECT 1 FROM orders JOIN items WHERE user = ... AND status = 'delivered' AND product = ...)
# items__product follows the reverse FK Order -> OrderItem (= .Any(o => o.Items.Any(...)) in LINQ).
def has_received(user, product):
    return Order.objects.filter(user=user, status=Order.Status.DELIVERED, items__product=product).exists()


# Recalculate both numbers from the reviews table (never "old average + new rate": that drifts,
# and it can't handle a delete). One aggregate query: SELECT AVG(rate), COUNT(id) ...
def update_product_rate(product):
    stats = Review.objects.filter(product=product).aggregate(average=Avg('rate'), count=Count('id'))
    # AVG of no rows is NULL -> None. Avg returns a float: through str() so 4.666... becomes an
    # exact Decimal, then rounded half up like the prices (4.67, not banker's rounding).
    average = Decimal(str(stats['average'] or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    # .update() is one UPDATE that skips save(): updated_at (auto_now) stays as it was, because
    # a new review isn't an edit of the product.
    Product.objects.filter(pk=product.pk).update(rate=average, reviews_count=stats['count'])

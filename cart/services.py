# Business rules for the cart (= AY Shop's CartService).
# Step 3 (yours): add_to_cart(user, product, count=1)
from django.db.models import F
from rest_framework.exceptions import ValidationError

from cart.models import CartItem


def add_to_cart(user, product, count=1):
    cart_item = CartItem.objects.filter(user=user, product=product)
    already = cart_item.values_list('count', flat=True).first() or 0
    if already + count > product.quantity:
        raise ValidationError(
            {'count': [f'Only {product.quantity} count; you already have in cart {already}.']},
            code='out_of_stock',
        )
    # SQL: UPDATE ... SET seats = seats + %s   -> returns how many rows changed
    if not cart_item.update(count=F('count') + count):
        return CartItem.objects.create(user=user, product=product, count=count)
    return cart_item.get()   # .update() doesn't refresh Python objects: read it again
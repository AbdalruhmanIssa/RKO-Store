# Business rules for the cart (= AY Shop's CartService).
from django.db.models import F
from rest_framework.exceptions import ValidationError

from cart.models import CartItem


# POST /api/cart/: ADDS to the count (a new line if the product isn't in the cart yet).
def add_to_cart(user, product, count=1):
    # a queryset of zero or one line (the (user, product) pair is unique)
    lines = CartItem.objects.filter(user=user, product=product)
    already = lines.values_list('count', flat=True).first() or 0
    if already + count > product.quantity:
        raise ValidationError(
            {'count': [f'Only {product.quantity} in stock; you already have {already} in your cart.']},
            code='out_of_stock',
        )
    # SQL: UPDATE ... SET count = count + %s   -> returns how many rows changed
    if not lines.update(count=F('count') + count):
        return CartItem.objects.create(user=user, product=product, count=count)
    return lines.get()   # .update() doesn't refresh Python objects: read it again


# PATCH /api/cart/<id>/: SETS the count. No F() needed: the new value doesn't depend on the
# old one, so the last write wins, which is what "set to 5" means.
def change_count(item, count):
    # item.product is already loaded (get_queryset() uses select_related('product'))
    if count > item.product.quantity:
        raise ValidationError(
            {'count': [f'Only {item.product.quantity} in stock.']},
            code='out_of_stock',
        )
    item.count = count
    item.save(update_fields=['count'])   # UPDATE ... SET count = %s, no other column
    return item


# DELETE /api/cart/clear/: every line of this user, hidden products' lines included
# (the customer can't see those, so can't remove them one by one).
def clear_cart(user):
    # .delete() on a queryset = one DELETE ... WHERE user_id = %s (= EF's ExecuteDeleteAsync);
    # it returns (total rows deleted, {model label: rows})
    deleted, _ = CartItem.objects.filter(user=user).delete()
    return deleted

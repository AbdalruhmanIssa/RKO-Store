from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from cart.models import CartItem
from catalog.models import Product


# One cart line (= AY Shop's CartResponse).
class CartItemSerializer(serializers.ModelSerializer):
    # source='product.name' follows the FK: the view must select_related('product') (no N+1)
    product_name = serializers.CharField(source='product.name', read_only=True)
    # Not model fields: they are annotated by CartItemQuerySet.with_totals()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'product_name', 'count', 'unit_price', 'line_total']


# The whole cart (= AY Shop's CartResponseSummary). A plain Serializer used for OUTPUT only:
# CartSerializer({'items': queryset, 'total': Decimal}).data
# The total goes through a DecimalField so it comes out as a string ("1999.98") like the
# line prices; a raw Decimal in a Response would be rendered as a float.
# many=False (docs only): GET /api/cart/ is the `list` action, and the docs generator assumes
# a list action returns an ARRAY. This one returns ONE object, so say so.
@extend_schema_serializer(many=False)
class CartSerializer(serializers.Serializer):
    items = CartItemSerializer(many=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)


# INPUT for POST /api/cart/ (a plain Serializer = an input DTO, like ForgotPasswordSerializer).
class AddToCartSerializer(serializers.Serializer):
    # queryset=visible(): a hidden product (inactive, or inactive category/brand) gets the SAME
    # 400 as an id that doesn't exist: {"product": ["Invalid pk \"7\" - object does not exist."]}
    # validated_data['product'] is the Product object, not the id.
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.visible())
    count = serializers.IntegerField(min_value=1, default=1)


# INPUT for PATCH /api/cart/<id>/: only the new count. The product of a line never changes
# (any other key in the body, like "product", is ignored). min_value=1: 0 -> 400, use DELETE.
class ChangeCountSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=1)

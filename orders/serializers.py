from rest_framework import serializers

from orders.models import Order, OrderItem


# One line of an order (output only). Every value is the copy made at checkout.
class OrderItemSerializer(serializers.ModelSerializer):
    # a @property on the model, not a field: declare it so DRF knows it's a decimal
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ['product', 'product_name', 'price', 'count', 'line_total']


# The customer's view of an order (output only: checkout takes no body).
class OrderSerializer(serializers.ModelSerializer):
    # the reverse FK, nested: the view must prefetch_related('items') (no N+1)
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = ['id', 'status', 'payment_method', 'total', 'city', 'street',
                  'shipped_date', 'tracking_number', 'created_at', 'items']
        read_only_fields = fields


# The admin's view: the same, plus who ordered it.
class AdminOrderSerializer(OrderSerializer):
    user_email = serializers.EmailField(source='user.email', read_only=True)

    class Meta(OrderSerializer.Meta):
        fields = ['id', 'user', 'user_email'] + OrderSerializer.Meta.fields[1:]
        read_only_fields = fields


# INPUT for PATCH /api/admin/orders/<id>/status/.
# ChoiceField: an unknown status ("lost") is a 400 before the service runs.
class ChangeStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
    tracking_number = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')

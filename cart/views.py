from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from cart import services
from cart.models import CartItem
from cart.serializers import AddToCartSerializer, CartItemSerializer, CartSerializer
from common.permissions import IsCustomer


# GenericViewSet + mixins = pick only the actions you want (ModelViewSet = all of them).
# ListModelMixin -> GET /api/cart/ (url name 'cart-list'). More mixins come in step 4.
class CartViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    # ONE line: get_serializer() (used by update in step 4) must describe a single CartItem.
    # The whole cart {items, total} is built by hand in list() with CartSerializer.
    serializer_class = CartItemSerializer
    permission_classes = [IsCustomer]

    # Step 2 (yours): get_queryset() and list()
    def get_queryset(self):
        return (CartItem.objects.filter(user=self.request.user)
                .visible().select_related('product').with_totals())

    def list(self, request, *args, **kwargs):
        items = self.get_queryset()
        return Response(CartSerializer({'items': items, 'total': items.total()}).data)

    # POST /api/cart/ {product, count}. The router sends POST to a method named create().
    # Same shape as ResetPasswordView.post: input serializer -> service -> response.
    def create(self, request, *args, **kwargs):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)            # 400: missing/hidden product, count < 1
        item = services.add_to_cart(request.user, **serializer.validated_data)   # 400: over stock
        # Read the line back through get_queryset() so it has unit_price and line_total
        line = self.get_queryset().get(pk=item.pk)
        return Response(CartItemSerializer(line).data, status=status.HTTP_201_CREATED)

from rest_framework import mixins, viewsets
from rest_framework.response import Response
from cart.models import CartItem
from cart.serializers import CartSerializer
from common.permissions import IsCustomer


# GenericViewSet + mixins = pick only the actions you want (ModelViewSet = all of them).
# ListModelMixin -> GET /api/cart/ (url name 'cart-list'). More mixins come in steps 3 and 4.
class CartViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = CartSerializer
    permission_classes = [IsCustomer]

    # Step 2 (yours): get_queryset() and list()
    def get_queryset(self):
        return (CartItem.objects.filter(user=self.request.user)
                .visible().select_related('product').with_totals())

    def list(self, request, *args, **kwargs):
        items = self.get_queryset()
        return Response(CartSerializer({'items': items, 'total': items.total()}).data)
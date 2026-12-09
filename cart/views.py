from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from cart import services
from cart.models import CartItem
from cart.serializers import AddToCartSerializer, CartItemSerializer, CartSerializer, ChangeCountSerializer
from common.permissions import IsCustomer


# GenericViewSet + mixins = pick only the actions you want (ModelViewSet = all of them).
# ListModelMixin    -> GET    /api/cart/       (url name 'cart-list')
# DestroyModelMixin -> DELETE /api/cart/<id>/  (url name 'cart-detail'): get_object() + delete() -> 204
# create() and partial_update() are written by hand below (POST / PATCH).
# clear() is an extra action: DELETE /api/cart/clear/ (url name 'cart-clear').
# No update() method -> PUT is 405; no retrieve() -> GET /api/cart/<id>/ is 405.
class CartViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    # ONE line: get_serializer() (used by update in step 4) must describe a single CartItem.
    # The whole cart {items, total} is built by hand in list() with CartSerializer.
    serializer_class = CartItemSerializer
    permission_classes = [IsCustomer]

    # Step 2 (yours): get_queryset() and list()
    def get_queryset(self):
        # drf-spectacular calls get_queryset() with no logged-in user while building the docs
        # (to learn the model behind <pk>). An empty queryset of the right model is enough.
        if getattr(self, 'swagger_fake_view', False):
            return CartItem.objects.none()
        return (CartItem.objects.filter(user=self.request.user)
                .visible().select_related('product').with_totals())

    # @extend_schema only changes the DOCS (= [ProducesResponseType] / [Consumes] in ASP.NET).
    # Needed where the code doesn't use serializer_class the usual way: the docs would guess wrong.
    @extend_schema(responses=CartSerializer)
    def list(self, request, *args, **kwargs):
        items = self.get_queryset()
        return Response(CartSerializer({'items': items, 'total': items.total()}).data)

    # POST /api/cart/ {product, count}. The router sends POST to a method named create().
    # Same shape as ResetPasswordView.post: input serializer -> service -> response.
    @extend_schema(request=AddToCartSerializer, responses={201: CartItemSerializer})
    def create(self, request, *args, **kwargs):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)            # 400: missing/hidden product, count < 1
        item = services.add_to_cart(request.user, **serializer.validated_data)   # 400: over stock
        # Read the line back through get_queryset() so it has unit_price and line_total
        line = self.get_queryset().get(pk=item.pk)
        return Response(CartItemSerializer(line).data, status=status.HTTP_201_CREATED)

    # PATCH /api/cart/<id>/ {count}: SETS the count (not adds), so sending it twice is harmless.
    # The docs mark every PATCH field optional (DRF's default for PATCH); count is required here
    @extend_schema(request=ChangeCountSerializer, responses=CartItemSerializer,
                   description='Sets the count (it does not add to it). `count` is required, 1 or more.')
    def partial_update(self, request, *args, **kwargs):
        # get_object() searches INSIDE get_queryset(): another user's line, or a line whose
        # product is now hidden -> 404. Nothing extra to write for that.
        item = self.get_object()
        serializer = ChangeCountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)            # 400: missing, < 1, not a number
        services.change_count(item, serializer.validated_data['count'])   # 400: over stock
        line = self.get_queryset().get(pk=item.pk)           # fresh unit_price / line_total
        return Response(CartItemSerializer(line).data)

    # detail=False: a URL on the whole collection (/api/cart/clear/), not on one line (no <pk>).
    # url_path defaults to the method name; url name = '<basename>-<url_name>' = 'cart-clear'.
    # The router lists detail=False routes BEFORE /api/cart/<pk>/, so 'clear' is never taken as a pk.
    # C#: [HttpDelete("clear")] on the controller.
    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=['delete'])
    def clear(self, request):
        # request.user, not get_queryset(): get_queryset() hides lines of hidden products,
        # and clear must remove those too
        services.clear_cart(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

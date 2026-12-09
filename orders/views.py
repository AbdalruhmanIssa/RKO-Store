from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common.pagination import StandardPagination
from common.permissions import IsAdminRole, IsCustomer
from orders import services
from orders.models import Order
from orders.serializers import AdminOrderSerializer, ChangeStatusSerializer, OrderSerializer


# Customer endpoints (IsCustomer: anonymous 401, admin 403):
#   POST /api/orders/              checkout          (url name 'order-list')
#   GET  /api/orders/              my orders, newest first, paginated
#   GET  /api/orders/<id>/         one of mine       (url name 'order-detail'); others' -> 404
#   POST /api/orders/<id>/cancel/  cancel if Pending (url name 'order-cancel')
# No update()/destroy(): PUT/PATCH/DELETE are 405. Orders change only through the services.
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = OrderSerializer
    permission_classes = [IsCustomer]
    pagination_class = StandardPagination

    # Per request: only this user's orders. get_object() searches inside it -> 404, not 403.
    def get_queryset(self):
        # the docs generator calls this with no logged-in user (see CartViewSet)
        if getattr(self, 'swagger_fake_view', False):
            return Order.objects.none()
        return Order.objects.filter(user=self.request.user).prefetch_related('items')

    # Checkout: no body, everything comes from the cart and the profile.
    # request=None: without it the docs would show OrderSerializer as the body to send.
    @extend_schema(request=None, responses={201: OrderSerializer})
    def create(self, request, *args, **kwargs):
        order = services.checkout(request.user)   # 400: empty_cart, address_required, out_of_stock
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        order = services.cancel_order(self.get_object())   # 400 invalid_transition if not Pending
        return Response(OrderSerializer(order).data)


# Admin endpoints (IsAdminRole):
#   GET   /api/admin/orders/?status=shipped   every order, paginated, filter by status
#   GET   /api/admin/orders/<id>/
#   PATCH /api/admin/orders/<id>/status/      {status, tracking_number?}  (url name 'admin-order-status')
class AdminOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Order.objects.select_related('user').prefetch_related('items')
    serializer_class = AdminOrderSerializer
    permission_classes = [IsAdminRole]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend]
    # ?status=shipped; an unknown value ("?status=lost") is a 400 (it's a choices field)
    filterset_fields = ['status']

    # The method isn't named `status`: that would hide rest_framework's `status` module
    # inside this class. url_path / url_name give it the short URL and name anyway.
    # The docs mark every PATCH field optional (DRF's default for PATCH); this view validates
    # the whole body, so the description says what is really required.
    @extend_schema(request=ChangeStatusSerializer, responses=AdminOrderSerializer,
                   description='`status` is required. `tracking_number` is saved only with `shipped`.')
    @action(detail=True, methods=['patch'], url_path='status', url_name='status')
    def change_status(self, request, pk=None):
        serializer = ChangeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        # 400 invalid_transition from the service (e.g. delivered -> pending)
        order = services.change_order_status(self.get_object(), data['status'], data['tracking_number'])
        return Response(AdminOrderSerializer(order).data)

from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import filters, generics, mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import services as accounts_services
from accounts.models import User
from accounts.serializers import (AdminUserSerializer, ChangeRoleSerializer, ForgotPasswordSerializer,
                                  ProfileSerializer, RegisterSerializer, ResetPasswordSerializer)
from common.pagination import StandardPagination
from common.permissions import CanManageUser, IsAdminRole, IsSuperAdmin


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def perform_create(self, serializer):
        serializer.instance = accounts_services.register_user(serializer.validated_data)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch']

    def get_object(self):
        return self.request.user


# The {"detail": "..."} reply of the two password views, described for the docs only.
MESSAGE = inline_serializer(name='Message', fields={'detail': serializers.CharField()})


# A plain APIView has no serializer_class, so the docs can't guess its body: say it here.
class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ForgotPasswordSerializer, responses=MESSAGE)
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        accounts_services.request_password_reset(serializer.validated_data['email'])
        return Response({'detail': 'If this email is registered, a reset-pass link is on its way.'})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ResetPasswordSerializer, responses=MESSAGE)
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        accounts_services.reset_password(serializer.validated_data['user'], serializer.validated_data['new_password'])
        return Response({'detail': 'Your password has been reset. You can log in now.'})


# Admin endpoints (= AY Shop's Admin/UsersController):
#   GET   /api/admin/users/?role=&is_active=&search=   every user, paginated
#   GET   /api/admin/users/<id>/
#   POST  /api/admin/users/<id>/block/      (url name 'admin-user-block')
#   POST  /api/admin/users/<id>/unblock/    (url name 'admin-user-unblock')
#   PATCH /api/admin/users/<id>/role/       {role}  SuperAdmin only (url name 'admin-user-role')
# No create/update/destroy: users register themselves, and a user with orders can't be deleted
# (Order.user is PROTECT). Blocking is the "delete" here.
class AdminUserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = User.objects.order_by('id')
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminRole]
    pagination_class = StandardPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['role', 'is_active']             # ?role=admin  ?is_active=false
    search_fields = ['email', 'username', 'full_name']   # ?search=ali (icontains on each, OR-ed)

    # Permissions per action, on top of IsAdminRole (= [Authorize(Policy=...)] per action).
    # CanManageUser is an OBJECT permission: it runs inside get_object(), once the target user
    # is loaded, so an unknown id is still a 404 and a user above you is a 403.
    def get_permissions(self):
        if self.action in ('block', 'unblock'):
            return [IsAdminRole(), CanManageUser()]
        if self.action == 'change_role':
            return [IsSuperAdmin(), CanManageUser()]
        return [IsAdminRole()]

    @extend_schema(request=None, responses=AdminUserSerializer)
    @action(detail=True, methods=['post'])
    def block(self, request, pk=None):
        return Response(AdminUserSerializer(accounts_services.block_user(self.get_object())).data)

    @extend_schema(request=None, responses=AdminUserSerializer)
    @action(detail=True, methods=['post'])
    def unblock(self, request, pk=None):
        return Response(AdminUserSerializer(accounts_services.unblock_user(self.get_object())).data)

    # The URL is .../role/ but the method isn't named `role`, to read as a verb (like
    # AdminOrderViewSet.change_status). get_object() first: a user above you is a 403 even
    # with a bad body.
    @extend_schema(request=ChangeRoleSerializer, responses=AdminUserSerializer)
    @action(detail=True, methods=['patch'], url_path='role', url_name='role')
    def change_role(self, request, pk=None):
        user = self.get_object()
        serializer = ChangeRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = accounts_services.change_role(user, serializer.validated_data['role'])
        return Response(AdminUserSerializer(user).data)

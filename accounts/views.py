from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import services as accounts_services
from accounts.serializers import (ForgotPasswordSerializer, ProfileSerializer, RegisterSerializer,
                                  ResetPasswordSerializer)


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

from rest_framework import generics
from rest_framework.permissions import AllowAny

from accounts import services as accounts_services
from accounts.serializers import RegisterSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def perform_create(self, serializer):
        serializer.instance = accounts_services.register_user(serializer.validated_data)


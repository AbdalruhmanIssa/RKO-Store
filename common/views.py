from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.response import Response

from common import services


# A mixin = a small class that adds ONE feature to any class that lists it as a parent.
# C#: no direct equivalent; closest is a base controller with a shared action, but Python
# can inherit from several classes, so a viewset picks features: (ToggleStatusMixin, ModelViewSet).
# Put mixins BEFORE the main base class: Python looks up methods left to right (the MRO).
#
# Works for any model that inherits BaseModel (it has .status and .Status).
class ToggleStatusMixin:
    # The router finds @action methods on parent classes too, so every viewset using
    # this mixin gets PATCH /<prefix>/<pk>/toggle-status/ (url name '<basename>-toggle-status').
    # request=None: the docs would otherwise show the full serializer as the body; nothing is sent
    @extend_schema(request=None)
    @action(detail=True, methods=['patch'], url_path='toggle-status')
    def toggle_status(self, request, pk=None):
        obj = self.get_object()           # 404 if missing, and runs the permission checks
        services.toggle_status(obj)
        return Response(self.get_serializer(obj).data)

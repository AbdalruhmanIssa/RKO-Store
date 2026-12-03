
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from catalog.models import Category,Brand
from catalog.serializers import AdminCategorySerializer, CategorySerializer,BrandSerializer
from common import services
from common.permissions import IsAdminRole

# Create your views here.CONTROLLER
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.active()
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]
    
class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Brand.objects.active()
    serializer_class = BrandSerializer
    permission_classes = [permissions.AllowAny]


class AdminCategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = AdminCategorySerializer
    permission_classes = [IsAdminRole]


   

    @action(detail=True, methods=['patch'],url_path='toggle-status')
    def toggle_status(self, request, pk=None):
        category = self.get_object()
        services.toggle_status(category)                             
        return Response(self.get_serializer(category).data)


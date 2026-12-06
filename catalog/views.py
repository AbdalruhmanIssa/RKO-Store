
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from catalog.models import Brand, Category, Product
from catalog.serializers import (AdminBrandSerializer, AdminCategorySerializer, BrandSerializer,
                                 CategorySerializer, ProductSerializer)
from common import services
from common.permissions import IsAdminRole
from catalog import services as catalog_services

# Create your views here.CONTROLLER
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.active()
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]
    
class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Brand.objects.active()
    serializer_class = BrandSerializer
    permission_classes = [permissions.AllowAny]


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    # select_related = JOIN for FKs (category, brand); prefetch_related = 1 extra query for the reverse FK (images)
    queryset = Product.objects.visible().select_related('category', 'brand').prefetch_related('images')
    serializer_class = ProductSerializer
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


class AdminBrandViewSet(viewsets.ModelViewSet):
    queryset = Brand.objects.all()
    serializer_class = AdminBrandSerializer
    permission_classes = [IsAdminRole]

    def perform_destroy(self, instance):
        return catalog_services.delete_brand(instance)
    def perform_update(self, serializer):
        return catalog_services.update_brand(serializer.instance,serializer.validated_data)

    @action(detail=True, methods=['patch'], url_path='toggle-status')
    def toggle_status(self, request, pk=None):
        brand = self.get_object()
        services.toggle_status(brand)
        return Response(self.get_serializer(brand).data)



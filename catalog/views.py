
from rest_framework import permissions, viewsets
from catalog.models import Brand, Category, Product
from catalog.serializers import (AdminBrandSerializer, AdminCategorySerializer, AdminProductSerializer,
                                 BrandSerializer, CategorySerializer, ProductSerializer)
from common.permissions import IsAdminRole
from common.views import ToggleStatusMixin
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


# ToggleStatusMixin first: it adds the toggle-status action (see common/views.py)
class AdminCategoryViewSet(ToggleStatusMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = AdminCategorySerializer
    permission_classes = [IsAdminRole]


class AdminBrandViewSet(ToggleStatusMixin, viewsets.ModelViewSet):
    queryset = Brand.objects.all()
    serializer_class = AdminBrandSerializer
    permission_classes = [IsAdminRole]

    def perform_destroy(self, instance):
        return catalog_services.delete_brand(instance)
    def perform_update(self, serializer):
        return catalog_services.update_brand(serializer.instance,serializer.validated_data)


class AdminProductViewSet(ToggleStatusMixin, viewsets.ModelViewSet):
    # all(), not visible(): admins must see inactive products and products in inactive categories
    queryset = Product.objects.select_related('category', 'brand').prefetch_related('images')
    serializer_class = AdminProductSerializer
    permission_classes = [IsAdminRole]
    # Step 4b: perform_create -> create_product service (extra images)
    # Step 4c: perform_destroy -> delete_product service (file cleanup)

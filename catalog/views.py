
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from catalog.models import Brand, Category, Product
from catalog.serializers import (AdminBrandSerializer, AdminCategorySerializer, AdminProductSerializer,
                                 BrandSerializer, CategorySerializer, ProductSerializer)
from common.permissions import IsAdminRole
from common.views import ToggleStatusMixin
from catalog import services as catalog_services
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, status, viewsets   # filters = DRF's SearchFilter / OrderingFilter
from catalog.filters import ProductFilter
from common.pagination import StandardPagination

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
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['name']
    ordering_fields = ['price', 'name', 'created_at', 'rate']   # ?ordering=-rate: best rated first
    pagination_class = StandardPagination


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
    pagination_class= StandardPagination

    # The service creates a NEW object, so point serializer.instance at it:
    # the 201 response is built from serializer.instance (id, images...)
    def perform_create(self, serializer):
        serializer.instance = catalog_services.create_product(serializer.validated_data)

    # PATCH/PUT: replacing main_image deletes the old file; uploaded_images adds images
    def perform_update(self, serializer):
        serializer.instance = catalog_services.update_product(serializer.instance, serializer.validated_data)

    # DELETE: row + main file + every extra image file
    def perform_destroy(self, instance):
        catalog_services.delete_product(instance)

    # DELETE /api/admin/products/<pk>/images/<image_id>/  (url name 'admin-product-delete-image')
    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=['delete'], url_path=r'images/(?P<image_id>\d+)')
    def delete_image(self, request, pk=None, image_id=None):
        product = self.get_object()
        # Look the image up THROUGH the product: another product's image id -> 404
        image = get_object_or_404(product.images, id=image_id)
        catalog_services.delete_product_image(image)
        return Response(status=status.HTTP_204_NO_CONTENT)

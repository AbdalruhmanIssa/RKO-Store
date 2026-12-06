from django.urls import path, include
from . import views
from rest_framework.routers import DefaultRouter


router = DefaultRouter()
router.register(r'categories', views.CategoryViewSet, basename='category')
router.register(r'admin/categories', views.AdminCategoryViewSet, basename='admin-category')
router.register(r'brands', views.BrandViewSet, basename='brand')
router.register(r'admin/brands', views.AdminBrandViewSet, basename='admin-brand')
router.register(r'products', views.ProductViewSet, basename='product')
router.register(r'admin/products', views.AdminProductViewSet, basename='admin-product')
urlpatterns = router.urls
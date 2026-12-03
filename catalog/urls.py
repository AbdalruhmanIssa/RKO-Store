from django.urls import path, include
from . import views
from rest_framework.routers import DefaultRouter


router = DefaultRouter()
router.register(r'categories', views.CategoryViewSet, basename='category')
router.register(r'admin/categories', views.AdminCategoryViewSet, basename='admin-category')
router.register(r'brands', views.BrandViewSet, basename='brand')
urlpatterns = router.urls
from django.urls import path, include
from . import views
from rest_framework.routers import DefaultRouter


router = DefaultRouter()
router.register(r'categories', views.CategoryViewSet, basename='category')
router.register(r'admin/categories', views.AdminCategoryViewSet, basename='admin-category')

urlpatterns = router.urls
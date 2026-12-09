from rest_framework.routers import DefaultRouter

from orders import views

router = DefaultRouter()
# OrderViewSet has get_queryset() and no queryset attribute, so basename is required
router.register(r'orders', views.OrderViewSet, basename='order')
router.register(r'admin/orders', views.AdminOrderViewSet, basename='admin-order')
urlpatterns = router.urls

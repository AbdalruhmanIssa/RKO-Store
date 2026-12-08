from rest_framework.routers import DefaultRouter

from cart import views

router = DefaultRouter()
# No queryset attribute on the viewset (get_queryset instead), so basename is required
router.register(r'cart', views.CartViewSet, basename='cart')
urlpatterns = router.urls

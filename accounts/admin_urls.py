from rest_framework.routers import DefaultRouter

from accounts.views import AdminUserViewSet

# Mounted under 'api/' in config/urls.py: /api/admin/users/...
# Its own file because accounts/urls.py is mounted under 'api/auth/'.
router = DefaultRouter()
router.register(r'admin/users', AdminUserViewSet, basename='admin-user')
urlpatterns = router.urls

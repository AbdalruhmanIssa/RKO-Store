from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

# Mounted under 'api/auth/' in config/urls.py, so these become
# /api/auth/login/ and /api/auth/refresh/.
urlpatterns = [
    path('login/', TokenObtainPairView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
]

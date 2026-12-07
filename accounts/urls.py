from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.views import RegisterView,MeView,ForgotPasswordView

# Mounted under 'api/auth/' in config/urls.py, so these become
# /api/auth/login/ and /api/auth/refresh/.
urlpatterns = [
    path('login/', TokenObtainPairView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('me/', MeView.as_view(), name='auth-me'),
    path('password/forgot/', ForgotPasswordView.as_view(), name='auth-password-forgot'),

]

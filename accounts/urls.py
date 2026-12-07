from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.views import ForgotPasswordView, MeView, RegisterView, ResetPasswordView

# Mounted under 'api/auth/' in config/urls.py, so these become /api/auth/login/,
# /api/auth/refresh/, /api/auth/register/, /api/auth/me/,
# /api/auth/password/forgot/ and /api/auth/password/reset/.
urlpatterns = [
    path('login/', TokenObtainPairView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('me/', MeView.as_view(), name='auth-me'),
    path('password/forgot/', ForgotPasswordView.as_view(), name='auth-password-forgot'),
    path('password/reset/', ResetPasswordView.as_view(), name='auth-password-reset'),
]

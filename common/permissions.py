from rest_framework.permissions import BasePermission

from accounts.models import User

class IsAdminRole(BasePermission):
    """
    Custom permission to only allow admin users to access certain views.
    """

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and (request.user.role == User.Role.ADMIN or request.user.role == User.Role.SUPERADMIN)

class IsCustomer(BasePermission):
    """
    Custom permission to only allow customer users to access certain views.
    """

    def has_permission(self, request, view):
        return   request.user.is_authenticated and (request.user.role == User.Role.CUSTOMER)
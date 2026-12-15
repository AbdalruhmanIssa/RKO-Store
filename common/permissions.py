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

# Phase 7: only a SuperAdmin may change roles (so only a SuperAdmin can create Admins).
class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.SUPERADMIN


# Phase 7: an OBJECT-level check. has_permission (the whole endpoint) is left at its default,
# True; DRF calls has_object_permission from the view's get_object(), with the user from the
# URL as obj. False -> 403 with `message`.
# (= a resource-based IAuthorizationService check in ASP.NET, after loading the entity.)
class CanManageUser(BasePermission):
    message = 'You can only manage users whose role is below yours.'

    def has_object_permission(self, request, view, obj):
        return request.user.outranks(obj)

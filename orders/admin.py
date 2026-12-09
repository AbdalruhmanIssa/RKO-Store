from django.contrib import admin

from .models import Order, OrderItem


# The lines, shown inside the order page (same idea as ProductImage inside Product).
class OrderItemInline(admin.TabularInline):
    model = OrderItem
    fields = ('product', 'product_name', 'price', 'count', 'line_total')
    readonly_fields = ('line_total',)   # a @property: the admin can show it, never edit it
    extra = 0                           # no empty "add another" rows


# Read-only, like CartItemAdmin: the admin form never calls orders/services.py, so a change
# here would skip the status rules (shipped_date, stock returned on cancel). Status changes
# go through PATCH /api/admin/orders/<id>/status/.
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'status', 'payment_method', 'total', 'created_at', 'shipped_date')
    list_filter = ('status', 'payment_method')
    search_fields = ('id', 'user__email', 'tracking_number')
    list_select_related = ('user',)
    inlines = [OrderItemInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    # Orders are records: never deleted, only Canceled
    def has_delete_permission(self, request, obj=None):
        return False

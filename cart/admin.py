from django.contrib import admin

from .models import CartItem


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'count')
    list_filter = ('user',)
    search_fields = ('user__email', 'product__name')
    # load user + product in the same query as the lines (no N+1 in the list page)
    list_select_related = ('user', 'product')
    # a search box instead of a dropdown of every user / product
    autocomplete_fields = ('user', 'product')

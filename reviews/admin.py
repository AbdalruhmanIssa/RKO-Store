from django.contrib import admin

from reviews import services
from reviews.models import Review


# Moderation only: admins can read and delete reviews, never write or edit a customer's words.
# Deletes go through the service, so the product's rate is recalculated (the admin's own
# delete would skip it, like the delete_brand gap in the catalog).
@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'user', 'rate', 'created_at')
    list_filter = ('rate',)
    search_fields = ('product__name', 'user__email', 'comment')
    list_select_related = ('product', 'user')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    # the delete button on one review
    def delete_model(self, request, obj):
        services.delete_review(obj)

    # the "delete selected" action on the list page
    def delete_queryset(self, request, queryset):
        for review in queryset:
            services.delete_review(review)

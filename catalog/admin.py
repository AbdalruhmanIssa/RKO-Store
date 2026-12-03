from django.contrib import admin

from .models import Category,Brand


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'created_at', 'updated_at')
    list_filter = ('status',)
    search_fields = ('name',)
@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ('name','main_image', 'status', 'created_at', 'updated_at')
    list_filter = ('status',)
    search_fields = ('name',)

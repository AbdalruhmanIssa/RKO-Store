from django.contrib import admin

from .models import Brand, Category, Product, ProductImage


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


# Edits a product's sub-images as table rows on the product's own page.
# Defined ABOVE ProductAdmin: the class body below needs this name to exist already.
class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1  # empty rows offered for new images


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'brand', 'price', 'discount', 'quantity', 'status', 'updated_at')
    list_filter = ('status', 'category', 'brand')
    search_fields = ('name',)
    # select_related: load category + brand in the same query as the products (no N+1 in the list page)
    list_select_related = ('category', 'brand')
    inlines = [ProductImageInline]

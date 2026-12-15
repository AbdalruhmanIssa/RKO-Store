from catalog.models import Brand, Category, Product, ProductImage
from rest_framework import serializers


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name']

class AdminCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'status', 'created_at', 'updated_at']
        read_only_fields = ['status', 'created_at', 'updated_at']

class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ['id', 'name','main_image']


class AdminBrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ['id', 'name', 'main_image', 'status', 'created_at', 'updated_at']
        read_only_fields = ['status', 'created_at', 'updated_at']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image']


# Nested: category/brand come out as objects, not ids. The view must load them with
# select_related/prefetch_related, or every product costs extra queries (N+1).
class ProductSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    brand = BrandSerializer(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    final_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Product
        fields = ['id', 'name', 'description', 'price','final_price', 'discount', 'quantity', 'main_image',
                  'category', 'brand','images', 'rate', 'reviews_count']


# Admin side: category/brand are WRITTEN and READ as ids (ModelSerializer's default for a FK
# is PrimaryKeyRelatedField), so the admin sends {"category": 3}. Customers get nested objects.
class AdminProductSerializer(serializers.ModelSerializer):
    final_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    # Several files under one multipart key (C#: List<IFormFile> SubImages).
    # write_only: accepted on input, never in the response (that's what `images` is for)
    uploaded_images = serializers.ListField(child=serializers.ImageField(), write_only=True, required=False)

    class Meta:
        model = Product
        fields = ['id', 'name', 'description', 'price', 'discount', 'final_price', 'quantity',
                  'main_image', 'category', 'brand', 'images', 'uploaded_images', 'rate', 'reviews_count',
                  'status', 'created_at', 'updated_at']
        # rate / reviews_count: only reviews/services.py writes them
        read_only_fields = ['rate', 'reviews_count', 'status', 'created_at', 'updated_at']

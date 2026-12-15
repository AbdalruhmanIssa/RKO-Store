from django.urls import path

from reviews import views

# Mounted under 'api/' in config/urls.py: /api/products/<id>/reviews/
# A plain path, not a router: one URL, nested under the catalog's products.
# The catalog router's product detail route ends at products/<pk>/, so the two never clash.
urlpatterns = [
    path('products/<int:product_pk>/reviews/', views.ProductReviewListView.as_view(), name='product-reviews'),
]

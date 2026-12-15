from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import AllowAny

from catalog.models import Product
from common.pagination import StandardPagination
from common.permissions import IsCustomer
from reviews import services
from reviews.models import Review
from reviews.serializers import ReviewSerializer


# GET  /api/products/<product_pk>/reviews/   anyone, newest first, paginated
# POST /api/products/<product_pk>/reviews/   customers {rate, comment?} -> 201
# (= AY Shop's ReviewsController.AddReview, plus a list it didn't have.)
# ListCreateAPIView = GenericAPIView + list() + create(): no router needed for one URL.
class ProductReviewListView(generics.ListCreateAPIView):
    serializer_class = ReviewSerializer
    pagination_class = StandardPagination

    # One view, two rules: reading is public, writing is for customers.
    # DRF calls this before the handler: anonymous POST -> 401, admin POST -> 403.
    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsCustomer()]
        return [AllowAny()]

    # The product from the URL, if customers may see it. Hidden or unknown -> 404.
    def get_product(self):
        return get_object_or_404(Product.objects.visible(), pk=self.kwargs['product_pk'])

    def get_queryset(self):
        # the docs generator calls this with no URL kwargs (see CartViewSet)
        if getattr(self, 'swagger_fake_view', False):
            return Review.objects.none()
        # select_related('user'): user_name needs the user, in the same query (no N+1)
        return self.get_product().reviews.select_related('user')

    # create() has validated the body; the service applies the rules and saves.
    # Setting serializer.instance makes create() return the saved review with a 201.
    def perform_create(self, serializer):
        serializer.instance = services.add_review(self.request.user, self.get_product(),
                                                  **serializer.validated_data)

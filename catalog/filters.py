import django_filters

from catalog.models import Product


# A FilterSet = a [FromQuery] filter DTO that also applies itself to the queryset
class ProductFilter(django_filters.FilterSet):
    # ?min_price=200  ->  WHERE price >= 200
    min_price = django_filters.NumberFilter(field_name='price', lookup_expr='gte')
    max_price = django_filters.NumberFilter(field_name='price', lookup_expr='lte')
    # TODO: max_price  ->  WHERE price <= ...   (same line, one word different)

    class Meta:
        model = Product
        # ?category=3 / ?brand=2: exact match; the id is validated (unknown id -> 400)
        fields = ['category', 'brand']
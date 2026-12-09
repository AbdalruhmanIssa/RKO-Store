from rest_framework import serializers


# INPUT: the query string (?date_from=2026-12-01&date_to=2026-12-31). Both optional, inclusive.
# A bad date ("2026-13-01") is a 400 before any query runs.
class ReportPeriodSerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if 'date_from' in attrs and 'date_to' in attrs and attrs['date_from'] > attrs['date_to']:
            raise serializers.ValidationError({'date_to': ['Must be on or after date_from.']},
                                              code='invalid_period')
        return attrs


# OUTPUT for the JSON version: describes the dict that reports.services.sales_report() returns.
class ProductSalesSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    name = serializers.CharField()
    orders = serializers.IntegerField()
    units = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)


class SalesReportSerializer(serializers.Serializer):
    date_from = serializers.DateField(allow_null=True)
    date_to = serializers.DateField(allow_null=True)
    generated_at = serializers.DateTimeField()
    orders = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    units_sold = serializers.IntegerField()
    average_order = serializers.DecimalField(max_digits=14, decimal_places=2)
    by_status = serializers.DictField(child=serializers.IntegerField())
    products = ProductSalesSerializer(many=True)

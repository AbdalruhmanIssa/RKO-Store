from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsAdminRole
from reports import documents, services
from reports.serializers import ReportPeriodSerializer, SalesReportSerializer


# GET /api/admin/reports/sales/        -> JSON
# GET /api/admin/reports/sales/pdf/    -> a PDF download
# GET /api/admin/reports/sales/docx/   -> a Word download
# All three take ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD (optional, inclusive).
# Three small classes (not one view with a file_type argument) so the API docs can show
# a different response for each URL: JSON, a PDF file, a Word file.
class SalesReportView(APIView):
    permission_classes = [IsAdminRole]

    # parameters=[a Serializer]: its fields are documented as ?query parameters
    @extend_schema(parameters=[ReportPeriodSerializer], responses=SalesReportSerializer)
    def get(self, request):
        return Response(SalesReportSerializer(self.report(request)).data)

    # Shared by the three URLs. query_params = the ?a=b part (= [FromQuery]).
    # Errors -> 400 JSON, even on the pdf/docx URLs: validation runs before any file is built.
    def report(self, request):
        period = ReportPeriodSerializer(data=request.query_params)
        period.is_valid(raise_exception=True)
        return services.sales_report(**period.validated_data)


# The file versions: same report(), different get(). Subclasses only set three attributes.
class SalesReportFileView(SalesReportView):
    build = None          # set with staticmethod(...) in the subclasses (see below)
    content_type = None
    extension = None

    def get(self, request):
        # A plain Django HttpResponse with bytes (= return File(bytes, contentType, fileName) in
        # ASP.NET). DRF's Response would try to render the bytes as JSON.
        response = HttpResponse(self.build(self.report(request)), content_type=self.content_type)
        # attachment = "download it" (inline would open it in the browser tab)
        filename = f'sales-report-{timezone.now():%Y-%m-%d}.{self.extension}'
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


class SalesReportPdfView(SalesReportFileView):
    # staticmethod: a plain function stored on a class is called as a method, with self as
    # its first argument: self.build(report) would become sales_report_pdf(self, report)
    build = staticmethod(documents.sales_report_pdf)
    content_type = 'application/pdf'
    extension = 'pdf'

    # BINARY = "a file", shown with a download link in Swagger UI
    @extend_schema(parameters=[ReportPeriodSerializer], responses={(200, content_type): OpenApiTypes.BINARY})
    def get(self, request):
        return super().get(request)


class SalesReportDocxView(SalesReportFileView):
    build = staticmethod(documents.sales_report_docx)
    content_type = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    extension = 'docx'

    @extend_schema(parameters=[ReportPeriodSerializer], responses={(200, content_type): OpenApiTypes.BINARY})
    def get(self, request):
        return super().get(request)

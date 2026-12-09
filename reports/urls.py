from django.urls import path

from reports import views

# Any other ending (xlsx/) matches nothing: a 404.
urlpatterns = [
    path('admin/reports/sales/', views.SalesReportView.as_view(), name='admin-report-sales'),
    path('admin/reports/sales/pdf/', views.SalesReportPdfView.as_view(), name='admin-report-sales-pdf'),
    path('admin/reports/sales/docx/', views.SalesReportDocxView.as_view(), name='admin-report-sales-docx'),
]

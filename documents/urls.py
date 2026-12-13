from django.urls import path

from documents import views

urlpatterns = [
    path('admin/documents/extract-text/', views.ExtractTextView.as_view(), name='admin-document-extract-text'),
]

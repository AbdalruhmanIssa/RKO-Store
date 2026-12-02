from django.shortcuts import render
from rest_framework import permissions, viewsets

from catalog.models import Category
from catalog.serializers import CategorySerializer

# Create your views here.
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.active()
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]

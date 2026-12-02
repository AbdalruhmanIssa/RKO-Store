import pytest
from django.db import IntegrityError
from catalog.models import Category
from conftest import api_client
#__str__ returns the name (the admin and the shell use it).
#A new category is Active by default. This proves the BaseModel inheritance works.
#Two categories with the same name raise IntegrityError.
#Category.objects.active() returns only active ones.

@pytest.mark.django_db
def test_category_name_unique(api_client):#checks if the name of the category is unique. If not it raises an IntegrityError
    Category.objects.create(name='Electronics')#category.object is a manager that allows you to create, retrieve, update and delete objects from the database. It is a class that inherits from models.Manager. It is used to interact with the database. It is used to create, retrieve, update and delete objects from the database.
    with pytest.raises(IntegrityError):
        Category.objects.create(name='Electronics')

@pytest.mark.django_db
def test_category_str(api_client):#checks if the __str__ method returns the name of the category
    category = Category(name='Electronics')
    assert str(category) == 'Electronics'

@pytest.mark.django_db   
def test_new_category_is_active_by_default(api_client):#checks if the default status of a new category is Active
    category = Category(name='Electronics')
    assert category.status == Category.Status.ACTIVE  #what does assert do? It checks if the condition is true, if not it raises an AssertionError

@pytest.mark.django_db    
def test_category_objects_active(api_client):#checks if Category.objects.active() returns only active categories
    category1 = Category.objects.create(name='Electronics', status=Category.Status.ACTIVE)
    category2 = Category.objects.create(name='Clothing', status=Category.Status.INACTIVE)
    active_categories = Category.objects.active()
    assert category1 in active_categories
    assert category2 not in active_categories
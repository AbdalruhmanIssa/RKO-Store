import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient
from catalog.models import Category,Brand
from conftest import api_client
from django.core.files.uploadedfile import SimpleUploadedFile
#__str__ returns the name (the admin and the shell use it).
#A new category is Active by default. This proves the BaseModel inheritance works.
#Two categories with the same name raise IntegrityError.
#Category.objects.active() returns only active ones.
# Start of Category Model Tests.
@pytest.mark.django_db
def test_category_name_unique(api_client: APIClient):#checks if the name of the category is unique. If not it raises an IntegrityError
    Category.objects.create(name='Electronics')#category.object is a manager that allows you to create, retrieve, update and delete objects from the database. It is a class that inherits from models.Manager. It is used to interact with the database. It is used to create, retrieve, update and delete objects from the database.
    with pytest.raises(IntegrityError):
        Category.objects.create(name='Electronics')

@pytest.mark.django_db
def test_category_str(api_client: APIClient):#checks if the __str__ method returns the name of the category
    category = Category(name='Electronics')
    assert str(category) == 'Electronics'

@pytest.mark.django_db   
def test_new_category_is_active_by_default(api_client: APIClient):#checks if the default status of a new category is Active
    category = Category(name='Electronics')
    assert category.status == Category.Status.ACTIVE  #what does assert do? It checks if the condition is true, if not it raises an AssertionError

@pytest.mark.django_db    
def test_category_objects_active(api_client: APIClient):#checks if Category.objects.active() returns only active categories
    category1 = Category.objects.create(name='Electronics', status=Category.Status.ACTIVE)
    category2 = Category.objects.create(name='Clothing', status=Category.Status.INACTIVE)
    active_categories = Category.objects.active()
    assert category1 in active_categories
    assert category2 not in active_categories
#End of Category Model Tests

#Start of Brand Model Tests
@pytest.mark.django_db
def test_brand_str(api_client: APIClient):#checks if the __str__ method returns the name of the brand
    brand = Brand(name='Apple')
    assert str(brand) == 'Apple'

@pytest.mark.django_db   
def test_new_brand_is_active_by_default(api_client: APIClient):#checks if the default status of a new brand is Active
    brand = Brand(name='Apple')
    assert brand.status == Brand.Status.ACTIVE

@pytest.mark.django_db
def test_brand_name_unique(api_client: APIClient):
    Brand.objects.create(name='Apple')
    with pytest.raises(IntegrityError):
        Brand.objects.create(name='Apple')
@pytest.mark.django_db    
def test_brand_objects_active(api_client: APIClient):#checks if brand.objects.active() returns only active categories
    b1 = Brand.objects.create(name='Apple', status=Brand.Status.ACTIVE)
    b2 = Brand.objects.create(name='Adidas', status=Brand.Status.INACTIVE)
    active_brands = Brand.objects.active()
    assert b1 in active_brands
    assert b2 not in active_brands

#Saving a brand with an image puts the file under brands/ and the file exists on disk	
@pytest.mark.django_db
def test_brand_save_image(api_client: APIClient):
    fake = SimpleUploadedFile('photo.png', b'any bytes', content_type='image/png')
    brand = Brand.objects.create(name='Apple', main_image=fake)

    # main_image is now a FieldFile; .name is the path saved in the DB (relative to MEDIA_ROOT)
    assert brand.main_image.name.startswith('brands/')
    # the storage really wrote the bytes to disk (like File.Exists)
    assert brand.main_image.storage.exists(brand.main_image.name)

    


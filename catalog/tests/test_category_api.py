import pytest
from django.urls import reverse
from catalog.models import Category
''' List shows only active categories, sorted by name. Create Phones (active), Laptops (active) and Tablets (inactive). GET the list, then assert the names in the response are exactly ['Laptops', 'Phones']. Checking the exact list tests the filter and the ordering together.
List items only have id and name. This is your response contract, the same as AY Shop's CategoryResponse. Customers don't need status (it's always active for them) or the timestamps.
Detail of an active category returns 200 and the right name.
Detail of an inactive category returns 404. This is the AY Shop bug, now covered by a test.
POST to the list returns 405. This proves the endpoint is read-only.'''
@pytest.mark.django_db
def test_category_list_shows_only_active_categories_sorted_by_name(api_client):
    # Create categories
    Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    Category.objects.create(name='Laptops', status=Category.Status.ACTIVE)
    Category.objects.create(name='Tablets', status=Category.Status.INACTIVE)

    # Get the list of categories
    url = reverse('category-list')
    response = api_client.get(url)

    # Assert the response is 200 OK
    assert response.status_code == 200

    # Assert the names in the response are exactly ['Laptops', 'Phones']
    expected_names = ['Laptops', 'Phones']
    actual_names = [category['name'] for category in response.data]
    assert actual_names == expected_names
@pytest.mark.django_db
def test_category_list_only_shows_id_and_name(api_client):
    # Create categories
    Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    Category.objects.create(name='Laptops', status=Category.Status.ACTIVE)

    # Get the list of categories
    url = reverse('category-list')
    response = api_client.get(url)

    # Assert the response is 200 OK
    assert response.status_code == 200

    # Assert the list contains only id and name
    assert response.data[0].keys() == {'id', 'name'}
    #for category in response.data:
     #   assert 'id' in category
      #  assert 'name' in category
       # assert len(category) == 2

@pytest.mark.django_db
def test_category_detail_of_active_category_returns_200(api_client):
    # Create an active category
    category = Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    response = api_client.get(reverse('category-detail', args=[category.id]))
    assert response.data['name'] == 'Phones'
    assert response.status_code == 200

@pytest.mark.django_db
def test_category_detail_of_inactive_category_returns_404(api_client):
    # Create an inactive category
    category = Category.objects.create(name='Tablets', status=Category.Status.INACTIVE)
    response = api_client.get(reverse('category-detail', args=[category.id]))
    assert response.status_code == 404
@pytest.mark.django_db
def test_category_list_post_returns_405(api_client):
    # Attempt to POST to the category list endpoint
    url = reverse('category-list')
    response = api_client.post(url, {'name': 'New Category'})

    # Assert the response is 405 Method Not Allowed
    assert response.status_code == 405

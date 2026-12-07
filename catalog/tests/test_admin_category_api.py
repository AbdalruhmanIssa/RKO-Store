''' Behaviour (authenticated as your admin fixture)
The list includes inactive categories. Create one active and one inactive category; both names should be in the response, and each item has a status key.
Create returns 201, and Category.objects.get(name=...) shows the category exists and is Active.
A duplicate name returns 400. Create "Phones" directly in the database, then POST "Phones" through the API.
status in the body is ignored. POST {"name": "X", "status": "inactive"} → the saved category is still Active.
PATCH renames. PATCH the detail URL with a new name → 200, and after refresh_from_db() the name has changed.
DELETE removes the row. → 204, and Category.objects.filter(id=...).exists() is False.
Toggle flips the status. PATCH the toggle URL → 200, and response.data["status"] is "inactive" for a category that was active.
Toggle on a missing id returns 404. Use an id that doesn't exist, like 999999.
A customer can't toggle. Authenticate as the customer → 403.'''
import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import Category,Brand


# ---------- Permissions ----------

@pytest.mark.django_db
def test_anonymous_cannot_list_admin_categories(api_client):
    response = api_client.get(reverse('admin-category-list'))

    # 401, not 403: no credentials at all, and JWT (the first auth class) asks for a Bearer token
    assert response.status_code == 401


@pytest.mark.django_db
def test_customer_cannot_list_admin_categories(api_client, customer_user):
    api_client.force_authenticate(user=customer_user)

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("role", [User.Role.ADMIN, User.Role.SUPERADMIN])
def test_admin_roles_can_list_admin_categories(api_client, role):
    user = User.objects.create_user(username="staff", email="staff@example.com", password="pass12345", role=role)
    api_client.force_authenticate(user=user)

    response = api_client.get(reverse('admin-category-list'))

    assert response.status_code == 200


# ---------- Behaviour (as admin) ----------

#list of inactive categories
@pytest.mark.django_db
def test_category_list_includes_inactive_categories(admin_api_client):
    # Create an active category
    Category.objects.create(name='Active Category', status=Category.Status.ACTIVE)
    # Create an inactive category
    Category.objects.create(name='Inactive Category', status=Category.Status.INACTIVE)

    # Get the list of categories
    url = reverse('admin-category-list')
    response = admin_api_client.get(url)

    # Assert the response is 200 OK
    assert response.status_code == 200

    # Assert both categories are in the response
    category_names = [category['name'] for category in response.data]
    assert 'Active Category' in category_names
    assert 'Inactive Category' in category_names

    # Admins see the status (customers don't)
    assert 'status' in response.data[0]


@pytest.mark.django_db
def test_category_create(admin_api_client):
    url = reverse('admin-category-list')
    data = {'name': 'New Category'}
    response = admin_api_client.post(url, data)

    assert response.status_code == 201
    assert Category.objects.get(name='New Category').status == Category.Status.ACTIVE


@pytest.mark.django_db
def test_category_create_duplicate_name(admin_api_client):
    Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    url = reverse('admin-category-list')
    data = {'name': 'Phones'}
    response = admin_api_client.post(url, data)

    assert response.status_code == 400


@pytest.mark.django_db
def test_category_create_ignores_status(admin_api_client):
    url = reverse('admin-category-list')
    data = {'name': 'X', 'status': 'inactive'}
    response = admin_api_client.post(url, data)

    assert response.status_code == 201
    assert Category.objects.get(name='X').status == Category.Status.ACTIVE #makw sure status is still active


@pytest.mark.django_db
def test_category_patch_renames(admin_api_client):
    category = Category.objects.create(name='Old Name', status=Category.Status.ACTIVE)
    url = reverse('admin-category-detail', args=[category.id])
    data = {'name': 'New Name'}
    response = admin_api_client.patch(url, data)

    assert response.status_code == 200
    category.refresh_from_db()
    assert category.name == 'New Name'


@pytest.mark.django_db
def test_category_delete(admin_api_client):
    category = Category.objects.create(name='To Be Deleted', status=Category.Status.ACTIVE)
    url = reverse('admin-category-detail', args=[category.id])
    response = admin_api_client.delete(url)

    assert response.status_code == 204
    assert not Category.objects.filter(id=category.id).exists()


@pytest.mark.django_db
def test_category_toggle_status(admin_api_client):
    category = Category.objects.create(name='Toggle Me', status=Category.Status.ACTIVE)
    url = reverse('admin-category-toggle-status', args=[category.id])
    response = admin_api_client.patch(url)

    assert response.status_code == 200
    category.refresh_from_db()# is this a patch request? yes, it is a patch request to toggle the status of the category
    assert category.status == Category.Status.INACTIVE
    assert response.data['status'] == 'inactive'


@pytest.mark.django_db
def test_category_toggle_status_missing_id(admin_api_client):
    url = reverse('admin-category-toggle-status', args=[999999])  # Use a non-existent ID
    response = admin_api_client.patch(url)

    assert response.status_code == 404


@pytest.mark.django_db
def test_customer_cannot_toggle_category_status(api_client, customer_user):
    category = Category.objects.create(name='Toggle Me', status=Category.Status.ACTIVE)
    url = reverse('admin-category-toggle-status', args=[category.id])

    # Authenticate as the customer user
    api_client.force_authenticate(user=customer_user)

    response = api_client.patch(url)

    assert response.status_code == 403


# ---------- Delete protection (step 4a) ----------

@pytest.mark.django_db
def test_deleting_category_with_products_returns_400(make_product, category, admin_api_client):
    make_product(category=category)
    url = reverse('admin-category-detail', args=[category.id])

    response = admin_api_client.delete(url)

    assert response.status_code == 400
    assert response.data['detail']  # a message is there (KeyError if the key is missing)
    assert Category.objects.filter(id=category.id).exists()


@pytest.mark.django_db
def test_deleting_brand_with_products_sets_their_brand_to_null(make_product, admin_api_client):
    # Green from the start: SET_NULL never raises ProtectedError, so the handler must not affect it
    brand = Brand.objects.create(name='abood')
    product = make_product(brand=brand)
    url = reverse('admin-brand-detail', args=[brand.id])

    response = admin_api_client.delete(url)

    assert response.status_code == 204
    product.refresh_from_db()
    assert product.brand is None

'''Admin Product API.
Repeated patterns (written for you): permissions, list shows everything, create with a main image,
validation from the model validators, toggle via the shared ToggleStatusMixin.
Yours (step 4a) are at the bottom.'''
from decimal import Decimal

import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import Brand, Category, Product


# ---------- Permissions ----------

@pytest.mark.django_db
def test_anonymous_cannot_list_admin_products(api_client):
    response = api_client.get(reverse('admin-product-list'))
    # 403 for now; becomes 401 in Phase 3 when JWT is the first authentication class
    assert response.status_code == 403


@pytest.mark.django_db
def test_customer_cannot_list_admin_products(api_client, customer_user):
    api_client.force_authenticate(user=customer_user)
    response = api_client.get(reverse('admin-product-list'))
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("role", [User.Role.ADMIN, User.Role.SUPERADMIN])
def test_admin_roles_can_list_admin_products(api_client, role):
    user = User.objects.create_user(username="staff", password="pass12345", role=role)
    api_client.force_authenticate(user=user)
    response = api_client.get(reverse('admin-product-list'))
    assert response.status_code == 200


# ---------- Behaviour (as admin) ----------

@pytest.mark.django_db
def test_admin_list_includes_inactive_and_hidden_products(admin_api_client, make_product):
    make_product(name='A Active')
    make_product(name='B Inactive', status=Product.Status.INACTIVE)
    off_category = Category.objects.create(name='Old', status=Category.Status.INACTIVE)
    make_product(name='C In inactive category', category=off_category)

    response = admin_api_client.get(reverse('admin-product-list'))

    assert [p['name'] for p in response.data] == ['A Active', 'B Inactive', 'C In inactive category']
    assert 'status' in response.data[0]


@pytest.mark.django_db
def test_admin_product_shows_category_and_brand_as_ids(admin_api_client, make_product, category):
    brand = Brand.objects.create(name='Apple')
    product = make_product(brand=brand)

    response = admin_api_client.get(reverse('admin-product-detail', args=[product.id]))

    assert response.data['category'] == category.id
    assert response.data['brand'] == brand.id


@pytest.mark.django_db
def test_admin_creates_product_with_main_image(admin_api_client, make_image, category):
    data = {'name': 'Pixel', 'price': '499.00', 'quantity': 5,
            'category': category.id, 'main_image': make_image('pixel.png')}

    response = admin_api_client.post(reverse('admin-product-list'), data, format='multipart')

    assert response.status_code == 201
    product = Product.objects.get(name='Pixel')
    assert product.category == category
    assert product.brand is None
    assert product.main_image.name.startswith('products/')
    assert product.status == Product.Status.ACTIVE


@pytest.mark.django_db
def test_admin_create_without_category_returns_400(admin_api_client, make_image):
    data = {'name': 'Pixel', 'price': '499.00', 'main_image': make_image()}
    response = admin_api_client.post(reverse('admin-product-list'), data, format='multipart')
    assert response.status_code == 400
    assert response.data['category'][0].code == 'required'


@pytest.mark.django_db
def test_admin_patch_discount_over_100_returns_400(admin_api_client, make_product):
    # ModelSerializer copies the model's validators, so this is a 400, not a DB IntegrityError (500)
    product = make_product()
    response = admin_api_client.patch(reverse('admin-product-detail', args=[product.id]), {'discount': '100.01'})
    assert response.status_code == 400
    assert response.data['discount'][0].code == 'max_value'


@pytest.mark.django_db
def test_admin_patch_zero_price_returns_400(admin_api_client, make_product):
    product = make_product()
    response = admin_api_client.patch(reverse('admin-product-detail', args=[product.id]), {'price': '0'})
    assert response.status_code == 400
    assert response.data['price'][0].code == 'min_value'


@pytest.mark.django_db
def test_admin_patch_updates_price_and_final_price(admin_api_client, make_product):
    product = make_product(discount=Decimal('10'))
    response = admin_api_client.patch(reverse('admin-product-detail', args=[product.id]), {'price': '200.00'})
    assert response.status_code == 200
    assert response.data['final_price'] == '180.00'
    product.refresh_from_db()
    assert product.price == Decimal('200.00')


@pytest.mark.django_db
def test_admin_toggle_product_status(admin_api_client, make_product):
    product = make_product()
    response = admin_api_client.patch(reverse('admin-product-toggle-status', args=[product.id]))
    assert response.status_code == 200
    assert response.data['status'] == 'inactive'
    product.refresh_from_db()
    assert product.status == Product.Status.INACTIVE


@pytest.mark.django_db
def test_admin_toggle_product_missing_id_returns_404(admin_api_client):
    response = admin_api_client.patch(reverse('admin-product-toggle-status', args=[999999]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_customer_cannot_toggle_product(api_client, customer_user, make_product):
    product = make_product()
    api_client.force_authenticate(user=customer_user)
    response = api_client.patch(reverse('admin-product-toggle-status', args=[product.id]))
    assert response.status_code == 403


@pytest.mark.django_db
def test_admin_product_list_query_count(admin_api_client, make_product, make_image, django_assert_num_queries):
    for i in range(3):
        product = make_product(name=f'Product {i}')
        product.images.create(image=make_image('front.png'))
    # 1 products + JOINs, 1 images; force_authenticate means no user query
    with django_assert_num_queries(2):
        admin_api_client.get(reverse('admin-product-list'))


# ---------- Yours (step 4a) ----------

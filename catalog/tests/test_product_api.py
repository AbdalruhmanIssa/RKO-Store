from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Brand, Category, Product


# ---------------------------------------------------------------------------
# Repeated patterns (written for you: same ideas as test_brand_api.py)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_anonymous_can_list_products(api_client, make_product):
    make_product()
    response = api_client.get(reverse('product-list'))
    assert response.status_code == 200
    # Paginated: the list is inside 'results'
    assert len(response.data['results']) == 1


@pytest.mark.django_db
def test_product_list_shows_only_active_products(api_client, make_product):
    make_product(name='Visible')
    make_product(name='Hidden', status=Product.Status.INACTIVE)
    response = api_client.get(reverse('product-list'))
    assert [p['name'] for p in response.data['results']] == ['Visible']


@pytest.mark.django_db
def test_product_detail_returns_active_product(api_client, make_product):
    product = make_product(name='iPhone')
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.status_code == 200
    assert response.data['name'] == 'iPhone'


@pytest.mark.django_db
def test_inactive_product_detail_returns_404(api_client, make_product):
    product = make_product(status=Product.Status.INACTIVE)
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_customer_api_is_read_only(api_client):
    response = api_client.post(reverse('product-list'), {'name': 'X'})
    assert response.status_code == 405


@pytest.mark.django_db
def test_product_main_image_is_absolute_url(api_client, make_product):
    product = make_product()
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.data['main_image'] == 'http://testserver/media/' + product.main_image.name


@pytest.mark.django_db
def test_money_fields_are_strings(api_client, make_product):
    # DRF sends DecimalField as a string by default ("999.99"), so no float rounding on the way out
    product = make_product()
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.data['price'] == '999.99'
    assert response.data['discount'] == '0.00'


# ---------------------------------------------------------------------------
# Your tests (step 3): nested data + query count
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_product_detail_returns_nested_category_brand_and_images(make_product,make_image,api_client,category):
    
    brand= Brand.objects.create(name='Apple')
    product= make_product(brand=brand)
    product.images.create(image=make_image('front.png'))
    product.images.create(image=make_image('back.png'))

    response=api_client.get(reverse('product-detail',args=[product.id]))

    assert response.data['category']== {'id':category.id,'name':'Phones' }
    assert response.data['brand']['name']=='Apple'
    assert len(response.data['images'])==2
    # images[0] is a dict {'id': ..., 'image': url}; storage may add a suffix, so check the prefix
    assert response.data['images'][0]['image'].startswith('http://testserver/media/products/images/')


@pytest.mark.django_db
def test_product_list_query_count_does_not_grow(make_product,make_image,api_client,django_assert_num_queries):
    # Arrange OUTSIDE the block: these setup queries must not be counted
    for i in range(3):
        brand = Brand.objects.create(name=f'Brand {i}')  # brand names are unique
        product = make_product(name=f'Product {i}', brand=brand)
        product.images.create(image=make_image('front.png'))
        product.images.create(image=make_image('back.png'))

    # 1 COUNT(*) for pagination, 1 for products + category + brand (JOINs),
    # 1 for all their images, no matter how many products there are
    with django_assert_num_queries(3):
        api_client.get(reverse('product-list'))
@pytest.mark.django_db      
def test_product_without_brand_has_null_brand(make_product,api_client):
    product=make_product()
    response=api_client.get(reverse('product-detail',args=[product.id]))
    assert response.data['brand'] is None

# ---------------------------------------------------------------------------
# Step 3b: the customer API uses visible(), and sends final_price
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_product_in_inactive_category_is_hidden_from_list(api_client, make_product, category):
    make_product()
    category.status = Category.Status.INACTIVE
    category.save()
    response = api_client.get(reverse('product-list'))
    assert response.data['results'] == []


@pytest.mark.django_db
def test_product_with_inactive_brand_detail_returns_404(api_client, make_product):
    brand = Brand.objects.create(name='Sam', status=Brand.Status.INACTIVE)
    product = make_product(brand=brand)
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_final_price_is_in_json_as_string(api_client, make_product):
    product = make_product(price=Decimal('200.00'), discount=Decimal('10'))
    response = api_client.get(reverse('product-detail', args=[product.id]))
    assert response.data['final_price'] == '180.00'

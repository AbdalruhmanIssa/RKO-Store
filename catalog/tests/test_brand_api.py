import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from catalog.models import Brand

'''Customer Brand API (read-only, anonymous).
List shows only active brands, sorted by name.
List items have exactly id, name and main_image: no status or timestamps leak out.
Detail of an active brand returns 200; detail of an inactive brand returns 404.
POST to the list returns 405: the endpoint is read-only.
main_image is an absolute URL built from the request (AY Shop's MainImageURL, without a hard-coded host),
and null when the brand has no image.'''


@pytest.mark.django_db
def test_brand_list_shows_only_active_brands_sorted_by_name(api_client):
    # Created out of order, with one inactive brand
    Brand.objects.create(name='Nike', status=Brand.Status.ACTIVE)
    Brand.objects.create(name='Apple', status=Brand.Status.ACTIVE)
    Brand.objects.create(name='Prado', status=Brand.Status.INACTIVE)

    response = api_client.get(reverse('brand-list'))

    assert response.status_code == 200
    # Checks the filter (no Prado) and the ordering (Apple before Nike) together
    actual_names = [brand['name'] for brand in response.data]
    assert actual_names == ['Apple', 'Nike']


@pytest.mark.django_db
def test_brand_list_shows_only_id_name_and_main_image(api_client):
    # No image needed: the main_image key is there even when it's null
    Brand.objects.create(name='Nike')

    response = api_client.get(reverse('brand-list'))

    assert response.status_code == 200
    assert len(response.data) == 1
    assert response.data[0].keys() == {'id', 'name', 'main_image'}


@pytest.mark.django_db
def test_brand_detail_of_active_brand_returns_200(api_client):
    brand = Brand.objects.create(name='Apple')

    response = api_client.get(reverse('brand-detail', args=[brand.id]))

    # Status first: if it were 404, response.data['name'] would raise a confusing KeyError
    assert response.status_code == 200
    assert response.data['name'] == 'Apple'


@pytest.mark.django_db
def test_brand_detail_of_inactive_brand_returns_404(api_client):
    brand = Brand.objects.create(name='Nike', status=Brand.Status.INACTIVE)

    response = api_client.get(reverse('brand-detail', args=[brand.id]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_brand_list_post_returns_405(api_client):
    response = api_client.post(reverse('brand-list'), {'name': 'New Brand'})

    assert response.status_code == 405


@pytest.mark.django_db
def test_brand_main_image_is_absolute_url(api_client):
    fake = SimpleUploadedFile('photo.png', b'any bytes', content_type='image/png')
    brand = Brand.objects.create(name='Apple', main_image=fake)

    response = api_client.get(reverse('brand-detail', args=[brand.id]))

    assert response.status_code == 200
    # Host 'testserver' comes from the test request; .name is the path really saved (may be renamed)
    assert response.data['main_image'] == 'http://testserver/media/' + brand.main_image.name


@pytest.mark.django_db
def test_brand_without_image_returns_null_main_image(api_client):
    # The model doesn't validate, so a brand can be saved with no image (stored as '')
    brand = Brand.objects.create(name='Apple')

    response = api_client.get(reverse('brand-detail', args=[brand.id]))

    assert response.status_code == 200
    assert response.data['main_image'] is None
